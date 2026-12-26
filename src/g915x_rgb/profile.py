"""Profile model and persistence for G915 X RGB.

Profiles are stored as JSON in ``~/.config/g915x-rgb/profiles/``. The
schema is versioned; ``Profile.from_dict`` migrates v1 documents on read
so older profiles keep working after the schema bump.

A v2 profile carries:

* group/key colors (unchanged from v1)
* a startup-animation config that plays once after each login
* an optional ambient-animation config that loops continuously while the
  profile is active
* optional layers: more effects drawn over that, on some or all keys
* an optional reactive-overlay config (typing effects)
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import CONFIG_DIR, write_json
from .keyboard_layout import G915X_KEYS, KEY_BY_ADDRESS

PROFILES_DIR = CONFIG_DIR / "profiles"
ORDER_PATH = CONFIG_DIR / "profile_order.json"

SCHEMA_VERSION = 2

RGB = tuple[int, int, int]
DEFAULT_PRIMARY: RGB = (0x00, 0x80, 0xFF)
DEFAULT_SECONDARY: RGB = (0xFF, 0x40, 0x80)


@dataclass
class AnimationProfile:
    """Per-profile knobs for an animation slot (startup or ambient)."""

    name: str = ""                          # registered animation name; "" = none
    primary: RGB = DEFAULT_PRIMARY
    secondary: RGB = DEFAULT_SECONDARY
    speed: float = 1.0
    intensity: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "primary": _rgb_to_hex(self.primary),
            "secondary": _rgb_to_hex(self.secondary),
            "speed": self.speed,
            "intensity": self.intensity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AnimationProfile":
        return cls(
            name=data.get("name", ""),
            primary=_parse_hex(data.get("primary", _rgb_to_hex(DEFAULT_PRIMARY))),
            secondary=_parse_hex(data.get("secondary", _rgb_to_hex(DEFAULT_SECONDARY))),
            speed=float(data.get("speed", 1.0)),
            intensity=float(data.get("intensity", 1.0)),
        )


@dataclass
class LayerProfile:
    """An effect drawn over the background, on some keys or all of them."""

    effect: AnimationProfile = field(default_factory=AnimationProfile)
    keys: frozenset[int] | None = None      # None for every key
    add: bool = False                       # add light to what is below, or cover it

    def to_dict(self) -> dict[str, Any]:
        return {**self.effect.to_dict(), "add": self.add,
                "keys": None if self.keys is None else sorted(self.keys)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LayerProfile":
        keys = data.get("keys")
        return cls(effect=AnimationProfile.from_dict(data), add=bool(data.get("add", False)),
                   keys=None if keys is None else frozenset(int(a) for a in keys))


@dataclass
class ReactiveProfile:
    """Reactive typing overlay configuration."""

    effect: str = ""                         # "" | "glow" | "ripple" | "starburst"
    color: RGB = (255, 255, 255)
    intensity: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "effect": self.effect,
            "color": _rgb_to_hex(self.color),
            "intensity": self.intensity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReactiveProfile":
        return cls(
            effect=data.get("effect", ""),
            color=_parse_hex(data.get("color", "ffffff")),
            intensity=float(data.get("intensity", 1.0)),
        )


@dataclass
class Profile:
    name: str
    group_colors: dict[str, RGB] = field(default_factory=dict)
    key_colors: dict[int, RGB] = field(default_factory=dict)
    startup: AnimationProfile = field(default_factory=AnimationProfile)
    ambient: AnimationProfile = field(default_factory=AnimationProfile)
    layers: list[LayerProfile] = field(default_factory=list)    # from the bottom up
    reactive: ReactiveProfile = field(default_factory=ReactiveProfile)
    _saved_path: Path | None = field(default=None, repr=False)

    # ----- color resolution -----
    def get_effective_color(self, address: int) -> RGB:
        if address in self.key_colors:
            return self.key_colors[address]
        key = KEY_BY_ADDRESS.get(address)
        return self.group_colors.get(key.group, (0, 0, 0)) if key else (0, 0, 0)

    def get_all_key_colors(self) -> dict[int, RGB]:
        """Every key's color. Unset keys are black, so nothing from a
        previously applied profile stays lit."""
        colors = {k.address: self.group_colors.get(k.group, (0, 0, 0))
                  for k in G915X_KEYS}
        colors.update({a: c for a, c in self.key_colors.items() if a in colors})
        return colors

    # ----- serialization -----
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": SCHEMA_VERSION,
            "startup": self.startup.to_dict(),
            "ambient": self.ambient.to_dict(),
            "layers": [layer.to_dict() for layer in self.layers],
            "reactive": self.reactive.to_dict(),
            "groups": {
                g: _rgb_to_hex(c) for g, c in self.group_colors.items()
            },
            "individual_keys": {
                str(addr): _rgb_to_hex(c)
                for addr, c in self.key_colors.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Profile":
        version = int(data.get("version", 1))
        if version >= 2:
            return cls._from_v2(data)
        return cls._from_v1(data)

    @classmethod
    def _from_v2(cls, data: dict[str, Any]) -> "Profile":
        p = cls(name=data.get("name", "Unnamed"))
        if "startup" in data:
            p.startup = AnimationProfile.from_dict(data["startup"])
        if "ambient" in data:
            p.ambient = AnimationProfile.from_dict(data["ambient"])
        p.layers = [LayerProfile.from_dict(layer) for layer in data.get("layers", [])]
        if "reactive" in data:
            p.reactive = ReactiveProfile.from_dict(data["reactive"])
        for group, color_hex in data.get("groups", {}).items():
            p.group_colors[group] = _parse_hex(color_hex)
        for addr_str, color_hex in data.get("individual_keys", {}).items():
            p.key_colors[int(addr_str)] = _parse_hex(color_hex)
        return p

    @classmethod
    def _from_v1(cls, data: dict[str, Any]) -> "Profile":
        p = cls(name=data.get("name", "Unnamed"))
        anim = data.get("startup_animation", "")
        if anim is True:
            anim = "arch"
        elif anim is False:
            anim = ""

        p.startup = AnimationProfile(
            name=anim,
            primary=_parse_hex(data["animation_primary"])
            if "animation_primary" in data else DEFAULT_PRIMARY,
            secondary=_parse_hex(data["animation_secondary"])
            if "animation_secondary" in data else DEFAULT_SECONDARY,
        )
        for group, color_hex in data.get("groups", {}).items():
            p.group_colors[group] = _parse_hex(color_hex)
        for addr_str, color_hex in data.get("individual_keys", {}).items():
            p.key_colors[int(addr_str)] = _parse_hex(color_hex)
        return p

    def save(self) -> Path:
        """Atomically write the profile to disk; remove the prior file if renamed."""
        path = self._target_path()
        write_json(path, self.to_dict())
        if self._saved_path and self._saved_path != path and self._saved_path.exists():
            self._saved_path.unlink()
        self._saved_path = path
        return path

    def _target_path(self) -> Path:
        """A path for this name that no other profile is using."""
        stem = _safe_filename(self.name)
        path, n = PROFILES_DIR / f"{stem}.json", 2
        while path != self._saved_path and path.exists():
            path = PROFILES_DIR / f"{stem}_{n}.json"
            n += 1
        return path

    def delete(self) -> None:
        """Remove the profile's file, if it has one."""
        if self._saved_path is not None:
            self._saved_path.unlink(missing_ok=True)
            self._saved_path = None

    def restore(self, saved: Profile) -> None:
        """Bring back a deleted profile's file as last saved; edits since stay unsaved."""
        self._saved_path = saved.save()

    @classmethod
    def load(cls, path: Path) -> "Profile":
        with open(path) as f:
            p = cls.from_dict(json.load(f))
        p._saved_path = path
        return p


