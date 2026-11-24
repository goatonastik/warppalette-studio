"""Manage open and recently closed WarpPalette projects in one window."""

import json
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWidgets import (QApplication, QFileDialog, QMainWindow, QMessageBox, QTabBar, QTabWidget,
                               QToolButton, QWidget)

from project_file import SUFFIX, WARP_LIMIT


class ProjectTabBar(QTabBar):
    layout_changed = Signal()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        self.layout_changed.emit()


class ProjectTabWidget(QTabWidget):
    def __init__(self, new_tab):
        super().__init__()
        self.setTabBar(ProjectTabBar())
        self.add_button = QToolButton(self)
        self.add_button.setText("+")
        self.add_button.setAccessibleName("New Project Tab")
        self.add_button.setToolTip("New Project Tab (Ctrl+T)")
        self.add_button.setAutoRaise(True)
        self.add_button.clicked.connect(new_tab)
        size = self.add_button.sizeHint().expandedTo(self.add_button.minimumSizeHint())
        self.add_button.resize(size)
        self.button_space = QWidget(self)
        self.button_space.setFixedSize(size)
        self.setCornerWidget(self.button_space, Qt.Corner.TopRightCorner)
        self.tabBar().layout_changed.connect(self.queue_button_position)
        self.tabBar().tabMoved.connect(self.queue_button_position)
        self.currentChanged.connect(self.queue_button_position)

    def queue_button_position(self, *_):
        QTimer.singleShot(0, self, self.position_button)

    def position_button(self):
        bar = self.tabBar()
        if self.count():
            last = bar.tabRect(self.count() - 1)
            right = bar.mapTo(self, last.topRight()).x() + 6
            x = min(right, self.button_space.x())
        else:
            x = 4
        y = self.button_space.y()
        self.add_button.move(QPoint(x, y))
        self.add_button.raise_()

    def tabInserted(self, index):
        super().tabInserted(index)
        self.queue_button_position()

    def tabRemoved(self, index):
        super().tabRemoved(index)
        self.queue_button_position()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.queue_button_position()


