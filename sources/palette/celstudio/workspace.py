from dataclasses import replace
import json
from pathlib import Path

from PIL import Image
import numpy as np
from PySide6.QtCore import QItemSelectionModel, QSignalBlocker, Qt, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QLineEdit, QListWidgetItem, QMessageBox, QVBoxLayout)

from .alpha import AlphaFixes
from .controls import button, row
from .engine import check_cancel
from .preview import image_from_rgba
from .session import (EditHistory, EditState, ImageRow, LIST_KIND, STARTUP_MODES,
                       read_document, read_hidden_bases, read_image_list, read_layer_stacks, save_image_list)
from .workers import Task


ROW_ROLE = Qt.ItemDataRole.UserRole + 1
DOCUMENT_ERRORS = (OSError, RuntimeError, ValueError, TypeError, KeyError)


class WorkspaceTools:
    def dialog_start(self, mode, filename=""):
        directory = self.prefs.value(f"lastDialogDirectory/{mode}", "", type=str)
        if directory and Path(directory).is_dir():
            return str(Path(directory) / filename) if filename else directory
        return filename

    def remember_dialog_folder(self, mode, directory):
        self.prefs.setValue(f"lastDialogDirectory/{mode}", str(directory))

    def build_list_controls(self, layout):
        self.open_list_button = button("Open List…", self.choose_image_list)
        self.merge_list_button = button("Merge Lists…", self.choose_merge_image_lists)
        self.merge_list_button.setToolTip("Add images from saved lists to the current list.")
        self.save_list_button = button("Save List…", self.choose_save_image_list)
        layout.addWidget(row(self.open_list_button, self.merge_list_button, self.save_list_button))
        self.recent_lists = QComboBox()
        self.recent_lists.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.recent_lists.setMinimumContentsLength(12)
        self.recent_lists.activated.connect(self.open_recent_list)
        layout.addWidget(self.recent_lists)
        self.save_list_profile = QCheckBox("Save settings with list")
        self.save_list_profile.setToolTip("Include processing settings and the current fixed or locked palette.")
        layout.addWidget(self.save_list_profile)
        self.refresh_recent_lists()

    def refresh_recent_lists(self):
        with QSignalBlocker(self.recent_lists):
            self.recent_lists.clear()
            self.recent_lists.addItem("Recent image lists…")
            for path in self.recent_paths:
                self.recent_lists.addItem(path.stem, path)
                self.recent_lists.setItemData(self.recent_lists.count() - 1, str(path), Qt.ItemDataRole.ToolTipRole)

    def remember_list(self, path):
        self.recent_paths = [path, *(p for p in self.recent_paths if p != path)][:10]
        self.prefs.setValue("recent_image_lists", [str(p) for p in self.recent_paths])
        self.refresh_recent_lists()
        self.refresh_actions()

    def open_recent_list(self, index):
        if index > 0:
            self.open_image_list(self.recent_lists.itemData(index))
            self.recent_lists.setCurrentIndex(0)

    def choose_image_list(self):
        if self.import_task or self.batch_task:
            return
        name, _ = QFileDialog.getOpenFileName(self, "Open image list", self.dialog_start("open"), "Image lists (*.json)")
        if name:
            self.remember_dialog_folder("open", Path(name).parent)
            self.open_image_list(Path(name))

    def choose_merge_image_lists(self):
        if self.import_task or self.batch_task or self.closing:
            return
        names, _ = QFileDialog.getOpenFileNames(self, "Merge image lists", self.dialog_start("open"), "Image lists (*.json)")
        if names:
            self.remember_dialog_folder("open", Path(names[0]).parent)
        self.merge_image_lists(tuple(map(Path, names)))

    def choose_save_image_list(self):
        if not self.items or self.import_task or self.batch_task:
            return
        dialog = QFileDialog(self, "Save image list")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter("Image lists (*.json)")
        dialog.setDefaultSuffix("json")
        directory = self.dialog_start("save")
        if directory:
            dialog.setDirectory(directory)
        if dialog.exec():
            try:
                self.write_image_list(Path(dialog.selectedFiles()[0]))
            except DOCUMENT_ERRORS as error:
                self.report_error(str(error))

    def write_image_list(self, path):
        path = path.resolve()
        profile = self.profile() if self.save_list_profile.isChecked() else None
        save_image_list(path, [record[0] for record in self.items.values()], profile,
                        alpha_fixes=self.alpha_fixes, layer_stacks=self.layer_stacks, hidden_bases=self.hidden_bases)
        self.saved_layer_stacks = dict(self.layer_stacks)
        self.saved_hidden_bases = self.hidden_bases
        self.remember_list(path)
        self.remember_dialog_folder("save", path.parent)
        self.batch_status.setText(f"Saved list · {path.name}")

    def inspect_image(self, item, notify):
        try:
            rgba = self.original_frames.load(item.path).rgba
            h, w = rgba.shape[:2]
            low, high = rgba[..., 3].min(), rgba[..., 3].max()
            alpha = "Opaque" if low == 255 else "Transparent" if high == 0 else "Has alpha"
            thumbnail = Image.fromarray(rgba)
            thumbnail.thumbnail((44, 44))
            icon = image_from_rgba(np.array(thumbnail))
            return ImageRow(item, icon, f"{w} × {h} · {alpha}", "Ready")
        except FileNotFoundError:
            notify("log", f"Missing image: {item.path}")
            return ImageRow(item, None, "Missing PNG", "Missing")
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            notify("log", f"{item.path.name}: {error}")
            return ImageRow(item, None, "Unreadable PNG", "Failed")

    def insert_image_row(self, record):
        item = record.item
        entry = QListWidgetItem()
        if record.thumbnail is not None:
            entry.setIcon(QIcon(QPixmap.fromImage(record.thumbnail)))
        entry.setData(Qt.ItemDataRole.UserRole, item.path)
        entry.setData(ROW_ROLE, record)
        entry.setToolTip(str(item.path))
        self.items[item.path] = (item, entry, record.metadata)
        self.update_item(item.path, record.status)
        self.files.addItem(entry)
        return entry

    def focus_image(self, entry):
        self.files.setCurrentItem(entry, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.files.scrollToItem(entry)
        self.files.setFocus()

    def replace_image_rows(self, rows, focus=None):
        with QSignalBlocker(self.files):
            self.files.clear()
            self.items.clear()
            for record in rows:
                self.insert_image_row(record)
            if focus in self.items:
                self.files.setCurrentItem(self.items[focus][1])
            elif rows:
                index = next((i for i, record in enumerate(rows) if record.status == "Ready"), 0)
                self.files.setCurrentRow(index)
        self.alpha_fixes = (replace(self.alpha_fixes, images=tuple(
            (path, curve) for path, curve in self.alpha_fixes.images if path in self.items))
            if rows else AlphaFixes())
        retained = {path: layers for path, layers in self.layer_stacks.items() if path in self.items}
        hidden = self.hidden_bases.intersection(self.items)
        if retained != self.layer_stacks or hidden != self.hidden_bases:
            self.set_layer_stacks(retained, hidden)
        self.refresh_file_count()
        self.current_changed(self.files.currentItem(), None)

    @staticmethod
    def read_list_contents(path):
        document = read_document(path)
        items, profile = read_image_list(path, document)
        stacks = read_layer_stacks(path, document)
        hidden = read_hidden_bases(path, document)
        alpha = (AlphaFixes.from_list_data(document["alpha_fixer"], path.parent,
                                          (item.path for item in items))
                 if "alpha_fixer" in document else AlphaFixes())
        return items, profile, stacks, hidden, alpha

    def open_image_list(self, path, *, startup=False):
        if self.import_task or self.batch_task or self.closing:
            return
        try:
            path = path.resolve()
            items, raw, layer_stacks, hidden_bases, alpha_fixes = self.read_list_contents(path)
            profile = self.prepare_profile(raw) if raw is not None else None
        except DOCUMENT_ERRORS as error:
            self.report_error(str(error))
            return

        def load(event, notify):
            rows = []
            for item in items:
                check_cancel(event)
                rows.append(self.inspect_image(item, notify))
            check_cancel(event)
            return path, rows, profile, alpha_fixes, layer_stacks, hidden_bases

        self.start_list_import(load, self.image_list_loaded, "Scanning PNGs…", startup=startup)

    def start_list_import(self, load, complete, status, *, startup=False):
        task = Task(load)
        self.import_task = task
        self.startup_import = startup
        task.signals.progress.connect(self.import_progress)
        task.signals.done.connect(complete)
        task.signals.error.connect(self.report_error)
        task.signals.finished.connect(self.import_finished)
        self.batch_status.setText(status)
        self.refresh_actions()
        self.pool.start(task)

    @Slot(object)
    def image_list_loaded(self, result):
        if self.closing or self.import_task.cancelled.is_set():
            return
        path, rows, profile, self.alpha_fixes, layer_stacks, hidden_bases = result
        if profile is not None:
            self.apply_prepared_profile(profile)
        self.set_layer_stacks(layer_stacks, hidden_bases)
        self.saved_layer_stacks = dict(layer_stacks)
        self.saved_hidden_bases = hidden_bases
        self.replace_image_rows(rows)
        self.remember_list(path)
        unavailable = sum(record.status != "Ready" for record in rows)
        self.batch_status.setText(f"{path.stem} · {len(rows)} images · {unavailable} unavailable")

    def merge_image_lists(self, paths):
        if not paths or self.import_task or self.batch_task or self.closing:
            return
        existing = set(self.items)

        def load(event, notify):
            seen = set(existing)
            rows, stacks, hidden, curves = [], {}, set(), {}
            duplicates = 0
            for path in paths:
                check_cancel(event)
                try:
                    items, _, source_stacks, source_hidden, alpha = self.read_list_contents(path.resolve())
                except DOCUMENT_ERRORS as error:
                    raise ValueError(f"{path.name}: {error}") from error
                source_curves = dict(alpha.images)
                for item in items:
                    check_cancel(event)
                    image = item.path
                    if image in seen:
                        duplicates += 1
                        continue
                    seen.add(image)
                    rows.append(self.inspect_image(item, notify))
                    if image in source_stacks:
                        stacks[image] = source_stacks[image]
                    if image in source_hidden:
                        hidden.add(image)
                    if image in source_curves:
                        curves[image] = source_curves[image]
            check_cancel(event)
            return rows, stacks, hidden, curves, duplicates

        self.start_list_import(load, self.image_lists_merged, "Merging image lists…")

    @Slot(object)
    def image_lists_merged(self, result):
        if self.closing or self.import_task.cancelled.is_set():
            return
        rows, stacks, hidden, curves, duplicates = result
        added = {record.item.path for record in rows if record.item.path not in self.items}
        duplicates += len(rows) - len(added)
        rows = [record for record in rows if record.item.path in added]
        if rows:
            with QSignalBlocker(self.files):
                entries = [self.insert_image_row(record) for record in rows]
            merged_stacks = self.layer_stacks | {path: stack for path, stack in stacks.items() if path in added}
            self.set_layer_stacks(merged_stacks, self.hidden_bases | (hidden & added))
            merged_curves = {path: curve for path, curve in curves.items() if path in added} | dict(self.alpha_fixes.images)
            self.alpha_fixes = replace(self.alpha_fixes, images=tuple(merged_curves.items()))
            first_ready = next((entry for entry, record in zip(entries, rows) if record.status == "Ready"), None)
            if first_ready is not None:
                self.focus_image(first_ready)
            elif self.active_path is None:
                self.files.setCurrentItem(entries[0])
            self.refresh_file_count()
        unavailable = sum(record.status != "Ready" for record in rows)
        skipped = "duplicate" if duplicates == 1 else "duplicates"
        status = f"Added {len(rows)} · {duplicates} {skipped} skipped"
        if unavailable:
            status += f" · {unavailable} unavailable"
        self.batch_status.setText(status)

    def capture_edit(self):
        rows = tuple(entry.data(ROW_ROLE) for _, entry, _ in self.items.values())
        return EditState(rows, self.collect(), self.fixed, self.locked, self.generation_scope,
                         self.alpha_fixes, tuple(self.layer_stacks.items()), self.hidden_bases)

    def record_edit(self, group=None):
        if self.import_task or self.restoring_history or self.history is None or self.closing:
            return
        try:
            self.history.record(self.capture_edit(), group)
        except ValueError:
            return
        self.refresh_history_actions()

    def refresh_history_actions(self):
        available = self.history is not None and not (self.import_task or self.batch_task or self.closing)
        self.undo_action.setEnabled(available and self.history.can_step(-1))
        self.redo_action.setEnabled(available and self.history.can_step(1))

    def step_history(self, direction):
        if self.history is None or self.import_task or self.batch_task or self.closing:
            return
        state = self.history.step(direction)
        if state is None:
            return
        self.restoring_history = True
        try:
            self.cancel_image_pick()
            self.fixed, self.locked, self.shown_palette = state.fixed, state.locked, state.fixed
            self.generation_scope = state.generation_scope
            self.alpha_fixes = state.alpha_fixes
            self.set_layer_stacks(state.layer_stacks, state.hidden_bases)
            self.usage = None
            self.apply_settings(state.settings)
            self.set_preset_label("Custom")
            rows = tuple(entry.data(ROW_ROLE) for _, entry, _ in self.items.values())
            if rows != state.rows:
                self.replace_image_rows(state.rows, self.active_path)
            else:
                self.sync_layers()
                self.fixer.configure(self.active_path, self.alpha_fixes)
                self.queue_preview()
            self.render_palette()
        finally:
            self.restoring_history = False
        self.batch_status.setText("Undo" if direction < 0 else "Redo")
        self.refresh_actions()

    def restore_startup(self, use_startup_list):
        mode = self.prefs.value("startup_mode", STARTUP_MODES[1], type=str)
        try:
            if mode == STARTUP_MODES[2]:
                path = Path(self.prefs.value("startup_file", "", type=str)).resolve()
                raw = read_document(path)
                if raw.get("kind") == LIST_KIND:
                    if use_startup_list:
                        self.open_image_list(path, startup=True)
                    elif raw.get("profile") is not None:
                        self.apply_profile(raw["profile"])
                else:
                    self.apply_startup_preset(raw)
            elif mode == STARTUP_MODES[1]:
                raw = self.prefs.value("profile", "", type=str)
                if raw:
                    self.apply_profile(json.loads(raw))
        except DOCUMENT_ERRORS as error:
            self.report_error(f"Startup settings could not load. {error}")
        self.history = EditHistory(self.capture_edit())

    def apply_startup_preset(self, raw):
        if "settings" not in raw and not any(name in self.controls for name in raw):
            raise ValueError("Choose a settings preset or an image list.")
        self.apply_profile(raw)

    def show_startup_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Startup Settings")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        mode = QComboBox()
        mode.addItems(STARTUP_MODES)
        mode.setCurrentText(self.prefs.value("startup_mode", STARTUP_MODES[1], type=str))
        filename = QLineEdit(self.prefs.value("startup_file", "", type=str))

        def browse():
            name, _ = QFileDialog.getOpenFileName(dialog, "Select startup file",
                                                  filename.text(), "Cell Palette Studio files (*.json)")
            if name:
                filename.setText(name)

        picker = row(filename, button("Browse…", browse))
        picker.setEnabled(mode.currentIndex() == 2)
        mode.currentIndexChanged.connect(lambda index: picker.setEnabled(index == 2))
        form.addRow("On launch", mode)
        form.addRow("Startup file", picker)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)

        def save():
            path = filename.text().strip()
            if mode.currentIndex() == 2:
                try:
                    resolved = Path(path).resolve()
                    raw = read_document(resolved)
                    if raw.get("kind") == LIST_KIND:
                        _, profile = read_image_list(resolved, raw)
                        if profile is not None:
                            self.prepare_profile(profile)
                    elif "settings" in raw or any(name in self.controls for name in raw):
                        self.prepare_profile(raw)
                    else:
                        raise ValueError("Choose a settings preset or an image list.")
                    path = str(resolved)
                except DOCUMENT_ERRORS as error:
                    QMessageBox.warning(dialog, "Invalid startup file", str(error))
                    return
            self.prefs.setValue("startup_mode", mode.currentText())
            self.prefs.setValue("startup_file", path)
            self.prefs.sync()
            dialog.accept()

        buttons.accepted.connect(save)
        dialog.resize(510, dialog.sizeHint().height())
        dialog.exec()
