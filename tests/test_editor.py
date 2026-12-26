"""Editing behavior behind the interface."""

from __future__ import annotations

import json

import pytest

from g915x_rgb import config
from g915x_rgb.animation import ANIMATIONS
from g915x_rgb.auto_switch import AutoSwitchRules
from g915x_rgb.gkey_actions import load_gkey_sets
from g915x_rgb.keyboard_layout import KEY_BY_NAME, KEY_GROUPS, neighbor
from g915x_rgb.profile import Profile, load_all_profiles
from g915x_rgb.starters import starters

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QUrl  # noqa: E402


def test_selecting_changes_no_colors(editor):
    before = editor._p.to_dict()
    editor.selectAll()
    editor.keyClicked(0x10, True)
    editor.selectGroup("logo")
    assert editor._p.to_dict() == before and not editor.anyDirty


def test_switching_profiles_leaks_nothing(editor):
    editor.selectProfile(1)
    editor.selectProfile(0)
    assert not editor.anyDirty
    assert editor._profiles[1].group_colors == {"keys": (0, 255, 0)}


def test_fill_undo_redo(editor):
    editor.selectGroup("logo")
    editor.fill("#010203")
    assert editor._p.group_colors["logo"] == (1, 2, 3)
    editor.undo()
    assert editor._p.group_colors["logo"] == (255, 0, 0)
    editor.redo()
    assert editor._p.group_colors["logo"] == (1, 2, 3)


def test_gkey_action_saves_without_undo(editor):
    action = {"type": "switch_profile", "target": "Two"}

    editor.gkeys.setAction(180, "switch_profile", "Two")

    assert editor.gkeys._actions[180] == action
    assert not editor.profile["canUndo"]
    assert not editor.profile["canRedo"]

    editor.undo()
    assert editor.gkeys._actions[180] == action


def test_gkeys_press_keys_or_type_text(editor):
    from PySide6.QtGui import QKeySequence
    editor.gkeys.setKeys(180, QKeySequence("Ctrl+K, Ctrl+C"))
    editor.gkeys.setAction(181, "text", "hello ")
    editor.gkeys.setAction(182, "text", "")
    assert editor.gkeys._actions == {180: {"type": "keys", "keys": "Ctrl+K, Ctrl+C"},
                                    181: {"type": "text", "text": "hello "}}
    gkeys = editor.gkeys.items
    assert (gkeys[0]["type"], gkeys[0]["value"]) == ("keys", "Ctrl+K, Ctrl+C")
    assert ("reload_gkey_actions",) in editor._daemon.calls

    editor.gkeys.setKeys(180, QKeySequence())
    assert 180 not in editor.gkeys._actions


def test_typing_permission_can_be_asked_again(editor):
    editor.gkeys.retryAccess()
    assert ("retry_macro_access",) in editor._daemon.calls


def test_gkeys_take_actions_with_and_without_a_value(editor):
    keys = editor.gkeys
    keys.setAction(0xB4, "command", "  konsole ")
    keys.setAction(0xB5, "toggle_lights", "")
    keys.setAction(0xB6, "command", " ")            # nothing to run: refused
    assert [(i["type"], i["value"]) for i in keys.items[:3]] == [
        ("command", "konsole"), ("toggle_lights", ""), ("", "")]


def test_blend_spans_the_selection_and_resets(editor):
    editor.selectGroup("fkeys")
    editor.blend("#000000", "#ffffff", "across")
    keys = sorted(KEY_GROUPS["fkeys"], key=lambda k: k.x)
    assert editor._p.get_effective_color(keys[0].address) == (0, 0, 0)
    assert editor._p.get_effective_color(keys[-1].address) == (255, 255, 255)
    editor.resetToGroup()
    assert editor._p.get_effective_color(keys[0].address) == (255, 0, 0)


