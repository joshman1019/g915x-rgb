"""G-key actions, their sets and persistence."""

from __future__ import annotations

import json

from .config import CONFIG_DIR, write_json

GKEYS_PATH = CONFIG_DIR / "gkeys.json"
GKEY_ADDRESSES = range(0xB4, 0xBD)

# Named sets of actions by G key; app rules choose one, or NO_SET to turn the keys off.
GKeySets = dict[str, dict[int, dict]]
DEFAULT_SET = "Default"
NO_SET = ""

# Each action type, and the field that holds its value.
ACTION_FIELDS = {"switch_profile": "target", "keys": "keys", "text": "text"}
TYPING_ACTIONS = ("keys", "text")


def make_action(action_type: str, value: str) -> dict | None:
    """An action of a type with its value, or None if either is not valid."""
    action = {"type": action_type, ACTION_FIELDS.get(action_type, ""): value}
    return action if _valid_action(action) else None


def action_value(action: dict | None) -> str:
    """The value of an action: its target profile, keys or text."""
    return action.get(ACTION_FIELDS.get(action.get("type"), ""), "") if action else ""


def uses_typing(actions: dict[int, dict]) -> bool:
    """Whether any action sends key presses."""
    return any(a.get("type") in TYPING_ACTIONS for a in actions.values())


def _valid_action(action: object) -> bool:
    """Return whether an action has a known type and a value."""
    if not isinstance(action, dict) or action.get("type") not in ACTION_FIELDS:
        return False
    value = action.get(ACTION_FIELDS[action["type"]])
    return isinstance(value, str) and bool(value.strip())


def load_gkey_sets() -> GKeySets:
    """Load every set of actions, the Default set first."""
    try:
        data = json.loads(GKEYS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    saved = data.get("sets") if isinstance(data, dict) else None
    saved = saved if isinstance(saved, dict) else {}
    return {name: _valid_actions(saved.get(name))
            for name in (DEFAULT_SET, *(n for n in saved if n not in ("", DEFAULT_SET)))}


def _valid_actions(actions: object) -> dict[int, dict]:
    result = {}
    for address, action in actions.items() if isinstance(actions, dict) else ():
        try:
            address = int(address)
        except (TypeError, ValueError):
            continue
        if address in GKEY_ADDRESSES and _valid_action(action):
            result[address] = dict(action)
    return result


def save_gkey_sets(sets: GKeySets) -> None:
    write_json(GKEYS_PATH, {"sets": {
        name: {str(address): action for address, action in _valid_actions(actions).items()}
        for name, actions in sets.items()}})


def rename_profile_target(actions: dict[int, dict], old: str, new: str) -> bool:
    """Update shared actions that point to a renamed profile."""
    changed = False

    for action in actions.values():
        if action.get("type") == "switch_profile" and action.get("target") == old:
            action["target"] = new
            changed = True

    return changed


def keys_switching_to(actions: dict[int, dict], profiles: set[str]) -> list[int]:
    """The addresses of the G keys that switch to one of these profiles."""
    return sorted(address for address in actions
                  if get_profile_switch_target(actions, address) in profiles)


def get_profile_switch_target(
    actions: dict[int, dict], address: int
) -> str | None:
    """Return the target profile for a valid switch action."""
    action = actions.get(address)

    if not _valid_action(action) or action["type"] != "switch_profile":
        return None

    return action["target"].strip()
