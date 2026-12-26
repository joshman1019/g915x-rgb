"""State behind the Schedule page."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime

from PySide6.QtCore import Property, QObject, Signal, Slot

from .schedule import UNCHANGED, Entry, Schedule, parse_time


class ScheduleEditor(QObject):
    """What changes at which time. Every change is saved at once."""

    changed = Signal()
    message = Signal(str)

    def __init__(self, daemon, parent=None) -> None:
        super().__init__(parent)
        self._daemon = daemon
        self._schedule = Schedule.load()

    def _store(self) -> None:
        self._schedule.sort()
        # An edit is for the next time, and changes nothing right away.
        self._schedule.done = datetime.now()
        try:
            self._schedule.save()
        except OSError as e:
            self.message.emit(f"Could not save the schedule: {e.strerror or e}")
        self._daemon.reload_schedule()
        self.changed.emit()

    # ---------- profiles ----------
    def rename_profile(self, old: str, new: str) -> None:
        used = [e for e in self._schedule.entries if e.profile == old]
        for e in used:
            e.profile = new
        if used:
            self._store()

    def times_for(self, names: set[str]) -> list[str]:
        return [e.time for e in self._schedule.entries if e.profile in names]

    def forget_profiles(self, names: set[str]) -> Callable[[], None]:
        """Drop what only shows these profiles; call the result to bring it back."""
        before = [Entry(**asdict(e)) for e in self._schedule.entries]
        if not self.times_for(names):
            return lambda: None
        for e in self._schedule.entries:
            if e.profile in names:
                e.profile = ""
        self._schedule.entries = [
            e for e in self._schedule.entries if e.profile or e.brightness != UNCHANGED]
        self._store()
        after = [asdict(e) for e in self._schedule.entries]

        def restore() -> None:
            if [asdict(e) for e in self._schedule.entries] == after:    # not edited since
                self._schedule.entries = before
                self._store()
        return restore

    # ---------- editing ----------
    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        self._schedule.enabled = enabled
        self._store()

    @Slot(str, str, int, result=bool)
    def add(self, time: str, profile: str, brightness: int) -> bool:
        """Add a change; refused if it has no valid time or changes nothing."""
        parsed = parse_time(time)
        if parsed is None or not (profile or brightness != UNCHANGED):
            return False
        self._schedule.entries.append(Entry(parsed, profile, brightness))
        self._store()
        return True

    @Slot(int, str, "QVariant", result=bool)
    def update(self, index: int, field: str, value) -> bool:
        if not 0 <= index < len(self._schedule.entries):
            return False
        entry = Entry(**asdict(self._schedule.entries[index]))
        value = {"time": lambda: parse_time(str(value)), "profile": lambda: str(value),
                 "brightness": lambda: int(value)}[field]()
        if value is None:
            return False
        setattr(entry, field, value)
        if not entry.profile and entry.brightness == UNCHANGED:
            return False
        self._schedule.entries[index] = entry
        self._store()
        return True

    @Slot(int)
    def remove(self, index: int) -> None:
        if 0 <= index < len(self._schedule.entries):
            del self._schedule.entries[index]
            self._store()

    enabled = Property(bool, lambda self: self._schedule.enabled, notify=changed)
    items = Property("QVariantList", lambda self: [asdict(e) for e in self._schedule.entries],
                     notify=changed)
