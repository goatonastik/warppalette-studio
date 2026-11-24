"""Exercise the same window and threads used during normal operation."""
import json
from time import monotonic
from traceback import format_exc

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtTest import QTest

from .palette import Palette
from .batch import Input
from .session import STARTUP_MODES, read_document, save_image_list
from .settings import ALGORITHMS, DITHERS, SCOPES, Settings
from .engine import Frame, process
from dataclasses import replace

def pixel_position(preview, x, y):
    rect = preview.image_rect()
    position = QPointF(rect.left() + (x+.5) * rect.width() / preview.original.width(),
                       rect.top() + (y+.5) * rect.height() / preview.original.height())
    assert preview.rect().contains(position.toPoint())
    return position

def click_pixel(preview, x, y):
    QTest.mouseClick(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     pixel_position(preview, x, y).toPoint())

def check_eyedropper(studio):
    preview = studio.preview
    base = studio.current_palette()
    previous_output = preview.processed
    studio.mode.setCurrentText("Processed")
    studio.pick_swatch.click()
    assert preview.picking_color and preview.cursor().shape() == Qt.CursorShape.CrossCursor
    assert not preview.pick_on_output
    click_pixel(preview, 8, 8)
    assert preview.picking_color and studio.current_palette() == base
    QTest.keyClick(preview, Qt.Key.Key_Escape)
    assert not preview.picking_color and studio.mode.currentText() == "Processed"
    assert studio.current_palette() == base

    x, y = preview.original.width() // 2, preview.original.height() // 2
    for offset in range(20):
        source = preview.original.pixelColor(x+offset, y)
        rendered = preview.processed.pixelColor(x+offset, y)
        if source.alpha() == 255 and source != rendered and source.getRgb()[:3] not in base.colors:
            x += offset
            break
    else:
        raise AssertionError("The smoke-test fixture needs a center pixel with distinct source RGB.")
    preview.set_scale(3 * preview.devicePixelRatioF())
    preview.offset = QPointF(22, 16)
    studio.mode.setCurrentText("Original")
    studio.pick_swatch.click()
    studio.pick_output.setChecked(True)
    assert preview.pick_on_output
    guide = preview.grab()
    on_screen = guide.toImage().pixelColor((pixel_position(preview, x, y) * guide.devicePixelRatio()).toPoint())
    assert on_screen.getRgb()[:3] == rendered.getRgb()[:3]
    click_pixel(preview, x, y)
    assert not preview.picking_color and studio.mode.currentText() == "Original"
    sampled = source.getRgb()[:3]
    assert studio.fixed.colors == (*base.colors, sampled) and studio.fixed.locked[-1]
    assert studio.swatch_index == len(base.colors)
    studio.pick_swatch.click()
    assert preview.processed is previous_output and preview.pick_on_output
    click_pixel(preview, x, y)
    assert studio.fixed.colors == (*base.colors, sampled) and not preview.picking_color
    studio.mode.setCurrentText("Compare")
    preview.set_scale()
    return sampled

def check_dither_transition(studio, wait_until):
    preview = studio.preview
    original_output = preview.processed
    displayed = []
    def track_display():
        displayed.append(preview.processed)
    preview.changed.connect(track_display)
    try:
        studio.controls["dither"].setCurrentText(DITHERS[2])
        studio.refresh_preview()
        assert preview.processed is original_output and not studio.preview_current
        studio.controls["dither"].setCurrentText(DITHERS[5])
        studio.mode.setCurrentText("Processed")
        assert "Showing previous result" in studio.preview_status.text()
        assert preview.processed is original_output and not studio.preview_current
        wait_until(lambda: studio.preview_current and studio.preview_task is None)
        assert displayed and all(image is not None for image in displayed)
        assert preview.processed is not original_output
        assert bytes(preview.processed.constBits()) != bytes(original_output.constBits())
    finally:
        preview.changed.disconnect(track_display)
    rendered_with_dither = bytes(preview.processed.constBits())
    selected_method = studio.controls["dither"].currentText()
    strength = studio.controls["strength"].value()
    studio.controls["dither_enabled"].setChecked(False)
    assert not studio.controls["dither"].isEnabled()
    assert not studio.controls["strength"].isEnabled()
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    cfg = replace(studio.collect(), dither=DITHERS[0], dither_enabled=True)
    reference = process(studio.frames.load(studio.active_path), studio.current_palette(), cfg)
    assert bytes(preview.processed.constBits()) == reference.rgba.tobytes()
    studio.controls["dither_enabled"].setChecked(True)
    assert studio.controls["dither"].isEnabled()
    assert studio.controls["dither"].currentText() == selected_method
    assert studio.controls["strength"].value() == strength
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert bytes(preview.processed.constBits()) == rendered_with_dither
    studio.mode.setCurrentText("Compare")