def test_rename_save_and_delete(editor):
    editor.rules.add("konsole", "", "One")
    editor.rules.setFallback("One")
    editor.setOption("lock_profile", "One")
    editor.renameProfile("Renamed")
    assert editor.save()
    assert editor.options["lock_profile"] == "Renamed"
    assert editor.rules._rules.rules[0].profile == "Renamed"
    assert editor.rules._rules.fallback == "Renamed"
    assert editor.rules.fallback == "Renamed"
    assert {p.name for p in load_all_profiles()} == {"Renamed", "Two"}
    editor.deleteProfile()
    assert [p.name for p in load_all_profiles()] == ["Two"]
    editor.deleteProfile()
    assert [p.name for p in load_all_profiles()] == ["Two"]


def test_deleting_a_profile_clears_what_points_to_it(editor):
    editor.rules.add("konsole", "", "One")
    editor.rules.add("steam", "", "Two")
    editor.rules.setFallback("One")
    editor.gkeys.setAction(0xB4, "switch_profile", "One")
    editor.gkeys.setAction(0xB5, "switch_profile", "Two")
    editor.gkeys.setAction(0xB6, "text", "One")
    editor.setOption("lock_action", "profile")
    editor.setOption("lock_profile", "One")
    assert editor.profileUses() == {
        "rules": ["konsole"], "gkeyRules": [], "gkeys": ["G1"], "times": [], "fallback": True, "lock": True}

    editor.deleteProfile()
    saved = AutoSwitchRules.load()
    assert [(r.class_regex, r.profile) for r in saved.rules] == [("steam", "Two")]
    assert saved.fallback is None
    assert load_gkey_sets()["Default"] == {0xB5: {"type": "switch_profile", "target": "Two"},
                                   0xB6: {"type": "text", "text": "One"}}
    assert (editor.options["lock_action"], editor.options["lock_profile"]) == ("off", "")
    assert editor._daemon.calls[-1] == ("apply", "Two", "")


def test_deleting_an_unused_profile_changes_nothing_else(editor):
    editor.rules.add("steam", "", "Two")
    editor.gkeys.setAction(0xB5, "switch_profile", "Two")
    editor.setOption("lock_profile", "Two")
    assert editor.profileUses() == {
        "rules": [], "gkeyRules": [], "gkeys": [], "times": [], "fallback": False, "lock": False}
    editor._daemon.calls.clear()
    editor.deleteProfile()
    assert editor._daemon.calls == [("apply", "Two", "")]


def test_deleting_a_renamed_profile_clears_its_saved_name(editor):
    editor.rules.add("konsole", "", "One")
    editor.renameProfile("Unsaved name")
    editor.gkeys.setAction(0xB4, "switch_profile", "Unsaved name")
    editor.deleteProfile()
    assert AutoSwitchRules.load().rules == [] and load_gkey_sets()["Default"] == {}


def test_a_failed_deletion_changes_nothing(editor, monkeypatch):
    def refuse(_profile):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Profile, "delete", refuse)
    editor.rules.add("konsole", "", "One")
    editor.deleteProfile()
    assert editor.profile["name"] == "One"
    assert [r.profile for r in AutoSwitchRules.load().rules] == ["One"]


def test_deleting_shows_the_next_profile_with_its_unsaved_edits(editor):
    editor.selectProfile(1)
    editor.setEffect("ambient", "name", "fire")
    editor.selectProfile(0)
    editor.deleteProfile()
    assert editor.profile["name"] == "Two"
    assert editor._daemon.calls[-1][0] == "preview"


def test_new_profiles_get_free_names(editor):
    editor.addProfile()
    editor.addProfile()
    assert [p.name for p in editor._profiles[2:]] == ["New profile", "New profile 2"]
    editor.selectProfile(0)
    editor.duplicateProfile()
    assert [p.name for p in editor._profiles[:3]] == ["One", "One copy", "Two"]
    assert editor.profile["name"] == "One copy"
    assert editor._p.group_colors == editor._profiles[0].group_colors


def test_save_all(editor):
    editor.setEffect("ambient", "name", "fire")
    editor.selectProfile(1)
    editor.setEffect("ambient", "speed", 2.0)
    assert editor.anyDirty and editor.saveAll() and not editor.anyDirty


