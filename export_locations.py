"""Shared export destinations and the Palette export dialog."""

import os
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout)


EXPORT_EXTENSIONS = {".png", ".jpg", ".webp", ".psd"}


def export_filename(suggested, custom_name, append):
    default_stem, _, extension = suggested.rpartition(".")
    extension = "." + extension.lower()
    if not default_stem or extension not in EXPORT_EXTENSIONS:
        raise ValueError("Choose a supported export format.")
    custom_name = custom_name.strip()
    stem = custom_name or default_stem
    typed_extension = PureWindowsPath(stem).suffix
    if custom_name and typed_extension.lower() in EXPORT_EXTENSIONS | {".jpeg"}:
        stem = stem[:-len(typed_extension)]
    if not stem or stem in (".", ".."):
        raise ValueError("Enter a valid file name.")
    return stem + (append if append.strip() else "") + extension


class ExportLocations:
    def export_locations(self):
        recent = self.prefs.value("exportLocations/recent", [], type=list)
        favorites = self.favorite_export_folders()
        default = self.dialog_start("save") or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        current = next((folder for folder in recent if Path(folder).is_dir()), default)
        return {"folder": current, "recent": recent, "favorites": favorites}

    def favorite_export_folders(self):
        return self.prefs.value("exportLocations/favorites", [], type=list)

    def browse_export_folder(self, current):
        return QFileDialog.getExistingDirectory(self, "Choose export folder", current or self.export_locations()["folder"])

    def toggle_export_favorite(self, current):
        folder = self.export_folder_path(current)
        favorites = self.favorite_export_folders()
        if folder in map(Path, favorites):
            favorites = [other for other in favorites if Path(other) != folder]
        else:
            favorites.append(str(self.existing_export_folder(current)))
        self.prefs.setValue("exportLocations/favorites", favorites)

    @staticmethod
    def export_folder_path(text):
        if not text.strip():
            raise ValueError("Choose an export folder.")
        path = Path(text.strip()).expanduser()
        if not path.is_absolute():
            raise ValueError("Choose an existing folder using its full path.")
        return Path(os.path.abspath(path))

    def existing_export_folder(self, text):
        path = self.export_folder_path(text)
        if not path.is_dir():
            raise ValueError("Choose an existing folder using its full path.")
        return path

    def remember_export_folder(self, folder):
        folder = Path(folder)
        recent = self.export_locations()["recent"]
        self.prefs.setValue("exportLocations/recent", [str(folder), *(item for item in recent if Path(item) != folder)][:10])
        self.remember_dialog_folder("save", folder)

    def export_target(self, folder, filename, *, overwrite=False):
        if (not filename or filename in (".", "..") or PureWindowsPath(filename).is_reserved()
                or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in filename)):
            raise ValueError("Enter a valid file name.")
        path = self.existing_export_folder(folder) / filename
        if path.is_dir():
            raise ValueError("That name belongs to a folder. Choose a different file name.")
        if overwrite and path.exists() and QMessageBox.question(
            self, "Replace export?", f'Replace "{path.name}"?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return None
        return path


class ExportLocationDialog(QDialog):
    def __init__(self, owner, title, name):
        super().__init__(owner)
        self.owner = owner
        self.suggested_name = name
        self.target = None
        self.setWindowTitle(title)
        self.resize(620, 220)
        layout = QVBoxLayout(self)
        rows = QFormLayout()
        layout.addLayout(rows)
        self.name = QLineEdit()
        self.name.setPlaceholderText(name)
        self.append = QLineEdit()
        self.folder = QLineEdit(owner.export_locations()["folder"])
        self.recent = QComboBox()
        self.favorites = QComboBox()
        self.favorite = QPushButton()
        self.favorite.clicked.connect(self.toggle_favorite)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder, 1)
        folder_row.addWidget(browse)
        rows.addRow("Custom file name", self.name)
        rows.addRow("Append to file name", self.append)
        rows.addRow("Export folder", folder_row)
        rows.addRow("Recent locations", self.recent)
        favorite_row = QHBoxLayout()
        favorite_row.addWidget(self.favorites, 1)
        favorite_row.addWidget(self.favorite)
        rows.addRow("Favorite locations", favorite_row)
        self.folder.textChanged.connect(self.update_favorite)
        for combo in self.recent, self.favorites:
            combo.activated.connect(lambda index, box=combo: self.select_location(box, index))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.load_locations()

    def load_locations(self):
        locations = self.owner.export_locations()
        for combo, key in ((self.recent, "recent"), (self.favorites, "favorites")):
            combo.clear()
            combo.addItem("Choose a location…")
            combo.addItems(locations[key])
        self.update_favorite()

    def update_favorite(self):
        try:
            current = self.owner.export_folder_path(self.folder.text())
        except (RuntimeError, ValueError):
            current = None
        favorites = self.owner.favorite_export_folders()
        self.favorite.setText("Remove favorite" if any(Path(path) == current for path in favorites) else "Add favorite")

    def select_location(self, combo, index):
        if index:
            self.folder.setText(combo.itemText(index))
            combo.setCurrentIndex(0)

    def browse(self):
        selected = self.owner.browse_export_folder(self.folder.text())
        if selected:
            self.folder.setText(selected)

    def toggle_favorite(self):
        try:
            self.owner.toggle_export_favorite(self.folder.text())
            self.load_locations()
        except (OSError, RuntimeError, ValueError) as error:
            QMessageBox.warning(self, "Favorite location", str(error))

    def accept(self):
        try:
            name = export_filename(self.suggested_name, self.name.text(), self.append.text())
            self.target = self.owner.export_target(self.folder.text(), name)
        except (OSError, RuntimeError, ValueError) as error:
            QMessageBox.warning(self, "Export image", str(error))
            return
        if self.target is not None:
            super().accept()
