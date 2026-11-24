from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
import math

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

from .alpha import IDENTITY, alpha_lookup
from .dither import map_indices, map_indices_gpu, native_speckles
from .palette import Palette
from .settings import ALGORITHMS, SCOPES

class Cancelled(Exception):
    pass

def check_cancel(event=None):
    if event is not None and event.is_set():
        raise Cancelled()

@dataclass
class Frame:
    rgba: np.ndarray
    metadata: dict

class FrameCache:
    def __init__(self, budget=160 * 1024**2):
        self.frames = OrderedDict()
        self.budget = budget
        self.total = 0
        self.lock = Lock()

    @staticmethod
    def key(path):
        info = path.stat()
        return (path, info.st_size, info.st_mtime_ns)

    def load(self, path):
        key = self.key(path)
        with self.lock:
            if key in self.frames:
                self.frames.move_to_end(key)
                return self.frames[key]
        frame = self.read(path)
        if frame.rgba.nbytes <= self.budget:
            with self.lock:
                if key not in self.frames:
                    self.frames[key] = frame
                    self.total += frame.rgba.nbytes
                    while self.total > self.budget:
                        self.total -= self.frames.popitem(last=False)[1].rgba.nbytes
        return frame

    @staticmethod
    def read(path):
        with path.open("rb") as source:
            header = source.read(29)
            if header[:8] != b"\x89PNG\r\n\x1a\n" or len(header) != 29:
                raise ValueError("Choose a valid PNG image.")
            if header[24] == 16:
                raise ValueError("16-bit PNGs are unsupported. Use an 8-bit/channel PNG.")
            source.seek(0)
            with Image.open(source) as image:
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Load animation frames as individual PNG files.")
                rgba = np.array(image.convert("RGBA"))
                metadata = {key: image.info[key] for key in ("icc_profile", "dpi")
                            if key in image.info}
        rgba.flags.writeable = False
        return Frame(rgba, metadata)

def ink_mask(rgb, settings):
    ink = np.zeros(rgb.shape[:2], dtype=np.float32)
    if settings.strict_palette:
        return ink
    if settings.protect_ink and settings.ink_strength:
        luminance = (rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152
                     + rgb[..., 2] * 0.0722)
        if settings.feather:
            ink[:] = np.clip((settings.threshold + settings.feather - luminance)
                             / settings.feather, 0, 1)
        else:
            ink[:] = luminance <= settings.threshold
        ink *= settings.ink_strength / 100
    if settings.preserve_black:
        ink[np.all(rgb == 0, axis=-1)] = 1
    return ink

def effective_alpha(alpha, settings, curve=None):
    if curve is not None:
        return alpha if curve == IDENTITY else alpha_lookup(curve)[alpha]
    if settings is None or not settings.adjusts_alpha:
        return alpha
    levels = np.arange(256, dtype=np.int32)
    # Two coincident copies compound the unoccupied fraction of each pixel.
    stacked = 255 - ((255 - levels)**2 + 127) // 255
    cutoff = (settings.solid_from * 255 + 99) // 100
    stacked[cutoff:] = 255
    return stacked.astype(np.uint8)[alpha]

def color_interior(alpha):
    near_opaque = alpha >= 250
    if near_opaque.all():
        return near_opaque
    interior = ndimage.binary_erosion(near_opaque, structure=np.ones((3, 3), bool), border_value=1)
    if np.any((alpha > 0) & ~near_opaque):
        low = ndimage.minimum_filter(alpha, size=3, mode="nearest")
        high = ndimage.maximum_filter(alpha, size=3, mode="nearest")
        # Flat translucent fills can be recolored. Protect the soft alpha ramps around them.
        interior |= (low > 0) & (high - low <= 4) & ~near_opaque
    return interior

def mandatory_palette(settings, locked):
    colors = list(dict.fromkeys(locked))
    for on, rgb in ((settings.force_black, (0, 0, 0)), (settings.force_white, (255, 255, 255))):
        if on and rgb not in colors:
            colors.append(rgb)
    if len(colors) > settings.colors:
        raise ValueError("Increase the color target or unlock colors to fit all required entries.")
    return colors

