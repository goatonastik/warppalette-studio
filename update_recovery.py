"""Recover the combined workspace after an in-app update."""

from hashlib import sha256
import json
from os import fsync
from pathlib import Path
import re
import sys
from uuid import uuid4

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtWidgets import QApplication, QMessageBox


class UpdateRecovery:
    def initialize_update_recovery(self, directory):
        executable = str(Path(sys.executable).resolve()).casefold()
        installation = sha256(executable.encode("utf-8")).hexdigest()[:16]
        self.update_recovery_marker = directory / f"update-session-{installation}.json"
        self.update_recovery_startup = self.update_recovery_marker.is_file()
        self.update_recovery_bridge_ready = False
        self.update_recovery_lock = None
        self.update_snapshot_saved = False
        self.keep_recovery_this_update = None

    def keep_project_on_update(self):
        return self.prefs.value("keepProjectOnUpdate", True, type=bool)

    def update_arguments(self):
        self.keep_recovery_this_update = self.keep_project_on_update()
        return ["-ConfirmInApp", "-KeepProject"] if self.keep_recovery_this_update else ["-ConfirmInApp"]

    def confirm_update_in_app(self):
        prompt = self.update_signal.with_name(self.update_signal.name + ".prompt")
        reply = self.update_signal.with_name(self.update_signal.name + ".reply")
        if reply.exists() or not prompt.is_file() or QApplication.activeModalWidget() is not None:
            return
        self.update_timer.stop()
        temporary = reply.with_name(reply.name + ".tmp")
        try:
            message = prompt.read_text(encoding="utf-8")
            owner = self.window()
            dialog = QMessageBox(QMessageBox.Icon.Question, "WarpPalette Studio", message,
                                  QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel, owner)
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
            dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
            response = "OK" if dialog.exec() == QMessageBox.StandardButton.Ok else "Cancel"
            if self.updater.poll() is None:
                temporary.write_text(response, encoding="ascii")
                temporary.replace(reply)
        except (OSError, UnicodeError) as error:
            self.notify(f"Could not answer the update confirmation. {error}")
        finally:
            self.remove_render(temporary)
            self.update_timer.start()

    def begin_update_snapshot(self):
        if self.update_recovery_marker.exists():
            self.recovery_error("An earlier recovery copy is still available. Restart to recover it before updating.")
            return
        archive = self.update_recovery_marker.with_name(f"update-project-{uuid4().hex}.warppalette")
        if not self.save_combined_project(archive, for_update=True):
            self.recovery_error("The current project could not be saved for the update.")

    def recovery_error(self, message):
        self.cancel_pending_update()
        self.notify(message)
        QMessageBox.warning(self, "WarpPalette recovery", message)

    def commit_update_snapshot(self, request):
        archive = request["path"]
        temp = self.update_recovery_marker.with_name(archive.stem + ".tmp")
        try:
            if self.updater.poll() is not None or not self.update_signal.is_file():
                raise ValueError("The update was canceled before the recovery copy was ready.")
            if self.pending or self.palette_to_warp or self.capture_edit() != request["palette_state"]:
                raise ValueError("The workspace changed while its recovery copy was being saved. Try updating again.")
            metadata = {
                "archive": archive.name,
                "project": str(self.project_path) if self.project_path else None,
                "palette_changed": request["palette_changed"],
                "warp_changed": self.project_path is not None and request["revision"] != self.project_warp_revision,
                "warp_unsaved": request.get("warp_unsaved", True),
                "output_dir": str(request["profile"]["settings"].get("output_dir", "")),
                "act_dir": str(request["profile"]["settings"].get("act_dir", "")),
            }
            with temp.open("x", encoding="utf-8") as stream:
                json.dump(metadata, stream)
                stream.flush()
                fsync(stream.fileno())
            temp.replace(self.update_recovery_marker)
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
            self.remove_render(temp)
            self.remove_render(archive)
            self.end_combined_project(request)
            self.recovery_error(str(error))
            return
        self.end_combined_project(request)
        self.update_snapshot_saved = True
        self.close_confirmed = True
        self.close()

    def restore_update_snapshot(self):
        if not (self.update_recovery_startup and self.warp_ready and self.update_recovery_bridge_ready):
            return
        self.update_recovery_startup = False
        lock = QLockFile(str(self.update_recovery_marker) + ".lock")
        if not lock.tryLock(0):
            self.editors.setEnabled(True)
            self.menuBar().setEnabled(True)
            self.notify("Another app window is opening the update recovery copy.")
            return
        self.update_recovery_lock = lock
        if not self.update_recovery_marker.is_file():
            self.release_update_restore()
            self.editors.setEnabled(True)
            self.menuBar().setEnabled(True)
            return
        try:
            metadata = json.loads(self.update_recovery_marker.read_text(encoding="utf-8"))
            filename = metadata["archive"]
            project = metadata["project"]
            if not isinstance(filename, str) or not re.fullmatch(r"update-project-[0-9a-f]{32}\.warppalette", filename):
                raise ValueError("The recovery file name is invalid.")
            if project is not None:
                project = Path(project)
                if not project.is_absolute() or project.suffix.lower() != ".warppalette":
                    raise ValueError("The recovery project path is invalid.")
            metadata["project"] = project
            archive = self.update_recovery_marker.with_name(filename)
            if not self.open_combined_project(archive, confirm=False, recovery=metadata):
                raise ValueError("The editor could not start opening the recovery copy.")
        except (OSError, TypeError, ValueError, KeyError) as error:
            self.failed_update_restore(str(error))

    def failed_update_restore(self, error):
        self.update_recovery_startup = False
        self.editors.setEnabled(True)
        self.menuBar().setEnabled(True)
        if self.update_recovery_lock is not None:
            try:
                failed = self.update_recovery_marker.with_suffix(f".{uuid4().hex}.failed.json")
                self.update_recovery_marker.rename(failed)
            except OSError:
                pass
            self.release_update_restore()
        self.recovery_error(f"Could not restore the update recovery copy. {error}\n"
                            f"Recovery files are in {self.update_recovery_marker.parent}.")

    def wait_for_update_restore(self):
        if self.update_recovery_startup:
            self.failed_update_restore("The Warp editor did not start in time.")

    def release_update_restore(self):
        if self.update_recovery_lock is not None:
            self.update_recovery_lock.unlock()
            self.update_recovery_lock = None

    def finish_update_restore(self, archive):
        try:
            self.update_recovery_marker.unlink()
        except OSError as error:
            self.notify(f"Project restored. Could not clear its recovery marker. {error}")
            return
        finally:
            self.release_update_restore()
        self.remove_render(archive)
        self.notify("Restored the project from before the update.")
