from threading import Event

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from .engine import Cancelled

class Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(object)
    finished = Signal()

class Task(QRunnable):
    def __init__(self, callback):
        super().__init__()
        self.signals = Signals()
        self.callback = callback
        self.cancelled = Event()

    @Slot()
    def run(self):
        try:
            result = self.callback(self.cancelled, lambda *args: self.signals.progress.emit(args))
        except Cancelled:
            pass
        except Exception as error:
            self.signals.error.emit(str(error))
        else:
            self.signals.done.emit(result)
        finally:
            self.signals.finished.emit()