def check_dither_methods(studio):
    rgba = np.full((54, 128, 4), 255, dtype=np.uint8)
    ramp = np.linspace(20, 230, 128)
    rgba[..., :3] = np.column_stack((ramp, .9*ramp, .85*ramp))
    frame = Frame(rgba, {})
    palette = Palette(((30, 35, 40), (108, 113, 111), (214, 212, 202)))
    config = Settings(strict_palette=True, strength=100)
    methods = studio.controls["dither"]
    rendered = set()
    for method in DITHERS:
        assert methods.findText(method) >= 0
        output = process(frame, palette, replace(config, dither=method)).rgba
        assert output.tobytes() not in rendered, method
        rendered.add(output.tobytes())
        np.testing.assert_array_equal(output[..., 3], rgba[..., 3])
    return len(rendered)

def check_opacity_correction(studio, work, wait_until):
    rgba = np.zeros((48, 64, 4), dtype=np.uint8)
    rgba[8:40, 8:56] = (202, 88, 76, 128)
    rgba[12:36, 12:52] = (186, 94, 68, 220)
    rgba[12:36, 12:52, 0] = np.arange(140, 220, 2)
    rgba[12:36, 32:52, 1:3] = (171, 198)
    fixture = work / "Opacity-Keyframe.png"
    Image.fromarray(rgba).save(fixture)
    studio.clear_images()
    studio.reset_palette()
    studio.add_paths([fixture])
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert studio.preview.processed.pixelColor(20, 20).alpha() == 220
    initial = bytes(studio.preview.processed.constBits())
    studio.controls["colors"].setValue(2)
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert bytes(studio.preview.processed.constBits()) != initial
    studio.controls["strict_palette"].setChecked(True)
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    reduced = np.frombuffer(studio.preview.processed.constBits(), np.uint8).reshape(rgba.shape)
    np.testing.assert_array_equal(reduced[..., 3], rgba[..., 3])
    assert len(np.unique(reduced[rgba[..., 3] > 0, :3], axis=0)) == 2
    assert studio.controls["lock_alpha"].isChecked()
    assert studio.preview_alpha_lock.isChecked()
    assert not studio.controls["double_opacity"].isEnabled()
    assert not studio.controls["solid_from"].isEnabled()
    studio.controls["double_opacity"].setChecked(True)
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    studio.background.setCurrentText("White")
    locked_preview = studio.preview.processed
    locked_pixels = np.frombuffer(locked_preview.constBits(), dtype=np.uint8).reshape(rgba.shape)
    np.testing.assert_array_equal(locked_pixels[..., 3], rgba[..., 3])
    screenshot = studio.preview.grab().toImage()
    for x in (3, 60):
        point = (pixel_position(studio.preview, x, 3) * screenshot.devicePixelRatio()).toPoint()
        assert screenshot.pixelColor(point).name() == "#ffffff"
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(work / "output" / "Opacity-Keyframe_cel.png") as saved:
        np.testing.assert_array_equal(np.asarray(saved), locked_pixels)
    studio.background.setCurrentText("Checkerboard")
    studio.preview_alpha_lock.click()
    assert not studio.controls["lock_alpha"].isChecked()
    assert studio.controls["double_opacity"].isEnabled()
    assert studio.controls["solid_from"].isEnabled()
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert studio.preview.original.pixelColor(20, 20).alpha() == 220
    expected = rgba[..., 3].copy()
    expected[expected == 128] = 192
    expected[expected == 220] = 255
    preview = studio.preview.processed
    pixels = np.frombuffer(preview.constBits(), dtype=np.uint8).reshape(rgba.shape)
    np.testing.assert_array_equal(pixels[..., 3], expected)
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(work / "output" / "Opacity-Keyframe_cel_2.png") as saved:
        np.testing.assert_array_equal(np.asarray(saved), pixels)
    with Image.open(fixture) as original:
        np.testing.assert_array_equal(np.asarray(original), rgba)


