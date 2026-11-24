from dataclasses import asdict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSlider,
    QSpinBox, QToolButton, QWidget)

from .settings import ALGORITHMS, DITHERS, SCOPES, Settings
from .gpu import ACCELERATION
from .dither_modes import (DITHER_GROUPS, GRADIENT_NOISE, KERNELS, NOISE, NOISE_CHANNELS,
                           NONE, PATTERN_ANGLES, PATTERN_MAPPING, PATTERNS)

def label(text, role=None):
    widget = QLabel(text)
    if role:
        widget.setProperty("role", role)
    return widget

def button(title, callback, primary=False):
    widget = QPushButton(title)
    widget.clicked.connect(callback)
    if primary:
        widget.setProperty("role", "primary")
    return widget

def row(*widgets):
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    for widget in widgets:
        layout.addWidget(widget)
    return holder

def scroll(content):
    area = QScrollArea()
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area

class SettingsPanel:
    def section(self, title, expanded=False):
        header = QToolButton()
        header.setObjectName("section")
        header.setText(title)
        header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        header.setCheckable(True)
        header.setChecked(expanded)
        body = QWidget()
        form = QFormLayout(body)
        form.setContentsMargins(4, 4, 2, 5)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        def toggle(on):
            body.setVisible(on)
            header.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        header.toggled.connect(toggle)
        toggle(expanded)
        self.sections.addWidget(header)
        self.sections.addWidget(body)
        return form

    def field(self, form, key, title, choices=None, *, slider=False, folder=False, tip=""):
        default = getattr(Settings(), key)
        if choices and isinstance(choices[0], str):
            widget = QComboBox()
            widget.addItems(choices)
            widget.setCurrentText(default)
            widget.currentIndexChanged.connect(self.settings_changed)
        elif type(default) is bool:
            widget = QCheckBox(title)
            widget.setChecked(default)
            widget.toggled.connect(self.settings_changed)
        elif type(default) is int:
            widget = QSpinBox()
            widget.setRange(*choices)
            widget.setValue(default)
            widget.valueChanged.connect(self.settings_changed)
        else:
            widget = QLineEdit(default)
            widget.textChanged.connect(self.settings_changed)
        widget.setToolTip(tip)
        widget.setAccessibleName(title)
        self.controls[key] = widget
        target = widget
        if slider:
            scale = QSlider(Qt.Orientation.Horizontal)
            scale.setRange(*choices)
            scale.setValue(default)
            scale.setAccessibleName(title)
            scale.setToolTip(tip)
            scale.valueChanged.connect(widget.setValue)
            widget.valueChanged.connect(scale.setValue)
            target = row(scale, widget)
        elif folder:
            target = row(widget, button("Browse…", lambda: self.browse_output(widget)))
        elif key == "ink_override":
            target = row(widget, button("Pick…", lambda: self.pick_ink(widget)))
        if type(default) is bool:
            form.addRow(target)
        else:
            form.addRow(title, target)
        return widget

    def make_settings(self):
        q = self.section("Color Quantization", True)
        colors = self.field(q, "colors", "Target colors", (2, 256), slider=True)
        quick = QComboBox()
        quick.addItems(["Quick counts…", "4", "8", "12", "16", "24", "32", "64", "128", "256"])
        def choose_count(index):
            if index:
                colors.setValue(int(quick.currentText()))
                quick.setCurrentIndex(0)
        quick.currentIndexChanged.connect(choose_count)
        q.addRow(quick)
        self.generated_color_controls = (colors.parentWidget(), quick)
        self.field(q, "algorithm", "Algorithm", ALGORITHMS)
        self.field(q, "scope", "Palette scope", SCOPES)
        self.field(q, "strict_palette", "Use only palette colors",
                   tip="Limit visible RGB to the palette, including ink and soft edges. "
                       "This setting only changes RGB.")
        self.field(q, "frequent", "Weight frequent colors")
        self.field(q, "force_black", "Force black into generated palette")
        self.field(q, "force_white", "Force white into generated palette")
        d = self.section("Dithering")
        enabled = self.field(d, "dither_enabled", "Enable",
                             tip="Turn dithering on or off while keeping the selected method and settings.")
        method = self.field(d, "dither", "Method", DITHERS)
        method.blockSignals(True)
        method.clear()
        for index, group in enumerate(DITHER_GROUPS):
            if index:
                method.insertSeparator(method.count())
            method.addItems(group)
        method.blockSignals(False)
        self.field(d, "strength", "Strength %", (0, 100), slider=True,
                   tip="Scales diffusion, RGB perturbation, or palette-pair coverage. 0% disables dithering.")
        self.field(d, "seed", "Random seed", (0, 2**31-1))
        self.field(d, "noise_channels", "Noise channels", NOISE_CHANNELS,
                   tip="Shared noise shifts all RGB channels together. Independent noise can create chromatic grain.")
        self.field(d, "perturbation_range", "Perturbation range", (1, 255),
                   tip="Peak-to-peak RGB change at full strength. A range of 96 gives up to ±48 RGB levels.")
        self.field(d, "pattern_mapping", "Pattern mapping", PATTERN_MAPPING,
                   tip="Palette-pair blending varies dot coverage between nearby colors across a gradient.")
        self.field(d, "pattern_scale", "Pattern cell size", (1, 16),
                   tip="Scale the pattern in original-image pixels. Inspect at 100% to see the pattern.")
        self.field(d, "pattern_angle", "Pattern angle", PATTERN_ANGLES)
        self.field(d, "pattern_x", "Pattern X offset", (-4096, 4096))
        self.field(d, "pattern_y", "Pattern Y offset", (-4096, 4096))
        self.field(d, "serpentine", "Serpentine error diffusion")
        self.field(d, "colored_only", "Dither only colored regions")
        self.field(d, "exclude_ink", "Exclude protected ink from dither")
        self.field(d, "exclude_transparent", "Exclude fully transparent pixels")
        barrier = self.field(d, "edge_barrier", "Block diffusion across alpha boundaries")
        self.field(d, "alpha_tolerance", "Alpha tolerance", (0, 255),
                   tip="Allow diffusion across this many alpha steps. Fully transparent pixels remain a separate region.")
        enabled.toggled.connect(self.sync_dither_controls)
        method.currentTextChanged.connect(self.sync_dither_controls)
        self.controls["pattern_mapping"].currentTextChanged.connect(self.sync_dither_controls)
        barrier.toggled.connect(self.sync_dither_controls)
        self.sync_dither_controls()
        ink = self.section("Ink Protection")
        self.field(ink, "protect_ink", "Protect dark ink")
        self.field(ink, "preserve_black", "Preserve pure-black pixels")
        self.field(ink, "threshold", "Darkness threshold", (0, 254))
        self.field(ink, "feather", "Feathering", (0, 100))
        self.field(ink, "ink_strength", "Protection %", (0, 100), slider=True)
        self.field(ink, "ink_override", "Ink override").setPlaceholderText("Original RGB")
        ink.addRow(button("Preview Ink Mask", self.show_ink_mask))
        t = self.section("Transparency")
        lock_alpha = self.field(t, "lock_alpha", "Lock original transparency",
                                tip="Keep every source alpha value in the processed preview and export. "
                                    "Unlock to use opacity correction. An enabled Transparency Fixer takes priority.")
        stack = self.field(t, "double_opacity", "Double up opacity",
                           tip="Stack the image over a copy of itself. Fully transparent pixels stay transparent.")
        solid = self.field(t, "solid_from", "Make solid from", (1, 100),
                           tip="Pixels at or above this original opacity become fully opaque. "
                               "Set to 100% to use two-copy blending alone.")
        solid.setSuffix("%")
        def update_opacity_controls():
            unlocked = not lock_alpha.isChecked()
            stack.setEnabled(unlocked)
            solid.setEnabled(unlocked and stack.isChecked())
        lock_alpha.toggled.connect(update_opacity_controls)
        stack.toggled.connect(update_opacity_controls)
        update_opacity_controls()
        self.field(t, "min_alpha", "Sampling alpha", (1, 255))
        self.field(t, "exclude_low_alpha", "Exclude low-alpha palette samples")
        edges = label("The preview background is display only.", "muted")
        edges.setWordWrap(True)
        t.addRow(edges)
        c = self.section("Interior Cleanup")
        self.field(c, "cleanup", "Enable interior cleanup")
        self.field(c, "min_region", "Minimum region size", (1, 4096))
        self.field(c, "speckles", "Speckle reduction %", (0, 100))
        self.field(c, "smoothing", "Region smoothing %", (0, 100))
        o = self.section("Output")
        use_blend = self.field(o, "blend_original", "Blend with original",
                               tip="Mix processed and original RGB. Transparency follows the current alpha settings.")
        blend_amount = self.field(o, "processed_mix", "Processed mix %", (0, 100), slider=True,
                                  tip="100% shows all processed color. 0% keeps the original RGB.")
        blend_row = blend_amount.parentWidget()
        blend_row.setEnabled(use_blend.isChecked())
        use_blend.toggled.connect(blend_row.setEnabled)
        self.field(o, "acceleration", "Acceleration", ACCELERATION,
                   tip="DirectCompute accelerates palette matching when available. "
                       "Classic error diffusion uses the CPU.")
        self.field(o, "output_dir", "Custom output", folder=True).setPlaceholderText("CelFlat beside source")
        self.field(o, "relative", "Preserve folder structure")
        self.field(o, "suffix", "Filename suffix")
        self.field(o, "export_act", "Save Palette as ACT")
        self.field(o, "export_json", "Export JSON palette")
        self.field(o, "act_dir", "ACT folder", folder=True).setPlaceholderText("Processed output folder")
        self.field(o, "act_base", "Palette base filename")
        self.field(o, "act_timestamp", "Add timestamp to ACT filename")
        self.field(o, "per_image_palette", "Export a palette per image")
        self.field(o, "act_legacy", "Legacy ACT format (768 bytes)")
        o.addRow(button("Open Output Folder", self.open_output))

    def sync_dither_controls(self):
        enabled = self.controls["dither_enabled"].isChecked()
        picker = self.controls["dither"]
        picker.setEnabled(enabled)
        method = picker.currentText() if enabled else NONE
        diffusion, pattern, noise = method in KERNELS, method in PATTERNS, method in NOISE
        self.controls["strength"].parentWidget().setEnabled(method != NONE)
        self.controls["seed"].setEnabled(noise)
        self.controls["noise_channels"].setEnabled(noise and method != GRADIENT_NOISE)
        self.controls["perturbation_range"].setEnabled(
            noise or (pattern and self.controls["pattern_mapping"].currentText() == PATTERN_MAPPING[0]))
        for name in ("pattern_mapping", "pattern_scale", "pattern_angle", "pattern_x", "pattern_y"):
            self.controls[name].setEnabled(pattern)
        for name in ("serpentine", "edge_barrier"):
            self.controls[name].setEnabled(diffusion)
        self.controls["alpha_tolerance"].setEnabled(diffusion and self.controls["edge_barrier"].isChecked())
        for name in ("colored_only", "exclude_ink", "exclude_transparent"):
            self.controls[name].setEnabled(method != NONE)

    def collect(self):
        values = {}
        for name, widget in self.controls.items():
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, QComboBox):
                value = widget.currentText()
            elif isinstance(widget, QSpinBox):
                value = widget.value()
            else:
                value = widget.text().strip()
            values[name] = value
        return Settings.from_dict(values)

    def apply_settings(self, settings):
        self.applying = True
        try:
            for name, value in asdict(settings).items():
                widget = self.controls[name]
                if isinstance(widget, QCheckBox):
                    widget.setChecked(value)
                elif isinstance(widget, QComboBox):
                    widget.setCurrentText(value)
                elif isinstance(widget, QSpinBox):
                    widget.setValue(value)
                else:
                    widget.setText(value)
        finally:
            self.applying = False

    def browse_output(self, widget):
        path = QFileDialog.getExistingDirectory(self, "Choose folder", widget.text() or self.dialog_start("save"))
        if path:
            widget.setText(path)

    def pick_ink(self, widget):
        color = QColorDialog.getColor(QColor(widget.text() or "#211d26"), self, "Ink override RGB")
        if color.isValid():
            widget.setText(color.name())
