"""Editable input bindings for the combined workspace."""

import json

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QDialog,
                                QDialogButtonBox, QGridLayout, QLabel, QLineEdit,
                                QPlainTextEdit, QPushButton, QScrollArea, QTextEdit,
                                QVBoxLayout, QWidget)


COMMANDS = {
    "undo": ("Undo", "both", ("Ctrl+Z",)),
    "redo": ("Redo", "both", ("Ctrl+Shift+Z", "Ctrl+Y")),
    "save": ("Save project", "both", ("Ctrl+S",)),
    "saveAs": ("Save project as", "both", ("Ctrl+Shift+S",)),
    "moveNode": ("Move node", "warp", ("V",)),
    "addPin": ("Add pin", "warp", ("P",)),
    "pan": ("Pan tool", "warp", ("H",)),
    "moveLayer": ("Move or resize layer", "warp", ("M",)),
    "rotateLayer": ("Rotate with Move", "warp", ("Ctrl+Left mouse",)),
    "draw": ("Control pen", "warp", ("D",)),
    "erase": ("Control eraser", "warp", ("E",)),
    "grid": ("Toggle grid", "warp", ("G",)),
    "original": ("Toggle original image", "warp", ("B",)),
    "fit": ("Fit image", "warp", ("F",)),
    "actual": ("Actual size", "warp", ("1",)),
    "deletePin": ("Remove free pin", "warp", ("Del",)),
    "preview": ("Preview selected", "palette", ("F5",)),
    "process": ("Process selected", "palette", ("Ctrl+Return",)),
    "processAll": ("Process all", "palette", ("Ctrl+Shift+Return",)),
}

DEFAULTS = {command: (keys + ("", ""))[:2] for command, (_, _, keys) in COMMANDS.items()}
PORTABLE = QKeySequence.SequenceFormat.PortableText
MODIFIERS = (
    (Qt.KeyboardModifier.ControlModifier, "Ctrl"),
    (Qt.KeyboardModifier.AltModifier, "Alt"),
    (Qt.KeyboardModifier.ShiftModifier, "Shift"),
    (Qt.KeyboardModifier.MetaModifier, "Meta"),
)
MOUSE = {
    Qt.MouseButton.LeftButton: "Left mouse",
    Qt.MouseButton.MiddleButton: "Middle mouse",
    Qt.MouseButton.RightButton: "Right mouse",
    Qt.MouseButton.BackButton: "Mouse 4",
    Qt.MouseButton.ForwardButton: "Mouse 5",
}
RESERVED_KEYS = {
    Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Space,
    Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Shift,
    Qt.Key.Key_Meta, Qt.Key.Key_unknown,
}
NAMED_KEYS = {"Del", "Ins", "Backspace", "Return", "PgUp", "PgDown", "Home", "End", "Pause"}
RESERVED_BINDINGS = {"Ctrl+O", "Ctrl+Shift+O", "Ctrl+Q", "Ctrl+T", "Ctrl+Alt+Z", "Alt+O", "Alt+W",
                     "Alt+F", "Alt+E", "Alt+P", "Alt+V", "Alt+S"}
TEXT_INPUTS = (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)


def chord(name, modifiers):
    return "+".join([label for flag, label in MODIFIERS if modifiers & flag] + [name])


def key_chord(event):
    key = event.key()
    if key in RESERVED_KEYS or event.modifiers() & Qt.KeyboardModifier.GroupSwitchModifier:
        return ""
    if key == Qt.Key.Key_Enter:
        key = Qt.Key.Key_Return
    name = QKeySequence(key).toString(PORTABLE)
    if not (name in NAMED_KEYS or Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24
            or (len(name) == 1 and name.isprintable() and not name.isspace())):
        return ""
    return chord(name, event.modifiers())


def mouse_chord(event):
    name = MOUSE.get(event.button())
    binding = chord(name, event.modifiers()) if name else ""
    return "" if binding == "Left mouse" else binding


