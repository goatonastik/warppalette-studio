from PySide6.QtGui import QColor, QPalette

def apply_theme(app, dark):
    app.setStyle("Fusion")
    if dark:
        palette = QPalette()
        colors = {
            "Window": "#20242d", "WindowText": "#eef0f5", "Base": "#181c24",
            "AlternateBase": "#252a35", "Text": "#eef0f5", "Button": "#2d3441",
            "ButtonText": "#eff2f6", "Highlight": "#8be9d9", "HighlightedText": "#132927",
            "ToolTipBase": "#303947", "ToolTipText": "#ffffff",
        }
        for role, color in colors.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
        for role in ("Text", "WindowText", "ButtonText"):
            palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role),
                             QColor("#8a92a2"))
        app.setPalette(palette)
        border, pane, muted, accent, well = "#3a4353", "#252a34", "#adb8ca", "#8be9d9", "#1b2029"
    else:
        app.setPalette(app.style().standardPalette())
        border, pane, muted, accent, well = "#c6cdd5", "#f0f3f6", "#4d5868", "#237d72", "#e6ebf0"
    app.setStyleSheet(f"""
        QWidget {{ font-family: 'Segoe UI'; font-size: 10pt; }}
        QLabel[role='heading'] {{ font-size: 14pt; font-weight: 600; }}
        QLabel[role='muted'] {{ color: {muted}; }}
        QFrame[role='card'] {{ background: {pane}; border: 1px solid {border}; border-radius: 8px; }}
        QWidget#previewBar {{ background: {pane}; }}
        QWidget#paletteWell {{ background: {well}; }}
        QSplitter::handle {{ background: {border}; }}
        QPushButton, QToolButton#section {{
          padding: 5px 9px; border: 1px solid {border}; border-radius: 5px;
        }}
        QPushButton:hover, QToolButton#section:hover {{ border-color: {accent}; }}
        QPushButton[role='primary'] {{ background: #8be9d9; color: #132927; font-weight: 700; border-color: #64b8aa; }}
        QPushButton[role='primary']:disabled {{ background: {well}; color: {muted}; border-color: {border}; }}
        QToolButton#section {{ text-align: left; font-weight: 600; padding: 7px; }}
        QListWidget, QPlainTextEdit, QLineEdit {{ border: 1px solid {border}; border-radius: 5px; }}
        QListWidget::item {{ padding: 5px 2px; }}
        QComboBox, QSpinBox, QLineEdit {{ padding: 3px 4px; }}
        QProgressBar {{ border: 1px solid {border}; border-radius: 4px; text-align: center; }}
        QProgressBar::chunk {{ background: #64b8aa; }}
    """)
