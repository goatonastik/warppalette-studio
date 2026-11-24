from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

def image_from_rgba(rgba):
    h, w = rgba.shape[:2]
    return QImage(rgba.data, w, h, w*4, QImage.Format.Format_RGBA8888).copy()

class Preview(QWidget):
    changed = Signal()
    color_picked = Signal(QColor)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 240)
        self.setMouseTracking(True)
        self.setAccessibleName("Before and after image preview")
        self.original = self.processed = self.mask = None
        self.mode = "Compare"
        self.picking_color = False
        self.pick_on_output = False
        self.background = None
        self.nearest = False
        self.fit = True
        self.scale = 1.0
        self.split = .5
        self.offset = QPointF()
        self.drag = None
        self.last = QPointF()
        self.tile = QPixmap(24, 24)
        self.tile.fill(QColor("#3f434c"))
        painter = QPainter(self.tile)
        painter.fillRect(0, 0, 12, 12, QColor("#535863"))
        painter.fillRect(12, 12, 12, 12, QColor("#535863"))
        painter.end()

    def set_images(self, original=None, processed=None, mask=None, reset=False):
        self.original, self.processed, self.mask = original, processed, mask
        if reset:
            self.fit = True
            self.offset = QPointF()
            self.split = .5
        self.changed.emit()
        self.update()

    def zoom(self):
        if self.original is not None and self.fit:
            return self.devicePixelRatioF() * min(max(1, self.width()-36) / self.original.width(),
                                                 max(1, self.height()-36) / self.original.height())
        return self.scale

    def set_scale(self, scale=None):
        self.fit = scale is None
        self.scale = scale or 1
        self.offset = QPointF()
        self.changed.emit()
        self.update()

    def zoom_by(self, factor, anchor=None):
        old = self.zoom()
        self.fit = False
        self.scale = min(max(old*factor, min(.015, old)), max(64, old))
        if anchor is not None:
            center = QPointF(self.width()/2, self.height()/2)
            self.offset = anchor - center - (anchor-center-self.offset) * (self.scale/old)
        self.changed.emit()
        self.update()

    def image_rect(self):
        z = self.zoom() / self.devicePixelRatioF()
        w, h = self.original.width()*z, self.original.height()*z
        return QRectF((self.width()-w)/2+self.offset.x(),
                      (self.height()-h)/2+self.offset.y(), w, h)

    def set_color_picking(self, enabled, *, show_output=False):
        self.picking_color = enabled
        self.pick_on_output = enabled and show_output
        self.drag = None
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.OpenHandCursor)
        self.update()

    def original_color_at(self, position):
        if self.original is None:
            return None
        rect = self.image_rect()
        u = (position.x() - rect.left()) / rect.width()
        v = (position.y() - rect.top()) / rect.height()
        if not (0 <= u < 1 and 0 <= v < 1):
            return None
        color = self.original.pixelColor(int(u * self.original.width()),
                                         int(v * self.original.height()))
        return color if color.alpha() else None

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#171a21"))
        if self.original is None or (self.pick_on_output and self.processed is None):
            p.setPen(QColor("#c9cedb"))
            message = ("Waiting for processed preview…" if self.pick_on_output
                       else "Add or drop PNG keyframes to begin")
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, message)
            return
        rect = self.image_rect()
        p.save()
        p.setClipRect(rect)
        if self.background is None:
            p.drawTiledPixmap(self.rect(), self.tile)
        else:
            p.fillRect(rect, self.background)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not (self.nearest or self.picking_color))
        if self.picking_color:
            p.drawImage(rect, self.processed if self.pick_on_output else self.original)
        elif self.mode == "Ink Mask" and self.mask is not None:
            p.drawImage(rect, self.mask)
        elif self.mode == "Processed" and self.processed is not None:
            p.drawImage(rect, self.processed)
        else:
            p.drawImage(rect, self.original)
            if self.mode == "Compare" and self.processed is not None:
                x = rect.left() + self.split * rect.width()
                p.save()
                p.setClipRect(QRectF(x, rect.top(), rect.right()-x, rect.height()),
                              Qt.ClipOperation.IntersectClip)
                if self.background is None:
                    p.drawTiledPixmap(self.rect(), self.tile)
                else:
                    p.fillRect(rect, self.background)
                p.drawImage(rect, self.processed)
                p.restore()
                p.setPen(QPen(QColor("#11151c"), 3))
                p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                p.setPen(QPen(QColor("#91ecdf"), 1))
                p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                mid = max(16, min(self.height()-16, rect.center().y()))
                p.setBrush(QColor("#91ecdf"))
                p.drawRoundedRect(QRectF(x-6, mid-16, 12, 32), 4, 4)
        p.restore()

    def near_split(self, pos):
        if self.original is None or self.processed is None or self.mode != "Compare":
            return False
        rect = self.image_rect()
        return (rect.top() <= pos.y() <= rect.bottom()
                and abs(pos.x() - rect.left() - self.split*rect.width()) <= 10)

    def mousePressEvent(self, event):
        if self.original is None or event.button() not in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            return
        self.last = event.position()
        if self.picking_color and event.button() == Qt.MouseButton.LeftButton:
            if not self.pick_on_output or self.processed is not None:
                color = self.original_color_at(self.last)
                if color is not None:
                    self.color_picked.emit(color)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.near_split(self.last):
            self.drag = "divider"
        else:
            self.drag = "pan"
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.drag == "divider":
            rect = self.image_rect()
            self.split = max(0, min(1, (pos.x()-rect.left())/rect.width()))
            self.update()
        elif self.drag == "pan":
            self.offset += pos-self.last
            self.update()
        elif self.picking_color:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.SplitHCursor if self.near_split(pos)
                           else Qt.CursorShape.OpenHandCursor)
        self.last = pos

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.setCursor(Qt.CursorShape.CrossCursor if self.picking_color else Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self, event):
        if self.original is not None and event.angleDelta().y():
            self.zoom_by(1.2 ** (event.angleDelta().y()/120), event.position())
            event.accept()

    def resizeEvent(self, event):
        self.changed.emit()
