"""First-run setup, and permission to read the keyboard's key presses."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from .commands import run
from .config import set_setup_done
from .reactive import HAVE_EVDEV, find_keyboard_event_devices

RULE_SOURCE = Path("/usr/share/doc/g915x-rgb/70-g915x-typing.rules")
RULE_PATH = Path("/etc/udev/rules.d") / RULE_SOURCE.name
PKEXEC_DISMISSED = 126


def key_access() -> str:
    """Whether key presses can be read: "allowed", or what is in the way."""
    if not HAVE_EVDEV:
        return "no_evdev"
    devices = find_keyboard_event_devices()
    if any(os.access(path, os.R_OK) for path in devices):
        return "allowed"
    if RULE_PATH.exists():
        return "reconnect"          # the rule applies when the keyboard is plugged in
    return "denied"


class Setup(QObject):
    changed = Signal()
    message = Signal(str)
    openRequested = Signal()

    def __init__(self, needed: bool, parent=None) -> None:
        super().__init__(parent)
        self._needed = needed
        self._state = self._read()

    def _read(self) -> tuple[str, bool]:
        return key_access(), RULE_PATH.exists()

    @Slot()
    def refresh(self) -> None:
        state = self._read()
        if state != self._state:
            self._state = state
            self.changed.emit()

    @Slot()
    def open(self) -> None:
        self.refresh()
        self.openRequested.emit()

    @Slot()
    def finish(self) -> None:
        """Do not open by itself again."""
        if self._needed:
            self._needed = False
            try:
                set_setup_done()
            except OSError as e:
                self.message.emit(f"Could not save: {e.strerror or e}")

    @Slot()
    def allowKeys(self) -> None:
        """Install the optional device rule; the system asks for a password."""
        if not RULE_SOURCE.exists():
            self.message.emit(f"{RULE_SOURCE} is missing. Install the package first.")
            return
        self._as_root("/usr/bin/install", "-Dm644", str(RULE_SOURCE), str(RULE_PATH))

    @Slot()
    def disallowKeys(self) -> None:
        self._as_root("/usr/bin/rm", "-f", str(RULE_PATH),
                      success="Reconnect the keyboard to finish.")

    def _as_root(self, *command: str, success: str = "") -> None:
        def done(code, error) -> None:
            self.refresh()
            if code == 0:
                if success:
                    self.message.emit(success)
            elif code != PKEXEC_DISMISSED:
                self.message.emit(error or "Could not change the permission")
        run(self, "pkexec", list(command), done)

    needed = Property(bool, lambda self: self._needed, constant=True)
    keyAccess = Property(str, lambda self: self._state[0], notify=changed)
    ruleInstalled = Property(bool, lambda self: self._state[1], notify=changed)
