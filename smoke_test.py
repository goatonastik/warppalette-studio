"""Exercise an editable Warp pin, layer transfer, and the real Palette exporter."""

from base64 import b64decode, b64encode
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
from time import monotonic
import traceback
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from PIL import Image
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox, QPushButton

from celstudio.palette import Palette
from celstudio.alpha import AlphaCurve
from celstudio.smoke import check_added_image_focus
from keybindings import BindingCapture


RESIZE_HANDLES_CHECK = """
(async () => {
    const element = id => document.getElementById(id);
    const viewport = element("viewport");
    const linked = element("aspect").checked;
    const capture = viewport.setPointerCapture;
    const frame = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const dimensions = () => ["width", "height", "x", "y"].map(field => element("layer-" + field).valueAsNumber);
    const equal = (a, b) => Math.abs(a - b) < 0.025;
    try {
        element("aspect").checked = false;
        viewport.setPointerCapture = () => {};
        document.querySelector('[data-tool="move"]').click();
        element("fit").click();
        await frame();
        const [width, height, x, y] = dimensions();
        const [vw, vh] = [viewport.clientWidth, viewport.clientHeight];
        const rect = viewport.getBoundingClientRect();
        const scale = Math.min((vw - (vw < 470 ? 30 : 85)) / width, (vh - 82) / height, 1);
        let checks = 0;
        for (const h of [-1, 0, 1]) for (const v of [-1, 0, 1]) {
            if (!h && !v) continue;
            const px = rect.left + vw / 2 + (x + h * width / 2) * scale;
            const py = rect.top + vh / 2 + (y + v * height / 2) * scale - 6;
            for (const shiftKey of [false, true]) {
                const dx = h ? h * (v < 0 ? 23 : 50) : 60;
                const dy = v ? v * (v < 0 ? 49 : 25) : 60;
                const emit = (type, clientX, clientY) => viewport.dispatchEvent(new PointerEvent(type, {
                    pointerId: 42, button: 0, bubbles: true, shiftKey, clientX, clientY,
                }));
                emit("pointerdown", px, py);
                emit("pointermove", px + dx, py + dy);
                emit("pointerup", px + dx, py + dy);
                const [w, t, left, top] = dimensions();
                const anchorX = (1 - h) / 2, anchorY = (1 - v) / 2;
                if (!equal(left + w * anchorX, x + width * anchorX) ||
                    !equal(top + t * anchorY, y + height * anchorY)) {
                    throw Error("Opposite anchor moved at " + [h, v, shiftKey]);
                }
                const useX = shiftKey && h && (!v || Math.abs(dx) > Math.abs(dy));
                const valid = shiftKey ? (useX ? w > width && t === height : t > height && w === width) :
                    w > width && t > height && Math.abs(w / width - t / height) < 0.00015;
                if (!valid) throw Error("Wrong resize at " + [h, v, shiftKey, w, t, width, height]);
                element("undo").click();
                await frame();
                checks++;
            }
        }
        const cx = rect.left + vw / 2 + x * scale, cy = rect.top + vh / 2 + y * scale - 6;
        const angle = () => element("layer-rotation").valueAsNumber;
        const rotate = (type, dx, dy) => viewport.dispatchEvent(new PointerEvent(type, {
            pointerId: 43, pointerType: "mouse", button: 0, bubbles: true, ctrlKey: true,
            clientX: cx + dx, clientY: cy + dy,
        }));
        rotate("pointermove", 60, 0);
        if (!viewport.style.cursor.includes("url(")) throw Error("Missing rotation cursor");
        rotate("pointerdown", 60, 0);
        rotate("pointermove", 0, 60);
        rotate("pointerup", 0, 60);
        await frame();
        if (!equal(angle(), 90) || dimensions().join() !== [width,height,x,y].join()) throw Error("Wrong rotation " + angle());
        element("undo").click();
        if (angle() !== 0) throw Error("Rotation undo failed");
        element("redo").click();
        if (!equal(angle(), 90)) throw Error("Rotation redo failed");
        rotate("pointerdown", 60, 0);
        rotate("pointermove", 0, -60);
        rotate("pointercancel", 0, -60);
        if (!equal(angle(), 90)) throw Error("Rotation cancel failed");
        element("undo").click();
        await frame();
        window.resizeHandlesResult = { checks };
    } catch (error) {
        window.resizeHandlesResult = { error: error.message };
    } finally {
        element("aspect").checked = linked;
        viewport.setPointerCapture = capture;
    }
})()
"""


