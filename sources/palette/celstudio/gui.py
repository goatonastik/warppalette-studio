from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import gettempdir
from uuid import uuid4

import numpy as np
from PySide6.QtCore import QSettings, QSize, QThreadPool, QTimer, Qt, QUrl, Slot
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog,
    QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QListWidget,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QSizePolicy, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from . import APP_NAME, VERSION
from .alpha import AlphaFixes
from .batch import PaletteCache, atomic_unique, batch, discover, export_dir
from .controls import SettingsPanel, button, label, row, scroll
from .editor import PaletteEditor
from .engine import FrameCache, check_cancel, process
from .fixer import TransparencyFixer
from .layers import LayerTools
from .palette import Palette
from .preview import Preview, image_from_rgba
from .settings import FACTORY, SCOPES, Settings
from .session import EditHistory
from .styles import apply_theme
from .workers import Task
from .workspace import ROW_ROLE, WorkspaceTools

class Studio(QMainWindow, SettingsPanel, PaletteEditor, WorkspaceTools, LayerTools):
    update_product = "Palette"

    def __init__(self, preferences=None, *, use_startup_list=True):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.resize(1410, 850)
        self.setMinimumSize(985, 600)
        self.setAcceptDrops(True)
        # Keep the original storage key so existing settings carry over after the rename.
        self.prefs = preferences if preferences is not None else QSettings("CelPaletteStudio", "EbSynth Cel Palette Studio")
        self.original_frames = FrameCache()
        self.set_layer_stacks({}, ())
        self.saved_layer_stacks = {}
        self.saved_hidden_bases = frozenset()
        self.palettes = PaletteCache()
        self.pool = QThreadPool(self)
        self.preview_pool = QThreadPool(self)
        self.preview_pool.setMaxThreadCount(1)
        self.preview_task = self.batch_task = self.import_task = None
        self.first_imported_image = None
        self.history = None
        self.restoring_history = self.startup_import = False
        self.recent_paths = [Path(name) for name in self.prefs.value("recent_image_lists", [], type=list) if name]
        self.fixed = self.shown_palette = self.usage = None
        self.requested_mix = None
        self.showing_mix = False
        self.active_path = self.last_folder = None
        self.alpha_fixes = AlphaFixes()
        self.generation_scope = SCOPES[0]
        self.generation = self.swatch_index = 0
        self.preview_generation = -1
        self.locked = ()
        self.items, self.controls = {}, {}
        self.messages = []
        self.closing = self.applying = False
        self.updater = None
        self.updater_requested_close = False
        self.update_timer = QTimer(self, interval=250)
        self.update_timer.timeout.connect(self.watch_update)
        self.preview_timer = QTimer(self, singleShot=True, interval=260)
        self.preview_timer.timeout.connect(self.start_preview)
        self.dark = self.prefs.value("dark", True, type=bool)
        apply_theme(QApplication.instance(), self.dark)
        self.build()
        geometry = self.prefs.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self.restore_startup(use_startup_list)
        self.refresh_actions()
        self.render_palette()

    def build(self):
        menu = self.menuBar().addMenu("&File")
        menu.addAction("Import as New Images…", self.choose_images).setShortcut("Ctrl+O")
        self.import_layer_action = menu.addAction("Import as Layers on Current Image…", self.choose_layer)
        menu.addAction("Add Folder…", self.choose_folder).setShortcut("Ctrl+Shift+O")
        menu.addAction("Open Image List…", self.choose_image_list)
        self.merge_list_action = menu.addAction("Merge Image Lists…", self.choose_merge_image_lists)
        menu.addAction("Save Image List…", self.choose_save_image_list)
        menu.addSeparator()
        menu.addAction("Load Settings Preset…", self.load_profile)
        menu.addAction("Save Settings Preset…", self.save_profile)
        menu.addSeparator()
        menu.addAction("Exit", self.close).setShortcut("Ctrl+Q")
        menu = self.menuBar().addMenu("&Edit")
        self.undo_action = menu.addAction("Undo", lambda: self.step_history(-1))
        self.undo_action.setShortcut(QKeySequence("Ctrl+Z"))
        self.redo_action = menu.addAction("Redo", lambda: self.step_history(1))
        self.redo_action.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        menu = self.menuBar().addMenu("&Process")
        self.preview_selected_action = menu.addAction("Preview Selected", self.refresh_preview)
        self.preview_selected_action.setShortcut("F5")
        self.process_selected_action = menu.addAction("Process Selected", lambda: self.run_batch(True))
        self.process_selected_action.setShortcut("Ctrl+Return")
        self.process_all_action = menu.addAction("Process All", lambda: self.run_batch(False))
        self.process_all_action.setShortcut("Ctrl+Shift+Return")
        menu = self.menuBar().addMenu("&View")
        theme = menu.addAction("Dark theme")
        theme.setCheckable(True)
        theme.setChecked(self.dark)
        theme.toggled.connect(self.change_theme)
        menu.addAction("Processing Log", self.show_log)
        settings_menu = self.menuBar().addMenu("&Settings")
        settings_menu.addAction("Startup…", self.show_startup_settings)
        settings_menu.addAction("Check for Updates…", self.check_for_updates)

        root = QWidget()
        base = QVBoxLayout(root)
        base.setContentsMargins(12, 10, 12, 10)
        base.setSpacing(10)
        self.setCentralWidget(root)
        top = QFrame()
        top.setProperty("role", "card")
        bar = QHBoxLayout(top)
        bar.setContentsMargins(12, 7, 12, 7)
        bar.addWidget(label(APP_NAME, "heading"))
        bar.addStretch()
        self.factory = QComboBox()
        self.factory.addItems(FACTORY)
        self.factory.currentTextChanged.connect(self.factory_changed)
        self.build_toolbar_actions(bar)
        base.addWidget(top)
        left = self.build_left()
        self.preview_tabs = QTabWidget()
        self.preview_tabs.addTab(self.build_center(), "Image Preview")
        self.layer_panel = self.build_layers()
        self.fixer = TransparencyFixer(self.get_settings)
        self.fixer.configure(None, self.alpha_fixes)
        self.fixer.scope_changed.connect(self.change_alpha_scope)
        self.fixer.curve_changed.connect(self.change_alpha_curve)
        self.preview_tabs.addTab(self.fixer, "Transparency Fixer")
        self.preview_tabs.addTab(self.layer_panel, "Layers")
        self.preview_tabs.currentChanged.connect(self.preview_tab_changed)
        base.addWidget(self.build_workspace(left, self.preview_tabs, self.build_right()), 1)

        foot = QFrame()
        foot.setProperty("role", "card")
        dock = QHBoxLayout(foot)
        dock.setContentsMargins(8, 6, 8, 6)
        self.build_status_bar(dock)
        base.addWidget(foot)

    def build_toolbar_actions(self, bar):
        bar.addWidget(label("Preset", "muted"))
        bar.addWidget(self.factory)

    def build_workspace(self, left, preview, right):
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        for pane in (left, preview, right):
            split.addWidget(pane)
        split.setSizes([329, 730, 260])
        split.setStretchFactor(1, 1)
        return split

    def build_status_bar(self, dock):
        self.progress = QProgressBar()
        self.progress.setFixedWidth(115)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        dock.addWidget(self.progress)
        self.batch_status = label("Ready", "muted")
        self.batch_status.setMinimumWidth(115)
        self.batch_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        dock.addWidget(self.batch_status, 1)
        dock.addWidget(button("Log", self.show_log))
        self.preview_button = button("Preview Selected", self.refresh_preview)
        self.selected_button = button("Process Selected", lambda: self.run_batch(True))
        self.all_button = button("Process All", lambda: self.run_batch(False), True)
        self.cancel_button = button("Cancel", self.cancel_work)
        for control in (self.preview_button, self.selected_button, self.all_button, self.cancel_button):
            dock.addWidget(control)

    def build_left(self):
        panel = QWidget()
        panel.setMinimumWidth(286)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)
        header = QHBoxLayout()
        self.keyframe_heading = label("Keyframes", "heading")
        header.addWidget(self.keyframe_heading)
        header.addStretch()
        self.file_count = label("0 images", "muted")
        header.addWidget(self.file_count)
        layout.addLayout(header)
        self.add_images_button = button("Add Images…", self.choose_images)
        self.add_folder_button = button("Add Folder…", self.choose_folder)
        layout.addWidget(row(self.add_images_button, self.add_folder_button))
        self.build_list_controls(layout)

        self.files = QListWidget()
        self.files.setIconSize(QSize(40, 40))
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setMinimumHeight(90)
        self.files.setAlternatingRowColors(True)
        self.files.currentItemChanged.connect(self.current_changed)
        self.files.itemSelectionChanged.connect(self.refresh_actions)
        self.remove_button = button("Remove Selected", self.remove_images)
        self.clear_button = button("Clear List", self.clear_images)
        upper = QWidget()
        u = QVBoxLayout(upper)
        u.setContentsMargins(0, 0, 0, 0)
        u.addWidget(self.files, 1)
        u.addWidget(row(self.remove_button, self.clear_button))

        settings_panel = QWidget()
        self.sections = QVBoxLayout(settings_panel)
        self.sections.setContentsMargins(0, 3, 1, 3)
        self.make_settings()
        self.sections.addStretch()
        panes = QSplitter(Qt.Orientation.Vertical)
        panes.setChildrenCollapsible(False)
        panes.addWidget(upper)
        self.settings_scroll = scroll(settings_panel)
        panes.addWidget(self.settings_scroll)
        panes.setSizes([204, 470])
        layout.addWidget(panes, 1)
        return panel

    def build_center(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(7, 0, 7, 0)
        self.preview = Preview()
        self.preview.changed.connect(self.preview_info)
        self.mode = QComboBox()
        self.mode.addItems(("Compare", "Original", "Processed", "Ink Mask"))
        self.mode.currentTextChanged.connect(self.change_preview_mode)
        self.background = QComboBox()
        self.background.addItems(("Checkerboard", "Black", "White", "Custom…"))
        self.background.setToolTip("Display only. The preview background is never included in the PNG.")
        self.background.currentIndexChanged.connect(self.change_background)
        nearest = QCheckBox("Pixel view")
        nearest.setToolTip("Use nearest-neighbor display scaling.")
        def set_nearest(enabled):
            self.preview.nearest = enabled
            self.preview.update()
        nearest.toggled.connect(set_nearest)
        tools = QWidget()
        tools.setObjectName("previewBar")
        bar = QHBoxLayout(tools)
        bar.setContentsMargins(6, 5, 6, 5)
        bar.addWidget(self.mode)
        bar.addWidget(self.background)
        bar.addStretch()
        bar.addWidget(button("−", lambda: self.preview.zoom_by(1/1.2)))
        bar.addWidget(button("+", lambda: self.preview.zoom_by(1.2)))
        bar.addWidget(button("Fit", lambda: self.preview.set_scale()))
        bar.addWidget(button("100%", lambda: self.preview.set_scale(1)))
        bar.addWidget(nearest)
        layout.addWidget(tools)
        layout.addWidget(self.preview, 1)
        caption = QHBoxLayout()
        self.preview_status = label("No image selected", "muted")
        self.preview_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.pick_hint = label("Picking from original · Click a visible pixel · Esc to cancel", "muted")
        self.pick_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.pick_hint.hide()
        self.dimensions = label("", "muted")
        self.backend_badge = label("", "muted")
        self.preview_alpha_lock = QCheckBox("Lock alpha")
        self.preview_alpha_lock.setToolTip("Preserve original alpha unless the Transparency Fixer is enabled. "
                                            "This mirrors the setting in the Transparency section.")
        lock = self.controls["lock_alpha"]
        self.preview_alpha_lock.setChecked(lock.isChecked())
        lock.toggled.connect(self.preview_alpha_lock.setChecked)
        self.preview_alpha_lock.toggled.connect(lock.setChecked)
        caption.addWidget(self.preview_status, 1)
        caption.addWidget(self.pick_hint, 1)
        caption.addWidget(self.preview_alpha_lock)
        caption.addWidget(self.backend_badge)
        caption.addWidget(self.dimensions)
        layout.addLayout(caption)
        return panel

    def check_for_updates(self):
        if self.import_task or self.batch_task or self.closing:
            self.report_error("Finish the current task before updating.")
            return
        if self.updater is not None and self.updater.poll() is None:
            return
        executable = Path(sys.executable)
        script = executable.with_name("Update-Studio.ps1")
        if not getattr(sys, "frozen", False) or not script.is_file():
            self.report_error("Run the packaged Windows edition to use the updater.")
            return
        try:
            self.update_signal = Path(gettempdir()) / f"Studio-close-{uuid4().hex}.signal"
            self.updater = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                 "-App", self.update_product, "-ProcessId", str(os.getpid()), "-Executable", str(executable),
                 "-CloseSignal", str(self.update_signal), *self.update_arguments()],
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.update_timer.start()
        except OSError as error:
            self.report_error(str(error))

    def update_arguments(self):
        return []

    def watch_update(self):
        if self.updater.poll() is not None:
            self.update_timer.stop()
            return
        if self.update_signal.is_file():
            self.update_timer.stop()
            self.updater_requested_close = True
            self.close()

    def cancel_pending_update(self):
        if self.updater_requested_close:
            self.updater_requested_close = False
            try:
                self.update_signal.unlink(missing_ok=True)
            except OSError as error:
                self.report_error(str(error))

    def choose_images(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add PNG keyframes", self.dialog_start("open"), "PNG images (*.png)")
        if paths:
            self.remember_dialog_folder("open", Path(paths[0]).parent)
        self.add_paths(paths)

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add folder of PNG keyframes", self.dialog_start("open"))
        if folder:
            self.remember_dialog_folder("open", Path(folder))
            self.add_paths([folder])

    def add_paths(self, paths):
        if not paths or self.import_task or self.batch_task or self.closing:
            return
        output = self.controls["output_dir"].text().strip()
        known = set(self.items)

        def load(event, notify):
            added = duplicates = 0
            for item in discover(paths, output, event):
                check_cancel(event)
                if item.path in known:
                    duplicates += 1
                    continue
                notify("item", self.inspect_image(item, notify))
                added += 1
            return added, duplicates

        task = Task(load)
        self.import_task = task
        task.signals.progress.connect(self.import_progress)
        task.signals.done.connect(self.import_done)
        task.signals.error.connect(self.report_error)
        task.signals.finished.connect(self.import_finished)
        self.batch_status.setText("Scanning PNGs…")
        self.refresh_actions()
        self.pool.start(task)

    @Slot(object)
    def import_progress(self, args):
        if self.closing:
            return
        if args[0] == "log":
            self.log(args[1])
            return
        record = args[1]
        self.insert_image_row(record)
        self.refresh_file_count()
        if self.first_imported_image is None and record.status == "Ready":
            self.first_imported_image = record.item.path

    @Slot(object)
    def import_done(self, result):
        added, duplicates = result
        self.batch_status.setText(f"Added {added} · {duplicates} duplicate inputs")
        if not added and not duplicates:
            self.log("No PNG files found in the selected paths.")

    @Slot()
    def import_finished(self):
        self.import_task = None
        first_image, self.first_imported_image = self.first_imported_image, None
        if first_image is not None and not self.closing:
            self.focus_image(self.items[first_image][1])
        if self.batch_status.text() in ("Scanning PNGs…", "Merging image lists…"):
            self.batch_status.setText("Import canceled")
        if self.startup_import:
            self.startup_import = False
            try:
                self.history = EditHistory(self.capture_edit())
            except ValueError:
                pass
        else:
            self.record_edit()
        self.refresh_actions()
        if self.controls["scope"].currentText() == SCOPES[1] and self.active_path:
            self.queue_preview()

    def update_item(self, path, status):
        if path in self.items:
            _, entry, metadata = self.items[path]
            entry.setText(f"{path.name}\n{metadata} · {status}")

    def remove_images(self):
        if self.batch_task or self.import_task:
            return
        rows = [entry.data(ROW_ROLE) for _, entry, _ in self.items.values() if not entry.isSelected()]
        self.replace_image_rows(rows, self.active_path)

    def clear_images(self):
        if self.batch_task or self.import_task:
            return
        self.replace_image_rows(())

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.batch_task and not self.import_task:
            event.acceptProposedAction()

    def drops_add_layers(self, target, paths):
        return False

    def drop_targets_layers(self, position, paths):
        target = self.childAt(position)
        tab_bar = self.preview_tabs.tabBar()
        layers_index = self.preview_tabs.indexOf(self.layer_panel)
        on_layers_tab = (layers_index >= 0 and target is tab_bar
                         and tab_bar.tabAt(tab_bar.mapFrom(self, position)) == layers_index)
        return (on_layers_tab or (target is not None and (target is self.layer_panel or self.layer_panel.isAncestorOf(target)))
                or self.drops_add_layers(target, paths))

    def import_dropped_layers(self, paths):
        if not paths or any(Path(path).suffix.lower() != ".png" for path in paths):
            self.report_error("Drop PNG images onto the Layers tab to import them as layers.")
        else:
            self.import_layer_paths(paths)

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if self.drop_targets_layers(event.position().toPoint(), paths):
            self.import_dropped_layers(paths)
        else:
            self.add_paths(paths)
        event.acceptProposedAction()

    def current_changed(self, current, previous):
        self.cancel_image_pick()
        self.active_path = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.sync_layers()
        self.showing_mix = False
        self.backend_badge.clear()
        self.backend_badge.setToolTip("")
        self.preview.set_images(reset=True)
        self.fixer.set_source(None)
        self.fixer.configure(self.active_path, self.alpha_fixes)
        self.usage = None
        if self.fixed is None and self.controls["scope"].currentText() == SCOPES[0]:
            self.shown_palette = None
            self.render_palette()
        self.queue_preview()

    def preview_tab_changed(self, index):
        if index != 0:
            self.cancel_image_pick()

    def change_alpha_scope(self, scope):
        self.alpha_fixes = replace(self.alpha_fixes, scope=scope)
        self.fixer.configure(self.active_path, self.alpha_fixes)
        self.queue_preview()

    def change_alpha_curve(self, curve):
        previous = self.alpha_fixes.for_image(self.active_path)
        self.alpha_fixes = self.alpha_fixes.update(self.active_path, curve)
        self.fixer.configure(self.active_path, self.alpha_fixes)
        group = (self.fixer.editor, self.alpha_fixes.scope, self.active_path) if previous.enabled == curve.enabled else None
        self.queue_preview(history_group=group)

    def refresh_actions(self):
        busy = self.import_task is not None or self.batch_task is not None
        for control in (self.add_images_button, self.add_folder_button):
            control.setEnabled(not busy)
        self.open_list_button.setEnabled(not busy)
        self.merge_list_button.setEnabled(not busy)
        self.merge_list_action.setEnabled(not busy)
        self.save_list_button.setEnabled(bool(self.items) and not busy)
        self.recent_lists.setEnabled(bool(self.recent_paths) and not busy)
        self.refresh_history_actions()
        selected = bool(self.files.selectedItems())
        self.remove_button.setEnabled(selected and not busy)
        self.clear_button.setEnabled(bool(self.items) and not busy)
        self.selected_button.setEnabled(selected and not busy)
        self.all_button.setEnabled(bool(self.items) and not busy)
        self.preview_button.setEnabled(self.active_path is not None)
        self.cancel_button.setEnabled(busy or self.preview_task is not None or self.preview_timer.isActive())
        self.sync_layer_controls()

    def refresh_file_count(self):
        count = len(self.items)
        self.file_count.setText("1 image" if count == 1 else f"{count} images")

    def settings_changed(self):
        if self.applying:
            return
        scope = self.controls["scope"].currentText()
        if scope == SCOPES[2]:
            if self.fixed is None:
                self.fixed = self.shown_palette
        else:
            self.generation_scope = scope
            if self.fixed is not None:
                self.fixed = None
                self.render_palette()
        self.set_preset_label("Custom")
        self.sync_palette_buttons()
        self.queue_preview(history_group=self.sender())

    def set_preset_label(self, name):
        self.factory.blockSignals(True)
        self.factory.setCurrentText(name)
        self.factory.blockSignals(False)

    @property
    def preview_current(self):
        return self.preview.processed is not None and self.preview_generation == self.generation

    def show_preview_status(self, message):
        suffix = " · Showing previous result" if self.preview.processed is not None else ""
        self.preview_status.setText(message + suffix)

    def queue_preview(self, *, history_group=None):
        if self.closing:
            return
        self.fixer.schedule()
        self.usage = None
        self.requested_mix = self.combiner.preview_rgb()
        self.generation += 1
        self.sync_palette_buttons()
        if self.preview_task:
            self.preview_task.cancelled.set()
        self.preview_timer.stop()
        if self.active_path:
            self.preview_status.setToolTip("")
            self.show_preview_status("Updating full-resolution preview…")
            self.preview_timer.start()
        else:
            self.preview.set_images()
            self.preview_status.setText("No image selected")
        self.record_edit(history_group)
        self.refresh_actions()

    def refresh_preview(self):
        self.queue_preview()
        if self.active_path:
            self.preview_timer.stop()
            self.start_preview()

    def get_settings(self):
        try:
            return self.collect()
        except ValueError as error:
            self.report_error(str(error))
            return None

    def start_preview(self):
        if self.preview_task or not self.active_path or self.closing:
            return
        settings = self.get_settings()
        if settings is None:
            if self.preview.pick_on_output:
                self.cancel_image_pick()
            self.show_preview_status("Check settings · see log")
            self.refresh_actions()
            return
        path, serial = self.active_path, self.generation
        sources = tuple(self.items) if settings.scope == SCOPES[1] else (path,)
        alpha_curves = self.alpha_fixes.enabled_curves(self.items)
        locked, fixed = self.locked, self.fixed
        mix = self.requested_mix
        show_original_early = self.preview.processed is None
        frames = self.frames

        def render(event, notify):
            frame = frames.load(path)
            original = image_from_rgba(frame.rgba)
            if show_original_early:
                notify("original", (original, frame.rgba[..., 3]))
            palette = self.palettes.get(sources, settings, frames, locked, fixed, event,
                                        lambda source, error: notify("warning", f"{source.name}: {error}"),
                                        alpha_curves=alpha_curves)
            showing_mix = mix is not None and len(palette.colors) < 256 and mix not in palette.colors
            preview_palette = palette.with_locked_color(mix) if showing_mix else palette
            result = process(frame, preview_palette, settings, event, alpha_curve=alpha_curves.get(path))
            overlay = np.zeros_like(frame.rgba)
            overlay[..., :3] = (108, 240, 211)
            overlay[..., 3] = np.minimum(result.mask, result.rgba[..., 3])
            check_cancel(event)
            usage = None if showing_mix else result.usage
            return (palette, usage, original, image_from_rgba(result.rgba), image_from_rgba(overlay),
                    showing_mix, result.backend, frame.rgba[..., 3])

        task = Task(render)
        self.preview_task, self.running_preview = task, serial
        task.signals.progress.connect(self.preview_progress)
        task.signals.done.connect(self.preview_done)
        task.signals.error.connect(self.preview_error)
        task.signals.finished.connect(self.preview_finished)
        self.preview_pool.start(task)
        self.refresh_actions()

    @Slot(object)
    def preview_progress(self, data):
        if self.running_preview == self.generation and not self.closing:
            if data[0] == "original":
                original, alpha = data[1]
                self.preview.set_images(original)
                self.fixer.set_source(alpha)
            else:
                self.log(data[1])

    @Slot(object)
    def preview_done(self, result):
        if self.running_preview != self.generation or self.closing:
            return
        self.shown_palette, self.usage, original, processed, mask, self.showing_mix, backend, alpha = result
        self.backend_badge.setText(backend.split()[0])
        self.backend_badge.setToolTip(backend)
        self.preview_generation = self.running_preview
        self.preview.set_images(original, processed, mask)
        self.fixer.set_source(alpha)
        self.change_preview_mode(self.mode.currentText())
        self.render_palette()

    @Slot(str)
    def preview_error(self, message):
        if self.running_preview == self.generation and not self.closing:
            if self.preview.pick_on_output:
                self.cancel_image_pick()
            self.show_preview_status("Preview unavailable · see log")
            self.preview_status.setToolTip(message)
            self.log(message)

    @Slot()
    def preview_finished(self):
        previous = self.running_preview
        self.preview_task = None
        if (previous != self.generation and not self.preview_timer.isActive()
                and self.active_path and self.preview_status.text().startswith("Updating")):
            self.start_preview()
        self.refresh_actions()

    def preview_info(self):
        if hasattr(self, "dimensions"):
            image = self.preview.original
            self.dimensions.setText(f"{image.width()} × {image.height()}  ·  {self.preview.zoom():.0%}" if image else "")

    def change_preview_mode(self, mode):
        self.preview.mode = mode
        self.preview.update()
        if self.preview_current:
            if self.showing_mix:
                self.preview_status.setText("Live mix preview · Add Mix to Palette to apply")
            else:
                self.preview_status.setText("Full-resolution preview · Original left / Processed right"
                                            if mode == "Compare" else "Full-resolution preview")

    def show_ink_mask(self):
        self.preview_tabs.setCurrentIndex(0)
        self.mode.setCurrentText("Ink Mask")

    def change_background(self, index):
        previous = getattr(self, "background_index", 0)
        if index == 3:
            color = QColorDialog.getColor(self.preview.background or QColor("#414858"),
                                          self, "Preview background")
            if not color.isValid():
                self.background.blockSignals(True)
                self.background.setCurrentIndex(previous)
                self.background.blockSignals(False)
                return
        else:
            color = (None, QColor("black"), QColor("white"))[index]
        self.background_index = index
        self.preview.background = color
        self.preview.update()

    def change_theme(self, enabled):
        self.dark = enabled
        apply_theme(QApplication.instance(), enabled)

    def run_batch(self, selected, destination=None):
        if self.batch_task or self.import_task or not self.items:
            return
        if destination is not None:
            chosen = (self.items[self.active_path][0],) if self.active_path in self.items else ()
        elif selected:
            paths = {item.data(Qt.ItemDataRole.UserRole) for item in self.files.selectedItems()}
            chosen = tuple(data[0] for path, data in self.items.items() if path in paths)
        else:
            chosen = tuple(data[0] for data in self.items.values())
        settings = self.get_settings()
        if not chosen or settings is None:
            return
        if settings.scope == SCOPES[2] and self.fixed is None:
            self.report_error("Import or lock a palette before processing in Fixed palette mode.")
            return
        loaded = tuple(data[0] for data in self.items.values())
        alpha_curves = self.alpha_fixes.enabled_curves(self.items)
        locked, fixed = self.locked, self.fixed
        target = (lambda item: destination) if destination is not None else self.batch_target(settings)
        task = Task(lambda event, notify: batch(chosen, loaded, settings, self.frames, self.palettes,
                                                 locked, fixed, event, notify, alpha_curves=alpha_curves,
                                                 image_target=target))
        self.batch_task = task
        task.signals.progress.connect(self.batch_progress)
        task.signals.done.connect(self.batch_done)
        task.signals.error.connect(self.report_error)
        task.signals.finished.connect(self.batch_finished)
        self.progress.setRange(0, len(chosen))
        self.progress.setValue(0)
        for item in chosen:
            self.update_item(item.path, "Queued")
        self.batch_status.setText("Preparing batch…")
        self.refresh_actions()
        self.pool.start(task)

    def batch_target(self, settings):
        return None

    @Slot(object)
    def batch_progress(self, args):
        if args[0] == "log":
            self.log(args[1])
        elif args[0] == "phase":
            self.batch_status.setText(args[1])
        else:
            _, path, status, index = args
            self.update_item(path, status)
            if index is not None:
                self.progress.setValue(index)
            if status == "Processing":
                self.batch_status.setText(path.name)
                self.batch_status.setToolTip(str(path))

    @Slot(object)
    def batch_done(self, result):
        completed, failed, skipped, output = result
        if output:
            self.last_folder = output
            if completed:
                self.remember_dialog_folder("save", output)
        self.batch_status.setText(f"{completed} completed · {failed} failed · {skipped} skipped")
        self.batch_status.setToolTip(self.batch_status.text())
        self.log(self.batch_status.text())

    @Slot()
    def batch_finished(self):
        self.batch_task = None
        self.refresh_actions()

    def cancel_work(self):
        if self.batch_task:
            self.batch_task.cancelled.set()
            self.batch_status.setText("Canceling batch…")
        elif self.import_task:
            self.import_task.cancelled.set()
        else:
            self.generation += 1
            self.preview_timer.stop()
            if self.preview_task:
                self.preview_task.cancelled.set()
            self.show_preview_status("Preview canceled")
        self.refresh_actions()

    def open_output(self):
        active = self.items.get(self.active_path)
        settings = self.get_settings()
        if settings is None:
            return
        choices = (self.last_folder, export_dir(active[0], settings) if active else None,
                   Path(settings.output_dir) if settings.output_dir else None)
        for path in choices:
            if path is not None and path.is_dir():
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve()))):
                    self.report_error(f"Could not open {path}")
                return
        self.report_error("The output folder will be created when an image is processed.")

    def log(self, message):
        self.messages.append(message)
        if len(self.messages) > 3000:
            self.messages = self.messages[-3000:]

    @Slot(str)
    def report_error(self, message):
        self.log(message)
        self.batch_status.setText("Error · see log")
        self.batch_status.setToolTip(message)

    def show_log(self):
        window = QDialog(self)
        window.setWindowTitle("Processing Log")
        window.resize(740, 440)
        layout = QVBoxLayout(window)
        log = QPlainTextEdit("\n".join(self.messages) or "No messages yet.")
        log.setReadOnly(True)
        layout.addWidget(log)
        layout.addWidget(button("Close", window.accept))
        window.exec()

    def factory_changed(self, name):
        config = FACTORY[name]
        if config is None:
            return
        if name == "Master Palette — Locked":
            if self.current_palette() is None:
                self.report_error("Generate or import a palette first.")
                self.set_preset_label("Custom")
                return
            self.set_fixed(self.current_palette())
        else:
            current = self.get_settings() or Settings()
            defaults = asdict(Settings())
            for key in ("output_dir", "relative", "suffix", "export_act", "export_json", "act_dir",
                        "act_base", "act_timestamp", "per_image_palette", "act_legacy",
                        "acceleration", "blend_original", "processed_mix"):
                defaults[key] = getattr(current, key)
            self.apply_profile({"settings": defaults | config})
        self.set_preset_label(name)

    def profile(self):
        settings = self.collect()
        return {"version": 1, "settings": asdict(settings),
                "palette": self.fixed.to_dict() if self.fixed else None,
                "locked_colors": self.locked}

    def prepare_profile(self, raw):
        if not isinstance(raw, dict):
            raise ValueError("A settings preset must be a JSON object.")
        settings = Settings.from_dict(raw.get("settings", raw)).available_directories()
        fixed = Palette.from_dict(raw["palette"]) if raw.get("palette") else None
        locked = raw.get("locked_colors", [])
        if locked:
            locked = Palette.from_dict({"colors": locked}).colors
        if settings.scope == SCOPES[2] and fixed is None:
            settings = replace(settings, scope=SCOPES[0])
            self.log("This preset has no fixed palette. Switched to per-image generation.")
        return settings, fixed, locked

    def apply_profile(self, raw):
        self.apply_prepared_profile(self.prepare_profile(raw))

    def apply_prepared_profile(self, profile):
        settings, fixed, locked = profile
        self.fixed = fixed if settings.scope == SCOPES[2] else None
        self.shown_palette, self.locked, self.usage = self.fixed, tuple(locked), None
        if settings.scope != SCOPES[2]:
            self.generation_scope = settings.scope
        self.apply_settings(settings)
        self.set_preset_label("Custom")
        self.render_palette()
        self.queue_preview()

    def load_profile(self):
        file, _ = QFileDialog.getOpenFileName(self, "Load settings preset", self.dialog_start("open"), "Settings (*.json)")
        if file:
            try:
                self.apply_profile(json.loads(Path(file).read_text(encoding="utf-8-sig")))
                self.remember_dialog_folder("open", Path(file).parent)
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.report_error(str(error))

    def save_profile(self):
        file, _ = QFileDialog.getSaveFileName(self, "Save settings preset",
                                             self.dialog_start("save", "CelSettings.json"), "Settings (*.json)")
        if file:
            try:
                data = json.dumps(self.profile(), indent=2, ensure_ascii=False) + "\n"
                path = Path(file)
                if path.suffix.lower() != ".json":
                    path = path.with_suffix(".json")
                saved = atomic_unique(path, lambda tmp: tmp.write_text(data, encoding="utf-8"))
                self.remember_dialog_folder("save", saved.parent)
                self.batch_status.setText(f"Saved {saved.name}")
            except (ValueError, OSError) as error:
                self.report_error(str(error))

    def closeEvent(self, event):
        if not self.closing:
            if self.layer_stacks != self.saved_layer_stacks or self.hidden_bases != self.saved_hidden_bases:
                choice = QMessageBox.question(self, "Unsaved layers",
                    "Close without saving the layer changes to your image list?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if choice != QMessageBox.StandardButton.Yes:
                    self.cancel_pending_update()
                    event.ignore()
                    return
            try:
                self.prefs.setValue("profile", json.dumps(self.profile()))
            except ValueError:
                pass
            self.prefs.setValue("dark", self.dark)
            self.prefs.setValue("pick_on_output", self.pick_output.isChecked())
            self.prefs.setValue("geometry", self.saveGeometry())
        self.closing = True
        self.preview_timer.stop()
        running = [task for task in (self.preview_task, self.batch_task, self.import_task) if task]
        for task in running:
            task.cancelled.set()
        if running:
            event.ignore()
            QTimer.singleShot(50, self.close)
        else:
            if hasattr(self, "layer_server"):
                self.layer_server.close()
                self.layer_receiver_lock.unlock()
            super().closeEvent(event)
