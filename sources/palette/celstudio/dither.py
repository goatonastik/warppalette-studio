import ctypes
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

from .dither_modes import (BAYER, BLUE_NOISE, CROSSHATCH, DIAMONDS, DOTS, GAUSSIAN_NOISE,
                           GRADIENT_NOISE, KERNELS, LINE, NOISE, NOISE_CHANNELS, PATTERNS,
                           PATTERN_MAPPING, TRIANGULAR_NOISE)
from .gpu import (ACCELERATION, AUTO_MIN_PIXELS, BLOCK_PIXELS, MAX_IMAGE_PIXELS,
                  GpuUnavailable, disable_thread_mapper, thread_mapper)

@lru_cache
def native_library():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return ctypes.CDLL(str(root / "native" / "diffuse.dll"))


@lru_cache
def native():
    diffuse = native_library().diffuse
    pointer, integer = ctypes.c_void_p, ctypes.c_int
    diffuse.argtypes = ([pointer, pointer, integer] + [pointer] * 3 + [integer] * 7
                        + [ctypes.c_float, pointer, integer, integer])
    diffuse.restype = None
    return diffuse


@lru_cache
def native_speckles():
    cleanup = native_library().cleanup_speckles
    cleanup.argtypes = [ctypes.c_void_p] * 7 + [ctypes.c_uint32] * 5
    cleanup.restype = None
    return cleanup

def bayer(size):
    matrix = np.zeros((1, 1), dtype=np.float32)
    while len(matrix) < size:
        matrix = np.block([[4 * matrix, 4 * matrix + 2],
                           [4 * matrix + 3, 4 * matrix + 1]])
    return (matrix + 0.5) / (size * size) - 0.5

