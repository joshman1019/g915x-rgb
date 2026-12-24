"""Run a program without blocking the interface."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QProcess
from shiboken6 import isValid


def run(parent: QObject, program: str, args: list[str], done: Callable[[int, str], None]) -> None:
    """Call done with the exit code and error output; the code is -1 if it cannot start."""
    proc = QProcess(parent)

    def finished(code, _status) -> None:
        if not isValid(proc):           # the interface closed while it was running
            return
        done(code, bytes(proc.readAllStandardError()).decode(errors="replace").strip())
        proc.deleteLater()

    def failed(error) -> None:
        if error == QProcess.ProcessError.FailedToStart:    # the others also finish
            done(-1, proc.errorString())
            proc.deleteLater()

    proc.finished.connect(finished)
    proc.errorOccurred.connect(failed)
    proc.start(program, args)
