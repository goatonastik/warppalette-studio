from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from celstudio.batch import Input, PaletteCache, atomic_unique, batch, discover, export_dir, save_png
from celstudio.dither import map_indices, pattern_tile
from celstudio.dither_modes import BLUE_NOISE, NOISE, PATTERNS, PATTERN_MAPPING
from celstudio.engine import Cancelled, Frame, FrameCache, cleanup_regions, generate, ink_mask, process
from celstudio.gpu import GpuUnavailable, Mapper
from celstudio.palette import Palette
from celstudio.settings import ALGORITHMS, DITHERS, SCOPES, Settings


def ramp(width=128, height=54, offset=0):
    rgba = np.full((height, width, 4), 255, dtype=np.uint8)
    x = np.linspace(20+offset, 230+offset, width)
    rgba[..., 0] = x
    rgba[..., 1] = x * .9
    rgba[..., 2] = x * .85
    return rgba


class Processing(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = FrameCache()
        self.palette = Palette(((30, 35, 40), (108, 113, 111), (214, 212, 202)))
        self.unprotected = replace(Settings(), protect_ink=False, preserve_black=False)

    def source(self, rgba, name="frame.png"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgba).save(path)
        return path

    def test_alpha_curve_changes_palette_sampling_and_invalidates_cached_palette(self):
        rgba = np.array([[(220, 40, 80, 32), (60, 140, 220, 128), (80, 80, 80, 255)]],
                        dtype=np.uint8)
        path = self.source(rgba)
        settings = replace(self.unprotected, min_alpha=16, exclude_low_alpha=True)
        cache = PaletteCache()
        original = cache.get((path,), settings, self.cache)
        curve = ((0, 0), (32, 0), (128, 255), (255, 255))
        corrected = cache.get((path,), settings, self.cache, alpha_curves={path: curve})
        self.assertIn((220, 40, 80), original.colors)
        self.assertNotIn((220, 40, 80), corrected.colors)
        result = process(self.cache.load(path), corrected, settings, alpha_curve=curve)
        np.testing.assert_array_equal(result.rgba[..., 3], [[0, 255, 255]])
        self.assertEqual(tuple(result.rgba[0, 0, :3]), (220, 40, 80))
        self.assertEqual(cache.get((path,), settings, self.cache), original)

    def test_canvas_alpha_and_edge_rgb_are_preserved(self):
        rgba = ramp()
        rgba[0, :, :3] = (255, 0, 240)
        rgba[0:5, :, 3] = np.arange(5)[:, None] * 44
        rgba[6, :, 3] = np.arange(rgba.shape[1])
        rgba[20, :, :3] = 0
        result = process(Frame(rgba, {}), self.palette, replace(Settings(), cleanup=True,
                        smoothing=100, dither=DITHERS[3], strength=80))
        self.assertEqual(result.rgba.shape, rgba.shape)
        np.testing.assert_array_equal(result.rgba[..., 3], rgba[..., 3])
        np.testing.assert_array_equal(result.rgba[rgba[..., 3] < 255], rgba[rgba[..., 3] < 255])
        np.testing.assert_array_equal(result.rgba[20], rgba[20])
        self.assertTrue(np.all(result.mask[20] == 255))
        self.assertTrue(np.all(result.mask[0] == 0))

    def test_near_opaque_and_translucent_interiors_are_quantized_without_changing_alpha(self):
        rgba = np.full((18, 18, 4), (187, 103, 76, 0), dtype=np.uint8)
        rgba[2:-2, 2:-2, 3] = 128
        rgba[3:-3, 3:-3, 3] = 253
        rgba[6:12, 6:12, 3] = 130
        out = process(Frame(rgba, {}), self.palette, self.unprotected).rgba
        np.testing.assert_array_equal(out[..., 3], rgba[..., 3])
        np.testing.assert_array_equal(out[2, 8], rgba[2, 8])
        np.testing.assert_array_equal(out[3, 8], rgba[3, 8])
        self.assertIn(tuple(out[4, 8, :3]), self.palette.colors)
        self.assertIn(tuple(out[8, 8, :3]), self.palette.colors)
        self.assertNotEqual(tuple(out[8, 8, :3]), tuple(rgba[8, 8, :3]))

    def test_strict_palette_maps_all_visible_pixels_including_ink_and_edges(self):
        rgba = ramp(20, 20)
        rgba[..., 3] = 253
        rgba[:5, :, 3] = np.arange(5)[:, None] * 44
        rgba[5, :, :3] = 0
        palette = Palette(((45, 13, 7), (227, 194, 142)))
        settings = replace(Settings(), strict_palette=True, ink_override="#FF0000")
        output = process(Frame(rgba, {}), palette, settings).rgba
        np.testing.assert_array_equal(output[..., 3], rgba[..., 3])
        np.testing.assert_array_equal(output[0], rgba[0])
        visible = output[..., 3] > 0
        self.assertEqual(set(map(tuple, output[visible, :3])), set(palette.colors))

    def test_double_opacity_matches_two_layer_compositing_and_solid_cutoff(self):
        rgba = ramp(256, 4)
        rgba[..., 3] = np.arange(256)
        frame = Frame(rgba, {})
        config = replace(self.unprotected, lock_alpha=False, double_opacity=True, solid_from=100)
        image = Image.fromarray(rgba)
        expected = np.asarray(Image.alpha_composite(image, image))[..., 3]
        blended = process(frame, self.palette, config).rgba
        np.testing.assert_array_equal(blended[..., 3], expected)

        solid = process(frame, self.palette, replace(config, solid_from=75)).rgba
        np.testing.assert_array_equal(solid[:, :192, 3], expected[:, :192])
        self.assertTrue(np.all(solid[:, 192:, 3] == 255))
        np.testing.assert_array_equal(solid[:, 0], rgba[:, 0])
        np.testing.assert_array_equal(rgba[..., 3], np.tile(np.arange(256), (4, 1)))

    def test_original_alpha_lock_overrides_opacity_correction_from_old_presets(self):
        rgba = ramp(256, 4)
        rgba[..., 3] = np.arange(256)
        settings = Settings.from_dict({"double_opacity": True, "solid_from": 1, "strict_palette": True})
        self.assertTrue(settings.lock_alpha)
        frame = Frame(rgba, {})
        locked = process(frame, self.palette, settings).rgba
        np.testing.assert_array_equal(locked[..., 3], rgba[..., 3])
        np.testing.assert_array_equal(locked[:, 0], rgba[:, 0])
        unlocked = process(frame, self.palette, replace(settings, lock_alpha=False)).rgba
        self.assertTrue(np.all(unlocked[:, 3:, 3] == 255))
        self.assertTrue(np.all(unlocked[:, 0, 3] == 0))

    def test_opacity_settings_regenerate_palette_and_quantize_newly_solid_regions(self):
        rgba = np.empty((20, 20, 4), dtype=np.uint8)
        rgba[:, :10] = (200, 65, 50, 202)
        rgba[:, 10:] = (20, 90, 230, 255)
        source = self.source(rgba)
        cache = PaletteCache()
        settings = replace(self.unprotected, min_alpha=255)
        original = cache.get([source], settings, self.cache)
        self.assertEqual(original.colors, ((20, 90, 230),))
        corrected = replace(settings, lock_alpha=False, double_opacity=True)
        updated = cache.get([source], corrected, self.cache)
        self.assertIn((200, 65, 50), updated.colors)
        blended = cache.get([source], replace(corrected, solid_from=100), self.cache)
        self.assertEqual(blended, original)
        result = process(self.cache.load(source), original, corrected).rgba
        self.assertTrue(np.all(result[:, :10] == (20, 90, 230, 255)))

    def test_optional_ink_tint_preserves_coordinates_and_alpha(self):
        rgba = ramp()
        rgba[:2, :, :3] = 0
        rgba[0, :, 3] = 110
        rgba[1, :, 3] = 0
        out = process(Frame(rgba, {}), self.palette, replace(Settings(), ink_override="#221144"))
        np.testing.assert_array_equal(out.rgba[..., 3], rgba[..., 3])
        self.assertTrue(np.all(out.rgba[0, :, :3] == (34, 17, 68)))
        self.assertTrue(np.all(out.rgba[1] == rgba[1]))

    def test_dither_zero_and_strength(self):
        frame = Frame(ramp(), {})
        baseline = process(frame, self.palette, self.unprotected).rgba
        patterns = set()
        for mode in DITHERS:
            with self.subTest(mode=mode):
                settings = replace(self.unprotected, dither=mode)
                zero = process(frame, self.palette, settings).rgba
                np.testing.assert_array_equal(zero, baseline)
                if mode != DITHERS[0]:
                    weak = process(frame, self.palette, replace(settings, strength=35)).rgba
                    strong = process(frame, self.palette, replace(settings, strength=100)).rgba
                    self.assertFalse(np.array_equal(weak, strong))
                    self.assertFalse(np.array_equal(baseline, strong))
                    self.assertTrue(np.array_equal(strong[..., 3], frame.rgba[..., 3]))
                    pattern = strong.tobytes()
                    self.assertNotIn(pattern, patterns, mode)
                    patterns.add(pattern)

    def test_noise_repeats_and_seed_changes_pattern(self):
        frame = Frame(ramp(), {})
        for method in NOISE:
            with self.subTest(method=method):
                settings = replace(self.unprotected, dither=method, strength=100, seed=1234)
                first = process(frame, self.palette, settings).rgba
                np.testing.assert_array_equal(first, process(frame, self.palette, settings).rgba)
                self.assertFalse(np.array_equal(first, process(frame, self.palette,
                                                               replace(settings, seed=5678)).rgba))

    def test_dither_enable_switch_matches_none_on_both_mapping_paths(self):
        frame = Frame(ramp(), {})
        for backend in ("CPU only", "Prefer GPU"):
            config = replace(self.unprotected, acceleration=backend, strength=85)
            expected = process(frame, self.palette, config).rgba
            for method in (DITHERS[1], BLUE_NOISE, NOISE[0]):
                options = replace(config, dither=method, dither_enabled=False)
                with self.subTest(backend=backend, method=method):
                    actual = process(frame, self.palette, options)
                    np.testing.assert_array_equal(actual.rgba, expected)
                    self.assertEqual(options.strength, 85)
                    self.assertEqual(options.dither, method)

    def test_palette_pair_mapping_uses_expected_coverage_and_pattern_controls(self):
        rgba = np.full((32, 32, 4), 64, np.uint8)
        rgba[..., 3] = 255
        palette = Palette(((0, 0, 0), (255, 255, 255)))
        settings = replace(self.unprotected, dither="Bayer 16×16", strength=100,
                           pattern_mapping=PATTERN_MAPPING[1])
        full = process(Frame(rgba, {}), palette, settings).rgba
        half = process(Frame(rgba, {}), palette, replace(settings, strength=50)).rgba
        self.assertEqual(np.count_nonzero(full[..., 0]), 256)
        self.assertEqual(np.count_nonzero(half[..., 0]), 128)
        for option in ({"pattern_scale": 2}, {"pattern_angle": "45°"}, {"pattern_x": 1}):
            result = process(Frame(rgba, {}), palette, replace(settings, **option)).rgba
            self.assertFalse(np.array_equal(full, result))
        below = rgba.copy()
        above = rgba.copy()
        below[..., :3], above[..., :3] = 127, 128
        dark = process(Frame(below, {}), palette, settings).rgba[..., 0]
        bright = process(Frame(above, {}), palette, settings).rgba[..., 0]
        self.assertTrue(np.all(dark <= bright))

    def test_blue_noise_is_ranked_and_suppresses_low_spatial_frequencies(self):
        tile = pattern_tile(BLUE_NOISE)
        self.assertEqual(np.unique(tile).size, tile.size)
        field = tile < -.25
        shuffled = np.random.default_rng(16).permutation(field.ravel()).reshape(field.shape)
        def low_energy(mask):
            spectrum = np.fft.fftshift(np.fft.fft2(mask - mask.mean()))
            center = mask.shape[0] // 2
            return float(np.sum(np.abs(spectrum[center-4:center+5, center-4:center+5])**2))
        self.assertLess(low_energy(field), .4 * low_energy(shuffled))

    def test_alpha_tolerance_passes_near_opaque_steps_but_blocks_zero(self):
        rgb = np.array([[[121, 121, 121], [120, 120, 120]]], dtype=np.uint8)
        colors = np.array([(0, 0, 0), (255, 255, 255)], dtype=np.uint8)
        mask = np.ones(rgb.shape[:2], dtype=bool)
        settings = replace(self.unprotected, dither=DITHERS[1], strength=100)
        def second_index(alpha, tolerance):
            return map_indices(rgb, np.array([alpha], dtype=np.uint8), mask, colors,
                               replace(settings, alpha_tolerance=tolerance), lambda: None)[0, 1]
        self.assertEqual(second_index((253, 254), 0), 0)
        self.assertEqual(second_index((253, 254), 4), 1)
        self.assertEqual(second_index((253, 0), 255), 0)

    def test_directcompute_matches_cpu_for_all_eligible_dither_modes(self):
        try:
            adapter = Mapper()
        except GpuUnavailable as error:
            self.skipTest(str(error))
        else:
            adapter.close()
        rng = np.random.default_rng(73)
        rgba = rng.integers(0, 256, (77, 113, 4), dtype=np.uint8)
        rgba.flags.writeable = False
        frame = Frame(rgba, {})
        colors = Palette(tuple(map(tuple, rng.integers(0, 256, (32, 3)).tolist())))
        config = replace(self.unprotected, acceleration="Prefer GPU", strict_palette=True, strength=77,
                         pattern_angle="45°", pattern_scale=3, pattern_x=-2, seed=431)
        methods = [(name, PATTERN_MAPPING[0]) for name in ("None", *PATTERNS, *NOISE)]
        methods.extend((name, PATTERN_MAPPING[1]) for name in PATTERNS)
        for method, mapping in methods:
            with self.subTest(method=method, mapping=mapping):
                settings = replace(config, dither=method, pattern_mapping=mapping)
                cpu = process(frame, colors, replace(settings, acceleration="CPU only"))
                gpu = process(frame, colors, settings)
                self.assertTrue(gpu.backend.startswith("GPU"), gpu.backend)
                np.testing.assert_array_equal(gpu.rgba, cpu.rgba)

    def test_gpu_fallback_matches_cpu(self):
        frame = Frame(ramp(), {})
        settings = replace(self.unprotected, acceleration="Prefer GPU")
        cpu = process(frame, self.palette, replace(settings, acceleration="CPU only"))
        with patch("celstudio.dither.thread_mapper", side_effect=GpuUnavailable("test error")), \
             patch("celstudio.dither.disable_thread_mapper"):
            fallback = process(frame, self.palette, settings)
        self.assertIn("CPU fallback", fallback.backend)
        np.testing.assert_array_equal(fallback.rgba, cpu.rgba)

    def test_original_output_blend_changes_only_rgb_when_enabled(self):
        rgba = ramp()
        rgba[:3, :, 3] = np.array([0, 130, 255])[:, None]
        frame = Frame(rgba, {})
        config = replace(self.unprotected, strict_palette=True, acceleration="CPU only")
        self.assertFalse(config.blend_original)
        self.assertEqual(config.processed_mix, 100)
        output = process(frame, self.palette, config).rgba
        for enabled, percent in ((False, 44), (True, 100), (True, 0), (True, 50)):
            result = process(frame, self.palette, replace(config, blend_original=enabled,
                                                          processed_mix=percent)).rgba
            effective = percent if enabled else 100
            rgb = (output[..., :3].astype(np.uint16) * effective
                   + rgba[..., :3].astype(np.uint16) * (100-effective) + 50) // 100
            np.testing.assert_array_equal(result[..., :3], rgb)
            np.testing.assert_array_equal(result[..., 3], rgba[..., 3])

    def test_native_speckles_preserve_edge_components_and_pick_stable_neighbors(self):
        indices = np.full((9, 10), 1, dtype=np.uint8)
        allowed = np.ones(indices.shape, dtype=bool)
        indices[4, 4:6] = 2
        indices[2:6, 6] = 0
        indices[0, 2] = 2
        corrected = cleanup_regions(indices, allowed, replace(Settings(), min_region=4,
                                    speckles=100), lambda: None)
        self.assertEqual(corrected[0, 2], 2)
        self.assertEqual(corrected[4, 4], 1)
        self.assertEqual(corrected[4, 5], 1)
        self.assertEqual(corrected[4, 6], 0)

    def test_pipelined_diffusion_batch_preserves_collision_order(self):
        first = self.source(ramp(107, 63), "a/frame.png")
        second = self.source(ramp(31, 13, 8), "b/frame.png")
        config = replace(self.unprotected, scope=SCOPES[2], dither=DITHERS[1], strength=75,
                         output_dir=str(self.root / "export"))
        items = [Input(first), Input(second)]
        report = batch(items, items, config, self.cache, PaletteCache(), fixed=self.palette)
        self.assertEqual(report[:3], (2, 0, 0))
        for source, name in ((first, "frame_cel.png"), (second, "frame_cel_2.png")):
            with Image.open(self.root / "export" / name) as saved:
                original = self.cache.load(source)
                np.testing.assert_array_equal(np.asarray(saved),
                                              process(original, self.palette, config).rgba)

    def test_barrier_blocks_long_diffusion_taps(self):
        rgba = np.full((20, 3, 4), 255, np.uint8)
        rgba[..., :3] = 110
        rgba[:, 1, 3] = 0
        original = rgba.copy()
        rgba[:, 0, :3] = 125
        palette = Palette(((0, 0, 0), (255, 255, 255)))
        settings = replace(self.unprotected, dither=DITHERS[2], serpentine=False, strength=100)
        alpha = np.ascontiguousarray(rgba[..., 3])
        colors = np.ascontiguousarray(palette.colors, dtype=np.uint8)
        active = alpha > 0
        left = map_indices(original[..., :3], alpha, active, colors, settings, lambda: None)
        right = map_indices(rgba[..., :3], alpha, active, colors, settings, lambda: None)
        np.testing.assert_array_equal(left[:, 2], right[:, 2])

    def test_generation_all_algorithms_and_locked_colors(self):
        src = self.source(ramp())
        for method in ALGORITHMS:
            with self.subTest(method=method):
                settings = replace(self.unprotected, algorithm=method, colors=8,
                                   force_black=True, force_white=True)
                locked = ((70, 250, 32),)
                palette = generate([src], settings, self.cache, locked)
                self.assertEqual(palette.colors[:3], (*locked, (0,0,0), (255,255,255)))
                self.assertTrue(palette.locked[0])
                self.assertGreaterEqual(len(palette.colors), 6)
                self.assertLessEqual(len(palette.colors), 8)
                with self.assertRaises(ValueError):
                    generate([src], replace(settings, colors=2), self.cache, locked)

    def test_sampling_excludes_hidden_and_low_alpha_rgb(self):
        rgba = np.full((20, 20, 4), 255, dtype=np.uint8)
        rgba[:5] = (255, 1, 200, 0)
        rgba[5:10] = (2, 255, 5, 70)
        rgba[10:] = (20, 110, 200, 255)
        path = self.source(rgba)
        palette = generate([path], Settings(), self.cache)
        self.assertEqual(palette.colors, ((20, 110, 200),))
        inclusive = generate([path], replace(Settings(), exclude_low_alpha=False), self.cache)
        self.assertIn((2, 255, 5), inclusive.colors)
        self.assertNotIn((255, 1, 200), inclusive.colors)
        full_transparent = self.source(rgba * 0, "transparent.png")
        output = process(self.cache.load(full_transparent),
                         generate([full_transparent], Settings(), self.cache), Settings())
        self.assertFalse(output.rgba.any())

    def test_palette_range_and_act_metadata(self):
        colors = tuple((i, 255-i, i//2) for i in range(256))
        original = Palette(colors[:12], transparent=2)
        self.assertEqual(Palette.from_act(original.act()), original)
        self.assertEqual(original.act()[-4:], bytes([0, 12, 0, 2]))
        self.assertEqual(Palette.from_act(Palette(colors).act(True)).colors, colors)
        self.assertEqual(len(original.act(True)), 768)
        self.assertEqual(len(original.act()), 772)
        self.assertEqual(Palette.from_act(original.act(True)).colors[12:], ((0,0,0),) * 244)
        for bad in (b"x", bytes(768)+struct.pack(">HH", 257, 65535),
                    bytes(768)+struct.pack(">HH", 2, 3)):
            with self.assertRaises(ValueError):
                Palette.from_act(bad)
        with self.assertRaises(ValueError):
            Palette(colors + ((0,0,0),))
        for invalid in (1, 257):
            with self.assertRaises(ValueError):
                Settings.from_dict({"colors": invalid})

    def test_shared_and_fixed_palette_exports(self):
        a = self.source(ramp(offset=0), "nested/a.png")
        b = self.source(ramp(offset=20), "b.png")
        output = self.root / "exports"
        items = discover([self.root])
        other_act = self.root / "tables"
        settings = replace(self.unprotected, scope=SCOPES[1], output_dir=str(output),
                           export_act=True, export_json=True, act_dir=str(other_act),
                           act_timestamp=True, per_image_palette=True)
        palettes = PaletteCache()
        expected = palettes.get([i.path for i in items], settings, self.cache)
        self.assertEqual(batch(items, items, settings, self.cache, palettes)[:3], (2, 0, 0))
        acts = sorted(other_act.glob("*.act"))
        self.assertEqual(len(acts), 2)
        for act in acts:
            self.assertRegex(act.name, r"_\d{8}_\d{6}\.act$")
            self.assertEqual(Palette.read(act).colors, expected.colors)
        for file in (a, b):
            folder = output / file.parent.relative_to(self.root)
            with Image.open(folder / (file.stem + "_cel.png")) as saved:
                original = self.cache.load(file)
                preview = process(original, expected, settings).rgba
                np.testing.assert_array_equal(np.asarray(saved), preview)
        locked = replace(settings, scope=SCOPES[2], per_image_palette=False,
                         output_dir=str(self.root / "fixed"), act_dir="")
        self.assertEqual(batch(items, items, locked, self.cache, palettes, fixed=expected)[:3], (2, 0, 0))
        self.assertEqual(len(list((self.root / "fixed").rglob("*.act"))), 1)

    def test_never_overwrites_source_and_collisions_use_unique_names(self):
        source = self.source(ramp())
        original = source.read_bytes()
        items = discover([source, source, self.root])
        self.assertEqual(len(items), 1)
        config = replace(self.unprotected, output_dir=str(source.parent), suffix="")
        for _ in range(2):
            self.assertEqual(batch(items, items, config, self.cache, PaletteCache())[:3], (1, 0, 0))
        self.assertEqual(source.read_bytes(), original)
        self.assertTrue((self.root / "frame_2.png").is_file())
        self.assertTrue((self.root / "frame_3.png").is_file())

    def test_simultaneous_output_does_not_overwrite(self):
        target = self.root / "threaded.txt"
        def write(i):
            return atomic_unique(target, lambda temp: temp.write_text(str(i)))
        with ThreadPoolExecutor(max_workers=6) as pool:
            outputs = list(pool.map(write, range(12)))
        self.assertEqual(len(set(outputs)), 12)
        self.assertEqual({int(p.read_text()) for p in outputs}, set(range(12)))

    def test_cancel_and_writer_failure_remove_temporary_files(self):
        event = Event()
        target = self.root / "frame_cel.png"
        def interrupt(temp):
            temp.write_bytes(b"incomplete")
            event.set()
        with self.assertRaises(Cancelled):
            atomic_unique(target, interrupt, event)
        self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(OSError):
            atomic_unique(target, lambda temp: (_ for _ in ()).throw(OSError("disk full")))
        self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(Cancelled):
            save_png(target, ramp(), {}, event)

    def test_shared_batch_skips_bad_input_and_can_cancel(self):
        good = self.source(ramp())
        bad = self.root / "bad.png"
        bad.write_bytes(b"not a PNG")
        items = discover([self.root])
        config = replace(Settings(), scope=SCOPES[1])
        self.assertEqual(batch(items, items, config, self.cache, PaletteCache())[:3], (1, 1, 0))
        event = Event()
        event.set()
        self.assertEqual(batch(items, items, config, self.cache, PaletteCache(),
                               event=event)[:3], (0, 0, 2))
        self.assertTrue(good.exists())

    def test_scope_relative_folders(self):
        item = Input(self.source(ramp(), "shot/close/frame.png"), self.root / "shot")
        self.assertEqual(export_dir(item, Settings()), self.root / "shot" / "CelFlat" / "close")
        self.assertEqual(export_dir(item, replace(Settings(), relative=False)),
                         self.root / "shot" / "close" / "CelFlat")


if __name__ == "__main__":
    unittest.main()