def check_transparency_fixer(studio, work, wait_until):
    studio.clear_images()
    studio.reset_palette()
    studio.controls["lock_alpha"].setChecked(True)
    studio.controls["scope"].setCurrentText(SCOPES[1])
    first, second = (work / f"Fixer-{name}.png" for name in ("A", "B"))
    rgba = np.full((40, 64, 4), (135, 75, 100, 255), np.uint8)
    rgba[:, :16, 3] = 0
    rgba[:, 16:32, 3] = 90
    rgba[:, 32:48, 3] = 209
    for path in (first, second):
        Image.fromarray(rgba).save(path)
    studio.add_paths([first, second])
    wait_until(lambda: len(studio.items) == 2 and studio.import_task is None)
    studio.files.setCurrentItem(studio.items[first][1])
    studio.preview_tabs.setCurrentWidget(studio.fixer)
    fixer = studio.fixer
    assert fixer.scope.currentText() == "Current image" and not fixer.enable.isChecked()
    wait_until(lambda: fixer.original_mask is not None)
    assert fixer.original_mask.pixelColor(20, 20).red() == 90
    fixer.enable.click()
    QTest.mouseClick(fixer.editor, Qt.MouseButton.LeftButton, pos=fixer.editor.position((110, 0)).toPoint())
    wait_until(lambda: fixer.adjusted_mask.pixelColor(20, 20).red() == 0)
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert studio.preview.processed.pixelColor(20, 20).alpha() == 0
    studio.step_history(-1)
    wait_until(lambda: fixer.adjusted_mask.pixelColor(20, 20).red() == 90)
    studio.step_history(1)
    wait_until(lambda: fixer.adjusted_mask.pixelColor(20, 20).red() == 0)
    fixer.view.setCurrentText("Compare masks")
    assert fixer.preview.mode == "Compare"
    studio.grab().save(str(work / "transparency-fixer.png"))
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(work / "output" / "Fixer-A_cel.png") as image:
        assert image.getpixel((20, 20))[3] == 0
        assert image.getpixel((56, 20))[3] == 255
    with Image.open(work / "output" / "Fixer-B_cel.png") as image:
        np.testing.assert_array_equal(np.asarray(image.getchannel("A")), rgba[..., 3])
    studio.files.setCurrentItem(studio.items[second][1])
    assert not fixer.enable.isChecked()
    fixer.scope.setCurrentText("Whole set")
    assert not fixer.enable.isChecked()
    fixer.enable.click()
    QTest.mouseClick(fixer.editor, Qt.MouseButton.LeftButton, pos=fixer.editor.position((185, 255)).toPoint())
    wait_until(lambda: fixer.adjusted_mask is not None and fixer.adjusted_mask.pixelColor(40, 20).red() == 255)
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    for name in ("A", "B"):
        with Image.open(work / "output" / f"Fixer-{name}_cel_2.png") as image:
            assert image.getpixel((40, 20))[3] == 255
            assert image.getpixel((4, 20))[3] == 0
    saved = work / "Fixer-list.json"
    studio.save_list_profile.setChecked(True)
    studio.write_image_list(saved)
    studio.clear_images()
    studio.open_image_list(saved)
    wait_until(lambda: len(studio.items) == 2 and studio.import_task is None)
    assert fixer.scope.currentText() == "Whole set" and fixer.enable.isChecked()
    fixer.scope.setCurrentText("Current image")
    studio.files.setCurrentItem(studio.items[first][1])
    assert fixer.enable.isChecked()
    wait_until(lambda: fixer.adjusted_mask is not None and fixer.adjusted_mask.pixelColor(20, 20).red() == 0)
    fixer.enable.click()
    wait_until(lambda: fixer.adjusted_mask.pixelColor(20, 20).red() == 90)


