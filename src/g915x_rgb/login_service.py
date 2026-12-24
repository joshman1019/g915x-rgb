"""Whether the lighting service starts at login."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot

UNIT = "g915x-rgb.service"


class LoginService(QObject):
    changed = Signal()
    message = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._enabled = False

    def _systemctl(self, args: list[str], done) -> None:
        proc = QProcess(self)
        proc.finished.connect(lambda code, _status: (done(code, proc), proc.deleteLater()))
        proc.errorOccurred.connect(lambda _e: proc.deleteLater())
        proc.start("systemctl", ["--user", *args])

    def query(self) -> None:
        def done(code, _proc) -> None:
            self._enabled = code == 0
            self.changed.emit()
        self._systemctl(["is-enabled", "--quiet", UNIT], done)

    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        def done(code, proc) -> None:
            if code:
                error = bytes(proc.readAllStandardError()).decode(errors="replace").strip()
                self.message.emit(error or "Could not change the login service")
            self.query()
        self._systemctl(["enable" if enabled else "disable", UNIT], done)

    enabled = Property(bool, lambda self: self._enabled, notify=changed)
