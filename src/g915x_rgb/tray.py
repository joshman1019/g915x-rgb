"""The icon in the system tray, and the setting that shows it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import APP_ID
from .config import CONFIG_DIR

# Its presence is the setting: Plasma starts the tray icon from it at login.
AUTOSTART_PATH = CONFIG_DIR.parent / "autostart" / f"{APP_ID}.tray.desktop"
AUTOSTART = f"""[Desktop Entry]
Type=Application
Name=G915 X Lighting (tray icon)
Exec=g915x-rgb --tray
Icon={APP_ID}
NoDisplay=true
"""
BRIGHTNESS_LEVELS = (100, 75, 50, 25, 10)


class TraySetting(QObject):
    """Whether there is a tray icon, now and after each login."""

    changed = Signal()
    message = Signal(str)

    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        try:
            if enabled:
                AUTOSTART_PATH.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART_PATH.write_text(AUTOSTART)
            else:
                AUTOSTART_PATH.unlink(missing_ok=True)
        except OSError as e:
            self.message.emit(f"Could not change the tray icon: {e.strerror or e}")
        self.changed.emit()

    enabled = Property(bool, lambda self: AUTOSTART_PATH.exists(), notify=changed)


class Tray(QObject):
    """Profiles, brightness and the light switch in the menu of a tray icon."""

    def __init__(self, editor, show_window: Callable[[], None],
                 quit_app: Callable[[], None], parent=None) -> None:
        super().__init__(parent)
        self._editor = editor
        self._icon = QSystemTrayIcon(QIcon.fromTheme(APP_ID, QIcon.fromTheme("input-keyboard")), self)
        self._menu = QMenu()
        self._show_window = show_window
        self._quit = quit_app
        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(self._activated)
        for changed in (editor.profilesChanged, editor.profileChanged, editor.optionsChanged,
                        editor.statusChanged):
            changed.connect(self.refresh)
        editor.tray.changed.connect(self._show_or_hide)
        self._shown: tuple | None = None        # what the menu was made for
        self._show_or_hide()

    def _show_or_hide(self) -> None:
        self.refresh()
        self._icon.setVisible(self._editor.tray.enabled)

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_window()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self._editor.setOption("lights_on", not self._editor.options["lights_on"])

    def refresh(self) -> None:
        editor, options = self._editor, self._editor.options
        names = [p["name"] for p in editor.profiles]
        current = editor.profile["index"]
        shows = (names, current, options["lights_on"], options["brightness"],
                 editor.status.get("connected"))
        if shows == self._shown:
            return
        self._shown = shows

        self._menu.clear()
        self._add_choices(self._menu, enumerate(names), current, editor.selectProfile)
        self._menu.addSeparator()
        lights = self._menu.addAction("Lights on")
        lights.setCheckable(True)
        lights.setChecked(options["lights_on"])
        lights.toggled.connect(lambda on: editor.setOption("lights_on", on))
        levels = self._menu.addMenu(f"Brightness: {options['brightness']}%")
        levels.setEnabled(options["lights_on"])
        self._add_choices(levels, ((n, f"{n}%") for n in BRIGHTNESS_LEVELS),
                          options["brightness"], lambda n: editor.setOption("brightness", n))
        self._menu.addSeparator()
        self._menu.addAction(QIcon.fromTheme("configure"), "Open").triggered.connect(
            lambda: self._show_window())
        self._menu.addAction(QIcon.fromTheme("application-exit"), "Quit").triggered.connect(
            lambda: self._quit())

        self._icon.setToolTip("G915 X Lighting\n" + (
            "Keyboard not connected" if not editor.status.get("connected")
            else names[current] if options["lights_on"] else "Lights off"))

    @staticmethod
    def _add_choices(menu: QMenu, choices, current, chosen: Callable) -> None:
        group = QActionGroup(menu)
        for value, text in choices:
            action = QAction(text.replace("&", "&&"), group, checkable=True)
            action.setChecked(value == current)
            action.triggered.connect(lambda _on, value=value: chosen(value))
            menu.addAction(action)