def check_color_combiner(studio, work, wait_until):
    a, b = (20, 40, 60), (220, 200, 180)
    rgba = np.full((30, 60, 4), 255, dtype=np.uint8)
    rgba[:, :20, :3] = a
    rgba[:, 20:40, :3] = (120, 120, 120)
    rgba[:, 40:, :3] = b
    fixture = work / "Mix-Keyframe.png"
    Image.fromarray(rgba).save(fixture)
    studio.clear_images()
    studio.controls["lock_alpha"].setChecked(True)
    studio.controls["double_opacity"].setChecked(False)
    studio.controls["strength"].setValue(0)
    studio.set_fixed(Palette((a, b)))
    studio.add_paths([fixture])
    preview = studio.preview
    combiner = studio.combiner
    def rendered():
        return studio.preview_current and studio.preview_task is None
    def center_rgb():
        return preview.processed.pixelColor(30, 15).getRgb()[:3]
    wait_until(rendered)
    before = center_rgb()
    assert before in (a, b)
    assert combiner.live.isChecked() and combiner.balance.value() == 50
    for endpoint, x in (("A", 10), ("B", 50)):
        combiner.endpoint_buttons[endpoint].click()
        assert preview.picking_color and preview.pick_on_output and studio.pick_target == endpoint
        click_pixel(preview, x, 15)
    wait_until(rendered)
    assert combiner.endpoints == {"A": a, "B": b}
    assert studio.showing_mix and center_rgb() == (120, 120, 120)
    assert studio.fixed.colors == (a, b)

    combiner.balance.setValue(75)
    wait_until(rendered)
    mixed = (170, 160, 150)
    assert center_rgb() == mixed
    combiner.live.setChecked(False)
    wait_until(rendered)
    assert not studio.showing_mix and center_rgb() == before
    combiner.live.setChecked(True)
    wait_until(rendered)
    assert center_rgb() == mixed
    studio.grab().save(str(work / "combiner.png"))
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(work / "output" / "Mix-Keyframe_cel.png") as exported:
        assert exported.getpixel((30, 15))[:3] == before
    combiner.add_button.click()
    wait_until(rendered)
    assert studio.fixed.colors == (a, b, mixed) and studio.fixed.locked[-1]
    assert not studio.showing_mix and center_rgb() == mixed
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(work / "output" / "Mix-Keyframe_cel_2.png") as exported:
        pixels = np.frombuffer(preview.processed.constBits(), np.uint8).reshape(rgba.shape)
        np.testing.assert_array_equal(np.asarray(exported), pixels)

def check_workspace(studio, work, wait_until):
    from .gui import Studio

    original_path = next(iter(studio.items))
    assert studio.fixed is not None
    previous = studio.fixed
    studio.append_color((12, 44, 222))
    studio.undo_action.trigger()
    assert studio.fixed == previous
    studio.redo_action.trigger()
    assert studio.fixed.colors[-1] == (12, 44, 222)
    studio.clear_images()
    assert not studio.items
    studio.undo_action.trigger()
    assert tuple(studio.items) == (original_path,)
    studio.redo_action.trigger()
    assert not studio.items
    studio.undo_action.trigger()
    assert tuple(studio.items) == (original_path,)

    image_only = work / "Keyframes only.json"
    with_settings = work / "Keyframes and settings.json"
    assert not studio.save_list_profile.isChecked()
    studio.write_image_list(image_only)
    assert "profile" not in read_document(image_only)
    studio.save_list_profile.setChecked(True)
    studio.write_image_list(with_settings)
    assert read_document(with_settings)["profile"]["palette"]["colors"][-1] == [12, 44, 222]
    assert studio.recent_lists.itemData(1) == with_settings.resolve()
    studio.clear_images()
    studio.reset_palette()
    studio.controls["colors"].setValue(7)
    studio.controls["colors"].setValue(8)
    studio.undo_action.trigger()
    assert studio.controls["colors"].value() == 2
    studio.redo_action.trigger()
    assert studio.controls["colors"].value() == 8
    studio.open_recent_list(2)
    wait_until(lambda: studio.import_task is None)
    assert tuple(studio.items) == (original_path,)
    assert studio.controls["colors"].value() == 8 and studio.fixed is None
    studio.clear_images()
    studio.open_image_list(with_settings)
    wait_until(lambda: studio.import_task is None)
    assert tuple(studio.items) == (original_path,) and studio.fixed.colors[-1] == (12, 44, 222)
    studio.undo_action.trigger()
    assert not studio.items and studio.fixed is None
    studio.redo_action.trigger()
    assert tuple(studio.items) == (original_path,)

    prefs = QSettings(str(work / "startup.ini"), QSettings.Format.IniFormat)
    for mode, startup_file, expected_colors, expected_items in (
        (STARTUP_MODES[0], None, 12, ()),
        (STARTUP_MODES[1], None, 9, ()),
        (STARTUP_MODES[2], image_only, 12, (original_path,)),
        (STARTUP_MODES[2], with_settings, 2, (original_path,)),
    ):
        prefs.setValue("profile", '{"settings": {"colors": 9}}')
        prefs.setValue("startup_mode", mode)
        if startup_file:
            prefs.setValue("startup_file", str(startup_file))
        window = Studio(prefs)
        try:
            wait_until(lambda: window.import_task is None)
            assert window.controls["colors"].value() == expected_colors
            assert tuple(window.items) == expected_items
            assert not window.undo_action.isEnabled()
        finally:
            window.close()
            wait_until(lambda: window.preview_task is None)