def weighted_median(colors, weights, target):
    groups = [np.arange(len(colors))]
    while len(groups) < target:
        candidates = [(float(np.ptp(colors[g], axis=0).max()) * math.sqrt(weights[g].sum()),
                       i) for i, g in enumerate(groups) if len(g) > 1]
        if not candidates:
            break
        _, index = max(candidates)
        group = groups.pop(index)
        axis = np.ptp(colors[group], axis=0).argmax()
        group = group[np.argsort(colors[group, axis], kind="stable")]
        counts = np.cumsum(weights[group])
        cut = min(len(group)-1, int(np.searchsorted(counts, counts[-1] / 2)) + 1)
        groups[index:index] = [group[:cut], group[cut:]]
    return np.array([np.average(colors[g], weights=weights[g], axis=0)
                     for g in groups]).round().astype(np.uint8)

def lab(rgb):
    rgb = rgb / 255.
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb+.055)/1.055)**2.4)
    xyz = linear @ np.array([[.4124564, .2126729, .0193339],
                             [.3575761, .7151522, .1191920],
                             [.1804375, .0721750, .9503041]])
    xyz /= [.95047, 1., 1.08883]
    curve = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16/116)
    x, y, z = curve.T
    return np.column_stack((116*y-16, 500*(x-y), 200*(y-z)))

def kmeans(colors, weights, target, fixed, check):
    points = lab(colors)
    initial = weighted_median(colors, weights, target)
    fixed_lab = lab(np.asarray(fixed).reshape(-1, 3))
    centers = np.vstack((fixed_lab, lab(initial)))
    for _ in range(22):
        check()
        labels = cKDTree(centers).query(points)[1]
        count = np.bincount(labels, weights=weights, minlength=len(centers))
        totals = np.column_stack([np.bincount(labels, weights=weights * axis,
                                             minlength=len(centers)) for axis in points.T])
        current = centers.copy()
        nonempty = count > 0
        nonempty[:len(fixed)] = False
        current[nonempty] = totals[nonempty] / count[nonempty, None]
        if np.max(np.abs(current - centers)) < .075:
            break
        centers = current
    # Use actual source-bin colors nearest the final Lab centers.
    return colors[cKDTree(points).query(centers[len(fixed):])[1]]

def octree(colors, weights, target, check):
    # Merge low-population branches of the RGB octree first.
    import heapq

    bins = colors.astype(np.int64)
    palettes, parents, pending, heap = {}, {}, {}, []
    for depth in range(8, -1, -1):
        check()
        code = (bins >> (8-depth))
        encoded = (code[:, 0] << (2*depth)) | (code[:, 1] << depth) | code[:, 2]
        nodes, inv = np.unique(encoded, return_inverse=True)
        totals = np.column_stack([
            np.bincount(inv, weights=weights * value)
            for value in (*bins.T, np.ones(len(bins)))])
        for code, total in zip(nodes.tolist(), totals):
            node = (depth, code)
            palettes[node] = total
            if depth == 8:
                pending[node] = 1
        if depth < 8:
            for child in previous:
                base = 1 << (depth+1)
                parent_code = (((child >> (2*(depth+1))) >> 1) << (2*depth)
                               | (((child >> (depth+1)) & (base-1)) >> 1) << depth
                               | (child & (base-1)) >> 1)
                parents.setdefault((depth, parent_code), []).append((depth+1, child))
            for code in nodes.tolist():
                node = (depth, code)
                heapq.heappush(heap, (-depth, palettes[node][3], code))
        previous = nodes.tolist()

    active = set(pending)
    while len(active) > target and heap:
        check()
        negative_depth, _, code = heapq.heappop(heap)
        node = (-negative_depth, code)
        children = parents[node]
        if not all(child in active for child in children):
            continue
        if len(active) - len(children) + 1 < target:
            continue
        active.difference_update(children)
        active.add(node)
    # A discrete octree merge may not reach the exact target.
    result = np.array([palettes[node][:3] / palettes[node][3] for node in sorted(active)])
    if len(result) > target:
        result = weighted_median(result, np.array([palettes[node][3] for node in sorted(active)]),
                                 target)
    return np.rint(result).astype(np.uint8)

