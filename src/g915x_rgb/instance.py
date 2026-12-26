"""Keeps to one running copy of the app: a second one brings up the first."""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import ClassInfo, QObject, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage

from . import APP_ID

PATH = "/Window"


@ClassInfo({"D-Bus Interface": APP_ID})
class Instance(QObject):
    def __init__(self, show_window: Callable[[], None], parent=None) -> None:
        super().__init__(parent)
        self._show_window = show_window

    def claim(self) -> bool:
        """Become the running copy; False if there is one already."""
        bus = QDBusConnection.sessionBus()
        bus.registerObject(PATH, self, QDBusConnection.RegisterOption.ExportAllSlots)
        # Without a session bus nobody can be asked, so carry on.
        return not bus.isConnected() or bus.registerService(APP_ID)

    @Slot(str)
    def Show(self, token: str) -> None:
        if token:                       # lets the window come to the front on Wayland
            os.environ["XDG_ACTIVATION_TOKEN"] = token
        self._show_window()

    @staticmethod
    def show_other() -> None:
        call = QDBusMessage.createMethodCall(APP_ID, PATH, APP_ID, "Show")
        call.setArguments([os.environ.get("XDG_ACTIVATION_TOKEN", "")])
        QDBusConnection.sessionBus().call(call)
