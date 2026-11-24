"""Transfer Palette artwork into the embedded Warp editor."""

from base64 import b64encode
import json
import re
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox


CANVAS_TAG = "WarpPalette canvas"


def artwork_stem(name):
    stem = re.sub(r"\.(?:png|jpe?g|webp|gif|bmp|psd|warp)$", "", name, flags=re.IGNORECASE)
    stem = re.sub(r"(?: - (?:warp|palette))+$", "", stem, flags=re.IGNORECASE)
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem)[:120].strip(" .") or "image"


class PaletteExchange:
    def send_to_warp(self, kind):
        if not self.can_use_combined_project():
            return
        if self.active_path is None:
            self.notify("Select a Palette image first.")
            return
        target = self.active_path
        try:
            layers = self.layer_stacks.get(target, ())
            selected = max(0, self.layer_list.currentRow())
            base = (target, artwork_stem(target.name), target not in self.hidden_bases, 100)
            overlays = [(layer.path, layer.name or layer.path.stem, layer.visible, layer.opacity) for layer in layers]
            items = [base, *overlays]
            if kind == "file" and overlays:
                with Image.open(target) as image:
                    if (image.info.get(CANVAS_TAG) == "1" and image.mode == "RGBA"
                            and image.getchannel("A").getextrema()[1] == 0):
                        items = overlays
                        selected = max(0, selected - 1)
            if kind == "layer":
                path, name, _, _ = items[selected]
                items = [(path, artwork_stem(name) + " - palette", True, 100)]
            if len(items) > 64:
                raise ValueError("A file sent to Warp can contain up to 64 layers, including its base.")
            total = 0
            entries = []
            sources = []
            for path, name, visible, opacity in items:
                with Image.open(path) as image:
                    width, height = image.size
                    if image.format != "PNG":
                        raise ValueError("Palette can send only PNG layers to Warp.")
                pixels = width * height
                stat = path.stat()
                size = stat.st_size
                total += pixels
                if max(width, height) > 16384 or pixels > 48_000_000 or total > 96_000_000 or size > pixels * 10 + 65536:
                    raise ValueError("The Palette artwork exceeds the Warp canvas or layer limits.")
                entries.append([name, visible, opacity, size])
                sources.append((path, size, stat.st_mtime_ns))
        except (IndexError, OSError, ValueError, Image.DecompressionBombError) as error:
            self.notify(str(error))
            return

        focus = self.transfer_focus() in ("always", kind)
        self.start_warp_import(
            {"kind": kind, "name": artwork_stem(target.name) + " - palette.png",
             "entries": entries, "focus": focus, "selected": selected}, sources, "Palette")

    def start_warp_import(self, document, sources, sender, finished=None):
        token = uuid4().hex
        payload = json.dumps({**document, "token": token})
        self.palette_to_warp = (token, sources)
        self.warp_import_sender = sender
        self.warp_import_finished = finished
        self.notify(f"Opening {sender} artwork in Warp…")

        def complete(result):
            if not self.palette_to_warp or self.palette_to_warp[0] != token:
                return
            self.palette_transfer_timer.stop()
            if document["kind"] == "file" and result is not False:
                answer = QMessageBox.question(self, "Replace Warp document?",
                                               f"Open the file from {sender} and discard unsaved Warp edits?",
                                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                               QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    self.finish_palette_transfer(token, "Transfer canceled.")
                    return
            if not self.palette_to_warp or self.palette_to_warp[0] != token:
                return
            self.palette_transfer_timer.start(90_000)
            self.warp_page.runJavaScript(f"Boolean(window.warpPaletteTransfer && window.warpPaletteReadPalette?.({payload}))",
                                         lambda started: None if started else
                                         self.finish_palette_transfer(token, f"Warp could not open the file from {sender}."))

        self.palette_transfer_timer.start(10_000)
        self.warp_page.runJavaScript("window.warpStudioHasUnsavedChanges?.()", complete)

    def palette_chunk(self, token, index, offset):
        if (not self.palette_to_warp or self.palette_to_warp[0] != token or offset < 0
                or not 0 <= index < len(self.palette_to_warp[1])):
            return ""
        path, size, modified = self.palette_to_warp[1][index]
        if offset >= size:
            return ""
        try:
            with path.open("rb") as stream:
                stream.seek(offset)
                chunk = stream.read(256 * 1024)
                stat = path.stat()
            if stat.st_size != size or stat.st_mtime_ns != modified:
                self.finish_palette_transfer(token, "A Palette layer changed while it was being sent.")
                return ""
        except OSError:
            return ""
        self.palette_transfer_timer.start(90_000)
        return b64encode(chunk).decode("ascii")

    def approve_palette_transfer(self, token):
        if not self.palette_to_warp or self.palette_to_warp[0] != token or not self.palette_transfer_timer.isActive():
            return False
        self.palette_transfer_timer.stop()
        return True

    def palette_transfer_timeout(self):
        if self.palette_to_warp:
            self.finish_palette_transfer(self.palette_to_warp[0], f"{self.warp_import_sender} transfer timed out.")

    def finish_palette_transfer(self, token, error):
        if not self.palette_to_warp or self.palette_to_warp[0] != token:
            return
        self.palette_to_warp = None
        finished, self.warp_import_finished = self.warp_import_finished, None
        self.palette_transfer_timer.stop()
        if error:
            self.notify(error)
        else:
            self.editors.setCurrentIndex(0)
            self.warp.setFocus(Qt.FocusReason.OtherFocusReason)
            self.notify(f"Opened {self.warp_import_sender} artwork in Warp.")
        if finished is not None:
            finished(error)
