"""G-key macros: key sequences and text turned into key presses for a layout."""

from __future__ import annotations

import pytest

from g915x_rgb.macros import parse_key_sequence, plan_keys, plan_text

xkb = pytest.importorskip("g915x_rgb.xkb")
try:
    US, DE = xkb.Keymap.from_names("us"), xkb.Keymap.from_names("de")
except (OSError, ValueError):
    pytest.skip("libxkbcommon or its layouts are not installed", allow_module_level=True)

CTRL, SHIFT, META, ALTGR = 29, 42, 125, 100
KEY_1, KEY_T, KEY_Q, KEY_Y, KEY_Z = 2, 20, 16, 21, 44


def tap(key, *held):
    return ([(k, True) for k in held] + [(key, True), (key, False)]
            + [(k, False) for k in reversed(held)])


@pytest.mark.parametrize("text, chords", [
    ("Ctrl+Shift+T", [(["Ctrl", "Shift"], "T")]),
    ("Ctrl+K, Ctrl+C", [(["Ctrl"], "K"), (["Ctrl"], "C")]),
    ("Ctrl++", [(["Ctrl"], "+")]),
    ("Ctrl+,, Ctrl+K", [(["Ctrl"], ","), (["Ctrl"], "K")]),
    ("Num+5", [([], "5")]),
    ("Meta+Volume Up", [(["Meta"], "Volume Up")]),
])
def test_key_sequences_split_into_chords(text, chords):
    assert parse_key_sequence(text) == chords


def test_chords_hold_their_modifiers():
    assert plan_keys("Ctrl+Shift+T", US) == tap(KEY_T, CTRL, SHIFT)
    assert plan_keys("Ctrl+K, Meta+Z", US) == tap(37, CTRL) + tap(KEY_Z, META)


def test_shifted_characters_add_shift():
    assert plan_keys("Ctrl+!", US) == tap(KEY_1, CTRL, SHIFT)


def test_named_keys():
    assert plan_keys("F5", US) == tap(63)
    assert plan_keys("PgDown", US) == tap(109)
    assert plan_keys("Esc", US) == tap(1)


def test_letters_follow_the_layout():
    # Y and Z swap places on a German keyboard.
    assert plan_keys("Ctrl+Z", US) == tap(KEY_Z, CTRL)
    assert plan_keys("Ctrl+Z", DE) == tap(KEY_Y, CTRL)


def test_unknown_keys_and_modifiers_are_refused():
    with pytest.raises(ValueError):
        plan_keys("Hyper+X", US)
    with pytest.raises(ValueError):
        plan_keys("Ctrl+NoSuchKey", US)


def test_text_uses_shift_and_altgr():
    events, missing = plan_text("a@", US)
    assert events == tap(30) + tap(3, SHIFT) and missing == ""
    events, missing = plan_text("@", DE)
    assert events == tap(KEY_Q, ALTGR) and missing == ""


def test_text_reports_what_the_layout_cannot_type():
    events, missing = plan_text("hé😀é", US)
    assert events == tap(35) and missing == "é😀"


def test_newlines_press_enter():
    assert plan_text("\n", US)[0] == tap(28)