def check_acceleration_and_blend(studio, work, wait_until):
    preview = studio.preview
    controls = studio.controls
    assert not controls["blend_original"].isChecked()
    assert controls["processed_mix"].value() == 100
    assert not controls["processed_mix"].isEnabled()
    def render_pixels(image):
        return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), image.width(), 4).copy()

    controls["acceleration"].setCurrentText("CPU only")
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    assert studio.backend_badge.text() == "CPU"
    before = render_pixels(preview.processed)
    source = render_pixels(preview.original)
    controls["acceleration"].setCurrentText("Prefer GPU")
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    backend = studio.backend_badge.toolTip()
    assert backend.startswith(("GPU", "CPU fallback")), backend
    np.testing.assert_array_equal(render_pixels(preview.processed), before)

    controls["blend_original"].setChecked(True)
    controls["processed_mix"].setValue(50)
    export = (work / "blended").resolve()
    controls["output_dir"].setText(str(export))
    wait_until(lambda: studio.preview_current and studio.preview_task is None)
    expected = before.copy()
    expected[..., :3] = (before[..., :3].astype(np.uint16) + source[..., :3] + 1) // 2
    assert not np.array_equal(expected, before)
    np.testing.assert_array_equal(render_pixels(preview.processed), expected)
    studio.all_button.click()
    wait_until(lambda: studio.batch_task is None)
    with Image.open(export / "Mix-Keyframe_cel.png") as actual:
        np.testing.assert_array_equal(np.asarray(actual), expected)
    controls["output_dir"].setText(str((work / "output").resolve()))
    controls["blend_original"].setChecked(False)
    controls["processed_mix"].setValue(100)
    controls["acceleration"].setCurrentText("Automatic")
    return backend

def check_added_image_focus(studio, work, wait_until):
    folder = work / "focus"
    folder.mkdir()
    fixture = Image.new("RGBA", (8, 6), (120, 80, 40, 255))
    paths = [folder / f"frame-{index:02}.png" for index in range(30)]
    for path in paths:
        fixture.save(path)

    def focused(path):
        current = studio.files.currentItem()
        if current is None or studio.active_path != path or not current.isSelected():
            return False
        return studio.files.viewport().rect().intersects(studio.files.visualItemRect(current))

    studio.clear_images()
    studio.add_paths(paths[:-3])
    wait_until(lambda: studio.import_task is None and focused(paths[0]))

    studio.add_paths(paths[-3:-1])
    wait_until(lambda: studio.import_task is None and focused(paths[-3]))

    studio.add_paths([paths[0]])
    wait_until(lambda: studio.import_task is None and focused(paths[-3]))

    image_list = folder / "append.json"
    save_image_list(image_list, (Input(paths[0]), Input(paths[-1])))
    studio.merge_image_lists((image_list,))
    wait_until(lambda: studio.import_task is None and focused(paths[-1]))
    wait_until(lambda: studio.preview_current and studio.preview_task is None)


