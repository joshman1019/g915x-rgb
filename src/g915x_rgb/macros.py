"""Turn G-key macros into key presses for a keyboard layout.

Key combinations are stored as Qt's portable key sequence text, as KDE's
shortcut recorder produces it: "Ctrl+Shift+T", or "Ctrl+K, Ctrl+C" for a
sequence of combinations. Text is typed one character at a time.
"""

from __future__ import annotations

from .xkb import Keymap, keysym_for_char, keysym_from_name

# (evdev key code, pressed)
KeyEvent = tuple[int, bool]

MODIFIER_KEYS = {"Ctrl": 29, "Shift": 42, "Alt": 56, "Meta": 125}   # left-hand keys

# Qt's names for keys whose keysym is named differently.
_QT_KEY_NAMES = {
    "Esc": "Escape", "Backtab": "ISO_Left_Tab", "Backspace": "BackSpace",
    "Enter": "KP_Enter", "Ins": "Insert", "Del": "Delete", "SysReq": "Sys_Req",
    "PgUp": "Prior", "PgDown": "Next", "CapsLock": "Caps_Lock", "NumLock": "Num_Lock",
    "ScrollLock": "Scroll_Lock", "Space": "space",
    "Volume Down": "XF86AudioLowerVolume", "Volume Mute": "XF86AudioMute",
    "Volume Up": "XF86AudioRaiseVolume", "Media Play": "XF86AudioPlay",
    "Media Stop": "XF86AudioStop", "Media Previous": "XF86AudioPrev",
    "Media Next": "XF86AudioNext", "Toggle Media Play/Pause": "XF86AudioPlay",
    "Media Pause": "XF86AudioPause", "Microphone Mute": "XF86AudioMicMute",
    "Monitor Brightness Up": "XF86MonBrightnessUp",
    "Monitor Brightness Down": "XF86MonBrightnessDown",
    "Calculator": "XF86Calculator", "Tools": "XF86Tools",
}


def parse_key_sequence(text: str) -> list[tuple[list[str], str]]:
    """Split "Ctrl+K, Ctrl+C" into [(["Ctrl"], "K"), (["Ctrl"], "C")]."""
    chords = []
    for chord in text.split(", "):
        if not chord:
            continue
        if chord.endswith("++") or chord == "+":
            names, key = chord[:-2].split("+") if len(chord) > 2 else [], "+"
        else:
            *names, key = chord.split("+")
        # "Num" marks a keypad key in Qt; the key's own name already says which.
        chords.append(([n for n in names if n and n != "Num"], key))
    return chords


def _key_keysym(name: str) -> int:
    if len(name) == 1:
        return keysym_for_char(name.lower())
    return keysym_from_name(_QT_KEY_NAMES.get(name, name))


def _press(keys: list[int], key: int) -> list[KeyEvent]:
    """Hold keys, tap key, then let go of keys in reverse order."""
    return ([(k, True) for k in keys] + [(key, True), (key, False)]
            + [(k, False) for k in reversed(keys)])


def plan_keys(sequence: str, keymap: Keymap, group: int = 0) -> list[KeyEvent]:
    """The key presses for a key sequence; ValueError names a key the layout lacks."""
    events: list[KeyEvent] = []
    for names, key in parse_key_sequence(sequence):
        unknown = [n for n in names if n not in MODIFIER_KEYS]
        if unknown:
            raise ValueError(f"unknown modifier {unknown[0]!r} in {sequence!r}")
        stroke = keymap.stroke(_key_keysym(key), group)
        if stroke is None:
            raise ValueError(f"no key for {key!r} in this keyboard layout")
        held = [MODIFIER_KEYS[n] for n in names]
        held += [m for m in stroke.modifiers if m not in held]
        events += _press(held, stroke.key)
    return events


def plan_text(text: str, keymap: Keymap, group: int = 0) -> tuple[list[KeyEvent], str]:
    """The key presses that type text, and the characters the layout can't type."""
    events: list[KeyEvent] = []
    missing = ""
    for char in text:
        stroke = keymap.stroke(keysym_for_char(char), group)
        if stroke is None:
            missing += char if char not in missing else ""
        else:
            events += _press(list(stroke.modifiers), stroke.key)
    return events, missing
