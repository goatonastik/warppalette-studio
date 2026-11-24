from dataclasses import replace

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPalette, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QVBoxLayout, QWidget)

from .alpha import ALPHA_SCOPES, IDENTITY
from .controls import button, label
from .engine import effective_alpha
from .preview import Preview


class CurveEditor(QWidget):
    edited = Signal(object)

    def __init__(self):
        super().__init__()
        self.points = IDENTITY
        self.selected = self.dragging = None
        self.setFixedHeight(180)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Opacity curve, input to output")
        self.setToolTip("Click to add a point. Drag to adjust. Right-click or press Delete to remove.")

    def set_points(self, points):
        self.points = points
        self.selected = self.dragging = None
        self.update()

    def graph(self):
        return QRectF(13, 10, self.width()-24, self.height()-23)

    def position(self, point):
        x, y = point
        rect = self.graph()
        return QPointF(rect.left() + rect.width()*x/255, rect.bottom() - rect.height()*y/255)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.graph()
        palette = self.palette()
        painter.fillRect(rect, palette.color(QPalette.ColorRole.Base))
        painter.setPen(palette.color(QPalette.ColorRole.Mid))
        painter.drawRect(rect)
        for level in (64, 128, 192):
            pos = self.position((level, level))
            painter.drawLine(QPointF(pos.x(), rect.top()), QPointF(pos.x(), rect.bottom()))
            painter.drawLine(QPointF(rect.left(), pos.y()), QPointF(rect.right(), pos.y()))
        painter.setPen(QPen(palette.color(QPalette.ColorRole.Mid), 1, Qt.PenStyle.DashLine))
        painter.drawLine(rect.bottomLeft(), rect.topRight())
        accent = palette.color(QPalette.ColorRole.Highlight)
        painter.setPen(QPen(accent, 2))
        coords = [self.position(point) for point in self.points]
        for start, end in zip(coords, coords[1:]):
            painter.drawLine(start, end)
        for index, pos in enumerate(coords):
            painter.setBrush(accent if index == self.selected else palette.color(QPalette.ColorRole.Base))
            painter.drawEllipse(pos, 4, 4)

    def values(self, pos):
        rect = self.graph()
        return (round((pos.x()-rect.left())*255/rect.width()),
                round((rect.bottom()-pos.y())*255/rect.height()))

    def publish(self, points):
        points = tuple(points)
        if points != self.points:
            self.points = points
            self.edited.emit(points)
        self.update()

    def move_point(self, index, x, y):
        left, right = self.points[index-1], self.points[index+1]
        point = (max(left[0]+1, min(x, right[0]-1)), max(left[1], min(y, right[1])))
        self.publish(self.points[:index] + (point,) + self.points[index+1:])

    def remove_point(self, index):
        if index is not None and 0 < index < len(self.points)-1:
            self.selected = self.dragging = None
            self.publish(self.points[:index] + self.points[index+1:])

    def mousePressEvent(self, event):
        pos = event.position()
        distances = [(self.position(p)-pos).manhattanLength() for p in self.points]
        closest = min(range(len(distances)), key=distances.__getitem__)
        hit = closest if distances[closest] <= 10 else None
        if event.button() == Qt.MouseButton.RightButton:
            self.remove_point(hit)
        elif event.button() == Qt.MouseButton.LeftButton:
            if hit is None and self.graph().contains(pos):
                x, y = self.values(pos)
                for index, (right_x, right_y) in enumerate(self.points[1:], 1):
                    left_x, left_y = self.points[index-1]
                    if left_x < x < right_x:
                        hit = index
                        self.publish(self.points[:index] + ((x, max(left_y, min(y, right_y))),)
                                     + self.points[index:])
                        break
            self.selected = hit
            if hit is not None and 0 < hit < len(self.points)-1:
                self.dragging = hit
            self.update()

    def mouseMoveEvent(self, event):
        if self.dragging is not None:
            self.move_point(self.dragging, *self.values(event.position()))

    def mouseReleaseEvent(self, event):
        self.dragging = None

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Delete:
            self.remove_point(self.selected)
            return
        arrows = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                  Qt.Key.Key_Down: (0, -1), Qt.Key.Key_Up: (0, 1)}
        if key in arrows and self.selected is not None and 0 < self.selected < len(self.points)-1:
            dx, dy = arrows[key]
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            x, y = self.points[self.selected]
            self.move_point(self.selected, x + dx*step, y + dy*step)
        else:
            super().keyPressEvent(event)


def mask_image(alpha):
    pixels = np.ascontiguousarray(alpha)
    h, w = pixels.shape
    return QImage(pixels.data, w, h, w, QImage.Format.Format_Grayscale8).copy()