@lru_cache(maxsize=1)
def blue_noise_tile():
    """Rank a tile by relaxing and filling voids on a toroidal Gaussian density map."""
    side = 64
    area = side * side
    rng = np.random.default_rng(7123)
    mask = np.zeros((side, side), dtype=bool)
    seed_count = area // 8
    mask.flat[rng.choice(area, seed_count, replace=False)] = True
    axis = np.minimum(np.arange(side), side - np.arange(side))
    kernel = np.exp(-(axis[:, None]**2 + axis[None, :]**2) / (2 * 1.5**2))
    density = np.fft.ifft2(np.fft.fft2(mask) * np.fft.fft2(kernel)).real

    def change(occupied, weights, index, to):
        y, x = divmod(index, side)
        occupied[y, x] = to
        shifted = np.roll(kernel, (y, x), axis=(0, 1))
        if to:
            weights += shifted
        else:
            weights -= shifted

    for _ in range(area):
        crowded = np.where(mask, density, -np.inf).argmax()
        change(mask, density, crowded, False)
        empty = np.where(~mask, density, np.inf).argmin()
        change(mask, density, empty, True)
        if empty == crowded:
            break

    rank = np.empty((side, side), dtype=np.int32)
    sparse, sparse_density = mask.copy(), density.copy()
    for value in range(seed_count - 1, -1, -1):
        crowded = np.where(sparse, sparse_density, -np.inf).argmax()
        rank.flat[crowded] = value
        change(sparse, sparse_density, crowded, False)
    for value in range(seed_count, area // 2):
        empty = np.where(~mask, density, np.inf).argmin()
        rank.flat[empty] = value
        change(mask, density, empty, True)
    # Once half the tile is filled, disperse the remaining holes.
    holes = ~mask
    density = kernel.sum() - density
    for value in range(area // 2, area):
        crowded = np.where(holes, density, -np.inf).argmax()
        rank.flat[crowded] = value
        change(holes, density, crowded, False)
    return (rank.astype(np.float32) + .5) / area - .5


@lru_cache
def pattern_tile(method):
    if method in BAYER:
        return bayer(BAYER[method])
    if method == BLUE_NOISE:
        return blue_noise_tile()
    y, x = np.indices((8, 8))
    center_x, center_y = abs(x - 3.5), abs(y - 3.5)
    if method == DOTS:
        score = center_x**2 + center_y**2
    elif method == DIAMONDS:
        score = center_x + center_y
    elif method == LINE:
        score = center_y
    elif method == CROSSHATCH:
        along = (x + y) % 8
        across = (x - y) % 8
        score = np.minimum(np.minimum(along, 8 - along), np.minimum(across, 8 - across))
    else:
        raise ValueError(f"Unknown ordered dither: {method}")
    order = np.lexsort((bayer(8).ravel(), score.ravel()))
    rank = np.empty(64, dtype=np.float32)
    rank[order] = np.arange(64)
    return (rank.reshape(8, 8) + 0.5) / 64 - 0.5


def pattern_block(tile, width, y, rows, settings):
    x = np.arange(width)[None, :] + settings.pattern_x
    yy = np.arange(y, y + rows)[:, None] + settings.pattern_y
    scale = settings.pattern_scale
    degrees = int(settings.pattern_angle[:-1])
    if degrees:
        angle = np.deg2rad(degrees)
        cosine, sine = round(float(np.cos(angle)), 12), round(float(np.sin(angle)), 12)
        x, yy = x * cosine + yy * sine, yy * cosine - x * sine
    size = len(tile)
    return tile[(yy // scale).astype(np.intp) % size, (x // scale).astype(np.intp) % size]


def noise_block(method, part, y, rng, phase, settings):
    if method == GRADIENT_NOISE:
        x = np.arange(part.shape[1], dtype=np.float64)[None, :] + phase[0]
        yy = np.arange(y, y + len(part), dtype=np.float64)[:, None] + phase[1]
        grid = ((.06711056 * x + .00583715 * yy) % 1 * 52.9829189) % 1
        return (grid.astype(np.float32) - .5)[..., None]
    channels = 1 if settings.noise_channels == NOISE_CHANNELS[1] else 3
    shape = (*part.shape[:2], channels)
    if method == GAUSSIAN_NOISE:
        return np.clip(rng.standard_normal(shape, dtype=np.float32) / 6, -.5, .5)
    white = rng.random(shape, dtype=np.float32) - .5
    if method == TRIANGULAR_NOISE:
        return (white + rng.random(shape, dtype=np.float32) - .5) * .5
    return white


def closest_indices(tree, part, colors, paired, check):
    # Resolve distance ties in palette order for both nearest-color slots.
    distance, candidates = tree.query(part, k=min(3 if paired else 2, len(colors)))
    first = candidates[..., 0].copy()
    second = candidates[..., 1].copy() if paired else None
    ties = distance[..., 0] == distance[..., 1]
    if paired and len(colors) > 2:
        ties |= distance[..., 1] == distance[..., 2]
    if ties.any():
        points = part[ties]
        primary = np.empty(len(points), dtype=np.intp)
        secondary = np.empty_like(primary) if paired else None
        for start in range(0, len(points), 4096):
            check()
            chunk = points[start:start+4096, None, :] - colors[None, :, :]
            squared = np.square(chunk).sum(axis=-1)
            best = squared.argmin(axis=1)
            primary[start:start+len(chunk)] = best
            if paired:
                squared[np.arange(len(chunk)), best] = np.inf
                secondary[start:start+len(chunk)] = squared.argmin(axis=1)
        first[ties] = primary
        if paired:
            second[ties] = secondary
    return first, second


def apply_palette_pair(part, colors, selected, second, threshold, allowed, strength):
    # Keep one threshold orientation when the closest swatch changes at the midpoint.
    lower = np.minimum(selected, second)
    upper = np.maximum(selected, second)
    base = colors[lower]
    axis = colors[upper] - base
    length = np.square(axis).sum(axis=-1)
    position = np.divide(((part - base) * axis).sum(axis=-1), length,
                         out=np.zeros_like(length), where=length > 0)
    coverage = np.clip(position, 0, 1) * strength + (selected == upper) * (1 - strength)
    return np.where(allowed, np.where(threshold + .5 < coverage, upper, lower), selected)


def perturbation(part, y, matrix, allowed, rng, phase, settings, amplitude):
    if matrix is not None:
        noise = pattern_block(matrix, part.shape[1], y, len(part), settings)[..., None]
    else:
        noise = noise_block(settings.dither, part, y, rng, phase, settings)
    return noise * amplitude * allowed[..., None]


def map_indices_gpu(rgba, active, colors, settings, check):
    """Map colors with DirectCompute; reuse CPU calculations for seeds and close ties."""
    height, width = rgba.shape[:2]
    method, strength = settings.dither, settings.active_dither_strength / 100
    if settings.acceleration == ACCELERATION[2] or len(colors) < 2:
        return None, "CPU"
    if strength and method in KERNELS and active.any():
        return None, "CPU · classic error diffusion"
    if width > BLOCK_PIXELS or width * height > MAX_IMAGE_PIXELS:
        return None, "CPU · image exceeds DirectCompute buffer limit"
    if settings.acceleration == ACCELERATION[0] and width * height < AUTO_MIN_PIXELS:
        return None, "CPU · small image"

    check()
    try:
        mapper = thread_mapper()
        mapper.prepare(rgba, colors)
    except GpuUnavailable as error:
        disable_thread_mapper(error)
        return None, f"CPU fallback · {error}"

    matrix = pattern_tile(method) if strength and method in PATTERNS and active.any() else None
    paired = matrix is not None and settings.pattern_mapping == PATTERN_MAPPING[1]
    perturbed = (matrix is not None and not paired) or (strength and method in NOISE)
    rng = np.random.default_rng(settings.seed)
    phase = rng.integers(0, 4096, size=2) if method == GRADIENT_NOISE else None
    amplitude = settings.perturbation_range * strength
    step = max(1, min(64, 65536 // width))
    dispatch_rows = max(step, (BLOCK_PIXELS // width // step) * step)
    floating_colors = colors.astype(np.float32)
    indices = np.empty((height, width), dtype=np.uint8)
    tie_tree = None
    for y in range(0, height, dispatch_rows):
        check()
        end = min(y + dispatch_rows, height)
        offsets = None
        if perturbed:
            parts = []
            # Preserve the CPU chunk boundaries so seeded noise keeps the same samples.
            for start in range(y, end, step):
                check()
                stop = min(start + step, end)
                parts.append(perturbation(rgba[start:stop, :, :3], start, matrix, active[start:stop],
                                          rng, phase, settings, amplitude))
            offsets = np.ascontiguousarray(np.concatenate(parts, axis=0), dtype=np.float32)
        try:
            packed = mapper.match(y * width, (end-y) * width, offsets, paired).reshape(end-y, width)
        except GpuUnavailable as error:
            disable_thread_mapper(error)
            return None, f"CPU fallback · {error}"
        selected = (packed & 255).astype(np.uint8)
        if paired:
            second = ((packed >> 8) & 255).astype(np.uint8)
            threshold = pattern_block(matrix, width, y, end-y, settings)
            selected = apply_palette_pair(rgba[y:end, :, :3].astype(np.float32), floating_colors,
                                          selected, second, threshold, active[y:end], strength)
        elif offsets is not None:
            ambiguous = (packed & 65536) != 0
            if ambiguous.any():
                from scipy.spatial import cKDTree

                if tie_tree is None:
                    tie_tree = cKDTree(colors)
                points = rgba[y:end, :, :3][ambiguous].astype(np.float32)
                points += offsets[ambiguous]
                np.clip(points, 0, 255, out=points)
                selected[ambiguous], _ = closest_indices(tie_tree, points, floating_colors, False, check)
        indices[y:end] = selected
    check()
    return indices, f"GPU · {mapper.name}"


def map_indices(rgb, alpha, active, colors, settings, check):
    height, width = alpha.shape
    if len(colors) == 1:
        check()
        return np.zeros((height, width), dtype=np.uint8)
    indices = np.empty((height, width), dtype=np.uint8)
    method, strength = settings.dither, settings.active_dither_strength / 100
    if strength and method in KERNELS and active.any():
        divisor, entries = KERNELS[method]
        taps = np.ascontiguousarray(entries, dtype=np.int32)
        work = np.ascontiguousarray(rgb, dtype=np.float32)
        active = np.ascontiguousarray(active, dtype=np.uint8)
        diffuse = native()
        for y in range(0, height, 24):
            check()
            diffuse(work.ctypes.data, colors.ctypes.data, len(colors), indices.ctypes.data,
                    active.ctypes.data, alpha.ctypes.data, width, height, y,
                    min(height, y+24), settings.serpentine, settings.edge_barrier,
                    settings.alpha_tolerance, strength, taps.ctypes.data, len(taps), divisor)
        return indices

    from scipy.spatial import cKDTree

    tree = cKDTree(colors)
    matrix = pattern_tile(method) if strength and method in PATTERNS and active.any() else None
    paired = matrix is not None and settings.pattern_mapping == PATTERN_MAPPING[1]
    floating_colors = colors.astype(np.float32)
    rng = np.random.default_rng(settings.seed)
    phase = rng.integers(0, 4096, size=2) if method == GRADIENT_NOISE else None
    rows = max(1, min(64, 65536 // width))
    amplitude = settings.perturbation_range * strength
    # Use exact RGB distance for the undithered path, including palette-order ties.
    for y in range(0, height, rows):
        check()
        part = rgb[y:y+rows].astype(np.float32)
        allowed = active[y:y+len(part)]
        if (matrix is not None and not paired) or (strength and method in NOISE):
            part += perturbation(part, y, matrix, allowed, rng, phase, settings, amplitude)
            np.clip(part, 0, 255, out=part)
        selected, second = closest_indices(tree, part, floating_colors, paired, check)
        if paired:
            threshold = pattern_block(matrix, width, y, len(part), settings)
            selected = apply_palette_pair(part, floating_colors, selected, second,
                                          threshold, allowed, strength)
        indices[y:y+rows] = selected
    return indices
