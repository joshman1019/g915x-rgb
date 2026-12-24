"""State behind the G keys page."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot
from PySide6.QtGui import QKeySequence

from .gkey_actions import (
    GKEY_ADDRESSES,
    action_value,
    keys_switching_to,
    load_gkey_actions,
    make_action,
    rename_profile_target,
    save_gkey_actions,
)
from .keyboard_layout import KEY_BY_ADDRESS


class GKeysEditor(QObject):
    """What each G key does. Changes are saved at once and are not part of undo."""

    changed = Signal()
    message = Signal(str)
    currentChanged = Signal()

    def __init__(self, daemon, profile_names: Callable[[], Iterable[str]], parent=None) -> None:
        super().__init__(parent)
        self._daemon = daemon
        self._profile_names = profile_names
        self._actions = load_gkey_actions()
        self._current = GKEY_ADDRESSES[0]
        self.changed.connect(self.currentChanged)

    def _store(self, actions: dict[int, dict]) -> None:
        """Save these actions and use them, or keep the current ones if that fails."""
        try:
            save_gkey_actions(actions)
        except OSError as e:
            self.message.emit(f"Could not save G-key actions: {e}")
            return
        self._actions = actions
        self._daemon.reload_gkey_actions()
        self.changed.emit()

    # ---------- profiles ----------
    def rename_profile(self, old: str, new: str) -> None:
        actions = {a: dict(action) for a, action in self._actions.items()}
        if rename_profile_target(actions, old, new):
            self._store(actions)

    def forget_profiles(self, names: set[str]) -> Callable[[], None]:
        """Clear keys that switch to these profiles; call the result to bring them back."""
        gone = {a: self._actions[a] for a in keys_switching_to(self._actions, names)}
        if gone:
            self._store({a: action for a, action in self._actions.items() if a not in gone})

        def restore() -> None:
            if gone:
                self._store({**gone, **self._actions})      # keys assigned since stay
        return restore

    def keys_for(self, names: set[str]) -> list[str]:
        """The G keys that switch to one of these profiles."""
        return [KEY_BY_ADDRESS[a].name for a in keys_switching_to(self._actions, names)]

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
            self._store(actions)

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