def test_automatic_switch_never_leaves_unsaved_work(editor):
    editor._on_switched("Two", "window:steam")
    assert editor.profile["name"] == "Two"
    editor.setEffect("ambient", "name", "fire")
    editor._on_switched("One", "window:steam")
    assert editor.profile["name"] == "Two"


def test_login_effect_preview_shows_unsaved_edits(editor, monkeypatch):
    import g915x_rgb.screen_keyboard as module
    editor.screen.setPage("effects")
    editor.setEffect("startup", "name", "plasma")
    colors = editor._p.get_all_key_colors()
    assert editor._keys.colors == colors
    editor._daemon.calls.clear()

    editor.screen.setPlaying(False)            # pauses the background effect only
    editor.previewStartup()
    # The waiting edit goes first: sent later, it would cut the effect off.
    assert [call[0] for call in editor._daemon.calls] == ["preview", "preview_startup"]
    assert json.loads(editor._daemon.calls[1][1])["name"] == "plasma"
    assert not editor._push.isActive()
    assert editor._keys.colors != colors and editor.screen._frames.isActive()

    now = module.time.monotonic()
    monkeypatch.setattr(module.time, "monotonic", lambda: now + module.STARTUP_SECONDS)
    editor.screen.render()
    assert editor._keys.colors == colors and not editor.screen._frames.isActive()


def test_an_edit_ends_the_login_effect_preview(editor):
    editor.screen.setPage("effects")
    editor.setEffect("startup", "name", "plasma")
    editor.previewStartup()
    editor.setEffect("startup", "speed", 2.0)
    assert editor._keys.colors == editor._p.get_all_key_colors()


def test_a_gkey_action_that_cannot_be_saved_is_not_used(editor, monkeypatch):
    import g915x_rgb.gkeys_editor as module

    def refuse(_actions):
        raise PermissionError(13, "Permission denied")

    editor.gkeys.setAction(180, "text", "kept")
    messages = []
    editor.message.connect(messages.append)
    monkeypatch.setattr(module, "save_gkey_sets", refuse)
    editor._daemon.calls.clear()
    editor.gkeys.setAction(180, "text", "lost")
    assert editor.gkeys.items[0]["value"] == "kept"
    assert editor._daemon.calls == [] and len(messages) == 1


def saved_rules():
    return [(r.class_regex, r.title_contains, r.profile) for r in AutoSwitchRules.load().rules]


def shown_rules(editor):
    model = editor.rules.items
    return [tuple(model.data(model.index(row), role) for role in model.ROLES)
            for row in range(model.rowCount())]


def test_rules_match_applications_titles_or_both(editor):
    editor.rules.add("konsole", "", "One")
    editor.rules.add("", " vim ", "Two")
    editor.rules.add("firefox", "YouTube", "One")
    editor.rules.add(" ", "", "Two")            # matches nothing
    assert saved_rules() == [("konsole", None, "One"), (None, "vim", "Two"),
                             ("firefox", "YouTube", "One")]
    assert shown_rules(editor)[1] == ("", "vim", "Two", "fade", "Default")


def test_a_rule_keeps_something_to_match(editor):
    editor.rules.add("konsole", "", "One")
    assert not editor.rules.update(0, "class_regex", " ")
    assert editor.rules.update(0, "title_contains", "vim")
    assert editor.rules.update(0, "class_regex", "")
    assert not editor.rules.update(0, "title_contains", "")
    assert saved_rules() == [(None, "vim", "One")]


