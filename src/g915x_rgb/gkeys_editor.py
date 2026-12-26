"""State behind the G keys page."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from copy import deepcopy

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot
from PySide6.QtGui import QKeySequence

from .gkey_actions import (
    DEFAULT_SET,
    GKEY_ADDRESSES,
    GKeySets,
    action_value,
    keys_switching_to,
    load_gkey_sets,
    make_action,
    rename_profile_target,
    save_gkey_sets,
)
from .keyboard_layout import KEY_BY_ADDRESS
from .profile import free_name


class GKeysEditor(QObject):
    """What each G key does, in each set. Changes are saved at once and are not part of undo."""

    changed = Signal()
    message = Signal(str)
    currentChanged = Signal()
    # The set that rules should use in place of another.
    setReplaced = Signal(str, str)

    def __init__(self, daemon, profile_names: Callable[[], Iterable[str]], parent=None) -> None:
        super().__init__(parent)
        self._daemon = daemon
        self._profile_names = profile_names
        self._sets = load_gkey_sets()
        self._set = DEFAULT_SET
        self._current = GKEY_ADDRESSES[0]
        self.changed.connect(self.currentChanged)

    @property
    def _actions(self) -> dict[int, dict]:
        return self._sets[self._set]

    def _store(self, sets: GKeySets, shown: str = "") -> bool:
        """Save these sets and use them, or keep the current ones if that fails."""
        try:
            save_gkey_sets(sets)
        except OSError as e:
            self.message.emit(f"Could not save G-key actions: {e}")
            return False
        self._sets = sets
        self._set = shown or self._set
        self._daemon.reload_gkey_actions()
        self.changed.emit()
        return True

    # ---------- profiles ----------
    def rename_profile(self, old: str, new: str) -> None:
        sets = deepcopy(self._sets)
        # A list, so that every set is changed.
        if any([rename_profile_target(actions, old, new) for actions in sets.values()]):
            self._store(sets)

    def forget_profiles(self, names: set[str]) -> Callable[[], None]:
        """Clear keys that switch to these profiles; call the result to bring them back."""
        gone = {name: {a: actions[a] for a in keys_switching_to(actions, names)}
                for name, actions in self._sets.items()}
        if not any(gone.values()):
            return lambda: None
        self._store({name: {a: action for a, action in actions.items() if a not in gone[name]}
                     for name, actions in self._sets.items()})

        def restore() -> None:
            # Keys assigned since stay, and sets removed since stay removed.
            self._store({name: {**gone.get(name, {}), **actions}
                         for name, actions in self._sets.items()})
        return restore

    def keys_for(self, names: set[str]) -> list[str]:
        """The G keys that switch to one of these profiles, with their set if not Default."""
        return [KEY_BY_ADDRESS[a].name + ("" if name == DEFAULT_SET else f" ({name})")
                for name, actions in self._sets.items()
                for a in keys_switching_to(actions, names)]

    # ---------- sets ----------
    @Slot(str)
    def selectSet(self, name: str) -> None:
        """Choose the set to edit."""
        if name in self._sets and name != self._set:
            self._set = name
            self.changed.emit()

    @Slot(str)
    def addSet(self, name: str) -> None:
        """Add an empty set and edit it."""
        if name := name.strip():
            name = free_name(name, self._sets)
            self._store({**self._sets, name: {}}, shown=name)

    @Slot(str)
    def renameSet(self, name: str) -> None:
        old, name = self._set, name.strip()
        if old == DEFAULT_SET or name in ("", old):
            return
        name = free_name(name, (n for n in self._sets if n != old))
        if self._store({name if n == old else n: actions for n, actions in self._sets.items()},
                       shown=name):
            self.setReplaced.emit(old, name)

    @Slot()
    def deleteSet(self) -> None:
        """Delete the set being edited; rules that use it go back to Default."""
        old = self._set
        if old != DEFAULT_SET and self._store(
                {n: actions for n, actions in self._sets.items() if n != old},
                shown=DEFAULT_SET):
            self.setReplaced.emit(old, DEFAULT_SET)

    # ---------- editing ----------
    @Slot(int)
    def select(self, address: int) -> None:
        """Choose the G key to edit."""
        if address in GKEY_ADDRESSES and address != self._current:
            self._current = address
            self.currentChanged.emit()

    @Slot(int, str, str)
    def setAction(self, address: int, action_type: str, value: str) -> None:
        """Assign a G key's action; an empty type removes it.

        value is the target profile, the keys to press or the text to type.
        """
        if address not in GKEY_ADDRESSES:
            return
        actions = {a: action for a, action in self._actions.items() if a != address}
        if action_type:
            action = make_action(action_type,
                                 value if action_type == "text" else value.strip())
            if action is None or (action_type == "switch_profile"
                                  and value not in self._profile_names()):
                return
            actions[address] = action
        if actions != self._actions:
            self._store({**self._sets, self._set: actions})

    @Slot(int, QKeySequence)
    def setKeys(self, address: int, keys: QKeySequence) -> None:
        """Assign recorded keys; clearing them removes the action."""
        text = keys.toString(QKeySequence.SequenceFormat.PortableText)
        self.setAction(address, "keys" if text else "", text)

    @Slot()
    def retryAccess(self) -> None:
        """Ask again for permission to press keys, after it was declined."""
        self._daemon.retry_macro_access()

    @Slot()
    def openShortcutSettings(self) -> None:
        """Open KDE's shortcut settings, where G keys can run commands."""
        if not QProcess.startDetached("systemsettings", ["kcm_keys"])[0]:
            self.message.emit("Could not open KDE's shortcut settings")

    def _describe(self, address: int) -> dict:
        action = self._actions.get(address)
        return {"address": address, "name": KEY_BY_ADDRESS[address].name,
                "type": action["type"] if action else "", "value": action_value(action)}

    items = Property("QVariantList", lambda self: [self._describe(a) for a in GKEY_ADDRESSES],
                     notify=changed)
    current = Property("QVariantMap", lambda self: self._describe(self._current),
                       notify=currentChanged)
    sets = Property("QStringList", lambda self: list(self._sets), notify=changed)
    currentSet = Property(str, lambda self: self._set, notify=changed)
    isDefaultSet = Property(bool, lambda self: self._set == DEFAULT_SET, notify=changed)