class WorkspaceTabs(QMainWindow):
    image_suffixes = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".psd"}

    def __init__(self, make_document, preferences, render_directory, title):
        super().__init__()
        self.make_document = make_document
        self.preferences = preferences
        self.render_directory = render_directory
        self.title = title
        self.documents = set()
        self.closed = {}
        self.history = []
        self.exiting = False
        self.exit_check = False
        self.updating = False
        self.premiere_receiving = False
        self.profile = QWebEngineProfile("WarpPalette", QApplication.instance())
        self.profile.setPersistentStoragePath(str(render_directory.parent / "web"))
        self.profile.setCachePath(str(render_directory.parent / "web-cache"))
        self.tabs = ProjectTabWidget(self.new_tab)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.current_changed)
        self.setCentralWidget(self.tabs)
        self.setAcceptDrops(True)
        QApplication.instance().installEventFilter(self)
        self.workspace_menu = self.menuBar().addMenu("&Workspace")
        self.setup_tab_menu(self.workspace_menu)
        self.resize(1410, 880)
        self.setMinimumSize(985, 630)
        geometry = preferences.value("tabWindowGeometry") or preferences.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self.add_document(initial=True)
        self.premiere_timer = QTimer(self, interval=800)
        self.premiere_timer.timeout.connect(self.poll_premiere)
        self.premiere_timer.start()

    def setup_tab_menu(self, menu):
        menu.addAction("New Project Tab", self.new_tab).setShortcut("Ctrl+T")
        menu.addAction("Open Project in New Tab…", self.choose_open)
        menu.addAction("Undo Tab Action", self.undo).setShortcut("Ctrl+Alt+Z")
        reopened = menu.addMenu("Reopen Closed Tabs")

        def fill():
            reopened.clear()
            for document in reversed(self.closed):
                reopened.addAction(self.label(document).replace("&", "&&"),
                                   lambda checked=False, item=document: self.reopen(item))
            if not self.closed:
                reopened.addAction("No closed tabs").setEnabled(False)

        reopened.aboutToShow.connect(fill)
        menu.addSeparator()

    def new_tab(self):
        if not self.transitioning():
            self.add_document()

    def transitioning(self):
        return self.exiting or self.exit_check or self.updating

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return False
        in_window = watched is self.windowHandle() or (isinstance(watched, QWidget) and watched.window() is self)
        if not in_window or self.transitioning() or not event.mimeData().hasUrls():
            return False
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if not paths or not event.possibleActions() & Qt.DropAction.CopyAction:
            return False
        document = self.tabs.currentWidget()
        project_suffixes = {SUFFIX, ".warp", ".json"}
        drop_action = self.open_dropped_paths
        if document is not None:
            global_position = watched.mapToGlobal(event.position().toPoint())
            position = document.mapFromGlobal(global_position)
            if document.editors.currentWidget() is document.warp:
                warp_position = document.warp.mapFromGlobal(global_position)
                if document.warp.rect().contains(warp_position):
                    drop_action = lambda files: self.open_warp_view_drop(document, warp_position, files)
            elif document.rect().contains(position):
                target = document.childAt(position)
                if document.drop_targets_layers(position, paths):
                    drop_action = document.import_dropped_layers
                elif not any(path.suffix.lower() in project_suffixes for path in paths):
                    if (document.drop_as_layers.isChecked() or target is document.files
                            or (target is not None and document.files.isAncestorOf(target))):
                        drop_action = document.add_paths
                    else:
                        drop_action = self.open_palette_dropped_paths
        if drop_action == self.open_dropped_paths:
            paths = [path for path in paths if path.suffix.lower() in self.image_suffixes | project_suffixes]
            if not paths or (document and self.preferences.value("dropAsLayers", False, type=bool)
                             and all(path.suffix.lower() in self.image_suffixes for path in paths)):
                return False
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if kind == QEvent.Type.Drop:
            QTimer.singleShot(0, self, lambda: self.finish_drop(drop_action, paths, document))
        return True

    def finish_drop(self, action, paths, document):
        if not self.transitioning() and (document is None or self.tabs.indexOf(document) != -1):
            action(paths)

    def open_warp_view_drop(self, document, position, paths):
        images_only = all(path.suffix.lower() in self.image_suffixes for path in paths)
        supported = self.image_suffixes | {SUFFIX, ".warp", ".json"}

        def route(target):
            if self.transitioning() or self.tabs.currentWidget() is not document or document.editors.currentWidget() is not document.warp:
                return
            if target == "layers" or (target == "canvas" and images_only and document.drop_as_layers.isChecked()):
                if images_only:
                    document.import_warp_layers(paths)
                else:
                    document.notify("Drop image or PSD files onto Layers. Open project files on the canvas.")
            else:
                self.open_dropped_paths([path for path in paths if path.suffix.lower() in supported])

        if document.warp_ready:
            zoom = document.warp.zoomFactor()
            document.warp_page.runJavaScript(
                f"window.warpPaletteDropTarget?.({position.x() / zoom}, {position.y() / zoom})", route)
        else:
            route(None)

    def open_palette_dropped_paths(self, paths):
        for path in paths:
            if path.suffix.lower() != ".png" and not path.is_dir():
                self.tabs.currentWidget().notify("Drop PNG images or a folder of PNG images onto Palette.")
                continue
            document = self.add_document(name=path.name)
            document.editors.setCurrentIndex(1)
            document.add_paths([path])

    def open_dropped_paths(self, paths):
        for path in paths:
            if path.suffix.lower() == SUFFIX:
                self.open_project(path)
            else:
                self.open_warp_file(path)

    def add_document(self, *, name="Untitled", initial=False):
        document = self.make_document(self.preferences, self.render_directory,
                                      tab_host=self, start_session=initial)
        self.documents.add(document)
        document.tab_name = name
        document.windowTitleChanged.connect(lambda _: self.update_title(document))
        self.show_tab(document, self.tabs.count())
        if not initial:
            self.history.append(("open", document))
        return document

    @staticmethod
    def label(document):
        return document.project_path.name if document.project_path else document.tab_name

    def show_tab(self, document, index):
        self.tabs.insertTab(index, document, "")
        self.update_title(document)
        self.tabs.setCurrentWidget(document)

    def update_title(self, document):
        index = self.tabs.indexOf(document)
        if index != -1:
            label = self.label(document)
            self.tabs.setTabText(index, label.replace("&", "&&"))
            self.tabs.setTabToolTip(index, str(document.project_path or label))
            if self.tabs.currentWidget() is document:
                self.setWindowTitle(f"{self.title} · {label}")

    def current_changed(self, _):
        document = self.tabs.currentWidget()
        self.menuBar().setVisible(document is None)
        if document is None:
            self.setWindowTitle(self.title)
        else:
            self.update_title(document)
            document.refresh_tab_preferences()

    def choose_open(self):
        if self.transitioning():
            return
        folder = self.preferences.value("lastDialogDirectory/open", "", type=str)
        path, _ = QFileDialog.getOpenFileName(self, "Open WarpPalette project", folder,
                                             "WarpPalette projects (*.warppalette)")
        if path:
            self.open_project(Path(path))

    def document_at_path(self, path):
        return next((document for document in self.documents if document.project_path == path
                     or document.tab_open_path == path or
                     (document.project_request and document.project_request.get("path") == path)), None)

    def open_project(self, path):
        if self.transitioning():
            return
        try:
            path = path.resolve()
        except (OSError, RuntimeError, ValueError) as error:
            self.statusBar().showMessage(str(error), 12000)
            return
        existing = self.document_at_path(path)
        if existing:
            if existing in self.closed:
                self.reopen(existing)
            else:
                self.tabs.setCurrentWidget(existing)
            return
        document = self.add_document(name=path.name)
        document.tab_open_path = path
        document.run_when_workspace_ready(lambda: document.open_combined_project(path, confirm=False),
                                          lambda error: self.failed_open(document, error))

    def open_warp_file(self, path, *, name=None, cleanup=None):
        if self.transitioning():
            if cleanup:
                cleanup()
            return
        try:
            stats = path.stat()
            if not path.is_file() or not 0 < stats.st_size <= WARP_LIMIT:
                raise ValueError("Choose a Warp file or image under 700 MB.")
        except (OSError, ValueError) as error:
            if cleanup:
                cleanup()
            QMessageBox.warning(self, "Open Warp file", str(error))
            return
        name = name or path.name
        document = self.add_document(name=name)
        request = {"kind": "native", "name": name, "entries": [[name, True, 100, stats.st_size]]}
        sources = [(path, stats.st_size, stats.st_mtime_ns)]
        def finished(error):
            if cleanup:
                cleanup()
            if error:
                self.failed_open(document, error)
        document.run_when_workspace_ready(
            lambda: document.start_warp_import(request, sources, "Warp file", finished), finished)

    def failed_open(self, document, error):
        index = self.tabs.indexOf(document)
        if index != -1:
            self.tabs.removeTab(index)
        self.documents.discard(document)
        self.history = [(kind, tab) for kind, tab in self.history if tab is not document]
        document.deleteLater()
        self.statusBar().showMessage(error, 12000)

    def close_tab(self, index, *, remember=True):
        document = self.tabs.widget(index)
        if document is None or self.transitioning():
            return False
        if document.workspace_busy() or document.tab_initial_action is not None:
            self.statusBar().showMessage(f"Wait for the current task in {self.label(document)}.", 12000)
            return False
        self.closed[document] = index
        self.tabs.removeTab(index)
        if remember:
            self.history.append(("close", document))
        return True

    def reopen(self, document, *, remember=True):
        if self.transitioning():
            return
        self.show_tab(document, min(self.closed.pop(document), self.tabs.count()))
        if remember:
            self.history.append(("open", document))

    def undo(self):
        if not self.history or self.transitioning():
            return
        kind, document = self.history[-1]
        if kind == "close":
            self.reopen(document, remember=False)
        elif not self.close_tab(self.tabs.indexOf(document), remember=False):
            return
        self.history.pop()

    def poll_premiere(self):
        if (self.premiere_receiving or self.transitioning() or QApplication.activeModalWidget()
                or QApplication.activePopupWidget()
                or any(doc.update_recovery_startup for doc in self.documents)):
            return
        document = self.tabs.currentWidget() or next(iter(self.closed), None)
        if document:
            document.poll_premiere_inbox()

    def closeEvent(self, event):
        if self.exiting:
            QApplication.instance().removeEventFilter(self)
            super().closeEvent(event)
            return
        event.ignore()
        if self.transitioning():
            return
        self.confirm_exit(self.tabs.currentWidget(), self.close)

    def confirm_exit(self, origin, complete, *, updating=False):
        documents = [doc for doc in self.documents if doc is not origin]
        if origin is not None and not updating:
            documents.insert(0, origin)
        self.exit_check = True
        self.updating = updating

        def continued(approved=True):
            if not approved:
                self.exit_check = False
                if updating:
                    origin.cancel_pending_update()
                return
            if documents:
                documents.pop(0).check_tab_exit(continued, updating=updating)
                return
            self.exit_check = False
            if updating:
                complete()
            else:
                self.exiting = True
                self.save_window_preferences(origin or next(iter(self.closed), None))
                complete()
                QApplication.instance().quit()

        continued()

    def finish_update(self):
        self.exiting = True
        self.preferences.setValue("tabWindowGeometry", self.saveGeometry())
        self.close()
        QApplication.instance().quit()

    def save_window_preferences(self, document):
        self.preferences.setValue("tabWindowGeometry", self.saveGeometry())
        if document is not None:
            try:
                self.preferences.setValue("profile", json.dumps(document.profile()))
            except ValueError:
                pass
            self.preferences.setValue("dark", document.dark)
            self.preferences.setValue("pick_on_output", document.pick_output.isChecked())
