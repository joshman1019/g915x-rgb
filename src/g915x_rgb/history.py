"""Undo, redo and unsaved changes, for each open profile."""

from __future__ import annotations

import time

from .profile import Profile

MAX_UNDO = 50
MERGE_SECONDS = 0.8


class History:
    """Remembers earlier states of profiles, and how each was last saved."""

    def __init__(self) -> None:
        self._undo: dict[int, list[dict]] = {}
        self._redo: dict[int, list[dict]] = {}
        self._saved: dict[int, dict] = {}
        self._last_edit = ("", 0.0)

    def mark_saved(self, p: Profile) -> None:
        self._saved[id(p)] = p.to_dict()

    def is_dirty(self, p: Profile) -> bool:
        return self._saved.get(id(p)) != p.to_dict()

    def saved_name(self, p: Profile) -> str | None:
        """The name in the profile's file, or None if it was never saved."""
        return self._saved.get(id(p), {}).get("name")

    def saved_version(self, p: Profile) -> Profile | None:
        """The profile as last saved, or None if it never was."""
        data = self._saved.get(id(p))
        return Profile.from_dict(data) if data else None

    def revert(self, p: Profile) -> None:
        """Take back every change since the profile was saved, as one step."""
        saved = self._saved.get(id(p))
        if saved is not None and saved != p.to_dict():
            self.begin(p, "revert")
            self._replace(p, saved)

    def begin(self, p: Profile, what: str) -> None:
        """Record an undo step; rapid edits of one control share a step."""
        key, now = f"{id(p)}:{what}", time.monotonic()
        merge = key == self._last_edit[0] and now - self._last_edit[1] < MERGE_SECONDS
        self._last_edit = (key, now)
        if not merge:
            stack = self._undo.setdefault(id(p), [])
            stack.append(p.to_dict())
            del stack[:-MAX_UNDO]
        self._redo.pop(id(p), None)

    def can_undo(self, p: Profile) -> bool:
        return bool(self._undo.get(id(p)))

    def can_redo(self, p: Profile) -> bool:
        return bool(self._redo.get(id(p)))

    def undo(self, p: Profile) -> bool:
        """Take back the last step; whether there was one."""
        return self._step(p, self._undo, self._redo)

    def redo(self, p: Profile) -> bool:
        """Repeat the last step taken back; whether there was one."""
        return self._step(p, self._redo, self._undo)

    def _step(self, p: Profile, source: dict, target: dict) -> bool:
        stack = source.get(id(p))
        if not stack:
            return False
        target.setdefault(id(p), []).append(p.to_dict())
        self._replace(p, stack.pop())
        return True

    def _replace(self, p: Profile, data: dict) -> None:
        old = Profile.from_dict(data)
        p.name, p.group_colors, p.key_colors = old.name, old.group_colors, old.key_colors
        p.startup, p.ambient, p.layers = old.startup, old.ambient, old.layers
        p.reactive = old.reactive
        self._last_edit = ("", 0.0)

    def forget(self, p: Profile) -> None:
        for store in (self._undo, self._redo, self._saved):
            store.pop(id(p), None)
