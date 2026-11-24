from dataclasses import replace
import os
from pathlib import Path
import re

import numpy as np
from PIL import Image
from PySide6.QtCore import QLockFile, QSignalBlocker, Qt, QTimer
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QLabel, QListWidget, QListWidgetItem, QSpinBox,
                                QVBoxLayout, QWidget)

from .controls import button, row
from .batch import Input
from .engine import Frame, FrameCache
from .session import Layer


class LayerFrames(FrameCache):
    """A processing snapshot of the layer stacks for the current image list."""

    def __init__(self, source, stacks, hidden_bases=()):
        super().__init__(budget=80 * 1024**2)
        self.source = source
        self.stacks = dict(stacks)
        self.hidden_bases = frozenset(hidden_bases)

    def visible(self, path):
        return tuple(layer for layer in self.stacks.get(path, ()) if layer.visible and layer.opacity)

    def key(self, path):
        base = self.source.key(path)
        layers = self.visible(path)
        return (base, path in self.hidden_bases, tuple((self.source.key(layer.path), layer.opacity) for layer in layers))

    def read(self, path):
        base = self.source.load(path)
        image = Image.fromarray(base.rgba)
        if path in self.hidden_bases:
            image = Image.new("RGBA", image.size)
        for layer in self.visible(path):
            overlay = Image.fromarray(self.source.load(layer.path).rgba)
            if overlay.size != image.size:
                raise ValueError(f"Layer dimensions differ from the base image: {layer.path.name}")
            if layer.opacity < 100:
                opacity = layer.opacity
                overlay.putalpha(overlay.getchannel("A").point([(n * opacity + 50) // 100 for n in range(256)]))
            image = Image.alpha_composite(image, overlay)
        rgba = np.array(image)
        rgba.flags.writeable = False
        return Frame(rgba, base.metadata)

    def load(self, path):
        return super().load(path) if path in self.hidden_bases or self.visible(path) else self.source.load(path)


class LayerTools:
    def build_layers(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        combined = self.update_product == "Combined"
        layout.addWidget(QLabel("Bottom to top" if combined else "Layers for the selected image · bottom to top"))
        self.layer_list = QListWidget()
        if combined:
            self.layer_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            self.layer_list.setDefaultDropAction(Qt.DropAction.MoveAction)
            self.layer_list.itemChanged.connect(self.toggle_layer_item)
            self.layer_list.model().rowsMoved.connect(self.reorder_palette_layers)
        self.layer_list.currentRowChanged.connect(self.sync_layer_controls)
        layout.addWidget(self.layer_list, 1)
        self.layer_add = button("Add layers…" if combined else "Import as Layer…", self.choose_layer)
        self.layer_remove = button("Remove", lambda: self.change_layer("remove"))
        self.layer_raise = button("Raise", lambda: self.change_layer("raise"))
        self.layer_lower = button("Lower", lambda: self.change_layer("lower"))
        if combined:
            layout.addWidget(row(self.layer_add, self.layer_remove))
            layout.addWidget(row(self.layer_raise, self.layer_lower))
        else:
            layout.addWidget(row(self.layer_add, self.layer_remove, self.layer_raise, self.layer_lower))
        self.layer_visible = QCheckBox("Visible")
        self.layer_visible.toggled.connect(lambda _: self.change_layer("style"))
        self.layer_opacity = QSpinBox()
        self.layer_opacity.setRange(0, 100)
        self.layer_opacity.setSuffix("%")
        self.layer_opacity.setKeyboardTracking(False)
        self.layer_opacity.valueChanged.connect(lambda _: self.change_layer("style"))
        layout.addWidget(row(self.layer_visible, QLabel("Opacity"), self.layer_opacity))
        return panel

    def set_layer_stacks(self, stacks, hidden_bases=None):
        if hidden_bases is not None:
            self.hidden_bases = frozenset(hidden_bases)
        self.layer_stacks = dict(stacks)
        self.frames = LayerFrames(self.original_frames, self.layer_stacks, self.hidden_bases)

    def sync_layers(self, selected=None):
        with QSignalBlocker(self.layer_list):
            self.layer_list.clear()
            if self.active_path:
                self.add_layer_item(self.active_path.name + " · base", 0, self.active_path not in self.hidden_bases)
                for index, layer in enumerate(self.layer_stacks.get(self.active_path, ()), 1):
                    self.add_layer_item(layer.name or layer.path.name, index, layer.visible)
                self.layer_list.setCurrentRow(self.layer_list.count() - 1 if selected is None else selected)
        self.sync_layer_controls()

    def add_layer_item(self, name, position, visible):
        combined = self.update_product == "Combined"
        item = QListWidgetItem(name if combined or visible else name + " (hidden)")
        if combined:
            item.setData(Qt.ItemDataRole.UserRole, position)
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            flags &= ~Qt.ItemFlag.ItemIsDropEnabled
            if position == 0:
                flags &= ~Qt.ItemFlag.ItemIsDragEnabled
            item.setFlags(flags)
            item.setCheckState(Qt.CheckState.Checked if visible else Qt.CheckState.Unchecked)
        self.layer_list.addItem(item)

    def toggle_layer_item(self, item):
        active = self.active_path
        position = item.data(Qt.ItemDataRole.UserRole)
        layers = self.layer_stacks.get(active, ())
        if active is None or type(position) is not int or not 0 <= position <= len(layers):
            return
        checked = item.checkState() == Qt.CheckState.Checked
        previous = active not in self.hidden_bases if position == 0 else layers[position - 1].visible
        if checked == previous:
            return

        def commit():
            if self.active_path != active or self.layer_stacks.get(active, ()) != layers:
                return
            if self.batch_task or self.import_task or self.closing:
                self.sync_layers(self.layer_list.currentRow())
                return
            self.layer_list.setCurrentRow(position)
            self.layer_visible.setChecked(checked)

        QTimer.singleShot(0, self, commit)

    def reorder_palette_layers(self, *_):
        active = self.active_path
        layers = self.layer_stacks.get(active, ())
        order = [self.layer_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.layer_list.count())]
        selected = self.layer_list.currentRow()
        def commit():
            if self.active_path != active or self.layer_stacks.get(active, ()) != layers:
                return
            if (self.batch_task or self.import_task or self.closing or len(order) != len(layers) + 1 or order[0] != 0
                    or set(order) != set(range(len(layers) + 1))):
                self.sync_layers(selected)
            else:
                self.update_layers([layers[i - 1] for i in order[1:]], selected)

        QTimer.singleShot(0, self, commit)

    def sync_layer_controls(self, _=-1):
        layers = self.layer_stacks.get(self.active_path, ())
        index = self.layer_list.currentRow() - 1
        idle = not (self.batch_task or self.import_task or self.closing)
        editable = idle and 0 <= index < len(layers)
        base_selected = idle and self.active_path is not None and index == -1
        self.layer_add.setEnabled(idle and self.active_path is not None)
        self.import_layer_action.setEnabled(self.layer_add.isEnabled())
        self.layer_raise.setEnabled(editable and index < len(layers) - 1)
        self.layer_lower.setEnabled(editable and index > 0)
        for control in (self.layer_remove, self.layer_opacity):
            control.setEnabled(editable)
        self.layer_visible.setEnabled(editable or base_selected)
        with QSignalBlocker(self.layer_opacity), QSignalBlocker(self.layer_visible):
            has_overlay = 0 <= index < len(layers)
            self.layer_opacity.setValue(layers[index].opacity if has_overlay else 100)
            self.layer_visible.setChecked(layers[index].visible if has_overlay else
                                          self.active_path is not None and self.active_path not in self.hidden_bases)

    def choose_layer(self):
        if self.active_path is None or self.batch_task or self.import_task or self.closing:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Import as layers", self.dialog_start("open"), "PNG images (*.png)")
        if paths:
            self.remember_dialog_folder("open", Path(paths[0]).parent)
        self.import_layer_paths(paths)

    def import_layer_paths(self, paths):
        if paths:
            try:
                self.add_layers(tuple(Layer(Path(path).resolve(), name=Path(path).name) for path in paths))
            except (OSError, ValueError, Image.DecompressionBombError) as error:
                self.report_error(str(error))

    def add_layer(self, source, name=""):
        self.add_layers((Layer(source, name=name or source.name),))

    def add_layers(self, additions, *, selected=None):
        if self.import_task or self.batch_task or self.closing:
            raise ValueError("Wait for Cell Palette Studio to finish its current task.")
        if self.active_path is None:
            raise ValueError("Select a base image in Cell Palette Studio first.")
        layers = self.layer_stacks.get(self.active_path, ())
        if len(layers) + len(additions) > 64:
            raise ValueError("This image has reached the 64-layer limit.")
        base = self.original_frames.load(self.active_path)
        for layer in additions:
            added = self.original_frames.load(layer.path)
            if base.rgba.shape != added.rgba.shape:
                height, width = base.rgba.shape[:2]
                raise ValueError(f"The layer must match the selected image size ({width} × {height}).")
        self.update_layers((*layers, *additions), len(layers) + len(additions) if selected is None else selected)
        self.show_layer_panel()
        self.batch_status.setText("Added layer · " + additions[0].name if len(additions) == 1
                                  else f"Added {len(additions)} layers")

    def show_layer_panel(self):
        self.preview_tabs.setCurrentWidget(self.layer_panel)

    def update_layers(self, layers, selected):
        stacks = dict(self.layer_stacks)
        if layers:
            stacks[self.active_path] = tuple(layers)
        else:
            stacks.pop(self.active_path, None)
        self.set_layer_stacks(stacks)
        self.sync_layers(selected)
        self.queue_preview()

    def change_layer(self, operation):
        index = self.layer_list.currentRow() - 1
        if self.batch_task or self.import_task or self.closing:
            return
        if index == -1 and operation == "style" and self.active_path is not None:
            hidden = set(self.hidden_bases)
            if self.layer_visible.isChecked():
                hidden.discard(self.active_path)
            else:
                hidden.add(self.active_path)
            self.set_layer_stacks(self.layer_stacks, hidden)
            self.sync_layers(0)
            self.queue_preview()
            return
        layers = list(self.layer_stacks.get(self.active_path, ()))
        if not 0 <= index < len(layers):
            return
        if operation == "style":
            layers[index] = replace(layers[index], visible=self.layer_visible.isChecked(),
                                    opacity=self.layer_opacity.value())
        elif operation == "remove":
            layers.pop(index)
            index = min(index, len(layers) - 1)
        else:
            destination = index + (1 if operation == "raise" else -1)
            if not 0 <= destination < len(layers):
                return
            layers[index], layers[destination] = layers[destination], layers[index]
            index = destination
        self.update_layers(layers, index + 1)

    def start_layer_receiver(self):
        folder = os.environ.get("LOCALAPPDATA")
        if not folder:
            return
        self.received_layers = Path(folder) / "Warp Studio" / "Palette Layers"
        try:
            self.received_layers.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.log(str(error))
            return
        self.layer_receiver_lock = QLockFile(str(self.received_layers / ".palette-receiver.lock"))
        self.layer_receiver_lock.setStaleLockTime(0)
        self.layer_server = QLocalServer(self)
        self.layer_server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.layer_server.newConnection.connect(self.accept_layer_sender)
        self.layer_receiver_timer = QTimer(self, interval=3000)
        self.layer_receiver_timer.timeout.connect(self.claim_layer_receiver)
        self.claim_layer_receiver()
        self.layer_receiver_timer.start()

    def claim_layer_receiver(self):
        if self.closing or self.layer_server.isListening() or not self.layer_receiver_lock.tryLock(0):
            return
        if not self.layer_server.listen("WarpStudio-CellPaletteStudio-v1"):
            self.layer_receiver_lock.unlock()

    def accept_layer_sender(self):
        while self.layer_server.hasPendingConnections():
            socket = self.layer_server.nextPendingConnection()
            socket.disconnected.connect(socket.deleteLater)
            socket.readyRead.connect(lambda socket=socket: self.read_layer_sender(socket))
            QTimer.singleShot(5000, socket, socket.disconnectFromServer)
            self.read_layer_sender(socket)

    def add_warp_image(self, source):
        if self.import_task or self.batch_task or self.closing:
            raise ValueError("Wait for Palette to finish its current task.")
        if source not in self.items:
            record = self.inspect_image(Input(source, None), lambda _, message: self.log(message))
            if record.status != "Ready":
                raise ValueError("The transferred PNG could not be opened.")
            entry = self.insert_image_row(record)
            self.refresh_file_count()
            self.focus_image(entry)
            self.record_edit()
            self.refresh_actions()
        self.batch_status.setText("Added Warp image · " + source.name)

    def read_layer_sender(self, socket):
        if socket.property("handled") or (not socket.canReadLine() and socket.bytesAvailable() < 38):
            return
        socket.setProperty("handled", True)
        request = bytes(socket.readLine(39)).rstrip(b"\r\n")
        try:
            match = re.fullmatch(rb"([0-9a-f]{32})( new)?", request)
            if match is None:
                raise ValueError("Invalid layer transfer.")
            source = self.received_layers / (match[1].decode("ascii") + ".png")
            if match[2]:
                self.add_warp_image(source)
            elif not any(layer.path == source for layers in self.layer_stacks.values() for layer in layers):
                self.add_layer(source, "Warped keyframe")
            response = "OK"
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            response = str(error).replace("\r", " ").replace("\n", " ")[:400]
        socket.write((response + "\n").encode("utf-8"))
        socket.disconnectFromServer()
