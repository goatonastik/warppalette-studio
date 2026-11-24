"""Save and restore the two editors as one workspace."""

from base64 import b64encode
from dataclasses import replace
import json
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, mkdtemp
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from celstudio.session import EditHistory, read_document
from celstudio.settings import SCOPES
from celstudio.workers import Task
from project_file import SUFFIX, WARP_LIMIT, extract_project, save_project, validate_references


class CombinedProjectTools:
    def setup_project_menu(self):
        self.project_path = self.project_request = self.project_palette_state = self.project_warp_revision = None
        self.recovered_unsaved_palette = False
        self.workspace_menu = menu = self.menuBar().addMenu("&Workspace")
        if self.tab_host is None:
            menu.addAction("Open WarpPalette Project…", self.choose_combined_open)
        else:
            self.tab_host.setup_tab_menu(menu)
        self.recent_project_menu = menu.addMenu("Recent Projects")
        self.recent_project_menu.setToolTipsVisible(True)
        self.recent_project_menu.aboutToShow.connect(self.fill_recent_project_menu)
        save = menu.addAction("Save WarpPalette Project", lambda: self.choose_combined_save(False))
        save_as = menu.addAction("Save WarpPalette Project As…", lambda: self.choose_combined_save(True))
        menu.addSeparator()
        menu.addAction("Check for Updates…", self.check_for_updates)
        return {"save": save, "saveAs": save_as}

    def recent_projects(self):
        return [Path(name) for name in self.prefs.value("recentProjects", [], type=list)
                if isinstance(name, str) and name and Path(name).is_absolute()
                and Path(name).suffix.lower() == SUFFIX][:10]

    def remember_project(self, path):
        recent = [path, *(other for other in self.recent_projects() if other != path)]
        self.prefs.setValue("recentProjects", [str(project) for project in recent[:10]])

    def fill_recent_project_menu(self):
        menu = self.recent_project_menu
        menu.clear()
        recent = self.recent_projects()
        if not recent:
            menu.addAction("No recent projects").setEnabled(False)
            return
        counts = {}
        for path in recent:
            counts[path.name.casefold()] = counts.get(path.name.casefold(), 0) + 1
        for path in recent:
            caption = path.name if counts[path.name.casefold()] == 1 else f"{path.name}  ·  {path.parent}"
            action = menu.addAction(caption.replace("&", "&&"))
            action.triggered.connect(lambda checked=False, project=path:
                self.open_combined_project(project) if self.tab_host is None else self.tab_host.open_project(project))
            action.setToolTip(str(path))
        menu.addSeparator()
        menu.addAction("Clear list", lambda: self.prefs.remove("recentProjects"))

    def choose_combined_open(self):
        if not self.can_use_combined_project():
            return
        selected, _ = QFileDialog.getOpenFileName(self, "Open WarpPalette project", self.dialog_start("open"),
                                                  "WarpPalette projects (*.warppalette)")
        if selected:
            self.open_combined_project(Path(selected))

    def choose_combined_save(self, new):
        if not self.can_use_combined_project():
            return
        target = self.project_path
        if target is None or new:
            dialog = QFileDialog(self, "Save WarpPalette project")
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setNameFilter("WarpPalette projects (*.warppalette)")
            dialog.setDefaultSuffix(SUFFIX[1:])
            directory = self.dialog_start("save")
            if directory:
                dialog.setDirectory(directory)
            if target:
                dialog.selectFile(target.name if directory else str(target))
            if not dialog.exec():
                return
            target = Path(dialog.selectedFiles()[0])
            if target.suffix.lower() != SUFFIX:
                QMessageBox.warning(self, "Save WarpPalette project", "Use the .warppalette file extension.")
                return
        self.save_combined_project(target)

    def can_use_combined_project(self):
        if (not self.warp_ready or self.project_request or self.pending or self.palette_to_warp
                or self.import_task or self.batch_task or self.closing):
            self.notify("Wait for the editors to finish the current task.")
            return False
        return True

    def begin_combined_project(self, mode, path):
        if not self.can_use_combined_project():
            return None
        try:
            path = path.resolve()
        except (OSError, RuntimeError, ValueError) as error:
            self.notify(str(error))
            return None
        request = {"mode": mode, "path": path, "id": uuid4().hex, "phase": "starting"}
        self.project_request = request
        self.editors.setEnabled(False)
        self.menuBar().setEnabled(False)
        self.notify("Saving WarpPalette project…" if mode == "save" else "Opening WarpPalette project…")
        return request

    def end_combined_project(self, request, error=None):
        if self.project_request is not request:
            return
        self.project_request = None
        if request["mode"] == "open":
            self.tab_open_path = None
        download = request.get("download")
        temporary = request.get("temporary")
        if download and not download.isFinished():
            if temporary:
                download.isFinishedChanged.connect(temporary.cleanup)
            download.cancel()
        elif temporary:
            temporary.cleanup()
        elif "directory" in request and not request.get("adopted"):
            rmtree(request["directory"], ignore_errors=True)
        self.editors.setEnabled(True)
        self.menuBar().setEnabled(True)
        if error:
            if request.get("for_update"):
                self.remove_render(request["path"])
                self.recovery_error(error)
                return
            if request.get("recovery") is not None:
                self.failed_update_restore(error)
                return
            self.notify(error)
            QMessageBox.warning(self, "WarpPalette project", error)
            if self.tab_host and request["mode"] == "open":
                self.tab_host.failed_open(self, error)

    def combined_browser_timeout(self, request):
        ticket = request["browser_ticket"] = object()

        def expire():
            if (self.project_request is request and request["phase"] == "browser" and
                    request["browser_ticket"] is ticket):
                remaining = request.get("download_progress", 0) + 120 - monotonic()
                if request.get("download") and remaining > 0:
                    QTimer.singleShot(max(1, int(remaining * 1000)), expire)
                    return
                if request["mode"] == "open":
                    self.warp_page.runJavaScript("window.warpPaletteCancelDocument?.()")
                self.end_combined_project(request, "The Warp editor did not finish the project operation.")
        QTimer.singleShot(120_000, expire)

    def start_project_worker(self, request, callback, done):
        request["phase"] = "worker"
        task = Task(callback)
        request["worker"] = task
        def finished(result):
            if self.project_request is request:
                try:
                    done(result)
                except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
                    self.end_combined_project(request, str(error))

        task.signals.done.connect(finished)
        task.signals.error.connect(lambda error: self.end_combined_project(request, error))
        self.pool.start(task)

    def save_combined_project(self, path, *, for_update=False):
        if self.tab_host is not None and not for_update:
            try:
                existing = self.tab_host.document_at_path(path.resolve())
            except (OSError, RuntimeError, ValueError) as error:
                self.notify(str(error))
                return False
            if existing is not None and existing is not self:
                self.notify("This project is already open in another tab.")
                return False
        request = self.begin_combined_project("save", path)
        if request is None:
            return False
        request["for_update"] = for_update
        try:
            if for_update:
                path.parent.mkdir(parents=True, exist_ok=True)
                self.notify("Saving a recovery copy before updating…")
            request["profile"] = self.profile()
            request["palette_state"] = self.capture_edit()
            if for_update:
                request["palette_changed"] = (request["palette_state"] != self.project_palette_state
                                              if self.project_path else bool(self.items))
            request["active"] = self.active_path
            request["tab"] = self.editors.currentIndex()
            request["applied"] = {path: set(revisions) for path, revisions in self.applied_paths.items()}
            request["temporary"] = TemporaryDirectory(prefix="warppalette-save-", ignore_cleanup_errors=True)
            request["directory"] = Path(request["temporary"].name)
            request["phase"] = "browser"
            self.combined_browser_timeout(request)
            self.warp_page.runJavaScript(f'window.warpPaletteWriteProject?.("{request["id"]}")',
                lambda result: self.warp_project_serialized(request, result))
        except (OSError, ValueError) as error:
            self.end_combined_project(request, str(error))
        return True

    def warp_project_serialized(self, request, result):
        if self.project_request is not request:
            return
        try:
            if not result:
                raise ValueError("The Warp editor could not serialize the document.")
            metadata = json.loads(result)
            if "error" in metadata:
                raise ValueError(metadata["error"])
            request["revision"] = metadata["revision"]
            request["warp_unsaved"] = metadata.get("dirty", True)
        except (TypeError, ValueError, KeyError) as error:
            self.end_combined_project(request, str(error) or "Warp could not save its document.")
            return
        self.write_combined_archive(request)

    def receive_project_download(self, download):
        name = download.suggestedFileName()
        if not (name.startswith("warppalette-") and name.endswith(".warp") and len(name) == 49):
            return False
        request = self.project_request
        if not request or request["mode"] != "save" or name != f'warppalette-{request["id"]}.warp':
            download.cancel()
            return True
        if "download" in request:
            download.cancel()
            return True
        request["download"] = download
        request["download_progress"] = monotonic()
        download.receivedBytesChanged.connect(lambda: request.update(download_progress=monotonic()))
        download.setDownloadDirectory(str(request["directory"]))
        download.setDownloadFileName("warp.warp")
        download.isFinishedChanged.connect(lambda: self.project_download_finished(request, download))
        download.accept()
        return True

    def project_download_finished(self, request, download):
        if self.project_request is not request or not download.isFinished():
            return
        if download.state() != QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
            self.end_combined_project(request, "Warp could not transfer its document.")
            return
        request["warp"] = request["directory"] / "warp.warp"
        self.write_combined_archive(request)

    def write_combined_archive(self, request):
        if request["phase"] != "browser" or "warp" not in request or "revision" not in request:
            return
        state = request["palette_state"]

        def work(event, notify):
            save_project(request["path"], request["directory"], request["warp"],
                         tuple(row.item for row in state.rows), request["profile"], state.alpha_fixes,
                         dict(state.layer_stacks), state.hidden_bases, request["active"], request["applied"],
                         request["tab"], state.generation_scope)

        def done(_):
            if request.get("for_update"):
                request["phase"] = "browser"
                self.combined_browser_timeout(request)

                def verified(revision):
                    if self.project_request is not request:
                        return
                    if revision != request["revision"]:
                        self.end_combined_project(request, "Warp changed during the recovery save. Try updating again.")
                        return
                    self.commit_update_snapshot(request)

                self.warp_page.runJavaScript("window.warpPaletteRevision?.()", verified)
                return
            self.project_path = request["path"]
            self.remember_project(self.project_path)
            self.remember_dialog_folder("save", self.project_path.parent)
            self.recovered_unsaved_palette = False
            self.project_palette_state = state
            self.project_warp_revision = request["revision"]
            self.saved_layer_stacks = dict(state.layer_stacks)
            self.saved_hidden_bases = state.hidden_bases
            self.warp_page.runJavaScript(f"window.warpPaletteMarkSaved?.({self.project_warp_revision})")
            self.update_project_title()
            self.notify(f"Saved {self.project_path.name}")
            self.end_combined_project(request)

        self.start_project_worker(request, work, done)

    def combined_palette_dirty(self):
        if self.project_path is None:
            return bool(self.items)
        try:
            return self.capture_edit() != self.project_palette_state
        except ValueError:
            return True

    def open_combined_project(self, path, *, confirm=True, recovery=None):
        request = self.begin_combined_project("open", path)
        if request is None:
            return False
        request["recovery"] = recovery
        request["phase"] = "browser"
        self.combined_browser_timeout(request)

        def confirmed(result):
            if self.project_request is not request:
                return
            try:
                revision, dirty = json.loads(result)
            except (TypeError, ValueError):
                revision, dirty = None, True
            if confirm and (dirty or self.combined_palette_dirty() or
                            (self.project_path and revision != self.project_warp_revision)):
                request["phase"] = "confirming"
                choice = QMessageBox.question(self, "Open WarpPalette project",
                    "Open the project and discard the current unsaved edits?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
                if choice != QMessageBox.StandardButton.Yes:
                    self.end_combined_project(request)
                    return
            if self.project_request is request:
                self.read_combined_archive(request)

        self.warp_page.runJavaScript(
            "JSON.stringify([window.warpPaletteRevision?.(), window.warpStudioHasUnsavedChanges?.()])", confirmed)
        return True

    def read_combined_archive(self, request):
        path = request["path"]
        try:
            assets = self.render_directory.parent / "project-media"
            assets.mkdir(parents=True, exist_ok=True)
            request["directory"] = directory = Path(mkdtemp(prefix="project-", dir=assets))
        except OSError as error:
            self.end_combined_project(request, str(error))
            return

        def work(event, notify):
            manifest, media = extract_project(path, directory)
            palette = directory / "palette.json"
            validate_references(read_document(palette), manifest, media)
            items, profile, stacks, hidden, alpha = self.read_list_contents(palette)
            rows = [self.inspect_image(item, notify) for item in items]
            for row in rows:
                if row.status != "Ready":
                    raise ValueError(f"The archived image {row.item.path.name} could not be opened.")
            for base, layers in stacks.items():
                shape = self.original_frames.load(base).rgba.shape
                if any(self.original_frames.load(layer.path).rgba.shape != shape for layer in layers):
                    raise ValueError("An archived Palette layer does not match its base image dimensions.")
            return manifest, rows, profile, stacks, hidden, alpha

        def done(result):
            try:
                if not self.warp_ready:
                    raise ValueError("The Warp editor is unavailable.")
                manifest, rows, profile, stacks, hidden, alpha = result
                if request["recovery"] is None:
                    raw_settings = profile["settings"]
                    profile = {**profile, "settings": {**raw_settings, "output_dir": "", "act_dir": ""}}
                else:
                    saved_dirs = {key: request["recovery"].get(key, "") for key in ("output_dir", "act_dir")}
                    profile = {**profile, "settings": {**profile["settings"], **saved_dirs}}
                settings, fixed, locked = self.prepare_profile(profile)
                if request["recovery"] is None:
                    settings = replace(settings, output_dir=str(path.parent / "CelFlat"))
                request["palette"] = (rows, (settings, fixed, locked), stacks, hidden, alpha)
                request["manifest"] = manifest
                request["warp"] = directory / "warp.warp"
                request["size"] = request["warp"].stat().st_size
                request["phase"] = "browser"
                self.combined_browser_timeout(request)
                self.warp_page.runJavaScript(
                    f'Boolean(window.warpPaletteTransfer && window.warpPaletteReadProject?.("{request["id"]}", {request["size"]}))',
                    lambda started: self.end_combined_project(request, "The Warp project bridge is unavailable.")
                    if started is not True else None)
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.end_combined_project(request, str(error))

        self.start_project_worker(request, work, done)

    def project_chunk(self, token, offset):
        request = self.project_request
        chunk_size = 256 * 1024
        if (not request or request["mode"] != "open" or request["id"] != token or
                request["phase"] != "browser" or not 0 <= offset < request["size"] <= WARP_LIMIT or offset % chunk_size):
            return ""
        try:
            with request["warp"].open("rb") as stream:
                stream.seek(offset)
                return b64encode(stream.read(chunk_size)).decode("ascii")
        except OSError:
            return ""

    def combined_warp_loaded(self, token, error, revision):
        request = self.project_request
        if not request or request["mode"] != "open" or request["id"] != token or request["phase"] != "browser":
            return
        if error or type(revision) is not int or revision < 0:
            self.end_combined_project(request, error or "Could not open the Warp document.")
            return
        manifest = request["manifest"]
        rows, profile, stacks, hidden, alpha = request["palette"]
        directory = request["directory"]
        recovery = request["recovery"]
        request["adopted"] = True
        self.restoring_history = True
        try:
            self.apply_prepared_profile(profile)
            if manifest.get("generation_scope") in SCOPES[:2]:
                self.generation_scope = manifest["generation_scope"]
            self.alpha_fixes = alpha
            self.set_layer_stacks(stacks, hidden)
            self.saved_layer_stacks = dict(stacks)
            self.saved_hidden_bases = hidden
            saved_active = manifest.get("active")
            active = directory / saved_active if saved_active else None
            self.replace_image_rows(rows, active)
            self.applied_paths = {directory / base: {directory / layer for layer in layers}
                                  for base, layers in manifest["applied"].items()}
            self.project_path = request["path"] if recovery is None else recovery["project"]
            self.recovered_unsaved_palette = bool(recovery and recovery.get("palette_changed") and not self.project_path)
            self.project_warp_revision = None if recovery and recovery.get("warp_changed") else revision
            state = self.capture_edit()
            self.project_palette_state = None if recovery and recovery.get("palette_changed") else state
            self.history = EditHistory(state)
            self.editors.setCurrentIndex(manifest["tab"])
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
            self.project_path = self.project_palette_state = self.project_warp_revision = None
            self.update_project_title()
            self.end_combined_project(request, str(error))
            return
        finally:
            self.restoring_history = False
        self.refresh_actions()
        self.update_project_title()
        if recovery is not None:
            def restored(confirmed):
                if self.project_request is not request:
                    return
                if confirmed is not True:
                    self.end_combined_project(request, "Could not restore Warp's unsaved-edit state.")
                    return
                self.end_combined_project(request)
                self.finish_update_restore(request["path"])

            if recovery.get("warp_unsaved"):
                self.combined_browser_timeout(request)
                self.warp_page.runJavaScript("window.warpPaletteMarkDirty?.()", restored)
            else:
                restored(True)
        else:
            self.remember_project(self.project_path)
            self.remember_dialog_folder("open", self.project_path.parent)
            self.end_combined_project(request)
            self.notify(f"Opened {self.project_path.name}")
