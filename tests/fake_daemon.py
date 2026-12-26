"""A stand-in for the link to the service that records every call."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class FakeDaemon(QObject):
    status, switched, windowPicked = Signal(dict), Signal(str, str), Signal(str, str)

    def __init__(self):
        super().__init__()
        self.calls = []

    def start(self):
        pass

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *args: self.calls.append((name, *args))
