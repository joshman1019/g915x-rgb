"""State behind the App rules page."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    Property, QAbstractListModel, QModelIndex, QObject, Qt, Signal, Slot,
)

from .auto_switch import AutoSwitchRules, Rule


class RuleModel(QAbstractListModel):
    """The rules in order. Rows change in place, so editing one keeps the focus."""

    ROLES = {Qt.UserRole + 1 + i: n for i, n in enumerate(
        (b"pattern", b"title", b"profile", b"transition"))}

    def __init__(self, rules: AutoSwitchRules, parent=None) -> None:
        super().__init__(parent)
        self._rules = rules

    def roleNames(self):
        return self.ROLES

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rules.rules)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rules.rules):
            return None
        rule = self._rules.rules[index.row()]
        values = (rule.class_regex or "", rule.title_contains or "", rule.profile,
                  rule.transition or self._rules.transition)
        i = role - Qt.UserRole - 1
        return values[i] if 0 <= i < len(values) else None

    def append(self, rule: Rule) -> None:
        row = len(self._rules.rules)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rules.rules.append(rule)
        self.endInsertRows()

    def remove(self, row: int) -> None:
        self.beginRemoveRows(QModelIndex(), row, row)
        del self._rules.rules[row]
        self.endRemoveRows()

    def move(self, row: int, to: int) -> None:
        # Qt counts the place before the moved row is taken out.
        self.beginMoveRows(QModelIndex(), row, row, QModelIndex(), to + (to > row))
        self._rules.move(row, to)
        self.endMoveRows()

    def refresh(self, row: int) -> None:
        self.dataChanged.emit(self.index(row), self.index(row))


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
        self._model = RuleModel(self._rules, self)

    def _store(self) -> None:
        try:
            self._rules.save()
        except OSError as e:
            self.message.emit(f"Could not save rules: {e.strerror or e}")
        self._daemon.reload_rules()
        self.changed.emit()

    # ---------- profiles ----------
    def rename_profile(self, old: str, new: str) -> None:
        self._change_all(self._rules.rename_profile, old, new)

    def forget_profiles(self, names: set[str]) -> Callable[[], None]:
        """Remove what shows these profiles; call the result to bring it back."""
        removed = [(i, r) for i, r in enumerate(self._rules.rules) if r.profile in names]
        fallback = self._rules.fallback if self._rules.fallback in names else None
        self._change_all(self._rules.remove_profiles, names)
        return lambda: self._change_all(self._put_back, removed, fallback)

    def _put_back(self, removed: list[tuple[int, Rule]], fallback: str | None) -> bool:
        for index, rule in removed:
            self._rules.rules.insert(index, rule)
        if fallback and self._rules.fallback is None:       # not chosen again since
            self._rules.fallback = fallback
        return bool(removed or fallback)

    def _change_all(self, change, *args) -> None:
        self._model.beginResetModel()
        changed = change(*args)
        self._model.endResetModel()
        if changed:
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

    @Slot(str, str, str)
    def add(self, pattern: str, title: str, profile: str) -> None:
        """Add a rule for an application, a window title, or both together."""
        pattern, title = pattern.strip(), title.strip()
        if (pattern or title) and profile:
            self._model.append(Rule(profile=profile, class_regex=pattern or None,
                                    title_contains=title or None))
            self._store()

    @Slot(int, str, str, result=bool)
    def update(self, index: int, field: str, value: str) -> bool:
        """Change one field; refused if the rule would no longer match anything."""
        if not self._has(index) or field not in (
                "profile", "transition", "class_regex", "title_contains"):
            return False
        rule = self._rules.rules[index]
        if field in ("class_regex", "title_contains"):
            value = value.strip() or None
            other = rule.title_contains if field == "class_regex" else rule.class_regex
            if value is None and other is None:
                return False
        setattr(rule, field, value)
        self._model.refresh(index)
        self._store()
        return True

    @Slot(int)
    def remove(self, index: int) -> None:
        if self._has(index):
            self._model.remove(index)
            self._store()

    @Slot(int, int)
    def move(self, index: int, to: int) -> None:
        if index != to and self._has(index) and self._has(to):
            self._model.move(index, to)
            self._store()

    def _has(self, index: int) -> bool:
        return 0 <= index < len(self._rules.rules)

    @Slot(str)
    def setFallback(self, profile: str) -> None:
        """The profile for windows no rule matches; empty keeps the chosen one."""
        self._rules.fallback = profile or None
        self._store()

    @Slot()
    def pickWindow(self) -> None:
        self._daemon.pick_window()

    enabled = Property(bool, lambda self: self._rules.enabled, notify=changed)
    fallback = Property(str, lambda self: self._rules.fallback or "", notify=changed)
    items = Property(QObject, lambda self: self._model, constant=True)
