"""Profiles in files of their own, to share or to keep a copy of."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from .config import write_json
from .profile import Profile

MAX_BYTES = 5_000_000
MAX_NAME = 60


def write_profiles(path: Path, profiles: Iterable[Profile]) -> None:
    write_json(path, {"g915x_profiles": [p.to_dict() for p in profiles]})


def read_profiles(path: Path) -> list[Profile]:
    """The profiles in an exported file, or in one from the settings folder.

    Raises ValueError if it holds anything else.
    """
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("the file is too large")
    data = json.loads(path.read_text(encoding="utf-8"), parse_constant=_refuse)
    if not isinstance(data, dict):
        raise ValueError("not a profile")
    entries = data.get("g915x_profiles", [data] if "groups" in data else None)
    if not isinstance(entries, list) or not entries:
        raise ValueError("not a profile")
    try:
        return [_read(entry) for entry in entries]
    except (AttributeError, KeyError, TypeError) as e:
        raise ValueError("a profile in it is damaged") from e


def _refuse(constant: str) -> float:
    raise ValueError(f"not a number: {constant}")


def _read(entry: dict) -> Profile:
    p = Profile.from_dict(entry)
    p.name = str(p.name).strip()[:MAX_NAME] or "Imported"
    for effect in (p.startup, p.ambient, *(layer.effect for layer in p.layers)):
        effect.name = str(effect.name)
        effect.speed = max(0.05, min(3.0, effect.speed))
        effect.intensity = max(0.05, min(3.0, effect.intensity))
    p.reactive.effect = str(p.reactive.effect)
    p.reactive.intensity = max(0.05, min(3.0, p.reactive.intensity))
    return p
