"""Receive Premiere Pro frames from an inbox in the current user's app data."""

import json
import os
from pathlib import Path
import re

from PIL import Image
from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication

from palette_exchange import artwork_stem


class PremiereInbox:
    def start_premiere_inbox(self, *, directory=None, poll=True):
        if directory is None:
            local = os.environ.get("LOCALAPPDATA")
            if not local:
                return
            directory = Path(local) / "WarpPalette Premiere" / "Inbox"
        self.premiere_inbox = directory
        if poll:
            self.premiere_timer = QTimer(self, interval=800)
            self.premiere_timer.timeout.connect(self.poll_premiere_inbox)
            self.premiere_timer.start()

    def poll_premiere_inbox(self):
        if not hasattr(self, "premiere_inbox"):
            return
        if self.tab_host is None and (
                not self.warp_ready or not self.update_recovery_bridge_ready or self.workspace_busy()
                or self.updater_requested_close or self.closing or self.close_check is not None
                or QApplication.activeModalWidget() is not None):
            return
        try:
            jobs = list(self.premiere_inbox.iterdir())
        except OSError:
            return
        ready = []
        for job in jobs:
            if (not re.fullmatch(r"[0-9a-f]{32}", job.name) or job.is_symlink() or job.is_junction()
                    or not job.is_dir() or (job / "result.json").exists()):
                continue
            marker = job / "request.json"
            try:
                if marker.is_file() and not marker.is_symlink():
                    ready.append((marker.stat().st_mtime_ns, job, marker))
            except OSError:
                continue
        for _, job, marker in sorted(ready):
            lock = QLockFile(str(job / "receive.lock"))
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):
                continue
            if (job / "result.json").exists() or not marker.is_file():
                lock.unlock()
                continue
            self.receive_premiere_frame(job, marker, lock)
            return

    def receive_premiere_frame(self, job, marker, lock):
        path = job / "frame.png"
        pane = None

        def finish(error):
            try:
                result = job / "result.tmp"
                result.write_text(json.dumps({"ok": not error, "message": error or ""}), encoding="utf-8")
                result.replace(job / "result.json")
                path.unlink(missing_ok=True)
                marker.unlink(missing_ok=True)
            except OSError as failure:
                (pane or self).notify(f"Could not acknowledge the Premiere transfer. {failure}")
            finally:
                lock.unlock()
                if self.tab_host is not None:
                    self.tab_host.premiere_receiving = False
            if error and pane is not None:
                self.tab_host.failed_open(pane, error)

        try:
            with marker.open("rb") as stream:
                metadata = json.loads(stream.read(4097))
            if not isinstance(metadata, dict) or not isinstance(metadata.get("name"), str):
                raise ValueError("The Premiere frame request is invalid.")
            if path.is_symlink() or not path.is_file():
                raise ValueError("The Premiere PNG is missing.")
            with Image.open(path) as image:
                width, height = image.size
                if (image.format != "PNG" or max(width, height) > 16384 or width * height > 48_000_000):
                    raise ValueError("The Premiere frame must be a PNG within Warp's canvas limits.")
            stats = path.stat()
            if stats.st_size > width * height * 10 + 65536:
                raise ValueError("The Premiere PNG exceeds Warp's size limit.")
            name = artwork_stem(metadata["name"]) + ".png"
            document = {"kind": "file", "name": name, "entries": [[name, True, 100, stats.st_size]],
                        "focus": True, "selected": 0}
            sources = [(path, stats.st_size, stats.st_mtime_ns)]
            if self.tab_host is None:
                self.start_warp_import(document, sources, "Premiere", finish)
            else:
                self.tab_host.premiere_receiving = True
                pane = self.tab_host.add_document(name=name)
                pane.run_when_workspace_ready(lambda: pane.start_warp_import(document, sources, "Premiere", finish), finish)
        except (OSError, RuntimeError, TypeError, ValueError, Image.DecompressionBombError) as error:
            finish(str(error))
