"""Ready-made looks to start a new profile from."""

from __future__ import annotations

from .animation import RGB
from .keyboard_layout import KEY_BY_NAME, KEY_GROUPS
from .profile import (
    AnimationProfile, LayerProfile, Profile, ReactiveProfile, create_default_profile, _parse_hex,
)

FKEYS = frozenset(k.address for k in KEY_GROUPS["fkeys"])
ACCENTS = ("modifiers", "functions", "gkeys", "logo", "multimedia", "indicators")


def _two_tone(main: str, accent: str, **parts) -> Profile:
    """The typing keys in one color, and those around them in another."""
    p = Profile(name="", group_colors=dict.fromkeys(KEY_GROUPS, _parse_hex(main)), **parts)
    p.group_colors.update(dict.fromkeys(ACCENTS, _parse_hex(accent)))
    return p


def _effect(name: str, primary: str, secondary: str, speed: float = 1.0) -> AnimationProfile:
    return AnimationProfile(name, _parse_hex(primary), _parse_hex(secondary), speed)


def _gaming() -> Profile:
    p = Profile(name="", group_colors=dict.fromkeys(KEY_GROUPS, (24, 0, 48)))
    colors: dict[str, RGB] = {
        **dict.fromkeys("WASD", (255, 40, 40)), **dict.fromkeys("QERF", (255, 150, 0)),
        **dict.fromkeys("12345", (0, 160, 255)),
        **dict.fromkeys(("LShift", "LCtrl", "Space", "Tab", "Esc"), (0, 220, 120))}
    p.key_colors = {KEY_BY_NAME[name].address: color for name, color in colors.items()}
    return p


def starters() -> dict[str, Profile]:
    """New profiles by the name of their look, the plain one first."""
    return {
        "Plain": create_default_profile(),
        "Ocean": _two_tone("0050ff", "00c8c8", ambient=_effect("plasma", "0032ff", "00e0c8", 0.6)),
        "Sunset": _two_tone("ff5a00", "c80050", ambient=_effect("cascade", "ff7800", "c80064", 0.5)),
        "Northern lights": _two_tone("00c878", "5000c8",
                                     ambient=_effect("aurora", "00ff96", "7800ff", 0.6)),
        "Embers": _two_tone("ff4600", "780000", ambient=_effect("fire", "ff7800", "b40000")),
        "Writer": _two_tone("ffd2a0", "503c28", reactive=ReactiveProfile("glow", (120, 200, 255))),
        "Gaming": _gaming(),
        "System monitor": _two_tone("2846a0", "1e2850", layers=[
            LayerProfile(_effect("cpu", "00ff50", "ff2000"), keys=FKEYS)]),
    }
