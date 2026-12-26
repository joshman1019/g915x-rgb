"""A small picture of the keyboard with a profile's colors and effects."""

from __future__ import annotations

import json
import time

from PySide6.QtCore import Property, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from .animation import ANIMATIONS
from .keyboard_layout import G915X_KEYS, LAYOUT_HEIGHT, LAYOUT_WIDTH, ROW_TOP
from .layers import EffectPlayer
from .profile import Profile

# Many effects start dark; a still picture shows them a little further in.
STILL_STEP = 0.25           # seconds; short enough that an effect plays all of it
STILL_STEPS = range(2, 10)
FRAME_MS = 1000 // 12


class Thumbnail(QQuickPaintedItem):
    """Still, unless it is playing. ``look`` is a profile as JSON."""

    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._look = ""
        self._profile = Profile(name="")
        self._player = EffectPlayer()
        self._frame: dict = {}
        self._playing = False
        self._timer = QTimer(self, interval=FRAME_MS)
        self._timer.timeout.connect(self._play)
        self.visibleChanged.connect(self._run)

    def _set_look(self, look: str) -> None:
        if look == self._look:
            return
        self._look = look
        self._profile = Profile.from_dict(json.loads(look)) if look else Profile(name="")
        self._player.restart()
        now = time.monotonic()
        for step in range(STILL_STEPS.stop):
            self._draw(now + (step - STILL_STEPS.stop) * STILL_STEP)
            if step in STILL_STEPS and any(map(any, self._frame.values())):
                break
        self._run()
        self.changed.emit()

    def _set_playing(self, playing: bool) -> None:
        if playing != self._playing:
            self._playing = playing
            self._run()
            self.changed.emit()

    def _run(self) -> None:
        p = self._profile
        moves = any(e.name in ANIMATIONS for e in (p.ambient, *(x.effect for x in p.layers)))
        if self._playing and moves and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def _play(self) -> None:
        if self.window() is not None and self.window().isVisible():
            self._draw()

    def _draw(self, now: float | None = None) -> None:
        p = self._profile
        self._frame = self._player.frame(p.get_all_key_colors(), p.ambient, p.layers,
                                         time.monotonic() if now is None else now)
        self.update()

    def paint(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#17191b"))
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 3, 3)
        edge = 3.0
        dx, dy = ((self.width() - 2 * edge) / LAYOUT_WIDTH, (self.height() - 2 * edge) / LAYOUT_HEIGHT)
        gap = 0.2
        for k in G915X_KEYS:
            color = self._frame.get(k.address, (0, 0, 0))
            # Unlit keys are still there.
            painter.setBrush(QColor(*color) if max(color) > 40 else QColor("#2b2e31"))
            painter.drawRect(QRectF(edge + (k.x + gap / 2) * dx, edge + (k.y - ROW_TOP + gap / 2) * dy,
                                    (k.w - gap) * dx, (k.h - gap) * dy))

    look = Property(str, lambda self: self._look, _set_look, notify=changed)
    playing = Property(bool, lambda self: self._playing, _set_playing, notify=changed)
