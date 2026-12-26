"""Entry point for the Kirigami interface."""

from __future__ import annotations

import os
import signal
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from . import APP_ID
from .editor import Editor
from .instance import Instance
from .logging_setup import configure as configure_logging
from .thumbnail import Thumbnail
from .tray import Tray


def load_interface(editor: Editor, on_warnings: Callable[[list], None] | None = None,
                   ) -> QQmlApplicationEngine:
    """Open the main window; on_warnings receives problems in the interface files."""
    qmlRegisterType(Thumbnail, "G915X", 1, 0, "Thumbnail")
    engine = QQmlApplicationEngine()
    if on_warnings is not None:
        engine.warnings.connect(on_warnings)
    engine.setInitialProperties({"editor": editor})
    engine.load(str(Path(__file__).resolve().parent / "qml" / "Main.qml"))
    return engine


class App:
    """The window and the tray icon; the window is only made when first shown."""

    def __init__(self, app: QApplication) -> None:
        self._app = app
        self._engine: QQmlApplicationEngine | None = None
        self.editor = Editor(app)
        self.tray = Tray(self.editor, self.show_window, self.quit, app)
        self.editor.tray.changed.connect(self._keep_running)
        self._keep_running()

    def _keep_running(self) -> None:
        self._app.setQuitOnLastWindowClosed(not self.editor.tray.enabled)

    @property
    def window(self) -> QQuickWindow | None:
        roots = self._engine.rootObjects() if self._engine is not None else []
        return roots[0] if roots else None

    def show_window(self) -> None:
        if self._engine is None:
            self._engine = load_interface(self.editor)
        if self.window is None:         # its files did not load; the log says why
            self._app.exit(1)
            return
        self.editor.window_shown()
        self.window.show()
        self.window.raise_()
        self.window.requestActivate()

    def quit(self) -> None:
        """Quit, after asking about unsaved changes."""
        if self.editor.anyDirty:
            self.show_window()
            self.window.setProperty("quitting", True)
            self.window.close()
        else:
            self._app.quit()

    def close(self) -> None:
        self.editor.shutdown()
        self._engine = None             # before the objects its files refer to


def main() -> int:
    configure_logging("gui")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
    app = QApplication(sys.argv)
    app.setApplicationName("g915x-rgb")
    app.setApplicationDisplayName("G915 X Lighting")
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon.fromTheme("input-keyboard")))
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    ticker = QTimer(interval=500)       # lets Python see Ctrl+C
    ticker.timeout.connect(lambda: None)
    ticker.start()

    only_tray = "--tray" in sys.argv[1:]
    parts: list[App] = []
    instance = Instance(lambda: parts[0].show_window() if parts else None, app)
    if not instance.claim():
        if not only_tray:
            Instance.show_other()
        return 0
    main_app = App(app)
    parts.append(main_app)
    if not (only_tray and main_app.editor.tray.enabled):
        main_app.show_window()
        if main_app.window is None:
            return 1
    app.aboutToQuit.connect(main_app.close)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
