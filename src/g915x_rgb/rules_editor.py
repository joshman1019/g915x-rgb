"""State behind the App rules page."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from .auto_switch import AutoSwitchRules, Rule


class RulesEditor(QObject):
    """The rules that switch profiles by application. Every change is saved at once."""

    changed = Signal()
    message = Signal(str)
    windowPicked = Signal(str)

    def __init__(self, daemon, parent=None) -> None:
        super().__init__(parent)
        self._daemon = daemon
        self._daemon.windowPicked.connect(self.windowPicked)
        self._rules = AutoSwitchRules.load()

    def _store(self) -> None:
        try:
            self._rules.save()
        except OSError as e:
            self.message.emit(f"Could not save rules: {e.strerror or e}")
        self._daemon.reload_rules()
        self.changed.emit()

    # ---------- profiles ----------
    def rename_profile(self, old: str, new: str) -> None:
        if self._rules.rename_profile(old, new):
            self._store()

    def forget_profiles(self, names: set[str]) -> None:
        if self._rules.remove_profiles(names):
            self._store()

    def patterns_for(self, names: set[str]) -> list[str]:
        """What the rules that show one of these profiles match."""
        return [r.class_regex or r.title_contains or ""
                for r in self._rules.rules if r.profile in names]

    # ---------- editing ----------
    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        self._rules.enabled = enabled
        self._store()

    @Slot(str, str)
    def add(self, pattern: str, profile: str) -> None:
        if pattern.strip() and profile:
            self._rules.rules.append(Rule(profile=profile, class_regex=pattern.strip()))
            self._store()

    @Slot(int, str, str)
    def update(self, index: int, field: str, value: str) -> None:
        if 0 <= index < len(self._rules.rules) and field in ("profile", "transition", "class_regex"):
            if field == "class_regex" and not value.strip():
                return
            setattr(self._rules.rules[index], field, value)
            self._store()

    @Slot(int)
    def remove(self, index: int) -> None:
        if 0 <= index < len(self._rules.rules):
            del self._rules.rules[index]
            self._store()

    @Slot(str)
    def setFallback(self, profile: str) -> None:
        """The profile for windows no rule matches; empty keeps the chosen one."""
        self._rules.fallback = profile or None
        self._store()

    @Slot()
    def pickWindow(self) -> None:
        self._daemon.pick_window()

    def _get_items(self):
        return [{"pattern": r.class_regex or "", "profile": r.profile,
                 "transition": r.transition or self._rules.transition}
                for r in self._rules.rules]

    enabled = Property(bool, lambda self: self._rules.enabled, notify=changed)
    fallback = Property(str, lambda self: self._rules.fallback or "", notify=changed)
    items = Property("QVariantList", _get_items, notify=changed)
