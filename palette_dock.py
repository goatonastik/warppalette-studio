"""Dockable sections around the Palette preview."""

import json

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu,
                                QScrollArea, QSplitter, QToolButton, QVBoxLayout, QWidget)


EDGES = ("left", "right", "top", "bottom")
DEFAULT_LAYOUT = {"left": [["images", "settings"]], "right": [["layers", "colors"]], "top": [], "bottom": []}


class DockGrip(QToolButton):
    def __init__(self, workspace, name):
        super().__init__()
        self.workspace = workspace
        self.name = name
        self.origin = None
        self.dragging = False
        self.setText("⠿")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag to dock or click for options")
        self.setAccessibleName(f"Move {workspace.titles[name]}")
        self.clicked.connect(self.show_options)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.globalPosition().toPoint()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            point = event.globalPosition().toPoint()
            if not self.dragging and (point - self.origin).manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
                self.workspace.begin_drag(self.name)
            if self.dragging:
                self.workspace.hover(point)
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.origin = None
        if self.dragging:
            self.dragging = False
            self.setDown(False)
            self.workspace.finish_drag(event.globalPosition().toPoint())
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self.dragging and event.key() == Qt.Key.Key_Escape:
            self.cancel_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def event(self, event):
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.FocusOut, QEvent.Type.Hide) and self.dragging:
            self.cancel_drag()
        return super().event(event)

    def cancel_drag(self):
        self.origin = None
        self.dragging = False
        self.setDown(False)
        self.workspace.finish_drag()

    def show_options(self):
        menu = QMenu(self)
        for edge in EDGES:
            menu.addAction(f"Dock {edge}", lambda side=edge: self.workspace.place(self.name, side))
        menu.addSeparator()
        menu.addAction("Move earlier", lambda: self.workspace.reorder(self.name, -1))
        menu.addAction("Move later", lambda: self.workspace.reorder(self.name, 1))
        menu.exec(self.mapToGlobal(QPoint(0, self.height())))
        menu.deleteLater()


