"""Run directly with the desktop build dependencies."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warppalette import WarpPalette, WorkspaceTabs, VERSION


def main():
    app = QApplication([])
    work = TemporaryDirectory(ignore_cleanup_errors=True)
    root = Path(work.name)
    prefs = QSettings(str(root / "test.ini"), QSettings.Format.IniFormat)
    prefs.setValue("dropAsLayers", False)
    host = WorkspaceTabs(WarpPalette, prefs, root / "renders", VERSION)
    host.premiere_timer.stop()
    host.show()
    doc = host.tabs.currentWidget()

    def wait(check):
        end = monotonic() + 15
        while not check():
            assert monotonic() < end, (doc.status_message, host.tabs.count())
            QTest.qWait(25)

    def js(source):
        result = []
        doc.warp_page.runJavaScript(source, result.append)
        wait(lambda: result)
        return result[0]

    def drop(selector, count):
        x, y = json.loads(js(f"""JSON.stringify((() => {{
            const el = document.querySelector('{selector}');
            el.scrollIntoView({{block: 'center'}});
            const r = el.getBoundingClientRect();
            return [r.x + r.width/2, r.y + r.height/2];
        }})())"""))
        assert js(f"Boolean(document.elementFromPoint({x}, {y})?.closest('{selector}'))"), (selector, x, y)
        zoom = doc.warp.zoomFactor()
        pos = doc.warp.mapTo(host, QPoint(round(x * zoom), round(y * zoom)))
        path = root / f"image-{count}.png"
        Image.new("RGB", (80, 60), "gold").save(path)
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(path))])
        args = (Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        for event in (QDragEnterEvent(pos, *args), QDropEvent(QPointF(pos), *args)):
            assert host.eventFilter(host.windowHandle(), event) and event.isAccepted()
        if count:
            wait(lambda: not doc.palette_to_warp and js("document.querySelector('#layer-list').childElementCount") == count)
            assert host.tabs.count() == 1 and host.tabs.currentWidget() is doc
        else:
            wait(lambda: host.tabs.count() == 2 and host.tabs.currentWidget().warp_ready)
        print(selector, count, "OK", flush=True)

    wait(lambda: doc.warp_ready and doc.update_recovery_bridge_ready)
    drop("#viewport", 1)
    drop("#viewport", 2)
    doc.warp.setZoomFactor(0.9)
    wait(lambda: abs(js("innerWidth") * doc.warp.zoomFactor() - doc.warp.width()) < 2)
    drop("#layer-list", 3)
    doc.warp_drop_as_layers.setChecked(False)
    drop("#layer-settings-body", 4)
    assert not doc.drop_as_layers.isChecked()
    drop("#viewport", 0)
    host.hide()
    host.deleteLater()
    app.processEvents()


if __name__ == "__main__":
    main()
