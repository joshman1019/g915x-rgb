"""Whether the lighting service starts at login."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from .commands import run

UNIT = "g915x-rgb.service"


class LoginService(QObject):
    changed = Signal()
    message = Signal(str)
    started = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._enabled = False

    def query(self) -> None:
        def done(code, _error) -> None:
            self._enabled = code == 0
            self.changed.emit()
        run(self, "systemctl", ["--user", "is-enabled", "--quiet", UNIT], done)

    def _changed(self, code: int, error: str) -> None:
        if code:
            self.message.emit(error or "Could not change the login service")
        self.query()

    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        run(self, "systemctl", ["--user", "enable" if enabled else "disable", UNIT], self._changed)

    @Slot()
    def turnOn(self) -> None:
        """Start the service now and at every login, even just after installing it."""
        def enabled(code, error) -> None:
            self._changed(code, error)
            if code == 0:
                self.started.emit()

        def reloaded(_code, _error) -> None:
            run(self, "systemctl", ["--user", "enable", "--now", UNIT], enabled)
        run(self, "systemctl", ["--user", "daemon-reload"], reloaded)

    enabled = Property(bool, lambda self: self._enabled, notify=changed)
