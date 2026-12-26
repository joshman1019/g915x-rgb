"""The keyboard drawn on screen: its keys, their colors and running effects."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import (
    Property, QAbstractListModel, QModelIndex, QObject, Qt, QTimer, Signal, Slot,
)

from .animation import ANIMATIONS, STARTUP_SECONDS, _lerp
from .keyboard_layout import G915X_KEYS, LAYOUT_HEIGHT, LAYOUT_WIDTH, ROW_TOP
from .layers import EffectPlayer
from .profile import Profile, _rgb_to_hex
from .reactive import ReactiveOverlay

BLACK = (0, 0, 0)


def css_color(color) -> str:
    return "#" + _rgb_to_hex(color)


class KeyModel(QAbstractListModel):
    ROLES = {Qt.UserRole + 1 + i: n for i, n in enumerate(
        (b"name", b"label", b"keyX", b"keyY", b"keyW", b"keyH", b"address", b"lit", b"chosen"))}
    LIT, CHOSEN = Qt.UserRole + 8, Qt.UserRole + 9

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.colors: dict = {}
        self.selection: set[int] = set()

    def roleNames(self):
        return self.ROLES

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(G915X_KEYS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(G915X_KEYS):
            return None
        k = G915X_KEYS[index.row()]
        if role == self.LIT:
            return css_color(self.colors.get(k.address, BLACK))
        if role == self.CHOSEN:
            return k.address in self.selection
        values = (k.name, k.label or k.name, k.x, k.y, k.w, k.h, k.address)
        i = role - Qt.UserRole - 1
        return values[i] if 0 <= i < len(values) else None

    def refresh(self, role: int) -> None:
        self.dataChanged.emit(self.index(0), self.index(len(G915X_KEYS) - 1), [role])


class ScreenKeyboard(QObject):
    """Shows the selected profile, animating only on the pages about effects."""

    playingChanged = Signal()

    def __init__(self, profile: Callable[[], Profile], parent=None) -> None:
        super().__init__(parent)
        self._profile = profile
        self.model = KeyModel(self)
        self.page = "colors"
        self._playing = True
        self._shown = True              # False while the window is closed
        self._player = EffectPlayer()
        self._startup_ends = 0.0        # when a preview of the effect at login ends
        self._overlay = ReactiveOverlay("", BLACK)
        self._frames = QTimer(self, interval=1000 // 15)
        self._frames.timeout.connect(self.render)

    @Slot(str)
    def setPage(self, page: str) -> None:
        self.page = page
        self.render()

    @Slot(bool)
    def setPlaying(self, playing: bool) -> None:
        self._playing = playing
        self.playingChanged.emit()
        self.render()

    def press(self, address: int) -> None:
        """Show the typing effect as if this key was pressed."""
        self._overlay.trigger(address)

    def play_startup(self) -> None:
        """Play the profile's effect at login once."""
        self._startup_ends = time.monotonic() + STARTUP_SECONDS
        self._player.restart()
        self.render()

    def refresh(self) -> None:
        """Show the profile after a change."""
        self._startup_ends = 0.0        # the keyboard drops the preview too
        self.render()

    def render(self) -> None:
        p = self._profile()
        previewing = time.monotonic() < self._startup_ends
        # The keyboard plays the effect at login alone.
        effect, layers = (p.startup, []) if previewing else (p.ambient, p.layers)
        animate = self.page == "effects" and any(
            e.name in ANIMATIONS for e in (effect, *(layer.effect for layer in layers)))
        frame = p.get_all_key_colors()
        if animate:
            frame = self._player.frame(frame, effect, layers, time.monotonic())
        else:
            self._player.restart()
        typing = self.page == "typing" and bool(p.reactive.effect)
        if typing:
            o = self._overlay
            o.effect, o.color, o.intensity = p.reactive.effect, p.reactive.color, p.reactive.intensity
            for a, (color, alpha) in o(time.monotonic()).items():
                frame[a] = _lerp(frame.get(a, BLACK), color, alpha)
        if frame != self.model.colors:
            self.model.colors = frame
            self.model.refresh(KeyModel.LIT)
        run = self._shown and ((animate and (self._playing or previewing)) or typing)
        if run != self._frames.isActive():
            self._frames.start() if run else self._frames.stop()

    def set_shown(self, shown: bool) -> None:
        """Whether anyone can see it; nothing moves otherwise."""
        self._shown = shown
        self.render()

    keys = Property(QObject, lambda self: self.model, constant=True)
    layoutWidth = Property(float, lambda self: LAYOUT_WIDTH, constant=True)
    layoutTop = Property(float, lambda self: ROW_TOP, constant=True)
    layoutHeight = Property(float, lambda self: LAYOUT_HEIGHT, constant=True)
    playing = Property(bool, lambda self: self._playing, notify=playingChanged)
