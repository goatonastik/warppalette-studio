"""One-window Warp and Palette prototype."""

from base64 import b64decode
from binascii import Error as Base64Error
from dataclasses import replace
import json
from pathlib import Path
from struct import error as StructError
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4
from zlib import error as ZlibError

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(ROOT / "sources" / "palette"))

from PIL import Image
from PIL.PngImagePlugin import PngInfo
from PySide6.QtCore import (QEvent, QFile, QIODevice, QMimeDatabase, QObject, Property, QSettings, QSignalBlocker,
                            QStandardPaths, Qt, QThreadPool, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile, QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (QApplication, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog,
                               QLabel, QMessageBox, QPushButton, QTabWidget)

from celstudio.batch import Input, export_dir, save_png
from celstudio.gui import Studio
from celstudio.session import Layer
from export_locations import EXPORT_EXTENSIONS, ExportLocationDialog, ExportLocations, export_filename
from keybindings import Keybindings
from depth_control import estimate_depth
from palette_dock import PaletteDock
from palette_exchange import CANVAS_TAG, PaletteExchange, artwork_stem
from premiere_inbox import PremiereInbox
from update_recovery import UpdateRecovery
from project_workspace import CombinedProjectTools
from project_file import WARP_LIMIT
from workspace_tabs import WorkspaceTabs

APP_NAME = "WarpPalette Studio"
VERSION = "0.3.12"
TRANSFER_FOCUS = {"always": "Always", "never": "Never", "layer": "Layer only", "file": "File only"}


class WarpPage(QWebEnginePage):
    def __init__(self, profile, editor_url, parent, owner):
        super().__init__(profile, parent)
        self.editor_url = editor_url
        self.owner = owner

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return is_main_frame and url == self.editor_url

    def chooseFiles(self, mode, old_files, accepted_types):
        owner = self.owner
        start = owner.dialog_start("open")
        if mode == self.FileSelectionMode.FileSelectUploadFolder:
            folder = QFileDialog.getExistingDirectory(owner, "Choose folder", start)
            if folder:
                owner.remember_dialog_folder("open", Path(folder))
            return [folder] if folder else []
        if mode not in (self.FileSelectionMode.FileSelectOpen, self.FileSelectionMode.FileSelectOpenMultiple):
            return super().chooseFiles(mode, old_files, accepted_types)
        database = QMimeDatabase()
        patterns = []
        for kind in accepted_types:
            if kind == "image/*":
                patterns.extend(f"*.{ext}" for ext in ("png", "jpg", "jpeg", "webp", "gif", "bmp", "svg", "avif"))
            elif kind.startswith("."):
                patterns.append("*" + kind)
            else:
                patterns.extend(f"*.{ext}" for ext in database.mimeTypeForName(kind).suffixes())
        file_filter = "All files (*)"
        if patterns:
            file_filter = f"Supported files ({' '.join(dict.fromkeys(patterns))});;{file_filter}"
        if mode == self.FileSelectionMode.FileSelectOpenMultiple:
            paths, _ = QFileDialog.getOpenFileNames(owner, "Open Warp files", start, file_filter)
        else:
            path, _ = QFileDialog.getOpenFileName(owner, "Open Warp file", start, file_filter)
            paths = [path] if path else []
        if paths:
            owner.remember_dialog_folder("open", Path(paths[0]).parent)
            accepted = set(accepted_types)
            if owner.tab_host and mode == self.FileSelectionMode.FileSelectOpen and (
                    "image/*" in accepted or ".warp" in accepted or ".psd" in accepted):
                QTimer.singleShot(0, owner, lambda: owner.tab_host.open_warp_file(Path(paths[0])))
                return []
        return paths


class WarpBridge(QObject):
    dropAsLayersChanged = Signal(bool)
    depthReady = Signal(str, str, str)

    @Slot(str, str)
    def estimateDepth(self, token, encoded):
        if len(encoded) > 4_000_000:
            self.depthReady.emit(token, "", "Depth input is too large.")
            return

        def run():
            try:
                result, error = estimate_depth(encoded), ""
            except Exception as exc:
                result, error = "", str(exc)
            try:
                self.depthReady.emit(token, result, error)
            except RuntimeError:
                pass  # The tab was closed during inference.

        QThreadPool.globalInstance().start(run)

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    @Slot()
    def workspaceReady(self):
        self.window.update_recovery_bridge_ready = True
        self.window.restore_update_snapshot()
        self.window.start_tab_initial_action()

    @Property(bool, notify=dropAsLayersChanged)
    def dropAsLayers(self):
        return self.window.prefs.value("warpDropAsLayers", True, type=bool)

    @Slot(str, str, int, result=bool)
    def stageDroppedFile(self, url, name, size):
        window = self.window
        host = window.tab_host
        if (host is None or host.transitioning() or QUrl(url).scheme() != "blob"
                or Path(name).name != name or len(name) > 255 or not 0 < size <= WARP_LIMIT
                or Path(name).suffix.lower() not in (host.image_suffixes | {".warp", ".json"})):
            return False
        window.web_drops[url] = (name, size)
        QTimer.singleShot(60_000, window, lambda: window.web_drops.pop(url, None))
        return True

    @Slot(str, str, bool, result=bool)
    def receive(self, token, encoded, final):
        return self.window.receive_render(token, encoded, final)

    @Slot(str, str)
    def sendArtwork(self, kind, name):
        if kind in ("layer", "file"):
            self.window.apply_warp(kind=kind, name=name)

    @Slot(str, str, result=bool)
    def beginFile(self, token, manifest):
        return self.window.begin_file_transfer(token, manifest)

    @Slot(str)
    def projectShortcut(self, command):
        if command in ("save", "saveAs") and self.window.editors.currentIndex() == 0:
            self.window.keys.trigger(command)

    @Slot(str, int, int, result=str)
    def paletteChunk(self, token, index, offset):
        return self.window.palette_chunk(token, index, offset)

    @Slot(str, result=bool)
    def approvePaletteTransfer(self, token):
        return self.window.approve_palette_transfer(token)

    @Slot(str, str)
    def paletteReceived(self, token, error):
        self.window.finish_palette_transfer(token, error)

    @Slot(str, int, result=str)
    def projectChunk(self, token, offset):
        return self.window.project_chunk(token, offset)

    @Slot(str, str, int)
    def projectLoaded(self, token, error, revision):
        self.window.combined_warp_loaded(token, error, revision)

    @Slot(result=str)
    def exportLocations(self):
        return json.dumps({**self.window.export_locations(), "enabled": not self.window.smoke})

    @Slot(str, result=str)
    def browseExportFolder(self, current):
        return self.window.browse_export_folder(current)

    @Slot(str, result=str)
    def toggleExportFavorite(self, current):
        try:
            self.window.toggle_export_favorite(current)
        except (OSError, RuntimeError, ValueError) as error:
            return str(error)
        return ""

    @Slot(str, str, str, str, str, result=str)
    def stageExport(self, url, folder, suggested, custom_name, append):
        try:
            if QUrl(url).scheme() != "blob":
                raise ValueError("Choose a valid export file name.")
            filename = export_filename(suggested, custom_name, append)
            path = self.window.export_target(folder, filename, overwrite=True)
        except (OSError, RuntimeError, ValueError) as error:
            return json.dumps({"error": str(error)})
        if path is None:
            return json.dumps({"canceled": True})
        self.window.staged_export = (url, path)
        return json.dumps({"filename": filename})


class WarpPalette(CombinedProjectTools, PaletteExchange, PremiereInbox, UpdateRecovery, ExportLocations, Studio):
    update_product = "Combined"

    def __init__(self, preferences, render_directory, *, smoke=False, tab_host=None, start_session=True):
        self.status_message = ""
        self.smoke = smoke
        self.staged_export = None
        self.web_drops = {}
        self.tab_host = tab_host
        self.tab_open_path = None
        self.tab_initial_action = None
        self.initialize_update_recovery(render_directory.parent)
        self.update_recovery_startup &= start_session
        super().__init__(preferences, use_startup_list=start_session and not smoke and not self.update_recovery_startup)
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.render_directory = render_directory
        self.applied_paths = {}
        self.pending = None
        self.palette_to_warp = None
        self.warp_ready = False
        self.close_confirmed = False
        self.close_check = None
        self.render_timer = QTimer(self, interval=250)
        self.render_timer.timeout.connect(self.check_render)
        self.palette_transfer_timer = QTimer(self, singleShot=True)
        self.palette_transfer_timer.timeout.connect(self.palette_transfer_timeout)

        palette = self.takeCentralWidget()
        self.editors = QTabWidget()
        self.setCentralWidget(self.editors)
        self.warp = QWebEngineView()
        self.editors.addTab(self.warp, "Warp")
        self.editors.addTab(palette, "Palette")

        self.profile_warp = tab_host.profile if tab_host else QWebEngineProfile("WarpPalette", self)
        if tab_host is None:
            self.profile_warp.setPersistentStoragePath(str(render_directory.parent / "web"))
            self.profile_warp.setCachePath(str(render_directory.parent / "web-cache"))
        editor_url = QUrl.fromLocalFile(str(ROOT / "sources" / "warp" / "index.html"))
        self.warp_page = WarpPage(self.profile_warp, editor_url, self.warp, self)
        self.warp.setPage(self.warp_page)
        self.channel = QWebChannel(self.warp_page)
        self.bridge = WarpBridge(self)
        self.channel.registerObject("warpTransfer", self.bridge)
        self.warp_page.setWebChannel(self.channel)
        script = QWebEngineScript()
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        webchannel_source = QFile(":/qtwebchannel/qwebchannel.js")
        if not webchannel_source.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError("Qt WebChannel JavaScript could not be loaded.")
        bridge_script = QWebEngineScript()
        bridge_script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        bridge_script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        bridge_script.setSourceCode(bytes(webchannel_source.readAll()).decode("utf-8") +
            "\nnew QWebChannel(qt.webChannelTransport, channel => { window.warpPaletteTransfer = channel.objects.warpTransfer;"
            " window.warpPaletteTransfer.workspaceReady(); });")
        self.warp_page.scripts().insert(bridge_script)
        self.profile_warp.downloadRequested.connect(self.download_requested)
        self.warp_page.loadingChanged.connect(self.warp_loaded)
        self.warp.renderProcessTerminated.connect(self.warp_terminated)

        self.palette_menus = [action for action in self.menuBar().actions() if action.menu()]
        for action in self.palette_menus:
            for item in action.menu().actions():
                item.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                palette.addAction(item)
                if item.text() == "Check for Updates…":
                    item.setVisible(False)
        workspace_actions = self.setup_project_menu()
        self.keys = Keybindings(self, palette, {
            **workspace_actions, "undo": self.undo_action, "redo": self.redo_action,
            "preview": self.preview_selected_action, "process": self.process_selected_action,
            "processAll": self.process_all_action,
        })
        script.setSourceCode("window.warpPaletteHost = true; window.warpPaletteTabbed = "
                             + json.dumps(tab_host is not None) + "; window.warpPaletteKeys = " + self.keys.warp_json() + ";")
        self.warp_page.scripts().insert(script)
        options = self.menuBar().addMenu("&Options")
        options.addAction("Keybindings…", self.keys.edit)
        options.addAction("Warp Cursor Options…", self.show_warp_cursor_options)
        options.addAction("Transfer Focus…", self.choose_transfer_focus)
        options.addAction("Reset Palette layout", self.palette_dock.reset)
        self.keep_update_project = options.addAction("Keep current project when updating")
        self.keep_update_project.setCheckable(True)
        self.keep_update_project.setChecked(self.keep_project_on_update())
        self.keep_update_project.toggled.connect(lambda enabled: self.prefs.setValue("keepProjectOnUpdate", enabled))
        self.open_export_folder = options.addAction("Open folder after export")
        self.open_export_folder.setCheckable(True)
        self.open_export_folder.setChecked(self.prefs.value("openExportFolder", True, type=bool))
        self.open_export_folder.toggled.connect(lambda enabled: self.prefs.setValue("openExportFolder", enabled))
        self.warp_drop_as_layers = options.addAction("Warp Canvas Drops Add as Layers")
        self.warp_drop_as_layers.setCheckable(True)
        self.warp_drop_as_layers.setChecked(self.bridge.dropAsLayers)
        self.warp_drop_as_layers.toggled.connect(self.set_warp_drop_as_layers)
        self.drop_as_layers = options.addAction("Palette Preview Drops Add as Layers")
        self.drop_as_layers.setCheckable(True)
        self.drop_as_layers.setChecked(self.prefs.value("dropAsLayers", False, type=bool))
        self.drop_as_layers.toggled.connect(self.set_drop_as_layers)
        self.apply_action = self.menuBar().addAction("Apply Warp to Selected Frame")
        self.apply_action.setEnabled(False)
        self.apply_action.triggered.connect(lambda: self.apply_warp())
        self.editors.currentChanged.connect(self.update_editor_menu)
        self.update_editor_menu(0)
        if self.update_recovery_startup:
            self.editors.setEnabled(False)
            self.menuBar().setEnabled(False)
            QTimer.singleShot(20_000, self, self.wait_for_update_restore)
        self.warp.load(editor_url)
        if not smoke:
            self.start_premiere_inbox(poll=tab_host is None)

    def build_toolbar_actions(self, bar):
        brand = bar.takeAt(0).widget()
        bar.takeAt(0)
        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        grid.addWidget(brand, 0, 0, Qt.AlignmentFlag.AlignLeft)
        preset = QHBoxLayout()
        preset.addWidget(QLabel("Preset"))
        preset.addWidget(self.factory)
        grid.addLayout(preset, 0, 1, Qt.AlignmentFlag.AlignCenter)
        actions = QHBoxLayout()
        self.palette_toolbar_buttons = []
        for name, callback in (
            ("Send layer to Warp", lambda: self.send_to_warp("layer")),
            ("Send file to Warp", lambda: self.send_to_warp("file")),
            ("Export layer", lambda: self.choose_palette_export(True)),
            ("Export image", lambda: self.choose_palette_export(False)),
        ):
            button = QPushButton(name)
            button.clicked.connect(callback)
            actions.addWidget(button)
            self.palette_toolbar_buttons.append(button)
        grid.addLayout(actions, 0, 2, Qt.AlignmentFlag.AlignRight)
        bar.addLayout(grid, 1)

    def build_workspace(self, left, preview, right):
        self.keyframe_heading.hide()
        self.palette_heading.hide()
        suffix = self.controls["suffix"]
        suffix.parentWidget().layout().setRowVisible(suffix, False)
        self.settings_scroll.setParent(None)
        preview.removeTab(preview.indexOf(self.layer_panel))
        self.palette_dock = PaletteDock(self.prefs, preview, {
            "images": ("Keyframes", left), "settings": ("Processing settings", self.settings_scroll),
            "colors": ("Palette colors", right), "layers": ("Layers", self.layer_panel),
        })
        return self.palette_dock

    def show_layer_panel(self):
        self.layer_list.setFocus()

    def refresh_actions(self):
        super().refresh_actions()
        enabled = bool(self.active_path and not (self.import_task or self.batch_task or self.closing))
        for button in self.palette_toolbar_buttons:
            button.setEnabled(enabled)

    def batch_target(self, settings):
        return lambda item: export_dir(item, settings) / f"{artwork_stem(item.path.name)}.png"

    def show_export_folder(self, folder):
        if self.prefs.value("openExportFolder", True, type=bool):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def batch_done(self, result):
        super().batch_done(result)
        if result[0] and result[3]:
            self.remember_export_folder(result[3])
            self.show_export_folder(result[3])

    def choose_palette_export(self, layer):
        if self.active_path is None or self.batch_task or self.import_task:
            self.notify("Select a Palette image and wait for the current task to finish.")
            return
        source = self.active_path
        name = source.name
        row = self.layer_list.currentRow() - 1
        overlays = self.layer_stacks.get(source, ())
        if layer and 0 <= row < len(overlays):
            source = overlays[row].path
            name = overlays[row].name or source.name
        title = "Export Palette layer" if layer else "Export Palette image"
        filename = artwork_stem(name) + ".png"
        if self.smoke:
            destination, _ = QFileDialog.getSaveFileName(self, title, self.dialog_start("save", filename), "PNG image (*.png)")
        else:
            dialog = ExportLocationDialog(self, title, filename)
            destination = dialog.target if dialog.exec() else None
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != ".png":
            path = path.with_name(path.name + ".png")
        if not layer:
            self.run_batch(True, path)
            return
        try:
            frame = self.original_frames.load(source)
            output = save_png(path, frame.rgba, frame.metadata, protected={source.resolve()})
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.notify(str(error))
            return
        self.last_folder = output.parent
        self.remember_export_folder(output.parent)
        self.notify(f"Exported {output.name}.")
        self.show_export_folder(output.parent)

    def update_editor_menu(self, index):
        for action in self.palette_menus:
            action.setVisible(index == 1)
        self.apply_action.setVisible(index == 0)

    def show_warp_cursor_options(self):
        self.editors.setCurrentIndex(0)
        self.warp_page.runJavaScript("window.warpStudioCursorOptions?.()")

    def transfer_focus(self):
        mode = self.prefs.value("transferFocus", "always")
        return mode if mode in TRANSFER_FOCUS else "always"

    def choose_transfer_focus(self):
        modes = list(TRANSFER_FOCUS)
        mode, confirmed = QInputDialog.getItem(
            self, "Transfer Focus", "Focus new layer or file when sent between Warp and Palette",
            list(TRANSFER_FOCUS.values()), modes.index(self.transfer_focus()), False)
        if confirmed:
            self.prefs.setValue("transferFocus", modes[list(TRANSFER_FOCUS.values()).index(mode)])

    def set_drop_as_layers(self, enabled):
        self.prefs.setValue("dropAsLayers", enabled)

    def set_warp_drop_as_layers(self, enabled):
        self.prefs.setValue("warpDropAsLayers", enabled)
        self.bridge.dropAsLayersChanged.emit(enabled)

    def drop_targets_layers(self, position, paths):
        panel, _ = self.palette_dock.panels["layers"]
        if panel.isVisible() and panel.rect().contains(panel.mapFrom(self, position)):
            return True
        return super().drop_targets_layers(position, paths)

    def drops_add_layers(self, target, paths):
        return (self.drop_as_layers.isChecked() and self.editors.currentIndex() == 1
                and self.active_path is not None
                and target is not self.files and (target is None or not self.files.isAncestorOf(target))
                and bool(paths) and all(Path(path).suffix.lower() == ".png" for path in paths))

    def import_warp_layers(self, paths):
        if not self.can_use_combined_project():
            return
        entries, sources = [], []
        total = 0
        try:
            if len(paths) > 64:
                raise ValueError("Drop up to 64 images or PSD files at a time.")
            for path in paths:
                stat = path.stat()
                total += stat.st_size
                if not path.is_file() or stat.st_size <= 0 or total > WARP_LIMIT:
                    raise ValueError("Choose nonempty files totaling no more than 700 MB.")
                entries.append([path.name, True, 100, stat.st_size])
                sources.append((path, stat.st_size, stat.st_mtime_ns))
        except (OSError, ValueError) as error:
            self.notify(str(error))
            return
        self.start_warp_import({"kind": "native-layers", "entries": entries}, sources, "dropped")

    def notify(self, message):
        self.status_message = message
        self.statusBar().showMessage(message, 12000)

    def update_project_title(self):
        title = f"{APP_NAME} {VERSION}"
        if self.project_path:
            title += f" · {self.project_path.name}"
        self.setWindowTitle(title)

    def run_when_workspace_ready(self, action, failed=None):
        self.tab_initial_action = (action, failed)
        self.start_tab_initial_action()
        QTimer.singleShot(20_000, self, self.expire_tab_initial_action)

    def start_tab_initial_action(self):
        if self.tab_initial_action and self.warp_ready and self.update_recovery_bridge_ready:
            action, failed = self.tab_initial_action
            self.tab_initial_action = None
            try:
                action()
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                if failed is not None:
                    failed(str(error))
                else:
                    self.notify(str(error))

    def refresh_tab_preferences(self):
        for action, key, default in (
            (self.keep_update_project, "keepProjectOnUpdate", True),
            (self.open_export_folder, "openExportFolder", True),
            (self.drop_as_layers, "dropAsLayers", False),
            (self.warp_drop_as_layers, "warpDropAsLayers", True),
        ):
            with QSignalBlocker(action):
                action.setChecked(self.prefs.value(key, default, type=bool))
        self.bridge.dropAsLayersChanged.emit(self.warp_drop_as_layers.isChecked())
        self.keys.load_bindings()
        if self.warp_ready:
            self.keys.update_warp()

    def expire_tab_initial_action(self):
        if self.tab_initial_action:
            _, failed = self.tab_initial_action
            self.tab_initial_action = self.tab_open_path = None
            message = "Warp could not start this tab."
            self.notify(message)
            if failed is not None:
                failed(message)

    def workspace_busy(self):
        return bool(self.project_request or self.pending or self.palette_to_warp or self.import_task or self.batch_task
                    or self.update_recovery_startup or self.updater_requested_close)

    def has_unsaved_warp(self, state):
        try:
            dirty, revision = json.loads(state)
        except (TypeError, ValueError):
            dirty, revision = True, None
        return dirty is not False or (self.project_path is not None and revision != self.project_warp_revision)

    def check_tab_exit(self, callback, *, updating=False):
        if self.workspace_busy() or self.tab_initial_action:
            self.tab_host.statusBar().showMessage(f"Wait for the current task in {self.tab_host.label(self)}.", 12000)
            callback(False)
            return
        answered = False

        def answer(state):
            nonlocal answered
            if answered:
                return
            answered = True
            dirty = self.has_unsaved_warp(state) or self.recovered_unsaved_palette or self.combined_palette_dirty()
            action = "Install the update" if updating else "Quit"
            approved = not dirty or QMessageBox.question(
                self.tab_host, "Unsaved project", f'{action} without saving edits in "{self.tab_host.label(self)}"?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            ) == QMessageBox.StandardButton.Yes
            callback(bool(approved))

        if self.warp_ready:
            QTimer.singleShot(3000, self, lambda: answer(None))
            self.warp_page.runJavaScript(
                "JSON.stringify([window.warpStudioHasUnsavedChanges?.(), window.warpPaletteRevision?.()])", answer)
        else:
            answer("[false,null]")

    def watch_update(self):
        if self.updater.poll() is None:
            self.confirm_update_in_app()
        if self.tab_host is None or self.updater.poll() is not None or not self.update_signal.is_file():
            super().watch_update()
            return
        self.update_timer.stop()
        self.updater_requested_close = True
        self.tab_host.confirm_exit(self, self.close, updating=True)

    def cancel_pending_update(self):
        if self.tab_host and self.updater_requested_close:
            self.tab_host.updating = False
        super().cancel_pending_update()

    def check_for_updates(self):
        if self.project_request or self.pending or self.palette_to_warp or self.import_task or self.batch_task:
            self.notify("Finish the current task before updating.")
            return
        if not getattr(sys, "frozen", False):
            self.notify("Run the packaged Windows edition to use the updater.")
            return
        super().check_for_updates()

    def warp_loaded(self, info):
        if info.url() != self.warp_page.editor_url:
            return
        status = info.status()
        if status == info.LoadStatus.LoadStartedStatus:
            self.warp_ready = False
            self.update_recovery_bridge_ready = False
            self.apply_action.setEnabled(False)
            if self.pending:
                self.finish_render("Warp reloaded before the transfer finished.")
            if self.palette_to_warp:
                self.finish_palette_transfer(self.palette_to_warp[0], "Warp reloaded before the transfer finished.")
        elif status == info.LoadStatus.LoadSucceededStatus:
            self.warp_ready = True
            self.apply_action.setEnabled(self.pending is None)
            self.keys.update_warp()
            self.restore_update_snapshot()
            self.start_tab_initial_action()
        elif status == info.LoadStatus.LoadFailedStatus:
            self.warp_ready = False
            self.apply_action.setEnabled(False)
            self.notify(f"Warp could not load its local editor. {info.errorString()}")

    def warp_terminated(self, *_):
        self.warp_ready = False
        if self.project_request and self.project_request["phase"] == "browser":
            self.end_combined_project(self.project_request, "The Warp renderer closed during the project operation.")
        if self.pending:
            self.finish_render("The Warp renderer closed before the transfer finished.")
        if self.palette_to_warp:
            self.finish_palette_transfer(self.palette_to_warp[0], "Warp closed before the transfer finished.")
        self.apply_action.setEnabled(False)
        self.notify("The Warp renderer closed. Reopen WarpPalette Studio to reload it.")

    def apply_warp(self, *, kind="apply", name=""):
        if self.pending or self.project_request or self.palette_to_warp:
            self.notify("Wait for the current transfer or project operation to finish.")
            return
        target = None if kind == "file" else self.active_path
        try:
            if target is None and kind != "file":
                raise ValueError("Open and select a base PNG in the Palette tab first.")
            if self.batch_task or self.import_task or self.closing:
                raise ValueError("Wait for Palette to finish its current task.")
            height, width = (0, 0) if target is None else self.original_frames.load(target).rgba.shape[:2]
            self.render_directory.mkdir(parents=True, exist_ok=True)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.notify(str(error))
            return
        token = uuid4().hex
        path = self.render_directory / f"{token}.png"
        self.pending = {"token": token, "target": target, "path": path, "kind": kind,
                        "name": name.strip()[:180], "deadline": monotonic() + 90,
                        "bytes": 0, "limit": width * height * 5 + 65536}
        self.apply_action.setEnabled(False)
        self.notify(f"Rendering Warp artwork for {target.name}…" if target else "Rendering layers for a new Palette file…")
        self.render_timer.start()
        self.warp_page.runJavaScript(
            f"window.warpPaletteRender?.({json.dumps(token)}, {width}, {height}, {json.dumps(kind)}) ?? 'Warp is still opening.'",
            lambda error: self.render_started(token, error))

    def begin_file_transfer(self, token, raw):
        request = self.pending
        if not request or request["kind"] != "file" or request["token"] != token or "layers" in request:
            return False
        try:
            if len(raw) > 80_000:
                raise ValueError("The Warp layer list is too large.")
            width, height, entries = json.loads(raw)
            # Match the canvas and stack limits enforced by the Warp editor.
            if (type(width) is not int or type(height) is not int or not (1 <= width <= 16384 and 1 <= height <= 16384)
                    or not isinstance(entries, list) or not 1 <= len(entries) <= 64
                    or width * height > 48_000_000 or width * height * len(entries) > 96_000_000):
                raise ValueError("The Warp file exceeds the Palette transfer limits.")
            folder = self.render_directory / token
            layers = []
            for index, (name, visible, opacity) in enumerate(entries):
                if not isinstance(name, str) or type(visible) is not bool or type(opacity) is not int or not 0 <= opacity <= 100:
                    raise ValueError("Warp sent invalid layer settings.")
                layers.append(Layer(folder / f"layer-{index + 1}.png", visible, opacity, name.strip()[:180] or f"Layer {index + 1}"))
            folder.mkdir()
            name = artwork_stem(request["name"])
            request.update(layers=layers, size=(width, height), path=layers[0].path,
                           base=folder / f"{name} - warp.png", index=0,
                           limit=width * height * 5 + 65536)
        except (OSError, ValueError, TypeError) as error:
            self.finish_render(str(error))
            return False
        return True

    def render_started(self, token, error):
        if self.pending and self.pending["token"] == token and error != "":
            self.finish_render(error or "Warp is still opening. Try again once the editor loads.")

    def check_render(self):
        request = self.pending
        if not request:
            return
        if monotonic() >= request["deadline"]:
            self.finish_render("Warp transfer timed out.")
        else:
            token = request["token"]
            self.warp_page.runJavaScript(
                f"window.warpPaletteRenderError?.id === {json.dumps(token)} ? window.warpPaletteRenderError.message : ''",
                lambda error: self.render_started(token, error) if error else None)

    def download_requested(self, download):
        if download.page() != self.warp_page:
            return
        if download.url().scheme() != "blob":
            download.cancel()
            return
        staged_drop = self.web_drops.pop(download.url().toString(), None)
        if staged_drop is not None:
            self.receive_dropped_download(download, *staged_drop)
            return
        if self.receive_project_download(download):
            return
        name = download.suggestedFileName()
        extension = Path(name).suffix.lower()
        image = extension in EXPORT_EXTENSIONS
        url = download.url().toString()
        if image and self.staged_export and self.staged_export[0] == url:
            saved = str(self.staged_export[1])
            self.staged_export = None
        else:
            saved, _ = QFileDialog.getSaveFileName(
                self, "Export Warp image" if image else "Save Warp file",
                self.dialog_start("save", Path(name).name),
                f"Image (*{extension})" if image else "")
        if saved and image and not Path(saved).suffix:
            saved += extension
        if extension == ".warp":
            def report_save(success):
                self.warp_page.runJavaScript(
                    f"window.warpPaletteProjectSaved?.({json.dumps(url)}, {json.dumps(success)})")

            if saved:
                download.isFinishedChanged.connect(lambda: report_save(
                    download.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted))
            else:
                report_save(False)
        if saved:
            path = Path(saved)
            def remember_download():
                if download.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
                    self.remember_dialog_folder("save", path.parent)
                    if image:
                        self.remember_export_folder(path.parent)
                        self.show_export_folder(path.parent)

            download.isFinishedChanged.connect(remember_download)
            download.setDownloadDirectory(str(path.parent))
            download.setDownloadFileName(path.name)
            download.accept()
        else:
            download.cancel()

    def receive_dropped_download(self, download, name, size):
        try:
            temporary = TemporaryDirectory(prefix="warppalette-drop-", ignore_cleanup_errors=True)
        except OSError as error:
            download.cancel()
            self.notify(f"Could not open the dropped file. {error}")
            return
        path = Path(temporary.name) / ("drop" + Path(name).suffix.lower())

        def finished():
            if download.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted and download.receivedBytes() == size:
                self.tab_host.open_warp_file(path, name=name, cleanup=temporary.cleanup)
            else:
                temporary.cleanup()
                self.notify("Could not read the dropped file.")

        download.setDownloadDirectory(str(path.parent))
        download.setDownloadFileName(path.name)
        download.isFinishedChanged.connect(finished)
        download.accept()

    def receive_render(self, token, encoded, final):
        request = self.pending
        if not request or request["token"] != token:
            return False
        if request["kind"] == "file" and "layers" not in request:
            self.finish_render("Warp did not send the file's layer list.")
            return False
        path = request["path"]
        try:
            if not encoded or len(encoded) > 350_000:
                raise ValueError("Warp sent an invalid PNG chunk.")
            chunk = b64decode(encoded, validate=True)
            if request["bytes"] + len(chunk) > request["limit"]:
                raise ValueError("The rendered PNG exceeds the frame size limit.")
            with path.open("ab" if request["bytes"] else "xb") as stream:
                stream.write(chunk)
            request["bytes"] += len(chunk)
        except (OSError, ValueError, Base64Error) as error:
            self.finish_render(str(error))
            return False
        if not final:
            return True
        try:
            target = request["target"]
            if (target is not None and self.active_path != target) or self.batch_task or self.import_task or self.closing:
                raise ValueError("The Palette target changed or became busy. Select the intended frame and apply again.")
            kind = request["kind"]
            focus = self.transfer_focus() in ("always", "file" if kind == "file" else "layer")
            if kind == "file":
                with Image.open(path) as image:
                    if image.format != "PNG" or image.size != request["size"]:
                        raise ValueError("A transferred layer did not match the Warp canvas.")
                    try:
                        image.verify()
                    except (SyntaxError, StructError, ZlibError) as error:
                        raise ValueError("Warp sent an invalid layer PNG.") from error
                request["index"] += 1
                if request["index"] < len(request["layers"]):
                    request.update(path=request["layers"][request["index"]].path, bytes=0, deadline=monotonic() + 90)
                    return True
                self.add_warp_file(request, focus)
                message = f"Added Palette file with {len(request['layers'])} artwork layers."
            elif kind == "layer":
                previous = self.layer_list.currentRow()
                self.add_layers((Layer(path, name=f"{artwork_stem(request['name'])} - warp"),),
                                selected=None if focus else previous)
                self.layer_list.scrollToItem(self.layer_list.item(self.layer_list.count() - 1))
                message = f"Sent layer to {target.name}."
            else:
                self.apply_rendered_layer(target, path, focus=focus)
                message = f"Applied Warp to {target.name}"
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.finish_render(str(error))
            return False
        self.finish_render(message, keep=True)
        self.editors.setCurrentIndex(1)
        self.preview_tabs.setCurrentIndex(0)
        if focus:
            (self.files if kind == "file" else self.preview_tabs).setFocus()
        return True

    def add_warp_file(self, request, focus):
        base = request["base"]
        metadata = PngInfo()
        metadata.add_text(CANVAS_TAG, "1")
        Image.new("RGBA", request["size"]).save(base, pnginfo=metadata)
        record = self.inspect_image(Input(base, None), lambda _, message: self.log(message))
        if record.status != "Ready":
            raise ValueError("The new Palette file could not be opened.")
        with QSignalBlocker(self.files):
            entry = self.insert_image_row(record)
        self.set_layer_stacks({**self.layer_stacks, base: tuple(request["layers"])})
        self.refresh_file_count()
        if focus:
            self.focus_image(entry)
        else:
            self.files.scrollToItem(entry)
        self.record_edit()
        self.refresh_actions()

    def apply_rendered_layer(self, target, path, *, focus=True):
        paths = self.applied_paths.setdefault(target, set())
        layers = list(self.layer_stacks.get(target, ()))
        index = next((i for i, layer in enumerate(layers) if layer.path in paths), None)
        if index is None:
            self.add_layers((Layer(path, name="Warped artwork"),),
                            selected=None if focus else self.layer_list.currentRow())
        else:
            if self.original_frames.load(path).rgba.shape != self.original_frames.load(target).rgba.shape:
                raise ValueError("Warp output does not match the selected Palette frame dimensions.")
            layers[index] = replace(layers[index], path=path)
            self.update_layers(layers, index + 1 if focus else self.layer_list.currentRow())
        paths.add(path)

    def finish_render(self, message, *, keep=False):
        request, self.pending = self.pending, None
        self.render_timer.stop()
        if request and not keep:
            if "layers" in request:
                for path in [request["base"], *(layer.path for layer in request["layers"])]:
                    self.remove_render(path)
                try:
                    request["base"].parent.rmdir()
                except OSError:
                    pass
            else:
                self.remove_render(request["path"])
        self.apply_action.setEnabled(self.warp_ready)
        self.notify(message)

    @staticmethod
    def remove_render(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    def closeEvent(self, event):
        if self.tab_host is not None and not self.updater_requested_close:
            event.ignore()
            self.tab_host.close()
            return
        if self.project_request and self.project_request.get("for_update"):
            event.ignore()
            self.notify("Waiting for the update recovery copy to finish…")
            return
        if self.project_request or (self.updater_requested_close and (self.pending or self.palette_to_warp)):
            self.close_confirmed = False
            event.ignore()
            self.cancel_pending_update()
            self.notify("Wait for the current project operation to finish.")
            return
        if self.close_confirmed or self.closing:
            if self.close_confirmed and (self.project_path or self.update_snapshot_saved):
                self.saved_layer_stacks = dict(self.layer_stacks)
                self.saved_hidden_bases = self.hidden_bases
            super().closeEvent(event)
            if not self.closing:
                self.close_confirmed = False
            if event.isAccepted() and self.pending:
                self.finish_render("Transfer canceled.")
            if event.isAccepted() and self.palette_to_warp:
                self.finish_palette_transfer(self.palette_to_warp[0], "Transfer canceled.")
            if event.isAccepted() and self.tab_host is not None:
                QTimer.singleShot(0, self.tab_host, self.tab_host.finish_update)
            return
        event.ignore()
        keep = self.keep_recovery_this_update
        if self.updater_requested_close and (self.keep_project_on_update() if keep is None else keep):
            self.close_check = None
            self.begin_update_snapshot()
            return
        if self.close_check is None:
            check = self.close_check = object()

            def answer(dirty):
                if self.close_check is check:
                    self.confirm_close(dirty)

            if self.warp_ready:
                QTimer.singleShot(3000, lambda: answer(None))
                self.warp_page.runJavaScript(
                    "JSON.stringify([window.warpStudioHasUnsavedChanges?.(), window.warpPaletteRevision?.()])", answer)
            else:
                QTimer.singleShot(0, lambda: answer("[false,null]"))

    def confirm_close(self, state):
        self.close_check = None
        has_shared_edits = self.project_path or self.recovered_unsaved_palette
        shared_dirty = has_shared_edits and self.combined_palette_dirty()
        message = ("Close without saving edits to the WarpPalette project?" if has_shared_edits else
                   "Close without saving edits in the Warp tab?")
        if (self.has_unsaved_warp(state) or shared_dirty) and QMessageBox.question(
            self, "Unsaved project", message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            self.cancel_pending_update()
            return
        self.close_confirmed = True
        self.close()


def main():
    app = QApplication([sys.argv[0]])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "warppalette.ico")))
    working = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    preferences = QSettings("WarpPalette", "WarpPalette Studio")
    smoke = len(sys.argv) == 3 and sys.argv[1] == "--smoke-test"
    if smoke:
        working = Path(sys.argv[2]).resolve()
        working.mkdir(exist_ok=True, parents=True)
        preferences = QSettings(str(working / "smoke.ini"), QSettings.Format.IniFormat)
        preferences.setValue("openExportFolder", False)
    window = (WarpPalette(preferences, working / "renders", smoke=True) if smoke else
              WorkspaceTabs(WarpPalette, preferences, working / "renders", f"{APP_NAME} {VERSION}"))
    window.show()
    if smoke:
        from smoke_test import run_smoke
        sample = ROOT / "sources" / "palette" / "examples" / "Sample-Keyframe.png"
        QTimer.singleShot(0, lambda: run_smoke(app, window, working, sample))
    exit_code = app.exec()
    if not smoke:
        window.deleteLater()
        QApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