def generate(paths, settings, cache, locked=(), fixed=None, event=None, warn=None, *, alpha_curves=None):
    def check():
        check_cancel(event)

    check()
    if settings.scope == SCOPES[2]:
        if fixed is None:
            raise ValueError("Import or lock a palette to use Fixed palette.")
        return fixed
    reserved = mandatory_palette(settings, locked)
    remaining = settings.colors - len(reserved)
    if remaining == 0:
        return Palette(tuple(reserved), tuple(rgb in locked for rgb in reserved))

    size = 1 << 15
    histogram = np.zeros((size, 4), dtype=np.float64)
    fallback = histogram.copy()
    readable = False
    for path in paths:
        check()
        try:
            rgba = cache.load(path).rgba
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            if warn is None:
                raise
            warn(path, error)
            continue
        readable = True
        rgb = rgba[..., :3]
        alpha = effective_alpha(rgba[..., 3], settings, alpha_curves.get(path) if alpha_curves else None)
        eligible = alpha >= (settings.min_alpha if settings.exclude_low_alpha else 1)
        ink = ink_mask(rgb, settings)
        # Only use protected RGB as a last resort on a fully protected image set.
        visible_positions = np.flatnonzero(eligible)
        clean_positions = np.flatnonzero(eligible & (ink == 0))
        if len(clean_positions):
            positions, destination = clean_positions, histogram
        elif len(visible_positions):
            positions, destination = visible_positions, fallback
        else:
            continue
        stride = max(1, math.ceil(len(positions) / 24000))
        pixels = rgba.reshape(-1, 4)[positions[stride//2::stride], :3].astype(np.int32)
        reduced = pixels >> 3
        ids = (reduced[:, 0] << 10) | (reduced[:, 1] << 5) | reduced[:, 2]
        destination[:, 3] += np.bincount(ids, minlength=size) * stride
        for c in range(3):
            destination[:, c] += np.bincount(ids, weights=pixels[:, c], minlength=size) * stride

    if not readable:
        raise ValueError("No readable PNGs for palette generation.")
    bins = histogram[histogram[:, 3] > 0]
    if not len(bins):
        bins = fallback[fallback[:, 3] > 0]
    if not len(bins):
        return Palette(tuple(reserved or [(0, 0, 0)]),
                       tuple(rgb in locked for rgb in reserved))
    colors = np.rint(bins[:, :3] / bins[:, 3:]).astype(np.uint8)
    if reserved:
        keep = np.array([tuple(row) not in reserved for row in colors])
        colors, bins = colors[keep], bins[keep]
    weights = bins[:, 3] if settings.frequent else np.ones(len(bins))
    if len(colors) <= remaining:
        generated = colors[np.argsort(-weights, kind="stable")]
    elif settings.algorithm == ALGORITHMS[0]:
        generated = weighted_median(colors, weights, remaining)
    elif settings.algorithm == ALGORITHMS[1]:
        generated = octree(colors, weights, remaining, check)
    else:
        generated = kmeans(colors, weights, remaining, reserved, check)
    result = tuple(dict.fromkeys(reserved + [tuple(map(int, row)) for row in generated]))
    return Palette(result, tuple(rgb in locked for rgb in result))

def cleanup_regions(indices, allowed, settings, check):
    result = indices.copy()
    # Protect the opaque perimeter, original ink, and their immediate neighbors.
    interior = ndimage.binary_erosion(allowed, structure=np.ones((3, 3), bool))
    if settings.speckles and settings.min_region > 1:
        limit = math.ceil(1 + (settings.min_region - 1) * settings.speckles / 100) - 1
        count = indices.size
        width = indices.shape[1]
        seen = np.zeros(count, dtype=np.uint8)
        queue = np.empty(count, dtype=np.uint32)
        boundary = np.zeros(count, dtype=np.uint32)
        remove = native_speckles()
        for start in range(0, count, 64 * width):
            check()
            remove(indices.ctypes.data, allowed.ctypes.data, interior.ctypes.data, result.ctypes.data,
                   seen.ctypes.data, queue.ctypes.data, boundary.ctypes.data,
                   width, count, start, min(count, start + 64 * width), limit)
    if settings.smoothing and min(result.shape) >= 3:
        check()
        center = result[1:-1, 1:-1]
        up, down = result[:-2, 1:-1], result[2:, 1:-1]
        left, right = result[1:-1, :-2], result[1:-1, 2:]
        agreements = ((down == up).astype(np.uint8) + (left == up) + (right == up))
        eligible = interior[1:-1, 1:-1] & (center != up)
        # One pass. The maximum setting allows three matching cardinal neighbors.
        change = eligible & (agreements >= (2 if settings.smoothing >= 67 else 3))
        center[change] = up[change]
    return result

@dataclass
class Result:
    rgba: np.ndarray
    mask: np.ndarray
    usage: np.ndarray
    backend: str

def process(frame, palette, settings, event=None, *, details=True, alpha_curve=None):
    def check():
        check_cancel(event)

    check()
    rgba = frame.rgba
    rgb = rgba[..., :3]
    alpha = np.ascontiguousarray(effective_alpha(rgba[..., 3], settings, alpha_curve))
    ink = ink_mask(rgb, settings)
    active = np.ones(alpha.shape, bool)
    if settings.exclude_transparent:
        active &= alpha > 0
    if settings.exclude_ink:
        active &= ink == 0
    if settings.colored_only:
        active &= np.ptp(rgb, axis=-1) > 12
    colors = np.ascontiguousarray(palette.colors, dtype=np.uint8)
    indices, backend = map_indices_gpu(rgba, active, colors, settings, check)
    if indices is None:
        indices = map_indices(rgb, alpha, active, colors, settings, check)
    interior = color_interior(alpha) if not settings.strict_palette or settings.cleanup else None
    write = alpha > 0 if settings.strict_palette else interior
    if settings.cleanup:
        indices = cleanup_regions(indices, interior & (ink == 0), settings, check)
    result = rgba.copy()
    result[..., 3] = alpha
    quantized = colors[indices]
    result[..., :3][write] = quantized[write]
    effective_ink = (ink > 0) & (alpha > 0)
    override = settings.ink_override and settings.protect_ink and settings.ink_strength
    blend = effective_ink & (write | bool(override))
    if blend.any():
        base = result[..., :3][blend].astype(np.float32)
        original = rgb[blend]
        target = original
        if override:
            target = np.array([int(settings.ink_override[i:i+2], 16) for i in (1, 3, 5)])
            # An override may tint preserved semi-transparent edge RGB explicitly.
            base = np.where(write[blend, None], base, original)
        weight = ink[blend, None]
        result[..., :3][blend] = np.rint(base * (1-weight) + target * weight).astype(np.uint8)
    if settings.blend_original and settings.processed_mix < 100:
        percent = settings.processed_mix
        for y in range(0, len(result), 64):
            check()
            dest = result[y:y+64, :, :3]
            source = rgb[y:y+64]
            dest[:] = (dest.astype(np.uint16) * percent
                       + source.astype(np.uint16) * (100-percent) + 50) // 100
    check()
    if result.shape != rgba.shape or not np.array_equal(result[..., 3], alpha):
        raise RuntimeError("The processed image failed the canvas and alpha integrity check.")
    usage = np.bincount(indices[write & ~effective_ink], minlength=len(colors)) if details else None
    mask = np.rint(ink * 255).astype(np.uint8) if details else None
    if mask is not None:
        mask[alpha == 0] = 0
    return Result(result, mask, usage, backend)