def test_rules_can_be_reordered(editor):
    from PySide6.QtTest import QAbstractItemModelTester
    tester = QAbstractItemModelTester(     # noqa: F841 (checks every change)
        editor.rules.items, QAbstractItemModelTester.FailureReportingMode.Fatal)
    for name in ("a", "b", "c"):
        editor.rules.add(name, "", "One")
    editor.rules.move(0, 2)
    assert [r[0] for r in saved_rules()] == ["b", "c", "a"]
    editor.rules.move(2, 1)
    assert [r[0] for r in saved_rules()] == ["b", "a", "c"]
    assert [r[0] for r in shown_rules(editor)] == ["b", "a", "c"]
    editor._daemon.calls.clear()
    for index, to in ((0, 0), (0, 3), (-1, 0)):
        editor.rules.move(index, to)
    assert editor._daemon.calls == []
    editor.rules.remove(1)
    assert [r[0] for r in saved_rules()] == ["b", "c"]


def test_undoing_a_deletion_brings_everything_back(editor):
    editor.rules.add("steam", "", "Two")
    editor.rules.add("konsole", "", "One")
    editor.rules.setFallback("One")
    editor.gkeys.setAction(0xB4, "switch_profile", "One")
    editor.setOption("lock_action", "profile")
    editor.setOption("lock_profile", "One")
    editor.setEffect("ambient", "name", "fire")         # not saved
    before = (saved_rules(), load_gkey_sets()["Default"], editor.options, editor.rules.fallback)

    deleted = []
    editor.profileDeleted.connect(deleted.append)
    editor.deleteProfile()
    assert deleted == ["One"] and saved_rules() == [("steam", None, "Two")]
    editor.undoDelete()
    assert (saved_rules(), load_gkey_sets()["Default"], editor.options, editor.rules.fallback) == before
    assert editor.profile["name"] == "One" and editor.profile["dirty"]
    assert editor.profile["index"] == 0
    assert [(p.name, p.ambient.name) for p in load_all_profiles()] == [("One", ""), ("Two", "")]
    editor.undo()
    assert not editor.anyDirty
    editor.undoDelete()                                 # only once
    assert len(editor._profiles) == 2


def test_undoing_a_deletion_keeps_later_choices(editor):
    editor.rules.setFallback("One")
    editor.gkeys.setAction(0xB4, "switch_profile", "One")
    editor.setOption("lock_action", "profile")
    editor.setOption("lock_profile", "One")
    editor.deleteProfile()
    editor.rules.setFallback("Two")
    editor.gkeys.setAction(0xB4, "text", "hi")
    editor.setOption("lock_action", "keep")
    editor.undoDelete()
    assert editor.rules.fallback == "Two"
    assert load_gkey_sets()["Default"] == {0xB4: {"type": "text", "text": "hi"}}
    assert editor.options["lock_action"] == "keep"


def test_undoing_a_deletion_never_replaces_another_profile(editor):
    messages = []
    editor.message.connect(messages.append)
    editor.deleteProfile()
    editor.renameProfile("One")
    editor.undoDelete()
    assert len(editor._profiles) == 1 and len(messages) == 1


def test_profiles_keep_their_order(editor):
    editor.addProfile()
    editor.renameProfile("Zed")
    editor.save()
    editor.moveProfile(2, 0)
    assert editor.profile["name"] == "Zed" and editor.profile["index"] == 0
    assert [p.name for p in load_all_profiles()] == ["Zed", "One", "Two"]
    editor.renameProfile("Yes")
    editor.save()
    assert [p.name for p in load_all_profiles()] == ["Yes", "One", "Two"]
    editor.moveProfile(0, 3)
    editor.moveProfile(-1, 0)
    assert [p.name for p in editor._profiles] == ["Yes", "One", "Two"]


def test_clicks_select_one_key_or_add_to_the_selection(editor):
    editor.keyClicked(0x10, False)
    editor.keyClicked(0x11, False)
    assert editor._keys.selection == {0x11}
    editor.keyClicked(0x10, True)
    assert editor._keys.selection == {0x10, 0x11}
    editor.keyClicked(0x11, True)
    assert editor._keys.selection == {0x10}