class PaletteDock(QWidget):
    def __init__(self, preferences, preview, sections):
        super().__init__()
        self.preferences = preferences
        self.preview = preview
        self.panels = {}
        self.titles = {name: title for name, (title, _) in sections.items()}
        self.groups = []
        self.drop_labels = []
        self.dragged = None
        self.outer = None
        self.middle = None
        self.sizes = {}
        self._body = QVBoxLayout(self)
        self._body.setContentsMargins(0, 0, 0, 0)
        try:
            saved = json.loads(preferences.value("paletteDock", "null", type=str))
        except ValueError:
            saved = None
        self.arrangement = self.checked_layout(saved)
        try:
            sizes = json.loads(preferences.value("paletteDockSizes", "{}", type=str))
            if isinstance(sizes, dict):
                self.sizes = {key: value for key, value in sizes.items() if type(value) is int and 0 < value < 20000}
        except ValueError:
            pass
        collapsed = preferences.value("paletteDockCollapsed", [], type=list)
        for name, (title, contents) in sections.items():
            if not isinstance(contents, QScrollArea):
                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QFrame.Shape.NoFrame)
                scroll.setWidget(contents)
                contents = scroll
            panel = QFrame()
            panel.setProperty("role", "card")
            panel.setProperty("dockSizeKey", "panel/" + name)
            panel.setMinimumWidth(178)
            stack = QVBoxLayout(panel)
            stack.setContentsMargins(3, 3, 3, 3)
            header = QHBoxLayout()
            header.addWidget(QLabel(title), 1)
            collapse = QToolButton()
            collapse.setCheckable(True)
            collapse.setChecked(name in collapsed)
            collapse.setArrowType(Qt.ArrowType.RightArrow if collapse.isChecked() else Qt.ArrowType.DownArrow)
            collapse.setAccessibleName(f"Collapse {title}")
            collapse.toggled.connect(lambda hidden, body=contents, control=collapse: self.collapse(body, control, hidden))
            header.addWidget(collapse)
            header.addWidget(DockGrip(self, name))
            stack.addLayout(header)
            stack.addWidget(contents, 1)
            contents.setHidden(collapse.isChecked())
            self.panels[name] = panel, collapse
        self.rebuild()

    def checked_layout(self, raw):
        if not isinstance(raw, dict):
            raw = DEFAULT_LAYOUT
        layout = {edge: [] for edge in EDGES}
        seen = set()
        for edge in EDGES:
            groups = raw.get(edge, [])
            if not isinstance(groups, list):
                continue
            for group in groups:
                if not isinstance(group, list):
                    continue
                names = []
                for name in group:
                    if isinstance(name, str) and name in self.titles and name not in seen:
                        names.append(name)
                        seen.add(name)
                if names:
                    layout[edge].append(names)
        missing = list(self.titles.keys() - seen)
        if "layers" in missing and layout["right"]:
            layout["right"][0].insert(0, "layers")
            missing.remove("layers")
        if missing:
            layout["right"].append(sorted(missing))
        return layout

    def collapse(self, contents, control, hidden):
        contents.setHidden(hidden)
        control.setArrowType(Qt.ArrowType.RightArrow if hidden else Qt.ArrowType.DownArrow)
        self.preferences.setValue("paletteDockCollapsed", [
            name for name, (_, toggle) in self.panels.items() if toggle.isChecked()
        ])

    @staticmethod
    def splitter(orientation):
        widget = QSplitter(orientation)
        widget.setChildrenCollapsible(False)
        return widget

    def remember_sizes(self, persist=False):
        for splitter in (self.outer, self.middle, *(widget for _, _, widget in self.groups)):
            for index, size in enumerate(splitter.sizes()):
                if size > 0:
                    self.sizes[splitter.widget(index).property("dockSizeKey")] = size
        if persist:
            self.preferences.setValue("paletteDockSizes", json.dumps(self.sizes))

    def restore_sizes(self, splitter, fallback):
        splitter.setSizes([self.sizes.get(splitter.widget(i).property("dockSizeKey"), fallback(splitter.widget(i)))
                           for i in range(splitter.count())])
        splitter.splitterMoved.connect(lambda *_: self.remember_sizes(persist=True))

    def rebuild(self, remember=True):
        if self.outer is not None:
            if remember:
                self.remember_sizes()
            for widget in (self.preview, *(panel for panel, _ in self.panels.values())):
                widget.setParent(None)
            self._body.removeWidget(self.outer)
            self.outer.setParent(None)
            self.outer.deleteLater()
        self.groups = []
        horizontal, vertical = Qt.Orientation.Horizontal, Qt.Orientation.Vertical
        self.outer = self.splitter(vertical)
        middle = self.middle = self.splitter(horizontal)
        middle.setProperty("dockSizeKey", "center-row")
        self.preview.setProperty("dockSizeKey", "center-preview")

        def populate(parent, edge, orientation):
            for group in self.arrangement[edge]:
                container = self.splitter(orientation)
                container.setProperty("dockSizeKey", "group/" + edge + "/" + ",".join(group))
                for name in group:
                    panel = self.panels[name][0]
                    container.addWidget(panel)
                    panel.show()
                self.restore_sizes(container, lambda panel: 260 if panel.property("dockSizeKey") == "panel/images" else 400)
                parent.addWidget(container)
                parent.setStretchFactor(parent.count() - 1, 0)
                self.groups.append((edge, group, container))

        populate(self.outer, "top", horizontal)
        self.outer.addWidget(middle)
        self.outer.setStretchFactor(self.outer.indexOf(middle), 1)
        populate(self.outer, "bottom", horizontal)
        populate(middle, "left", vertical)
        middle.addWidget(self.preview)
        self.preview.show()
        middle.setStretchFactor(middle.indexOf(self.preview), 1)
        populate(middle, "right", vertical)
        self.restore_sizes(middle, lambda widget: 720 if widget is self.preview else 305)
        self.restore_sizes(self.outer, lambda widget: 540 if widget is middle else 200)
        self._body.addWidget(self.outer)

    def place(self, name, edge, group=None, index=None):
        if group is None:
            group = []
            groups = self.arrangement[edge]
            if edge in ("top", "left"):
                groups.insert(0, group)
            else:
                groups.append(group)
        for groups in self.arrangement.values():
            for other in groups:
                if name in other:
                    if other is group and index is not None and other.index(name) < index:
                        index -= 1
                    other.remove(name)
                    break
        group.insert(len(group) if index is None else index, name)
        for side, groups in self.arrangement.items():
            self.arrangement[side] = [other for other in groups if other]
        self.preferences.setValue("paletteDock", json.dumps(self.arrangement))
        self.rebuild()
        self.preferences.setValue("paletteDockSizes", json.dumps(self.sizes))

    def reorder(self, name, step):
        for edge, group, _ in self.groups:
            if name in group:
                old = group.index(name)
                if 0 <= old + step < len(group):
                    self.place(name, edge, group, old - 1 if step < 0 else old + 2)
                return

    def reset(self):
        self.arrangement = self.checked_layout(None)
        self.preferences.remove("paletteDock")
        self.preferences.remove("paletteDockSizes")
        self.sizes.clear()
        for _, toggle in self.panels.values():
            toggle.setChecked(False)
        self.rebuild(remember=False)

    def begin_drag(self, name):
        if self.drop_labels:
            self.finish_drag()
        self.dragged = name
        view = self.preview.rect().translated(self.preview.mapTo(self, QPoint()))
        center = view.center()
        positions = {
            "left": QPoint(view.left() + 42, center.y()), "right": QPoint(view.right() - 42, center.y()),
            "top": QPoint(center.x(), view.top() + 30), "bottom": QPoint(center.x(), view.bottom() - 30),
        }
        for edge, point in positions.items():
            self.add_target("Dock " + edge, point, edge, None)
        for edge, group, widget in self.groups:
            column = edge in ("left", "right")
            point = widget.mapTo(self, QPoint(widget.width() // 2, min(25, widget.height() // 2)))
            self.add_target("Add to column" if column else "Add to row", point, edge, group)

    def add_target(self, text, center, edge, group):
        target = QLabel(text, self)
        target.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        target.setStyleSheet("padding: 5px; color: #e9ffd6; border: 1px dashed #a7d680;"
                             "border-radius: 4px; background: #28352c;")
        target.adjustSize()
        target.move(center - QPoint(target.width() // 2, target.height() // 2))
        target.show()
        target.raise_()
        self.drop_labels.append((target, edge, group))

    def hover(self, global_point):
        point = self.mapFromGlobal(global_point)
        for target, _, _ in self.drop_labels:
            target.setStyleSheet(
                "padding: 5px; border: 1px dashed #a7d680; border-radius: 4px;"
                + ("background: #c9f66c; color: #202419;" if target.geometry().contains(point)
                   else "background: #28352c; color: #e9ffd6;"))

    def finish_drag(self, global_point=None):
        name, self.dragged = self.dragged, None
        point = self.mapFromGlobal(global_point) if global_point is not None else None
        target = next(((edge, group) for label, edge, group in reversed(self.drop_labels)
                       if point is not None and label.geometry().contains(point)), None)
        for label, _, _ in self.drop_labels:
            label.hide()
            label.deleteLater()
        self.drop_labels.clear()
        if name and target:
            self.place(name, *target)
        elif name and point is not None:
            for edge, group, widget in self.groups:
                if not widget.rect().contains(widget.mapFrom(self, point)):
                    continue
                column = edge in ("left", "right")
                for index, other in enumerate(group):
                    panel = self.panels[other][0]
                    center = panel.mapTo(self, panel.rect().center())
                    before = point.y() < center.y() if column else point.x() < center.x()
                    if before:
                        self.place(name, edge, group, index)
                        return
                self.place(name, edge, group)
                return
