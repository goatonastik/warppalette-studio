from dataclasses import replace
import colorsys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog,
                              QGridLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from .batch import atomic_unique
from .combiner import ColorCombiner
from .controls import button, label, row, scroll
from .palette import Palette
from .settings import SCOPES

class PaletteEditor:
    def build_right(self):
        panel = QWidget()
        panel.setMinimumWidth(220)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 0, 0, 0)
        self.palette_heading = label("Palette", "heading")
        layout.addWidget(self.palette_heading)
        self.palette_caption = label("", "muted")
        self.palette_caption.setWordWrap(True)
        layout.addWidget(self.palette_caption)
        self.freeze = QCheckBox("Lock entire palette")
        self.freeze.setToolTip("Freeze all colors for preview and exports.")
        self.freeze.toggled.connect(self.freeze_palette)
        layout.addWidget(self.freeze)
        self.swatches = QWidget()
        self.swatches.setObjectName("paletteWell")
        holder = QVBoxLayout(self.swatches)
        holder.setContentsMargins(5, 6, 5, 6)
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        holder.addLayout(self.grid)
        holder.addStretch()
        self.swatch_scroll = scroll(self.swatches)
        layout.addWidget(self.swatch_scroll, 1)
        self.swatch_info = label("", "muted")
        self.swatch_info.setWordWrap(True)
        layout.addWidget(self.swatch_info)
        self.edit_swatch = button("Edit…", self.edit_color)
        self.add_swatch = button("Add…", self.add_color)
        self.delete_swatch = button("Delete", self.delete_color)
        layout.addWidget(row(self.edit_swatch, self.add_swatch, self.delete_swatch))
        self.pick_swatch = QPushButton("Color Picker")
        self.pick_swatch.setCheckable(True)
        self.pick_swatch.setToolTip("Sample the exact RGB of a visible pixel from the original keyframe.")
        self.pick_target = None
        self.pick_swatch.clicked.connect(lambda: self.toggle_image_pick("palette"))
        self.pick_escape = QShortcut(QKeySequence("Esc"), self)
        self.pick_escape.setEnabled(False)
        self.pick_escape.activated.connect(self.cancel_image_pick)
        self.preview.changed.connect(self.sync_image_picker)
        self.preview.color_picked.connect(self.add_picked_color)
        layout.addWidget(self.pick_swatch)
        self.pick_output = QCheckBox("Pick on output view")
        self.pick_output.setChecked(self.prefs.value("pick_on_output", False, type=bool))
        self.pick_output.setToolTip("Click the processed image to sample the original color at that same pixel. "
                                   "Also applies to Color Combiner A and B.")
        self.pick_output.toggled.connect(self.change_pick_view)
        layout.addWidget(self.pick_output)
        self.color_lock = QCheckBox("Lock selected color")
        self.color_lock.setToolTip("Keep the selected swatch when generating a new palette.")
        self.color_lock.toggled.connect(self.toggle_lock)
        layout.addWidget(self.color_lock)
        self.combiner = ColorCombiner(self.add_mix)
        self.combiner.endpoint_requested.connect(self.toggle_image_pick)
        self.combiner.changed.connect(self.mix_updated)
        layout.addWidget(self.combiner)
        sort = QComboBox()
        sort.addItems(("Sort palette", "Frequency", "Luminance", "Hue"))
        sort.currentIndexChanged.connect(lambda index: self.sort_palette(sort, index))
        layout.addWidget(sort)
        layout.addWidget(row(button("Import…", self.import_palette),
                             button("Save…", self.save_palette), button("Reset", self.reset_palette)))
        return panel

    def current_palette(self):
        return self.fixed or self.shown_palette

    def select_swatch(self, index):
        self.swatch_index = index
        self.sync_palette_buttons()
        self.highlight_swatches()

    def highlight_swatches(self):
        palette = self.current_palette()
        if palette is None:
            return
        for index, rgb in enumerate(palette.colors):
            item = self.grid.itemAt(index)
            if item is None:
                continue
            swatch = item.widget()
            color = QColor(*rgb)
            edge = "#70d9cc" if index == self.swatch_index else "#7b8494"
            stroke = 3 if index == self.swatch_index else 1
            text = "#161a21" if color.lightness() >= 128 else "#ffffff"
            swatch.setStyleSheet(f"background: {color.name()}; color: {text}; padding: 0;"
                                 f"border: {stroke}px solid {edge}; border-radius: 4px;")
            swatch.setText("•" if palette.locked[index] else "")
            swatch.setToolTip(f"{color.name().upper()}  RGB {rgb}"
                              + (" · Locked" if palette.locked[index] else ""))

    def render_palette(self):
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        palette = self.current_palette()
        if palette:
            self.swatch_index = min(self.swatch_index, len(palette.colors) - 1)
            for index, rgb in enumerate(palette.colors):
                swatch = button("", lambda _, i=index: self.select_swatch(i))
                swatch.setFixedHeight(31)
                swatch.setMinimumWidth(27)
                swatch.setAccessibleName(f"Swatch {index+1} {QColor(*rgb).name()}")
                self.grid.addWidget(swatch, index // 5, index % 5)
        self.highlight_swatches()
        self.sync_palette_buttons()

    def sync_palette_buttons(self):
        palette = self.current_palette()
        count = len(palette.colors) if palette else 0
        target = self.controls["colors"].value()
        fixed = self.controls["scope"].currentText() == SCOPES[2]
        summary = f"{count} fixed palette entries" if fixed else f"{target} target · {count} entries"
        note = "Unlock the palette to change the target." if fixed else (
            "All visible RGB uses the palette." if self.controls["strict_palette"].isChecked()
            else "Protected ink and edges can add RGB values.")
        self.palette_caption.setText(f"{summary}\n{note}")
        for control in self.generated_color_controls:
            control.setEnabled(not fixed)
        self.freeze.blockSignals(True)
        self.freeze.setEnabled(bool(palette))
        self.freeze.setChecked(fixed and self.fixed is not None)
        self.freeze.blockSignals(False)
        self.edit_swatch.setEnabled(bool(count))
        self.delete_swatch.setEnabled(count > 1)
        self.add_swatch.setEnabled(count < 256)
        self.sync_image_picker()
        self.color_lock.blockSignals(True)
        self.color_lock.setEnabled(bool(count))
        if count and self.swatch_index < count:
            index = self.swatch_index
            rgb = palette.colors[index]
            self.color_lock.setChecked(palette.locked[index])
            shown = f"{QColor(*rgb).name().upper()}  ·  RGB {rgb}"
            if self.usage is not None and len(self.usage) == count:
                total = int(self.usage.sum())
                pixel_count = int(self.usage[index])
                shown += f"\n{pixel_count:,} mapped pixels · {(pixel_count/total if total else 0):.1%}"
            self.swatch_info.setText(shown)
        else:
            self.color_lock.setChecked(False)
            self.swatch_info.setText("No swatches available")
        self.color_lock.blockSignals(False)
        for key in ("algorithm", "frequent", "force_black", "force_white"):
            self.controls[key].setEnabled(not fixed)

    def set_fixed(self, palette):
        self.fixed = palette
        self.shown_palette = palette
        self.locked = tuple(rgb for rgb, locked in zip(palette.colors, palette.locked) if locked)
        self.usage = None
        self.controls["scope"].setCurrentText(SCOPES[2])
        self.render_palette()
        self.queue_preview()

    def freeze_palette(self, enabled):
        if enabled and self.current_palette():
            self.set_fixed(self.current_palette())
        elif not enabled:
            self.fixed = None
            self.controls["scope"].setCurrentText(self.generation_scope)
            self.render_palette()
            self.queue_preview()

    def edit_color(self):
        palette = self.current_palette()
        if palette is None:
            return
        colors = list(palette.colors)
        index = self.swatch_index
        color = QColorDialog.getColor(QColor(*colors[index]), self, "Edit swatch")
        if color.isValid():
            colors[index] = color.getRgb()[:3]
            self.set_fixed(replace(palette, colors=tuple(colors)))

    def add_color(self):
        color = QColorDialog.getColor(QColor("#b58272"), self, "Add swatch")
        if color.isValid():
            self.append_color(color.getRgb()[:3])

    def append_color(self, rgb):
        palette = self.current_palette()
        if palette is None:
            self.swatch_index = 0
            self.set_fixed(Palette((rgb,), (True,)))
        elif len(palette.colors) < 256:
            self.swatch_index = len(palette.colors)
            self.set_fixed(palette.with_locked_color(rgb))

    def sync_image_picker(self):
        palette = self.current_palette()
        image_available = self.preview.original is not None
        available = image_available and (palette is None or len(palette.colors) < 256)
        if not image_available or (self.pick_target == "palette" and not available):
            self.cancel_image_pick()
        self.pick_swatch.setEnabled(available)
        self.combiner.set_picker(self.pick_target, image_available)
        self.sync_mix_controls()

    def toggle_image_pick(self, target):
        self.set_image_pick(None if self.pick_target == target else target)

    def set_image_pick(self, target):
        if target is not None:
            self.preview_tabs.setCurrentIndex(0)
        self.pick_target = target
        enabled = target is not None
        self.preview.set_color_picking(enabled, show_output=self.pick_output.isChecked())
        self.pick_swatch.setChecked(target == "palette")
        self.pick_swatch.setText("Cancel Color Picker" if target == "palette" else "Color Picker")
        self.combiner.set_picker(target, self.preview.original is not None)
        self.pick_escape.setEnabled(enabled)
        self.mode.setEnabled(not enabled)
        self.preview_status.setVisible(not enabled)
        title = f"{target} · " if target in ("A", "B") else ""
        guide = "Click output to sample original" if self.preview.pick_on_output else "Click original to sample"
        self.pick_hint.setText(f"{title}{guide} · Esc to cancel")
        self.pick_hint.setVisible(enabled)

    def change_pick_view(self):
        if self.pick_target is not None:
            self.set_image_pick(self.pick_target)

    def cancel_image_pick(self):
        if self.pick_target is not None:
            self.set_image_pick(None)

    def add_picked_color(self, color):
        target = self.pick_target
        self.cancel_image_pick()
        rgb = color.getRgb()[:3]
        if target in ("A", "B"):
            self.combiner.set_color(target, rgb)
            return
        palette = self.current_palette()
        if palette is not None and rgb in palette.colors:
            self.select_swatch(palette.colors.index(rgb))
        else:
            self.append_color(rgb)
        QTimer.singleShot(0, self.reveal_selected_swatch)

    def sync_mix_controls(self):
        palette = self.current_palette()
        rgb = self.combiner.rgb()
        ready = palette is not None and (self.fixed is not None or self.preview_current)
        can_add = ready and rgb is not None and len(palette.colors) < 256 and rgb not in palette.colors
        self.combiner.add_button.setEnabled(can_add)
        if rgb is not None and palette is not None and rgb in palette.colors:
            tip = "This color is already in the palette."
        elif palette is not None and len(palette.colors) >= 256:
            tip = "The palette already has 256 colors."
        else:
            tip = "Add the mix as a locked swatch."
        self.combiner.add_button.setToolTip(tip)

    def mix_updated(self):
        if self.combiner.preview_rgb() != self.requested_mix:
            self.queue_preview()
        else:
            self.sync_mix_controls()

    def add_mix(self):
        if self.combiner.add_button.isEnabled():
            self.append_color(self.combiner.rgb())
            QTimer.singleShot(0, self.reveal_selected_swatch)

    def reveal_selected_swatch(self):
        item = self.grid.itemAt(self.swatch_index)
        if item is not None:
            self.swatch_scroll.ensureWidgetVisible(item.widget())

    def delete_color(self):
        palette = self.current_palette()
        if palette and len(palette.colors) > 1:
            self.set_fixed(palette.reordered(i for i in range(len(palette.colors))
                                             if i != self.swatch_index))

    def toggle_lock(self, enabled):
        palette = self.current_palette()
        if palette is None:
            return
        new = list(palette.locked)
        new[self.swatch_index] = enabled
        updated = replace(palette, locked=tuple(new))
        locked = tuple(dict.fromkeys(rgb for rgb, on in zip(updated.colors, new) if on))
        if self.controls["scope"].currentText() == SCOPES[2]:
            self.set_fixed(updated)
        else:
            self.shown_palette, self.locked = updated, locked
            self.render_palette()
            self.queue_preview()

    def sort_palette(self, combo, index):
        palette = self.current_palette()
        if index == 0:
            return
        combo.blockSignals(True)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)
        if palette is None:
            return
        usage = self.usage
        def sort_key(i):
            rgb = palette.colors[i]
            if index == 1:
                return -int(usage[i]) if usage is not None and len(usage) == len(palette.colors) else i
            if index == 2:
                return sum(a*b for a, b in zip(rgb, (.2126, .7152, .0722)))
            return colorsys.rgb_to_hsv(*(channel/255 for channel in rgb))
        self.set_fixed(palette.reordered(sorted(range(len(palette.colors)), key=sort_key)))

    def reset_palette(self):
        self.fixed, self.shown_palette, self.locked, self.usage = None, None, (), None
        if self.controls["scope"].currentText() == SCOPES[2]:
            self.controls["scope"].setCurrentText(SCOPES[0])
        self.render_palette()
        self.queue_preview()

    def import_palette(self):
        name, _ = QFileDialog.getOpenFileName(self, "Import palette", self.dialog_start("open"), "Palette files (*.act *.json)")
        if name:
            try:
                self.set_fixed(Palette.read(Path(name)))
                self.remember_dialog_folder("open", Path(name).parent)
            except (OSError, ValueError, TypeError) as error:
                QMessageBox.warning(self, "Could not import palette", str(error))

    def save_palette(self):
        palette = self.current_palette()
        if palette is None:
            self.report_error("Generate or import a palette first.")
            return
        name, chosen = QFileDialog.getSaveFileName(self, "Save palette", self.dialog_start("save", "MasterPalette"),
                                                   "Adobe Color Table (*.act);;JSON palette (*.json)")
        if not name:
            return
        target = Path(name)
        if target.suffix.lower() not in (".json", ".act"):
            target = target.with_suffix(".json" if chosen.startswith("JSON") else ".act")
        try:
            payload = (palette.json_bytes() if target.suffix.lower() == ".json"
                       else palette.act(self.controls["act_legacy"].isChecked()))
            saved = atomic_unique(target, lambda file: file.write_bytes(payload))
            self.remember_dialog_folder("save", saved.parent)
            self.log(f"Saved {saved}")
            self.batch_status.setText(f"Saved {saved.name}")
        except OSError as error:
            self.report_error(str(error))
