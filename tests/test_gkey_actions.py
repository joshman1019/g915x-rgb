import json

import g915x_rgb.gkey_actions as gkey_actions
from g915x_rgb.gkey_actions import (
    get_profile_switch_target,
    rename_profile_target,
)

def test_returns_target_for_switch_profile_action():
    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "Blue",
        }
    }

    assert get_profile_switch_target(actions, 0xB4) == "Blue"


def test_returns_none_when_action_is_missing():
    assert get_profile_switch_target({}, 0xB4) is None


def test_returns_none_for_unsupported_action():
    actions = {
        0xB4: {
            "type": "launch_application",
            "target": "Blue",
        }
    }

    assert get_profile_switch_target(actions, 0xB4) is None


def test_returns_none_for_invalid_target():
    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "   ",
        }
    }

    assert get_profile_switch_target(actions, 0xB4) is None


def test_returns_none_for_non_dict_action():
    assert get_profile_switch_target({0xB4: "Blue"}, 0xB4) is None


def test_strips_whitespace_from_profile_target():
    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "  Blue  ",
        }
    }

    assert get_profile_switch_target(actions, 0xB4) == "Blue"


def test_saves_actions_under_default_set(tmp_path, monkeypatch):
    path = tmp_path / "gkeys.json"
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", path)

    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "Blue",
        }
    }

    gkey_actions.save_gkey_sets({"Default": actions})

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {
        "sets": {
            "Default": {
                "180": {
                    "type": "switch_profile",
                    "target": "Blue",
                }
            }
        }
    }


def test_saved_actions_load_correctly(tmp_path, monkeypatch):
    path = tmp_path / "gkeys.json"
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", path)

    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "Blue",
        }
    }

    gkey_actions.save_gkey_sets({"Default": actions})

    assert gkey_actions.load_gkey_sets()["Default"] == actions


def test_rename_profile_target_updates_memory_and_saved_actions(
    tmp_path, monkeypatch
):
    path = tmp_path / "gkeys.json"
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", path)

    actions = {
        0xB4: {
            "type": "switch_profile",
            "target": "Old",
        }
    }

    assert rename_profile_target(actions, "Old", "New")
    assert actions[0xB4]["target"] == "New"

    gkey_actions.save_gkey_sets({"Default": actions})

    assert gkey_actions.load_gkey_sets()["Default"] == {
        0xB4: {
            "type": "switch_profile",
            "target": "New",
        }
    }


def test_typing_actions_need_a_value():
    assert gkey_actions.make_action("keys", "Ctrl+T") == {"type": "keys", "keys": "Ctrl+T"}
    assert gkey_actions.make_action("text", "hi ") == {"type": "text", "text": "hi "}
    assert gkey_actions.make_action("text", "") is None
    assert gkey_actions.make_action("launch", "x") is None


def test_action_values_and_typing():
    keys = gkey_actions.make_action("keys", "F5")
    switch = gkey_actions.make_action("switch_profile", "Blue")
    assert gkey_actions.action_value(keys) == "F5"
    assert gkey_actions.action_value(switch) == "Blue"
    assert gkey_actions.action_value(None) == ""
    assert gkey_actions.uses_typing({0xB4: keys})
    assert not gkey_actions.uses_typing({0xB4: switch})


def test_typing_actions_are_saved_and_loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", tmp_path / "gkeys.json")
    actions = {0xB4: {"type": "keys", "keys": "Ctrl+K, Ctrl+C"},
               0xB5: {"type": "text", "text": "hello"}}
    gkey_actions.save_gkey_sets({"Default": actions})
    assert gkey_actions.load_gkey_sets()["Default"] == actions
    assert gkey_actions.get_profile_switch_target(actions, 0xB4) is None


def test_sets_keep_their_names_with_default_first(tmp_path, monkeypatch):
    path = tmp_path / "gkeys.json"
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", path)
    assert gkey_actions.load_gkey_sets() == {"Default": {}}
    text = {"type": "text", "text": "ls"}
    path.write_text(json.dumps({"sets": {
        "Shell": {"180": text, "7": text, "x": text}, "Broken": 3, "": {"180": text}}}))
    sets = gkey_actions.load_gkey_sets()
    assert list(sets.items()) == [("Default", {}), ("Shell", {0xB4: text}), ("Broken", {})]
    gkey_actions.save_gkey_sets(sets)
    assert gkey_actions.load_gkey_sets() == sets