# =====================================================================
# Bulk operations
# =====================================================================

def list_profiles() -> list[Path]:
    if not PROFILES_DIR.exists():
        return []
    return sorted(PROFILES_DIR.glob("*.json"))


@dataclass
class LoadResult:
    profiles: list[Profile]
    errors: list[tuple[Path, str]]   # (path, error message)


def load_all_profiles_with_errors() -> LoadResult:
    """Load all saved profiles in order, and any per-file errors."""
    profiles: list[Profile] = []
    errors: list[tuple[Path, str]] = []
    for path in list_profiles():
        try:
            profiles.append(Profile.load(path))
        except (KeyError, ValueError, TypeError, AttributeError, OSError) as e:
            errors.append((path, f"{type(e).__name__}: {e}"))
    places = {name: i for i, name in enumerate(load_order())}
    profiles.sort(key=lambda p: places.get(p.name, len(places)))
    return LoadResult(profiles=profiles, errors=errors)


def load_order() -> list[str]:
    """Profile names in the order chosen in the interface; empty if none was."""
    try:
        names = json.loads(ORDER_PATH.read_text())
    except (OSError, ValueError):
        return []
    return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []


def save_order(names: list[str]) -> None:
    write_json(ORDER_PATH, names)


def load_all_profiles() -> list[Profile]:
    """Convenience wrapper for callers that don't care about errors."""
    return load_all_profiles_with_errors().profiles


def free_name(name: str, used: Iterable[str]) -> str:
    """The name, with a number if it is already used in any capitalization."""
    taken = {u.lower() for u in used}
    candidate, n = name, 2
    while candidate.lower() in taken:
        candidate, n = f"{name} {n}", n + 1
    return candidate


def create_default_profile() -> Profile:
    p = Profile(name="Default")
    p.group_colors["keys"] = (255, 255, 255)
    p.group_colors["fkeys"] = (200, 200, 255)
    p.group_colors["modifiers"] = (180, 180, 180)
    p.group_colors["arrows"] = (200, 200, 255)
    p.group_colors["numeric"] = (200, 200, 200)
    p.group_colors["functions"] = (180, 180, 255)
    p.group_colors["gkeys"] = (100, 0, 200)
    p.group_colors["logo"] = (100, 0, 200)
    p.group_colors["indicators"] = (200, 200, 200)
    p.group_colors["multimedia"] = (150, 150, 200)
    return p


def duplicate_profile(p: Profile, new_name: str) -> Profile:
    """Return a copy of ``p`` under a new name (unsaved)."""
    return Profile.from_dict({**p.to_dict(), "name": new_name})


# =====================================================================
# Helpers
# =====================================================================

def _parse_hex(hex_str: str) -> RGB:
    hex_str = str(hex_str).lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", hex_str):
        raise ValueError(f"not a color: {hex_str!r}")
    return (
        int(hex_str[0:2], 16),
        int(hex_str[2:4], 16),
        int(hex_str[4:6], 16),
    )


def _rgb_to_hex(c: RGB) -> str:
    r, g, b = c
    return f"{r:02x}{g:02x}{b:02x}"


def _safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-]", "_", name).lower() or "profile"
