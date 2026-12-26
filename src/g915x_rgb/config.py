"""Application configuration: last-used profile and device options."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Container
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "g915x-rgb"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_OPTIONS: dict[str, Any] = {
    "lock_action": "off",       # "off", "keep" or "profile"
    "lock_profile": "",         # shown while locked when lock_action is "profile"
    "idle_minutes": 0,          # 0 = never dim
    "battery_gkeys": False,
    "lights_on": True,
    "brightness": 100,          # percent, on top of what the profile says
    "caps_lock_color": "",      # shown while it is on; "" = the profile's color
    "num_lock_color": "",
    "layout": "ansi",           # used from the next start
}
OPTION_CHOICES: dict[str, Container] = {
    "lock_action": ("off", "keep", "profile"),
    "brightness": range(5, 101),
    "layout": ("ansi", "iso"),
}


def write_json(path: Path, data: Any) -> None:
    """Write JSON so that a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_config() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _update(**changes: Any) -> None:
    write_json(CONFIG_PATH, {**load_config(), **changes})


def get_last_profile() -> str | None:
    return load_config().get("last_profile")


def set_last_profile(profile_name: str) -> None:
    if get_last_profile() != profile_name:
        _update(last_profile=profile_name)


def is_setup_done() -> bool:
    return load_config().get("setup_done") is True


def set_setup_done() -> None:
    _update(setup_done=True)


def get_recent_colors() -> list[str]:
    """The colors used last, newest first, as six hex digits."""
    colors = load_config().get("recent_colors")
    return [c for c in colors if isinstance(c, str) and _is_color(c)] if isinstance(
        colors, list) else []


def set_recent_colors(colors: list[str]) -> None:
    _update(recent_colors=colors)


def get_portal_token() -> str:
    """The portal's restore token for typing macros, or "" if there is none."""
    token = load_config().get("portal_token")
    return token if isinstance(token, str) else ""


def set_portal_token(token: str) -> None:
    _update(portal_token=token)


def _is_color(text: str) -> bool:
    return re.fullmatch("[0-9a-fA-F]{6}", text) is not None


def _valid_option(name: str, value: Any) -> bool:
    if name.endswith("_color") and value and not _is_color(str(value)):
        return False
    return (type(value) is type(DEFAULT_OPTIONS[name])
            and value in OPTION_CHOICES.get(name, (value,)))


def get_options() -> dict[str, Any]:
    saved = load_config().get("options")
    saved = saved if isinstance(saved, dict) else {}
    if "lock_action" not in saved and saved.get("off_when_locked") is False:
        saved = {**saved, "lock_action": "keep"}   # saved before lock_action existed
    return {k: saved[k] if _valid_option(k, saved.get(k)) else v
            for k, v in DEFAULT_OPTIONS.items()}


def set_option(name: str, value: Any) -> bool:
    if name not in DEFAULT_OPTIONS or not _valid_option(name, value):
        return False
    _update(options={**get_options(), name: value})
    return True