def test_arrow_keys_move_the_selection(editor):
    def at(name):
        return KEY_BY_NAME[name].address

    editor.keyClicked(at("S"), False)
    for (dx, dy), name in (((1, 0), "D"), ((0, -1), "E"), ((-1, 0), "W"), ((0, 1), "S")):
        editor.moveSelection(dx, dy, False)
        assert editor._keys.selection == {at(name)}
    editor.moveSelection(1, 0, True)
    assert editor._keys.selection == {at("S"), at("D")}
    editor.keyClicked(at("Num0"), False)
    editor.moveSelection(0, 1, False)                   # nothing below
    assert editor._keys.selection == {at("Num0")}


def test_arrow_keys_reach_every_key():
    reached, waiting = set(), [KEY_BY_NAME["S"]]
    while waiting:
        key = waiting.pop()
        if key.name not in reached:
            reached.add(key.name)
            waiting += [neighbor(key, *step) for step in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    assert reached == set(KEY_BY_NAME)


def rule_sets():
    return [(r.class_regex, r.profile, r.gkeys) for r in AutoSwitchRules.load().rules]


def test_g_key_sets_are_added_renamed_and_deleted(editor):
    editor.gkeys.setAction(0xB4, "text", "default")
    editor.gkeys.addSet(" ")
    editor.gkeys.addSet("Shell")
    assert editor.gkeys.currentSet == "Shell" and editor.gkeys.current["type"] == ""
    editor.gkeys.setAction(0xB4, "text", "ls")
    editor.gkeys.addSet("shell")
    assert editor.gkeys.sets == ["Default", "Shell", "shell 2"]
    editor.gkeys.selectSet("Shell")
    editor.rules.add("konsole", "", "", "Shell")
    editor.rules.add("game", "", "One", "")
    assert editor.rules.patternsUsing("Shell") == ["konsole"]

    editor.gkeys.renameSet("Terminal")
    assert load_gkey_sets()["Terminal"] == {0xB4: {"type": "text", "text": "ls"}}
    assert rule_sets() == [("konsole", "", "Terminal"), ("game", "One", "")]
    editor.gkeys.deleteSet()
    assert editor.gkeys.currentSet == "Default"
    assert rule_sets() == [("konsole", "", "Default"), ("game", "One", "")]
    editor.gkeys.renameSet("Other")
    editor.gkeys.deleteSet()                    # Default stays
    assert list(load_gkey_sets()) == ["Default", "shell 2"]
    assert editor.gkeys.current["value"] == "default"


def test_a_profile_is_followed_in_every_set(editor):
    editor.gkeys.setAction(0xB4, "switch_profile", "One")
    editor.gkeys.addSet("Shell")
    editor.gkeys.setAction(0xB5, "switch_profile", "One")
    editor.renameProfile("Renamed")
    editor.save()
    before = load_gkey_sets()
    assert [a["target"] for actions in before.values() for a in actions.values()] == ["Renamed"] * 2
    assert editor.profileUses()["gkeys"] == ["G1", "G2 (Shell)"]
    editor.deleteProfile()
    assert load_gkey_sets() == {"Default": {}, "Shell": {}}
    editor.undoDelete()
    assert load_gkey_sets() == before


def test_a_rule_keeps_its_g_keys_when_its_profile_is_deleted(editor):
    editor.rules.add("a", "", "One")
    editor.rules.add("b", "", "One", "")
    editor.rules.add("c", "", "Two")
    before = rule_sets()
    uses = editor.profileUses()
    assert (uses["rules"], uses["gkeyRules"]) == (["a"], ["b"])
    editor.deleteProfile()
    assert rule_sets() == [("b", "", ""), ("c", "Two", "Default")]
    editor.undoDelete()
    assert rule_sets() == before

    editor.deleteProfile()
    editor.rules.remove(0)                      # removed since: stays removed
    editor.undoDelete()
    assert rule_sets() == [("a", "One", "Default"), ("c", "Two", "Default")]


def test_options_follow_changes_made_elsewhere(editor):
    changed = []
    editor.optionsChanged.connect(lambda: changed.append(editor.options["brightness"]))
    editor._daemon.status.emit({"options": {**editor.options, "brightness": 40, "unknown": 1}})
    editor._daemon.status.emit({"options": dict(editor.options)})
    assert changed == [40] and "unknown" not in editor.options


def test_the_editor_follows_a_command(editor):
    editor._daemon.switched.emit("Two", "command")
    assert editor.profile["name"] == "Two"


def test_blends_go_down_and_outward(editor):
    editor.selectAll()
    color = lambda name: editor._p.get_effective_color(KEY_BY_NAME[name].address)[0]  # noqa: E731
    editor.blend("#000000", "#ff0000", "down")
    assert color("G6") == 0 and color("Space") == 255
    assert color("Q") == color("P")
    editor.blend("#000000", "#ff0000", "outward")
    assert color("Num0") > color("P") < color("G1")


def test_brightness_keeps_the_hue_and_the_groups(editor):
    editor.selectGroup("fkeys")
    editor.fill("#64c800")
    editor.scaleBrightness(0.5)
    assert editor._p.group_colors["fkeys"] == (50, 100, 0) and editor._p.key_colors == {}
    editor.scaleBrightness(10.0)
    assert editor._p.group_colors["fkeys"] == (127, 255, 0)


def test_keys_of_the_same_color_are_selected(editor):
    editor.selectGroup("fkeys")
    editor.fill("#0000ff")
    editor.keyClicked(KEY_BY_NAME["F1"].address, False)
    editor.selectSameColor()
    assert editor.selection["count"] == 12


def test_recent_colors_are_remembered(editor):
    editor.selectGroup("fkeys")
    for i in range(10):
        editor.fill(f"#0000{i:02x}")
    editor.fill("#000005")
    assert editor.recentColors[:3] == ["#000005", "#000009", "#000008"]
    assert len(editor.recentColors) == 8 == len(config.get_recent_colors())


def test_new_profiles_get_the_name_and_look_that_were_chosen(editor):
    editor.addProfile(" Deep ", "Ocean")
    assert editor.profile["name"] == "Deep" and editor.profile["ambient"]["name"] == "plasma"
    editor.addProfile("deep", "Plain")
    assert editor.profile["name"] == "deep 2"
    editor.duplicateProfile("Copy")
    assert editor.profile["name"] == "Copy"


def test_every_starter_is_complete():
    for name, p in starters().items():
        assert Profile.from_dict(json.loads(json.dumps(p.to_dict()))).to_dict() == p.to_dict(), name
        names = [p.ambient.name, *(x.effect.name for x in p.layers)]
        assert all(n in ANIMATIONS for n in names if n), name


def test_profiles_are_exported_and_imported(editor, tmp_path):
    messages = []
    editor.message.connect(messages.append)
    file = QUrl.fromLocalFile(str(tmp_path / "mine"))
    editor.exportProfiles(file, True)
    assert messages == ["Exported to mine.json"]
    editor.importProfiles(QUrl.fromLocalFile(str(tmp_path / "mine.json")))
    assert [p["name"] for p in editor.profiles] == ["One", "Two", "One 2", "Two 2"]
    assert editor.profile["name"] == "One 2" and not editor.anyDirty
    assert len(list(editor._p._saved_path.parent.glob("*.json"))) == 4



@pytest.mark.parametrize("text", [
    "", "[]", "{}", '{"g915x_profiles": []}', '{"g915x_profiles": [1]}',
    '{"version": 2, "groups": {"keys": "red"}}', '{"version": 2, "groups": []}',
    '{"version": 2, "groups": {}, "ambient": {"speed": NaN}}',
    '{"version": 2, "groups": {}, "layers": [{"keys": "x"}]}'])
def test_other_files_are_refused(editor, tmp_path, text):
    messages = []
    editor.message.connect(messages.append)
    (tmp_path / "x.json").write_text(text)
    editor.importProfiles(QUrl.fromLocalFile(str(tmp_path / "x.json")))
    assert len(messages) == 1 and messages[0].startswith("Could not import")
    assert len(editor.profiles) == 2