CONTROL_RELEASE_CHECK = """
(async () => {
    const viewport = document.getElementById("viewport");
    const capture = viewport.setPointerCapture;
    const Brush = window.WarpBrush;
    let stroke;
    try {
        window.WarpBrush = class extends Brush {
            constructor(...args) {
                super(...args);
                stroke = this;
            }
        };
        viewport.setPointerCapture = () => {};
        document.getElementById("add-control").click();
        document.getElementById("control-create").click();
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const rect = viewport.getBoundingClientRect();
        const step = Math.min(rect.width, rect.height) * .12;
        const start = rect.x + rect.width / 2 - step;
        const y = rect.y + rect.height / 2;
        const emit = (type, clientX) => viewport.dispatchEvent(new PointerEvent(type, {
            pointerId: 42, button: 0, bubbles: true, clientX, clientY: y,
        }));
        document.getElementById("brush-width").value = 20;
        document.getElementById("brush-softness").value = 0;
        const check = (tool, smoothing, changesOnRelease) => {
            document.querySelector('[data-tool="' + tool + '"]').click();
            document.getElementById(tool + "-width").value = 20;
            document.getElementById(tool + "-softness").value = 0;
            document.getElementById(tool + "-smoothing").value = smoothing;
            emit("pointerdown", start);
            const first = stroke.canvas.toDataURL();
            emit("pointermove", start + step);
            const moved = stroke.canvas.toDataURL();
            emit("pointerup", start + step * 2);
            const released = stroke.canvas.toDataURL();
            if (first === moved || (moved !== released) !== changesOnRelease) {
                throw Error("Unexpected " + tool + " release at smoothing " + smoothing);
            }
        };
        check("brush", 0, true);
        check("eraser", 100, false);
        document.getElementById("undo").click();
        document.getElementById("undo").click();
        check("brush", 100, false);
        window.controlReleaseResult = { checks: 3 };
    } catch (error) {
        window.controlReleaseResult = { error: error.message };
    } finally {
        window.WarpBrush = Brush;
        viewport.setPointerCapture = capture;
    }
})()
"""


