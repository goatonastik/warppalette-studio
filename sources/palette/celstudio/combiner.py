from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QGroupBox, QPushButton, QSlider, QVBoxLayout

from .controls import button, label, row


def mix_rgb(a, b, toward_b):
    return tuple((left * (100 - toward_b) + right * toward_b + 50) // 100
                 for left, right in zip(a, b))


def color_style(rgb):
    if rgb is None:
        return ""
    color = QColor(*rgb)
    text = "#161a21" if color.lightness() >= 128 else "#ffffff"
    return f"background-color: {color.name()}; color: {text}; border-radius: 4px;"


class ColorCombiner(QGroupBox):
    endpoint_requested = Signal(str)
    changed = Signal()

    def __init__(self, add_mix):
        super().__init__("Color Combiner")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 7)
        layout.setSpacing(5)
        self.endpoints = {"A": None, "B": None}
        self.endpoint_buttons = {}
        for endpoint in self.endpoints:
            control = QPushButton(f"{endpoint} · Pick")
            control.setCheckable(True)
            control.setAccessibleName(f"Pick color {endpoint} from original")
            control.setToolTip(f"Sample color {endpoint} from the original image.")
            control.clicked.connect(lambda _, name=endpoint: self.endpoint_requested.emit(name))
            self.endpoint_buttons[endpoint] = control
        layout.addWidget(row(*self.endpoint_buttons.values()))

        self.balance = QSlider(Qt.Orientation.Horizontal)
        self.balance.setRange(0, 100)
        self.balance.setValue(50)
        self.balance.setAccessibleName("Share of color B")
        self.balance.setToolTip("0% B = all A. 100% B = all B.")
        self.ratio = label("50% B", "muted")
        layout.addWidget(row(self.balance, self.ratio))
        self.swatch = label("Pick A and B")
        self.swatch.setMinimumHeight(24)
        self.swatch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.swatch)
        self.live = QCheckBox("Live preview")
        self.live.setChecked(True)
        self.live.setToolTip("Try the mix in the output preview before adding it to the palette.")
        layout.addWidget(self.live)
        self.add_button = button("Add Mix to Palette", add_mix)
        self.add_button.setEnabled(False)
        layout.addWidget(self.add_button)
        self.balance.valueChanged.connect(self.update_mix)
        self.live.toggled.connect(self.changed)

    def set_color(self, endpoint, rgb):
        self.endpoints[endpoint] = rgb
        control = self.endpoint_buttons[endpoint]
        control.setText(f"{endpoint} · {QColor(*rgb).name().upper()}")
        control.setStyleSheet(color_style(rgb))
        self.update_mix()

    def set_picker(self, target, image_available):
        for endpoint, control in self.endpoint_buttons.items():
            control.setEnabled(image_available)
            control.setChecked(endpoint == target)

    def update_mix(self):
        self.ratio.setText(f"{self.balance.value()}% B")
        rgb = self.rgb()
        if rgb is not None:
            self.swatch.setText(QColor(*rgb).name().upper())
            self.swatch.setStyleSheet(color_style(rgb))
        self.changed.emit()

    def rgb(self):
        a, b = self.endpoints.values()
        return mix_rgb(a, b, self.balance.value()) if a is not None and b is not None else None

    def preview_rgb(self):
        return self.rgb() if self.live.isChecked() else None