def run_smoke(app, studio, work, source):
    work.mkdir(parents=True, exist_ok=True)

    def wait_until(condition):
        limit = monotonic() + 45
        while not condition():
            if monotonic() >= limit:
                raise AssertionError("Timed out. " + " | ".join(studio.messages))
            QTest.qWait(20)

    try:
        studio.resize(1350, 800)
        mode_count = check_dither_methods(studio)
        studio.controls["algorithm"].setCurrentText(ALGORITHMS[2])
        studio.controls["scope"].setCurrentText(SCOPES[1])
        studio.controls["dither"].setCurrentText(DITHERS[1])
        studio.controls["strength"].setValue(31)
        studio.controls["strength"].setValue(45)
        studio.controls["output_dir"].setText(str((work / "output").resolve()))
        studio.controls["export_act"].setChecked(True)
        studio.add_paths([source, source])
        wait_until(lambda: len(studio.items) == 1 and studio.import_task is None)
        wait_until(lambda: studio.preview_current and studio.preview_task is None)
        check_dither_transition(studio, wait_until)
        preview = studio.preview.processed
        pixels = np.frombuffer(preview.constBits(), dtype=np.uint8).reshape(preview.height(),
                                                                            preview.width(), 4)
        palette = studio.current_palette()
        assert len(palette.colors) > 1
        studio.all_button.click()
        wait_until(lambda: studio.batch_task is None)
        outputs = list((work / "output").glob("*.png"))
        assert len(outputs) == 1
        with Image.open(outputs[0]) as output, Image.open(source) as original:
            assert np.array_equal(np.asarray(output), pixels)
            assert np.array_equal(np.asarray(output.getchannel("A")), np.asarray(original.getchannel("A")))
        act = next((work / "output").glob("*.act"))
        assert Palette.read(act).colors == palette.colors
        studio.freeze.setChecked(True)
        assert studio.fixed.colors == palette.colors
        assert not studio.controls["colors"].isEnabled()
        studio.freeze.setChecked(False)
        assert studio.controls["scope"].currentText() == SCOPES[1]
        assert studio.controls["colors"].isEnabled()
        wait_until(lambda: studio.preview_current and studio.preview_task is None)
        studio.preview.set_scale(1)
        assert studio.preview.zoom() == 1
        assert abs(studio.preview.image_rect().width() * studio.preview.devicePixelRatioF()
                   - preview.width()) < 1e-6
        studio.preview.set_scale()
        sampled = check_eyedropper(studio)
        wait_until(lambda: studio.preview_current and studio.preview_task is None)
        studio.all_button.click()
        wait_until(lambda: studio.batch_task is None)
        assert len(list((work / "output").glob("*.png"))) == 2
        picked_act = next((work / "output").glob(f"*_{len(palette.colors)+1}colors.act"))
        assert Palette.read(picked_act).colors == (*palette.colors, sampled)
        studio.grab().save(str(work / "studio.png"))
        check_opacity_correction(studio, work, wait_until)
        check_color_combiner(studio, work, wait_until)
        acceleration_backend = check_acceleration_and_blend(studio, work, wait_until)
        check_workspace(studio, work, wait_until)
        check_transparency_fixer(studio, work, wait_until)
        check_added_image_focus(studio, work, wait_until)
        report = {"ok": True, "png": outputs[0].name, "palette_entries": len(palette.colors),
                  "dimensions": [preview.width(), preview.height()], "preview_matches_export": True,
                  "alpha_matches_source": True, "sampled_rgb_in_act": sampled,
                  "opacity_correction_matches_export": True,
                  "color_combiner_preview_and_commit": True,
                  "output_picker_samples_original": True,
                  "alpha_lock_overrides_opacity_and_preview_background": True,
                  "transparent_preview_pixels_match_background": True,
                  "workspace_undo_redo_lists_and_startup": True,
                  "new_imports_and_merges_are_focused": True,
                  "transparency_fixer_masks_scopes_and_exports": True,
                  "distinct_dither_modes": mode_count,
                  "acceleration_backend": acceleration_backend,
                  "blend_matches_export": True,
                  "dither_preview_swaps_without_clearing": True,
                  "dither_enable_preserves_selected_settings": True}
        code = 0
    except Exception:
        report = {"ok": False, "error": format_exc(), "log": studio.messages}
        code = 1
    (work / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    studio.close()
    app.exit(code)