class BindingCapture(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.binding = ""
        layout = QVBoxLayout(self)
        self.target = QLabel("Press a key combination or click a mouse button here.\n"
                             "Use a modifier with the left mouse button.")
        self.target.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.target.setFrameStyle(QLabel.Shape.StyledPanel)
        self.target.setMinimumSize(350, 90)
        self.target.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.target.installEventFilter(self)
        layout.addWidget(self.target)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.rejected.connect(self.reject)
        buttons.addButton("Unassign", QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(self.accept)
        layout.addWidget(buttons)
        self.target.setFocus()

    def eventFilter(self, watched, event):
        if watched is self.target:
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress:
                binding = mouse_chord(event)
                if binding:
                    self.binding = binding
                    self.accept()
                return True
            if kind in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
                binding = key_chord(event)
                if binding:
                    event.accept()
                    if kind == QEvent.Type.KeyPress:
                        self.binding = binding
                        self.accept()
                    return True
        return super().eventFilter(watched, event)


class Keybindings(QObject):
    def __init__(self, window, palette, actions):
        super().__init__(window)
        self.window = window
        self.palette = palette
        self.actions = actions
        self.load_bindings()
        for action in actions.values():
            action.setShortcuts([])
        self.captured_buttons = set()
        self.right_click = False
        QApplication.instance().installEventFilter(self)

    def load_bindings(self):
        self.bindings = DEFAULTS.copy()
        try:
            saved = json.loads(self.window.prefs.value("keybindings", "{}", type=str))
        except ValueError:
            saved = {}
        if isinstance(saved, dict):
            for command, values in saved.items():
                if command in COMMANDS and isinstance(values, list) and all(isinstance(x, str) for x in values):
                    self.bindings[command] = (tuple(values) + ("", ""))[:2]

        # Keep existing custom mouse assignments on upgrade.
        if isinstance(saved, dict) and "rotateLayer" not in saved and any(
                "Ctrl+Left mouse" in self.bindings[key] for key, (_, area, _) in COMMANDS.items()
                if key != "rotateLayer" and area != "palette"):
            self.bindings["rotateLayer"] = ("", "")

    def warp_json(self):
        return json.dumps({key: [binding for binding in self.bindings[key] if binding]
                           for key, (_, area, _) in COMMANDS.items() if area != "palette"})

    def update_warp(self):
        self.window.warp_page.runJavaScript(f"window.warpPaletteSetKeys?.({self.warp_json()})")

    def trigger(self, command):
        action = self.actions.get(command)
        if action is not None and action.isEnabled():
            action.trigger()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride, QEvent.Type.MouseButtonPress,
                        QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease, QEvent.Type.ContextMenu):
            return False
        if QApplication.activeModalWidget() is not None or not isinstance(watched, QWidget):
            return False
        palette_active = self.window.editors.currentIndex() == 1
        keyboard = kind in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride)
        if palette_active:
            if (watched not in (self.window, self.window.editors, self.palette)
                    and not self.palette.isAncestorOf(watched)):
                return False
        else:
            focus = QApplication.focusWidget()
            if (not keyboard or (watched is not self.window and not self.window.isAncestorOf(watched))
                    or (focus is not None and (focus is self.window.warp or self.window.warp.isAncestorOf(focus)))):
                return False
        if kind == QEvent.Type.ContextMenu:
            if self.right_click and event.reason() == event.Reason.Mouse:
                self.right_click = False
                return True
            return False
        if keyboard:
            binding = key_chord(event)
        else:
            button = event.button()
            captured = button in self.captured_buttons
            self.captured_buttons.discard(button)
            if kind == QEvent.Type.MouseButtonRelease:
                return captured
            if button == Qt.MouseButton.RightButton:
                self.right_click = False
            area = self.window.preview_tabs
            if watched is not area and not area.isAncestorOf(watched):
                return False
            binding = mouse_chord(event)
        if not binding:
            return False
        commands = self.actions if palette_active else ("undo", "redo", "save", "saveAs")
        command = next((key for key in commands if binding in self.bindings[key]), None)
        if command is None:
            return False
        if keyboard:
            focus = QApplication.focusWidget()
            editing = isinstance(focus, TEXT_INPUTS) or (isinstance(focus, QComboBox) and focus.isEditable())
            if editing and (command not in ("save", "saveAs") or not binding.startswith(("Ctrl+", "Meta+"))):
                return False
        event.accept()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self.captured_buttons.add(button)
            self.right_click = button == Qt.MouseButton.RightButton
            self.trigger(command)
        elif kind == QEvent.Type.KeyPress and not event.isAutoRepeat():
            if not palette_active and command in ("undo", "redo"):
                self.window.warp_page.runJavaScript(f"window.warpPaletteHistoryKey?.({json.dumps(command)})")
            else:
                self.trigger(command)
        return True

    def edit(self):
        dialog = QDialog(self.window)
        dialog.setWindowTitle("Keybindings")
        dialog.resize(630, 600)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Click a binding to change it. Mouse bindings work over the editor area."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form = QWidget()
        rows = QGridLayout(form)
        rows.setColumnStretch(0, 2)
        for column, title in enumerate(("Action", "Primary", "Secondary")):
            rows.addWidget(QLabel(title), 0, column)
            if column:
                rows.setColumnStretch(column, 1)
        scroll.setWidget(form)
        layout.addWidget(scroll)
        draft = self.bindings.copy()
        fields = {}
        message = QLabel()
        message.setWordWrap(True)
        layout.addWidget(message)

        def assign(command, slot):
            title, area, _ = COMMANDS[command]
            capture = BindingCapture(dialog, f"{title} ({'Primary' if slot == 0 else 'Secondary'})")
            if not capture.exec():
                return
            binding = capture.binding
            conflict = next((label for key, (label, other_area, _) in COMMANDS.items()
                             if (area == other_area or "both" in (area, other_area))
                             and any(binding and binding == value and (key, index) != (command, slot)
                                     for index, value in enumerate(draft[key]))), None)
            if command == "rotateLayer" and binding and (not binding.endswith("+Left mouse") or binding == "Shift+Left mouse"):
                message.setText("Hold Ctrl, Alt or a modifier combination and click the left mouse button. Shift alone resizes.")
            elif binding in RESERVED_BINDINGS:
                message.setText(f"{binding} is reserved for a menu action.")
            elif conflict:
                message.setText(f"{binding} is already assigned to {conflict}.")
            else:
                primary, secondary = draft[command]
                draft[command] = (binding, secondary) if slot == 0 else (primary, binding)
                fields[command, slot].setText(binding or "Unassigned")
                message.clear()

        def reset():
            draft.update(DEFAULTS)
            for (command, slot), field in fields.items():
                field.setText(draft[command][slot] or "Unassigned")
            message.clear()

        for row, (command, (label, area, _)) in enumerate(COMMANDS.items(), start=1):
            rows.addWidget(QLabel(label if area == "both" else f"{label}  ·  {area.title()}"), row, 0)
            for slot, binding in enumerate(draft[command]):
                button = QPushButton(binding or "Unassigned")
                button.setAccessibleName(f"{label}, {'Primary' if slot == 0 else 'Secondary'} binding")
                button.clicked.connect(lambda _, key=command, index=slot: assign(key, index))
                fields[command, slot] = button
                rows.addWidget(button, row, slot + 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        buttons.addButton("Restore defaults", QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(reset)
        layout.addWidget(buttons)
        if dialog.exec():
            self.bindings = draft
            changes = {command: slots for command, slots in draft.items() if slots != DEFAULTS[command]}
            self.window.prefs.setValue("keybindings", json.dumps(changes))
            self.update_warp()