class TransparencyFixer(QWidget):
    scope_changed = Signal(str)
    curve_changed = Signal(object)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.alpha = self.original_mask = self.adjusted_mask = None
        self.last_curve = self.curve = None
        self.timer = QTimer(self, singleShot=True, interval=25)
        self.timer.timeout.connect(self.refresh_masks)
        layout = QHBoxLayout(self)
        panel = QWidget()
        panel.setFixedWidth(205)
        controls = QVBoxLayout(panel)
        controls.setContentsMargins(0, 0, 5, 0)
        self.enable = QCheckBox("Enable")
        self.enable.setToolTip("Use the curve for output alpha in this scope. It takes priority over Lock alpha and Double opacity.")
        self.enable.toggled.connect(lambda enabled: self.curve_changed.emit(replace(self.curve, enabled=enabled)))
        controls.addWidget(self.enable)
        self.scope = QComboBox()
        self.scope.addItems(ALPHA_SCOPES)
        self.scope.setAccessibleName("Transparency Fixer scope")
        self.scope.currentTextChanged.connect(self.scope_changed.emit)
        controls.addWidget(self.scope)
        self.target = label("", "muted")
        self.target.setWordWrap(True)
        controls.addWidget(self.target)
        controls.addWidget(label("Output opacity", "muted"))
        self.editor = CurveEditor()
        self.editor.edited.connect(lambda points: self.curve_changed.emit(replace(self.curve, points=points)))
        controls.addWidget(self.editor)
        controls.addWidget(label("Input opacity →", "muted"))
        self.reset = button("Reset Curve", lambda: self.curve_changed.emit(replace(self.curve, points=IDENTITY)))
        controls.addWidget(self.reset)
        guide = label("Click to add a point, drag to adjust, and right-click to remove. Black is transparent. White is opaque.", "muted")
        guide.setWordWrap(True)
        controls.addWidget(guide)
        controls.addStretch()
        layout.addWidget(panel)
        viewer = QVBoxLayout()
        bar = QHBoxLayout()
        self.view = QComboBox()
        self.view.addItems(("Adjusted mask", "Original mask", "Compare masks"))
        self.view.currentIndexChanged.connect(self.show_masks)
        bar.addWidget(self.view)
        bar.addStretch()
        self.preview = Preview()
        self.preview.setMinimumSize(125, 200)
        self.preview.setAccessibleName("Transparency mask preview")
        for title, callback in (("−", lambda: self.preview.zoom_by(1/1.2)),
                                ("+", lambda: self.preview.zoom_by(1.2)),
                                ("Fit", self.preview.set_scale),
                                ("100%", lambda: self.preview.set_scale(1))):
            bar.addWidget(button(title, callback))
        viewer.addLayout(bar)
        viewer.addWidget(self.preview, 1)
        layout.addLayout(viewer, 1)

    def configure(self, path, fixes):
        curve = fixes.for_image(path)
        with QSignalBlocker(self.enable), QSignalBlocker(self.scope):
            self.enable.setChecked(curve.enabled)
            self.scope.setCurrentText(fixes.scope)
        available = fixes.scope == ALPHA_SCOPES[1] or path is not None
        self.enable.setEnabled(available)
        self.editor.setEnabled(available and curve.enabled)
        self.reset.setEnabled(available and curve.enabled and curve.points != IDENTITY)
        self.target.setText("All images in the list" if fixes.scope == ALPHA_SCOPES[1]
                            else (path.name if path else "Select an image"))
        self.target.setToolTip(str(path) if path is not None and fixes.scope == ALPHA_SCOPES[0] else "")
        if (curve.points != self.editor.points
                or self.curve is None or not self.editor.isEnabled()):
            self.editor.set_points(curve.points)
        self.curve = curve
        self.schedule()

    def set_source(self, alpha):
        if alpha is not None and self.alpha is not None and alpha.base is self.alpha.base:
            return
        self.alpha = alpha
        self.original_mask = self.adjusted_mask = None
        self.last_curve = None
        self.preview.set_images(reset=alpha is None)
        self.schedule()

    def schedule(self):
        if self.isVisible() and self.alpha is not None:
            self.timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule()

    def refresh_masks(self):
        if not self.isVisible() or self.alpha is None:
            return
        if self.original_mask is None:
            self.original_mask = mask_image(self.alpha)
        settings = self.settings()
        curve = self.curve.points if self.curve.enabled else None
        key = (curve, settings.adjusts_alpha if settings else False,
               settings.solid_from if settings and settings.adjusts_alpha else None)
        if key != self.last_curve:
            alpha = effective_alpha(self.alpha, settings, curve)
            self.adjusted_mask = self.original_mask if alpha is self.alpha else mask_image(alpha)
            self.last_curve = key
        self.show_masks()

    def show_masks(self):
        mode = self.view.currentIndex()
        self.preview.mode = ("Processed", "Original", "Compare")[mode]
        self.preview.set_images(self.original_mask, self.adjusted_mask)