def run_smoke(app, window, work, sample):
    def wait_for(condition):
        deadline = monotonic() + 50
        while not condition():
            if monotonic() >= deadline:
                raise AssertionError(f"Timed out. {window.status_message} {window.messages}")
            QTest.qWait(25)

    def js(code):
        result = []
        window.warp_page.runJavaScript(code, result.append)
        wait_for(lambda: result)
        return result[0]

    def open_artwork(path, input_id):
        data = b64encode(path.read_bytes()).decode("ascii")
        js(f"""(() => {{
            const bytes = Uint8Array.from(atob({json.dumps(data)}), char => char.charCodeAt(0));
            const files = new DataTransfer();
            files.items.add(new File([bytes], {json.dumps(path.name)}, {{type:"image/png"}}));
            const input = document.getElementById({json.dumps(input_id)});
            input.files = files.files;
            input.dispatchEvent(new Event("change"));
        }})()""")

    def apply():
        window.editors.setCurrentIndex(0)
        window.apply_action.trigger()
        try:
            wait_for(lambda: window.pending is None)
        except AssertionError as error:
            state = js("""JSON.stringify({
                renderer: document.getElementById('renderer').textContent,
                transfer: typeof window.warpPaletteTransfer?.receive,
                error: window.warpPaletteRenderError,
                status: document.getElementById('status').textContent,
                phase: window.warpPaletteTransferPhase
            })""")
            raise AssertionError(f"{error}\nWarp: {state}, pending: {window.pending}") from error
        assert window.editors.currentIndex() == 1, window.status_message
        return window.layer_stacks[window.active_path]

    def send(kind, completed):
        window.editors.setCurrentIndex(0)
        assert js(f"!document.getElementById('send-{kind}-to-palette').disabled")
        js(f"document.getElementById('send-{kind}-to-palette').click()")
        wait_for(lambda: completed() and window.pending is None)
        assert window.editors.currentIndex() == 1, window.status_message

    def palette_button(name):
        return next(button for button in window.findChildren(QPushButton) if button.text() == name)

    def check_docks():
        window.editors.setCurrentIndex(1)
        QTest.qWait(60)
        dock = window.palette_dock
        assert dock.arrangement["left"] == [["images", "settings"]]
        dock.begin_drag("colors")
        assert sum(label.text() == "Add to column" for label, _, _ in dock.drop_labels) == 2
        top = next(label for label, edge, group in dock.drop_labels if edge == "top" and group is None)
        dock.finish_drag(top.mapToGlobal(top.rect().center()))
        assert dock.arrangement["top"] == [["colors"]]
        QTest.qWait(60)
        dock.begin_drag("colors")
        left = next(label for label, edge, group in dock.drop_labels if edge == "left" and group is not None)
        dock.finish_drag(left.mapToGlobal(left.rect().center()))
        assert dock.arrangement["left"] == [["images", "settings", "colors"]]
        assert json.loads(window.prefs.value("paletteDock")) == dock.arrangement
        dock.reset()
        window.editors.setCurrentIndex(0)

        assert js("""(() => {
            const panel = document.querySelector('[data-panel]');
            const grip = panel.querySelector('.dock-grip');
            const origin = grip.getBoundingClientRect();
            grip.setPointerCapture = () => {};
            const emit = (type, x, y) => grip.dispatchEvent(new PointerEvent(type,
                {pointerId: 18, button: 0, pointerType: 'mouse', clientX: x, clientY: y}));
            const start = () => {
                emit('pointerdown', origin.x + 2, origin.y + 2);
                emit('pointermove', origin.x + 20, origin.y + 20);
            };
            const finish = (target) => {
                const box = target.getBoundingClientRect();
                emit('pointerup', box.x + box.width / 2, box.y + box.height / 2);
            };
            const layout = window.WarpDock.checkedLayout({left: [], right: ['layers'], top: [], bottom: []});
            if (!Array.isArray(layout.right[0])) return false;
            start();
            if (!document.querySelector('[data-dock=right] .dock-group-target').checkVisibility()) return false;
            finish(document.querySelector('[data-dock-edge=left]'));
            if (panel.closest('[data-dock]').dataset.dock !== 'left') return false;
            start();
            finish(document.querySelector('[data-dock=right] .dock-group-target'));
            return panel.closest('[data-dock]').dataset.dock === 'right' && !document.querySelector('.studio.docking');
        })()""")

    def check_reverse_transfer():
        window.editors.setCurrentIndex(1)
        target = window.active_path
        with Image.open(target) as image:
            layer = work / "reverse-overlay.png"
            Image.new("RGBA", image.size, (100, 40, 70, 180)).save(layer)
        window.import_layer_paths([layer])
        window.prefs.remove("openExportFolder")
        saved = work / "reverse-output.png"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(saved), "")) as dialog, \
                patch.object(QDesktopServices, "openUrl", return_value=True) as opener:
            palette_button("Export layer").click()
            assert saved.is_file()
            assert Path(dialog.call_args.args[2]).name == "reverse-overlay.png"
            assert Path(opener.call_args.args[0].toLocalFile()) == work
        window.prefs.setValue("openExportFolder", False)
        count = js("document.getElementById('layer-list').childElementCount")
        palette_button("Send layer to Warp").click()
        wait_for(lambda: window.palette_to_warp is None and window.editors.currentIndex() == 0)
        assert js("document.getElementById('layer-list').childElementCount") == count + 1
        assert js("document.getElementById('layer-list').textContent.includes('reverse-overlay - palette')")
        window.editors.setCurrentIndex(1)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as confirm:
            palette_button("Send file to Warp").click()
            wait_for(lambda: window.palette_to_warp is None and confirm.called)
        assert window.editors.currentIndex() == 1
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            palette_button("Send file to Warp").click()
            wait_for(lambda: window.palette_to_warp is None and window.editors.currentIndex() == 0)
        assert js("document.getElementById('layer-list').childElementCount") == 2
        assert js("document.getElementById('filename').textContent") == f"{target.stem} - palette.png"
        assert js("Boolean(document.getElementById('export-layer').checkVisibility())")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(work / "isolated-warp.png"), "")) as dialog:
            js("document.getElementById('export-layer').click(); document.getElementById('download').click();")
            wait_for(lambda: (work / "isolated-warp.png").is_file())
            assert Path(dialog.call_args.args[2]).name == "reverse-overlay.png"

    def check_control_menu():
        click = lambda name: js(f"document.getElementById('{name}').click()")
        count = "document.getElementById('layer-list').childElementCount"
        before = js(count)
        click("add-control")
        assert js("document.activeElement.id") == "control-create"
        click("control-cancel")
        assert js(count) == before
        for kind in ("edge", "lineart", "silhouette", "outline", "depth", "normal"):
            click("add-control")
            assert js("document.querySelector('#control-kinds [aria-pressed=true]').dataset.kind") == "blank"
            js(f"""document.querySelector('[data-kind="{kind}"]').click()""")
            wait_for(lambda: js("""!document.getElementById('control-create').disabled ||
                !['Rendering…','Estimating depth locally…'].includes(document.getElementById('control-message').textContent)"""))
            assert js("document.getElementById('control-message').hidden"), (kind, js("document.getElementById('control-message').textContent"))
            assert js("""(() => {
                const c = document.getElementById('control-sample');
                const data = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                return data.some((v,i) => i % 4 === 3 && v > 0);
            })()""")
            click("control-create")
            assert js(count) == before + 1
            assert js("document.querySelector('[data-tool=brush]').getAttribute('aria-pressed')") == "true"
            click("undo")
            assert js(count) == before

    def check_control_eraser():
        window.editors.setCurrentIndex(0)
        js("document.getElementById('add-control').click()")
        js("document.getElementById('control-create').click()")
        QTest.qWait(80)

        assert js("""(() => {
            const field = (id) => document.getElementById(id);
            const viewport = field("viewport"), ring = field("control-cursor");
            const rect = viewport.getBoundingClientRect();
            const tool = (name) => document.querySelector('[data-tool="' + name + '"]').click();
            const update = (id, value) => {
                field(id).value = value;
                field(id).dispatchEvent(new Event("input"));
            };
            viewport.dispatchEvent(new PointerEvent("pointermove", {
                pointerType: "mouse", clientX: rect.x + rect.width / 2, clientY: rect.y + rect.height / 2,
            }));
            if (!ring.hidden || viewport.style.cursor !== "crosshair") return false;
            tool("eraser");
            if (ring.hidden || viewport.style.cursor !== "none") return false;
            update("eraser-width", 36);
            const width = parseFloat(ring.style.width);
            update("eraser-width", 72);
            if (!(width > 0) || Math.abs(parseFloat(ring.style.width) - 2 * width) > .1) return false;
            update("eraser-softness", 23);
            update("eraser-smoothing", 77);
            update("eraser-cursor", "crosshair");
            if (!ring.hidden || viewport.style.cursor !== "crosshair") return false;
            tool("brush");
            if (!ring.hidden || viewport.style.cursor !== "crosshair" || field("brush-width").value === "72"
                || field("brush-softness").value === "23" || field("brush-smoothing").value === "77") return false;
            update("brush-cursor", "circle");
            if (ring.hidden) return false;
            update("brush-cursor", "crosshair");
            update("eraser-cursor", "circle");
            return field("eraser-width").value === "72" && field("eraser-softness").value === "23"
                && field("eraser-smoothing").value === "77";
        })()""")

        def dab(width, softness):
            js(f"""(() => {{
                const viewport = document.getElementById("viewport");
                const rect = viewport.getBoundingClientRect();
                const tool = document.getElementById("eraser-settings").hidden ? "brush" : "eraser";
                document.getElementById(tool + "-width").value = {width};
                document.getElementById(tool + "-softness").value = {softness};
                for (const type of ["pointerdown", "pointerup"]) {{
                    viewport.dispatchEvent(new PointerEvent(type, {{ pointerId: 42, button: 0,
                        clientX: rect.x + rect.width / 2, clientY: rect.y + rect.height / 2, bubbles: true }}));
                }}
            }})()""")

        def control_pixels(name):
            target = work / (name + ".warp")
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                js("document.getElementById('project').click(); document.getElementById('save-project').click();")
                wait_for(lambda: target.exists() and js("window.warpStudioHasUnsavedChanges()") is False)
            layers = json.loads(target.read_text(encoding="utf-8"))["layers"]
            assert layers[0]["image"] == artwork
            assert layers[-1]["control"]
            with Image.open(BytesIO(b64decode(layers[-1]["image"].split(",", 1)[1]))) as bitmap:
                return np.array(bitmap.convert("RGBA"))

        dab(128, 0)
        drawn = control_pixels("control-drawn")
        js("""document.getElementById("viewport").dispatchEvent(new KeyboardEvent("keydown",
            {key: "e", bubbles: true}));""")
        assert js("""document.querySelector('[data-tool="eraser"]').getAttribute('aria-pressed') === 'true'
            && document.getElementById('brush-color-setting').hidden""")
        dab(48, 0)
        erased = control_pixels("control-erased")
        assert np.any((drawn[:, :, 3] == 255) & (erased[:, :, 3] == 0))
        assert np.any(erased[:, :, 3] == 255)
        assert np.all(erased[:, :, 3] <= drawn[:, :, 3])
        js("document.getElementById('undo').click()")
        np.testing.assert_array_equal(control_pixels("control-undo"), drawn)
        js("document.getElementById('redo').click()")
        np.testing.assert_array_equal(control_pixels("control-redo"), erased)

    def check_layer_order():
        order = js("""(() => {
            const list = document.getElementById("layer-list");
            const rows = () => [...list.children];
            const ids = () => rows().map(row => row.dataset.layerId);
            const initial = ids();
            const selected = list.querySelector(".selected").dataset.layerId;
            const [top, middle, bottom] = initial;
            const start = (index, transfer) => rows()[index].querySelector(".layer-name").dispatchEvent(
                new DragEvent("dragstart", {bubbles: true, cancelable: true, dataTransfer: transfer}));
            const move = (from, to, above) => {
                const transfer = new DataTransfer();
                start(from, transfer);
                const row = rows()[to];
                const box = row.getBoundingClientRect();
                const point = {bubbles: true, cancelable: true, dataTransfer: transfer,
                    clientY: box.top + box.height * (above ? .25 : .75)};
                row.dispatchEvent(new DragEvent("dragover", point));
                if (!row.classList.contains(above ? "drop-above" : "drop-below")) return false;
                row.dispatchEvent(new DragEvent("drop", point));
                return !list.querySelector(".drop-above,.drop-below");
            };
            if (!move(2, 0, true) || ids().join() !== [bottom, top, middle].join()) return "Drop above failed";
            if (!move(0, 2, false) || ids().join() !== initial.join()) return "Drop below failed";
            document.getElementById("undo").click();
            if (ids().join() !== [bottom, top, middle].join()) return "Undo order failed";
            document.getElementById("redo").click();
            if (ids().join() !== initial.join()) return "Redo order failed";
            document.getElementById("undo").click();
            if (list.querySelector(".selected").dataset.layerId !== selected) return "Active layer changed";
            return JSON.stringify(ids().reverse());
        })()""")
        assert order.startswith("["), order
        target = work / "reordered.warp"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            js("document.getElementById('project').click(); document.getElementById('save-project').click();")
            wait_for(lambda: target.exists() and js("window.warpStudioHasUnsavedChanges()") is False)
        layers = json.loads(target.read_text(encoding="utf-8"))["layers"]
        assert [layer["id"] for layer in layers] == json.loads(order)

    def check_shared_workspace():
        window.focus_image(window.items[base][1])
        old_layer = window.layer_stacks[base][0]
        window.update_layers((replace(old_layer, opacity=63),), 1)
        window.change_alpha_curve(AlphaCurve(enabled=True, points=((0, 0), (128, 110), (255, 255))))
        fixed = window.fixed.colors
        edited_width = js("""(() => {
            const width = document.getElementById("layer-width");
            width.value = width.valueAsNumber + 12;
            width.dispatchEvent(new Event("change"));
            return width.valueAsNumber;
        })()""")
        assert js("window.warpStudioHasUnsavedChanges()") is True
        target = work / "shot.warppalette"
        errors = []
        with patch.object(QMessageBox, "warning", side_effect=lambda *args: errors.append(args[-1])):
            window.save_combined_project(target)
            wait_for(lambda: window.project_request is None)
            assert not errors and target.is_file(), errors
            assert window.project_path == target
            assert window.recent_projects()[0] == target
            assert Path(window.dialog_start("save")) == target.parent
            moved = work / "moved" / target.name
            moved.parent.mkdir()
            target.rename(moved)
            window.clear_images()
            window.applied_paths.clear()
            js("""const field = document.getElementById("layer-width");
                field.value = field.valueAsNumber + 24; field.dispatchEvent(new Event("change"));""")
            assert js("document.getElementById('layer-width').valueAsNumber") != edited_width
            window.open_combined_project(moved, confirm=False)
            wait_for(lambda: window.project_request is None)
            assert not errors and window.project_path == moved, errors
            assert window.recent_projects()[:2] == [moved, target]
            assert Path(window.dialog_start("open")) == moved.parent
            assert Path(window.dialog_start("save")) == target.parent
            window.fill_recent_project_menu()
            action = window.recent_project_menu.actions()[0]
            assert action.toolTip() == str(moved)
            with patch.object(window, "open_combined_project", wraps=window.open_combined_project) as opened:
                action.trigger()
                opened.assert_called_once_with(moved)
                wait_for(lambda: window.project_request is None)

        restored = window.active_path
        assert restored != base and restored.name == base.name and len(window.items) == 2
        other, = [path for path in window.items if path != restored]
        assert len(window.layer_stacks[other]) == 2
        assert window.fixed.colors == fixed
        assert dict(window.alpha_fixes.images)[restored].points[1] == (128, 110)
        assert js("document.getElementById('layer-width').valueAsNumber") == edited_width
        assert js("window.warpStudioHasUnsavedChanges()") is False
        (restored_layer,) = window.layer_stacks[restored]
        assert restored_layer.path != old_layer.path and restored_layer.path.read_bytes() == old_layer.path.read_bytes()
        assert restored_layer.opacity == 63
        (updated,) = apply()
        assert updated.path != restored_layer.path and updated.opacity == 63

        broken = work / "broken.warppalette"
        with ZipFile(moved) as valid, ZipFile(broken, "w") as archive:
            for name in valid.namelist():
                archive.writestr(name, b'{}' if name == "warp.warp" else valid.read(name))
        with patch.object(QMessageBox, "warning", side_effect=lambda *args: errors.append(args[-1])):
            window.open_combined_project(broken, confirm=False)
            wait_for(lambda: window.project_request is None)
        assert errors and "Warp Studio project" in errors[-1], errors
        assert window.project_path == moved and window.active_path == restored
        assert broken not in window.recent_projects()
        assert window.layer_stacks[restored] == (updated,)

    try:
        source = Image.open(sample).convert("RGBA")
        base = work / "base.png"
        Image.new("RGBA", source.size).save(base)
        window.add_paths([base])
        wait_for(lambda: window.active_path == base and window.import_task is None)
        wait_for(window.apply_action.isEnabled)
        open_artwork(sample, "image-file")
        wait_for(lambda: sample.name in (js("document.getElementById('filename').textContent") or ""))
        js(RESIZE_HANDLES_CHECK)
        wait_for(lambda: js("Boolean(window.resizeHandlesResult)"))
        resize_check = json.loads(js("JSON.stringify(window.resizeHandlesResult)"))
        assert resize_check == {"checks": 16}, resize_check
        check_control_menu()
        js("document.querySelector('[data-tool=move]').click()")
        (first,) = apply()
        assert Image.open(first.path).size == source.size
        window.layer_opacity.setValue(75)
        assert window.layer_stacks[base][0].opacity == 75
        window.editors.setCurrentIndex(0)
        js("""(() => {
            const viewport = document.getElementById("viewport");
            const rect = viewport.getBoundingClientRect();
            const x = rect.x + rect.width * 0.43, y = rect.y + rect.height * 0.43;
            const emit = (type, clientX, clientY) => viewport.dispatchEvent(new PointerEvent(type,
                {pointerId: 42, clientX, clientY, button: 0, pointerType: "mouse", bubbles: true}));
            // Synthetic events have no real pointer to capture.
            viewport.setPointerCapture = () => {};
            document.querySelector('[data-tool="pin"]').click();
            emit("pointerdown", x, y);
            emit("pointerdown", x, y);
            emit("pointermove", x + 35, y + 18);
            emit("pointerup", x + 35, y + 18);
        })()""")
        assert js("window.warpStudioHasUnsavedChanges()") is True
        assert js("document.getElementById('delete-node').disabled") is False
        (second,) = apply()
        assert first.path != second.path
        assert second.opacity == 75
        window.layer_opacity.setValue(100)
        with Image.open(first.path) as original, Image.open(second.path) as warped:
            rgba = np.asarray(warped.convert("RGBA"))
            assert not np.array_equal(np.asarray(original.convert("RGBA")), rgba)
            assert np.any((rgba[:, :, 3] > 0) & (rgba[:, :, 3] < 255))

        window.set_fixed(Palette.read(sample.with_name("Sample-Palette.act")))
        window.controls["output_dir"].setText(str(work / "output"))
        window.run_batch(False)
        wait_for(lambda: window.batch_task is None)
        (output,) = list((work / "output").glob("*.png"))
        with Image.open(output) as processed:
            assert processed.size == source.size
            assert np.array_equal(np.asarray(processed.getchannel("A")), rgba[:, :, 3])

        window.editors.setCurrentIndex(0)
        project = work / "smoke.warp"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(project), "")):
            js("document.getElementById('project').click(); document.getElementById('save-project').click();")
            wait_for(lambda: project.exists() and js("window.warpStudioHasUnsavedChanges()") is False)
        saved_layer = json.loads(project.read_text(encoding="utf-8"))["layers"][0]
        artwork = saved_layer["image"]
        mesh = saved_layer["mesh"]
        assert any(pin["dx"] or pin["dy"] for pin in mesh["pins"])

        folder = work / "chosen-folder"
        folder.mkdir()
        chosen = folder / "chosen-image.png"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(chosen), "")) as dialog:
            js("document.getElementById('export').click(); document.getElementById('download').click();")
            wait_for(chosen.is_file)
            assert dialog.call_args.args[1] == "Export Warp image"
            assert Path(dialog.call_args.args[2]).name == sample.name
            with Image.open(chosen) as saved:
                assert saved.size == source.size

        overlay = work / "overlay.png"
        Image.new("RGBA", (91, 67), (255, 0, 0, 200)).save(overlay)
        open_artwork(overlay, "layer-file")
        wait_for(lambda: "Imported 1 layer" in (js("document.getElementById('status').textContent") or ""))
        assert window.transfer_focus() == "always"
        send("file", lambda: len(window.items) == 2)
        assert window.active_path != base and window.active_path in window.items
        assert window.active_path.name == f"{sample.stem} - warp.png"
        assert window.preview_tabs.currentIndex() == 0
        assert window.preview_tabs.tabText(0) == "Image Preview"
        assert window.preview_tabs.indexOf(window.layer_panel) == -1
        bottom, top = window.layer_stacks[window.active_path]
        assert bottom.name == sample.name and top.name == overlay.name
        with Image.open(top.path) as added:
            colors = np.asarray(added.convert("RGBA"))
            assert added.size == source.size
            assert np.all(colors[colors[:, :, 3] > 0, 0] == 255)
            assert np.any(colors[:, :, 3] == 0)
        check_shared_workspace()
        target = window.active_path
        for mode, focus_layer in (("never", False), ("layer", True), ("file", False), ("always", True)):
            window.prefs.setValue("transferFocus", mode)
            window.layer_list.setCurrentRow(0)
            count = len(window.layer_stacks[target])
            send("layer", lambda: len(window.layer_stacks[target]) == count + 1)
            assert window.layer_stacks[target][-1].name == "overlay - warp"
            assert window.layer_list.currentRow() == (count + 1 if focus_layer else 0)
        for mode, focus_file in (("never", False), ("layer", False), ("file", True)):
            window.prefs.setValue("transferFocus", mode)
            window.focus_image(window.items[target][1])
            known = set(window.items)
            send("file", lambda: len(window.items) == len(known) + 1)
            added_path, = set(window.items) - known
            assert window.active_path == (added_path if focus_file else target)
            assert [layer.name for layer in window.layer_stacks[added_path]] == [sample.name, overlay.name]
        window.prefs.remove("transferFocus")
        check_added_image_focus(window, work, wait_for)
        check_control_eraser()
        check_layer_order()
        js(CONTROL_RELEASE_CHECK)
        wait_for(lambda: js("Boolean(window.controlReleaseResult)"))
        control_release = json.loads(js("JSON.stringify(window.controlReleaseResult)"))
        assert control_release == {"checks": 3}, control_release
        assert window.keys.bindings["undo"] == ("Ctrl+Z", "")
        assert window.keys.bindings["redo"] == ("Ctrl+Shift+Z", "Ctrl+Y")
        capture = BindingCapture(window, "Undo")
        QTimer.singleShot(0, lambda: QTest.keyClick(capture.target, Qt.Key.Key_U, Qt.KeyboardModifier.ControlModifier))
        assert capture.exec() and capture.binding == "Ctrl+U"
        capture = BindingCapture(window, "Redo")
        QTimer.singleShot(0, lambda: QTest.mouseClick(capture.target, Qt.MouseButton.BackButton))
        assert capture.exec() and capture.binding == "Mouse 4"
        window.keys.bindings.update(undo=("Ctrl+U", "Mouse 5"), redo=("Ctrl+R", "Mouse 4"))
        window.keys.update_warp()
        wait_for(lambda: "Ctrl+U" in js("document.getElementById('undo').title"))
        window.editors.setCurrentIndex(0)
        assert js("!document.getElementById('undo').disabled && document.getElementById('redo').disabled")
        js("""document.getElementById('viewport').dispatchEvent(
            new KeyboardEvent('keydown', {key: 'z', ctrlKey: true, bubbles: true}));""")
        assert js("document.getElementById('redo').disabled")
        js("""document.getElementById('viewport').dispatchEvent(
            new KeyboardEvent('keydown', {key: 'u', ctrlKey: true, bubbles: true, cancelable: true}));""")
        assert js("!document.getElementById('redo').disabled")
        js("""document.getElementById('viewport').dispatchEvent(
            new PointerEvent('pointerdown', {button: 3, pointerType: 'mouse', bubbles: true, cancelable: true}));""")
        assert js("document.getElementById('redo').disabled")
        js("""document.getElementById('viewport').dispatchEvent(
            new PointerEvent('pointerdown', {button: 4, pointerType: 'mouse', bubbles: true, cancelable: true}));""")
        assert js("!document.getElementById('redo').disabled")
        js("""document.getElementById('viewport').dispatchEvent(
            new KeyboardEvent('keydown', {key: 'r', ctrlKey: true, bubbles: true, cancelable: true}));""")
        assert js("document.getElementById('redo').disabled")
        window.editors.setCurrentIndex(1)
        index = window.history.index
        assert window.undo_action.isEnabled() and window.preview_tabs.isVisible()
        QTest.keyClick(window.files, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert window.history.index == index
        QTest.keyClick(window.files, Qt.Key.Key_U, Qt.KeyboardModifier.ControlModifier)
        assert window.history.index == index - 1
        QTest.mouseClick(window.preview_tabs, Qt.MouseButton.BackButton)
        assert window.history.index == index
        QTest.mouseClick(window.preview_tabs, Qt.MouseButton.ForwardButton)
        assert window.history.index == index - 1
        QTest.keyClick(window.files, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
        assert window.history.index == index
        assert not window.drop_as_layers.isChecked()
        assert window.warp_drop_as_layers.isChecked()
        assert js("window.warpPaletteTransfer.dropAsLayers") is True
        assert not window.drops_add_layers(window.preview, [str(base)])
        window.drop_as_layers.setChecked(True)
        assert window.warp_drop_as_layers.isChecked()
        window.editors.setCurrentIndex(1)
        assert window.drops_add_layers(window.preview, [str(base)])
        assert not window.drops_add_layers(window.files.viewport(), [str(base)])
        window.editors.setCurrentIndex(0)
        drop = f"""(() => {{
            const files = new DataTransfer();
            const bytes = Uint8Array.from(atob({json.dumps(b64encode(overlay.read_bytes()).decode("ascii"))}),
                char => char.charCodeAt(0));
            files.items.add(new File([bytes], "drop-test.png", {{type: "image/png"}}));
            document.getElementById("viewport").dispatchEvent(new DragEvent("drop", {{ dataTransfer: files, bubbles: true }}));
        }})()"""
        count = js("document.getElementById('layer-list').childElementCount")
        js(drop)
        wait_for(lambda: js("document.getElementById('layer-list').childElementCount") == count + 1)
        window.warp_drop_as_layers.setChecked(False)
        window.drop_as_layers.setChecked(False)
        wait_for(lambda: js("window.warpPaletteTransfer.dropAsLayers") is False)
        js(drop.replace('"viewport"', '"layer-settings-body"'))
        wait_for(lambda: js("document.getElementById('layer-list').childElementCount") == count + 2)
        js(drop)
        wait_for(lambda: js("document.getElementById('layer-list').childElementCount") == 1)
        check_docks()
        check_reverse_transfer()
        result = {"renderer": js("document.getElementById('renderer').textContent"),
                  "dimensions": source.size, "reapplied": True, "alpha_preserved": True,
                  "output": output.name, "applied_png": second.path.name, "editable_warp": project.name,
                  "chosen_folder": True, "layered_file_transfer": True, "transfer_focus_modes": 4,
                  "drops_as_layers_opt_in": True,
                  "primary_and_secondary_bindings": True, "control_render_modes": 6,
                  "bidirectional_transfers_and_export_names": True, "row_and_column_docking": True,
                  "new_imports_and_merges_are_focused": True, "control_eraser_undo_redo": True,
                  "resize_handle_checks": resize_check["checks"], "layer_reorder_undo_redo": True,
                  "control_release_checks": control_release["checks"],
                  "shared_project_moved_and_reopened": True, "reapply_replaced_restored_layer": True}
        (work / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        app.exit(0)
    except Exception:
        (work / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        app.exit(1)
