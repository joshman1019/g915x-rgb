"""Renderer, profile storage and daemon behavior, with a fake keyboard."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

from g915x_rgb import config
from g915x_rgb.keyboard_layout import ALL_ADDRESSES, KEY_GROUPS
from g915x_rgb.profile import Profile, load_all_profiles
from g915x_rgb.renderer import Renderer

pytest.importorskip("dbus")
from g915x_rgb import daemon  # noqa: E402


class FakeKeyboard:
    def __init__(self):
        self.is_connected = False
        self.lit = {}
        self.sent = 0
        self.fail = False

    def connect(self):
        self.is_connected = True

    def disconnect(self):
        self.is_connected = False

    def get_battery(self):
        return (10, False)

    def apply_key_colors(self, colors):
        if self.fail:
            raise OSError("gone")
        self.sent += len(colors)
        self.lit.update(colors)


def wait(condition, seconds=3.0):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        time.sleep(0.02)
    return condition()


def solid(name, color, **kw):
    return Profile(name=name, group_colors={g: color for g in KEY_GROUPS}, **kw)


def test_failed_frame_is_sent_again():
    kb = FakeKeyboard()
    r = Renderer(kb)
    kb.fail = True
    r._cancel.set()
    r._diff_send({1: (9, 9, 9)})
    kb.fail = False
    r._diff_send({1: (9, 9, 9)})
    assert kb.lit == {1: (9, 9, 9)}


def test_restart_resends_everything():
    kb = FakeKeyboard()
    r = Renderer(kb)
    r.set_base({1: (9, 9, 9)})
    r.start()
    assert wait(lambda: kb.lit)
    r.stop()
    kb.lit = {}
    r.start()
    assert wait(lambda: kb.lit)
    r.stop()


def test_names_that_look_alike_do_not_overwrite(home):
    a, b = Profile(name="A b"), Profile(name="A/b")
    assert a.save() != b.save()
    assert {p.name for p in load_all_profiles()} == {"A b", "A/b"}


def test_delete_and_rename_leave_no_files_behind(home):
    p = Profile(name="One")
    p.save()
    p.name = "Two"
    p.save()
    assert [q.name for q in load_all_profiles()] == ["Two"]
    p.delete()
    assert load_all_profiles() == []


def test_unset_groups_are_black():
    colors = Profile(name="x", group_colors={"keys": (1, 1, 1)}).get_all_key_colors()
    assert set(colors) == set(ALL_ADDRESSES)
    assert colors[KEY_GROUPS["logo"][0].address] == (0, 0, 0)


def test_damaged_profile_is_skipped(home):
    Profile(name="Good").save()
    (home / "profiles" / "bad.json").write_text('{"groups": {"keys": "zzz"}}')
    (home / "profiles" / "list.json").write_text("[]")
    assert [p.name for p in load_all_profiles()] == ["Good"]


def test_options_reject_unknown_names_and_types(home):
    assert not config.set_option("nope", 1)
    assert not config.set_option("idle_minutes", True)
    assert config.set_option("idle_minutes", 5)
    config.set_last_profile("x")
    assert config.get_options()["idle_minutes"] == 5
    assert not config.set_option("lock_action", "sometimes")


def test_lock_option_carries_over_from_the_checkbox(home):
    config.write_json(config.CONFIG_PATH, {"options": {"off_when_locked": False}})
    assert config.get_options()["lock_action"] == "keep"
    config.write_json(config.CONFIG_PATH, {"options": {"off_when_locked": True}})
    assert config.get_options()["lock_action"] == "off"


@pytest.fixture
def ctl(home):
    solid("Red", (255, 0, 0)).save()
    solid("Blue", (0, 0, 255)).save()
    kb = FakeKeyboard()
    c = daemon.Controller(kb, defer=lambda fn, *args: fn(*args))
    c.reload_profiles()
    config.set_last_profile("Red")
    c.connect()
    yield c, kb
    c.disconnect()


def all_lit(kb, color):
    return wait(lambda: len(kb.lit) == len(ALL_ADDRESSES) and set(kb.lit.values()) == {color})


def test_last_profile_is_applied_on_connect(ctl):
    assert all_lit(ctl[1], (255, 0, 0))


def test_reconnect_restores_lighting(ctl):
    c, kb = ctl
    assert all_lit(kb, (255, 0, 0))
    c.disconnect()
    kb.lit = {}
    c.connect()
    assert all_lit(kb, (255, 0, 0))


def test_preview_is_temporary(ctl):
    c, kb = ctl
    assert c.preview(json.dumps(solid("tmp", (1, 2, 3)).to_dict()))
    assert all_lit(kb, (1, 2, 3))
    assert config.get_last_profile() == "Red"
    c.stop_preview()
    assert all_lit(kb, (255, 0, 0))
    assert not c.preview("not json")


def test_transition_ends_on_the_new_profile(ctl):
    c, kb = ctl
    assert c.set_profile("Blue", "fade")
    assert all_lit(kb, (0, 0, 255))


def test_gkey_action_persists_across_profile_switches(ctl):
    c, _ = ctl
    g1 = KEY_GROUPS["gkeys"][0].address

    c._gkey_actions[g1] = {
        "type": "switch_profile",
        "target": "Blue",
    }

    c._key_pressed(g1)
    assert c.status.current_profile == "Blue"

    c.set_profile("Red")
    assert c.status.current_profile == "Red"

    c._key_pressed(g1)
    assert c.status.current_profile == "Blue"


def test_gkey_action_does_not_switch_profile_during_preview(ctl):
    c, _ = ctl
    g1 = KEY_GROUPS["gkeys"][0].address

    c._gkey_actions[g1] = {
        "type": "switch_profile",
        "target": "Blue",
    }

    c.preview(json.dumps(solid("tmp", (1, 2, 3)).to_dict()))
    c._key_pressed(g1)

    assert c.status.current_profile == "Red"

    c.stop_preview()
    c._key_pressed(g1)

    assert c.status.current_profile == "Blue"


def test_replaced_startup_effect_does_not_return(ctl):
    c, kb = ctl
    animated = solid("a", (1, 1, 1))
    animated.ambient.name = animated.startup.name = "plasma"
    c._show(animated)
    assert c._play_startup(animated.startup)
    c._show(solid("b", (2, 2, 2)))
    assert all_lit(kb, (2, 2, 2))
    assert c._renderer.ambient_name() == ""


def test_startup_effect_gives_way_to_the_background(ctl, monkeypatch):
    c, _ = ctl
    monkeypatch.setattr(daemon, "STARTUP_SECONDS", 0.2)
    p = solid("a", (1, 1, 1))
    p.startup.name, p.ambient.name = "plasma", "fire"
    c._show(p)
    assert c._play_startup(p.startup)
    assert c._renderer.ambient_name() == ""
    assert wait(lambda: c._renderer.ambient_name() == "fire")


@pytest.fixture
def played(ctl, home, monkeypatch):
    """The effects at login played since a login, with one set on each profile."""
    c, _ = ctl
    for profile, effect in (("Red", "plasma"), ("Blue", "fire")):
        c.find_profile(profile).startup.name = effect
    effects = []
    monkeypatch.setattr(c._renderer, "play_one_shot",
                        lambda name, *_args, **_kw: effects.append(name))
    c.disconnect()
    monkeypatch.setenv("XDG_SESSION_ID", "next")
    return effects


def test_login_effect_plays_once_per_login(ctl, played, monkeypatch):
    c, _ = ctl
    c.connect()
    assert played == ["plasma"]
    c.disconnect()
    c.connect()
    assert played == ["plasma"]
    c.disconnect()
    monkeypatch.setenv("XDG_SESSION_ID", "another")
    c.connect()
    assert played == ["plasma", "plasma"]


def test_login_effect_is_that_of_the_profile_a_rule_picks(ctl, played):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c._last_window = ("org.kde.konsole", "shell")
    c.connect()
    assert played == ["fire"]


def test_login_effect_preview_leaves_the_profile_alone(ctl, monkeypatch):
    c, kb = ctl
    assert all_lit(kb, (255, 0, 0))
    monkeypatch.setattr(daemon, "STARTUP_SECONDS", 0.2)
    assert c.preview_startup(json.dumps({"name": "plasma"}))
    assert wait(lambda: set(kb.lit.values()) != {(255, 0, 0)})
    assert all_lit(kb, (255, 0, 0))
    assert c.status.current_profile == "Red" and not c._previewing
    assert not c.preview_startup(json.dumps({"name": ""}))
    assert not c.preview_startup("not json")


def test_tiny_changes_are_skipped_only_while_moving():
    kb = FakeKeyboard()
    r = Renderer(kb)
    r._diff_send({1: (100, 0, 0), 2: (3, 0, 0)})
    r._moving = True
    r._diff_send({1: (102, 0, 0), 2: (0, 0, 0)})
    assert kb.lit == {1: (100, 0, 0), 2: (0, 0, 0)}
    r._moving = False
    r._diff_send({1: (102, 0, 0), 2: (0, 0, 0)})
    assert kb.lit[1] == (102, 0, 0)


def test_lock_turns_off_and_unlock_restores(ctl):
    c, kb = ctl
    assert all_lit(kb, (255, 0, 0))
    c.set_locked(True)
    assert all_lit(kb, (0, 0, 0))
    c.set_locked(False)
    assert all_lit(kb, (255, 0, 0))


def test_lock_can_keep_the_lighting(ctl):
    c, kb = ctl
    c.set_option("lock_action", "keep")
    c.set_locked(True)
    assert all_lit(kb, (255, 0, 0))


def test_lock_profile_shows_until_unlock(ctl):
    c, kb = ctl
    c.set_option("lock_action", "profile")
    c.set_option("lock_profile", "Blue")
    c.set_locked(True)
    assert all_lit(kb, (0, 0, 255))
    assert c.status.current_profile == "Red"
    c.set_locked(False)
    assert all_lit(kb, (255, 0, 0))


def test_switches_while_locked_wait_for_unlock(ctl):
    c, kb = ctl
    solid("Green", (0, 255, 0)).save()
    c.reload_profiles()
    c.set_option("lock_action", "profile")
    c.set_option("lock_profile", "Blue")
    c.set_locked(True)
    c.set_profile("Green")
    assert all_lit(kb, (0, 0, 255))
    c.set_locked(False)
    assert all_lit(kb, (0, 255, 0))


def test_missing_lock_profile_turns_off(ctl):
    c, kb = ctl
    c.set_option("lock_action", "profile")
    c.set_option("lock_profile", "Gone")
    c.set_locked(True)
    assert all_lit(kb, (0, 0, 0))


class FakeVirtualKeyboard:
    """Runs each macro's plan against a US layout and keeps the key events."""

    def __init__(self):
        self.events, self.prepared, self.retried = [], 0, 0

    def send(self, plan):
        from g915x_rgb.xkb import Keymap
        self.events += plan(Keymap.from_names("us"), 0)

    def prepare(self):
        self.prepared += 1

    def retry(self):
        self.retried += 1

    def close(self):
        pass


@pytest.fixture
def typing_ctl(ctl):
    pytest.importorskip("g915x_rgb.xkb")
    c, kb = ctl
    c._keyboard = FakeVirtualKeyboard()
    return c, c._keyboard


def test_gkeys_press_keys_and_type_text(typing_ctl):
    c, vk = typing_ctl
    g1, g2 = KEY_GROUPS["gkeys"][0].address, KEY_GROUPS["gkeys"][1].address
    c._gkey_actions = {g1: {"type": "keys", "keys": "Ctrl+T"},
                       g2: {"type": "text", "text": "Hi"}}
    c._key_pressed(g1)
    assert vk.events == [(29, True), (20, True), (20, False), (29, False)]
    vk.events.clear()
    c._key_pressed(g2)
    assert vk.events == [(42, True), (35, True), (35, False), (42, False),
                         (23, True), (23, False)]
    assert c.status.current_profile == "Red"


def test_assigning_a_typing_action_asks_for_permission(typing_ctl, home):
    from g915x_rgb import gkey_actions
    c, vk = typing_ctl
    gkey_actions.save_gkey_sets({"Default": {0xB4: {"type": "switch_profile", "target": "Blue"}}})
    c.reload_gkey_actions()
    assert vk.prepared == 0
    gkey_actions.save_gkey_sets({"Default": {0xB4: {"type": "text", "text": "hi"}}})
    c.reload_gkey_actions()
    assert vk.prepared == 1


def test_macro_permission_is_reported_and_can_be_asked_again(typing_ctl):
    c, vk = typing_ctl
    statuses = []
    c.on_status = statuses.append
    c._macro_access_changed("denied")
    assert statuses[-1]["macro_access"] == "denied"
    c.retry_macro_access()
    assert vk.retried == 1


def test_gkeys_do_nothing_while_locked(ctl):
    c, _ = ctl
    g1 = KEY_GROUPS["gkeys"][0].address
    c._gkey_actions[g1] = {"type": "switch_profile", "target": "Blue"}
    c.set_locked(True)
    c._key_pressed(g1)
    assert c.status.current_profile == "Red"


def test_idle_dims(ctl):
    c, kb = ctl
    c._set_idle(True)
    assert all_lit(kb, (38, 0, 0))


def test_low_battery_marks_g_keys(ctl):
    c, kb = ctl
    c.set_profile("Blue")
    c.set_option("battery_gkeys", True)
    g1 = KEY_GROUPS["gkeys"][0].address
    assert wait(lambda: kb.lit.get(g1) == (255, 0, 0))


def test_rules_switch_profiles_but_not_during_a_preview(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "rules": [{"profile": "Blue", "class_regex": "^steam$"}]})
    c.preview(json.dumps(solid("tmp", (1, 2, 3)).to_dict()))
    c.window_changed("steam", "")
    assert c.status.current_profile == "Red"
    c.stop_preview()
    c.window_changed("steam", "")
    assert c.status.current_profile == "Blue"


def test_rules_return_to_the_chosen_profile(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c.window_changed("org.kde.konsole", "shell")
    assert c.status.current_profile == "Blue"
    assert config.get_last_profile() == "Red"
    c.window_changed("firefox", "page")
    assert c.status.current_profile == "Red"


def test_rule_checked_again_after_a_preview(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c.preview(json.dumps(solid("tmp", (1, 2, 3)).to_dict()))
    c.window_changed("org.kde.konsole", "shell")
    assert c.status.current_profile == "Red"
    c.stop_preview()
    assert c.status.current_profile == "Blue"


@pytest.mark.parametrize("pattern", ["*Konsole*", "konsole", "^org\\.kde\\.konsole$", "org.kde.*"])
def test_rule_patterns(pattern):
    rule = daemon.AutoSwitchRules.from_dict(
        {"rules": [{"profile": "x", "class_regex": pattern}]}).rules[0]
    assert rule.matches("org.kde.konsole", "")
    assert not rule.matches("firefox", "")


def test_fallback_covers_unmatched_windows(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "fallback": "Red",
         "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c.set_profile("Blue")          # chosen in the editor, e.g. to edit it
    c.window_changed("firefox", "page")
    assert c.status.current_profile == "Red"
    c.window_changed("org.kde.konsole", "shell")
    assert c.status.current_profile == "Blue"


def test_a_new_title_switches_only_when_another_rule_matches(ctl):
    c, _ = ctl
    solid("Green", (0, 255, 0)).save()
    c.reload_profiles()
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "rules": [{"profile": "Blue", "title_contains": "vim"},
                                    {"profile": "Red", "class_regex": "konsole"}]})
    c.window_changed("konsole", "shell")
    assert c.status.current_profile == "Red"
    c.window_changed("konsole", "vim notes")
    assert c.status.current_profile == "Blue"
    c.set_profile("Green", reason="gkey")
    c.window_changed("konsole", "vim notes [+]")
    assert c.status.current_profile == "Green"
    c.window_changed("konsole", "shell")
    assert c.status.current_profile == "Red"


def test_missing_fallback_keeps_the_chosen_profile(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "fallback": "Gone",
         "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c.window_changed("org.kde.konsole", "shell")
    c.window_changed("firefox", "page")
    assert c.status.current_profile == "Red"


def test_catch_all_rule_becomes_the_fallback():
    old = {"rules": [{"profile": "Blue", "class_regex": "konsole"},
                     {"profile": "Red", "class_regex": ".*"}]}
    rules = daemon.AutoSwitchRules.from_dict(old)
    assert rules.fallback == "Red" and len(rules.rules) == 1
    again = daemon.AutoSwitchRules.from_dict(rules.to_dict())
    assert again.fallback == "Red" and len(again.rules) == 1


def test_own_windows_do_not_switch(ctl):
    c, _ = ctl
    c.rules = daemon.AutoSwitchRules.from_dict(
        {"enabled": True, "fallback": "Red",
         "rules": [{"profile": "Blue", "class_regex": "konsole"}]})
    c.window_changed(daemon.APP_ID, "Red — G915 X Lighting")
    c.set_profile("Blue")          # picked in the editor
    c.window_changed(daemon.APP_ID, "Choose a color")
    assert c.status.current_profile == "Blue"
    c.window_changed("firefox", "page")
    assert c.status.current_profile == "Red"


def test_portal_token_is_remembered(home):
    assert config.get_portal_token() == ""
    config.set_portal_token("abc")
    assert config.get_portal_token() == "abc"


def test_rules_choose_the_g_keys(typing_ctl):
    from g915x_rgb import gkey_actions
    c, vk = typing_ctl
    blue, red = ({0xB4: {"type": "switch_profile", "target": t}} for t in ("Blue", "Red"))
    gkey_actions.save_gkey_sets({"Default": red, "Shell": blue})
    c.rules = daemon.AutoSwitchRules.from_dict({"enabled": True, "rules": [
        {"class_regex": "konsole", "gkeys": "Shell"},
        {"class_regex": "game", "gkeys": ""},
        {"class_regex": "gone", "gkeys": "Deleted"},
        {"class_regex": "steam", "profile": "Blue"}]})
    c.reload_gkey_actions()

    c.window_changed("steam", "")
    assert c.status.current_profile == "Blue" and c._gkey_actions == red
    c.window_changed("game", "")
    assert c.status.current_profile == "Blue" and c._gkey_actions == {}     # lighting kept
    c._key_pressed(0xB4)
    assert c.status.current_profile == "Blue"
    c.window_changed(daemon.APP_ID, "")                                     # the editor
    c.reload_gkey_actions()
    assert c._gkey_actions == {}
    c.window_changed("firefox", "")
    assert c.status.current_profile == "Red" and c._gkey_actions == red
    c.window_changed("konsole", "")
    c._key_pressed(0xB4)
    assert c.status.current_profile == "Blue"
    c.window_changed("gone", "")
    assert c._gkey_actions == red
    c.window_changed("konsole", "")
    c.reload_rules()                                                        # none saved
    assert c._gkey_actions == red
    assert vk.prepared == 0


def test_older_rules_use_the_default_g_keys():
    old = {"enabled": True, "rules": [{"profile": "Blue", "class_regex": "konsole"}]}
    rules = daemon.AutoSwitchRules.from_dict(old)
    assert rules.rules[0].gkeys == "Default"
    assert rules.to_dict()["rules"] == old["rules"]


def test_each_switch_uses_its_own_transition(ctl, monkeypatch):
    c, _ = ctl
    shown = []
    monkeypatch.setattr(c, "_show", lambda _profile, transition="": shown.append(transition))
    c.rules = daemon.AutoSwitchRules.from_dict({
        "enabled": True, "fallback": "Red", "fallback_transition": "iris",
        "rules": [{"profile": "Blue", "class_regex": "konsole", "transition": "burn"}]})
    c.window_changed("konsole", "")
    c.window_changed("firefox", "")
    assert shown == ["burn", "iris"]
    c.rules.fallback = None                     # back to the chosen profile
    c.window_changed("konsole", "")
    c.window_changed("firefox", "")
    assert shown[2:] == ["burn", "iris"]


def test_older_files_keep_their_transition_when_no_rule_matches():
    rules = daemon.AutoSwitchRules.from_dict({"transition": "dissolve", "fallback": "Red"})
    assert rules.fallback_transition == "dissolve"
    assert daemon.AutoSwitchRules.from_dict(rules.to_dict()) == rules


def test_picking_a_window_returns_its_application_and_title(monkeypatch):
    monkeypatch.setattr(daemon, "detect_compositor", lambda: "kwin")
    class KWin:
        def queryWindowInfo(self, *, reply_handler, **_kw):
            reply_handler({"resourceClass": "org.kde.konsole", "caption": "app : claude"})

    service = SimpleNamespace(_bus=SimpleNamespace(get_object=lambda *_: KWin()))
    replies = []
    daemon.Service.PickWindow(service, lambda *r: replies.append(r), pytest.fail)
    assert replies == [("org.kde.konsole", "app : claude")]
    monkeypatch.setattr(daemon, "detect_compositor", lambda: "sway")
    service._c = SimpleNamespace(last_window=("foot", "vim"))
    daemon.Service.PickWindow(service, lambda *r: replies.append(r), pytest.fail)
    assert replies[1] == ("foot", "vim")


def test_brightness_and_the_light_switch_apply_to_every_profile(ctl):
    c, kb = ctl
    statuses = []
    c.on_status = statuses.append
    assert c.set_option("brightness", 50)
    assert all_lit(kb, (127, 0, 0))
    assert statuses[-1]["options"]["brightness"] == 50
    c.set_profile("Blue")
    assert all_lit(kb, (0, 0, 127))
    c.set_option("lights_on", False)
    assert all_lit(kb, (0, 0, 0))
    c.step_brightness(-60)                      # shows the change, and never goes dark
    assert c.options["lights_on"] and c.options["brightness"] == 5
    assert all_lit(kb, (0, 0, 12))
    c.step_brightness(500)
    assert all_lit(kb, (0, 0, 255))
    assert not c.set_option("brightness", 0) and not c.set_option("brightness", 101)


def test_stepping_goes_round_the_profiles(ctl):
    c, _kb = ctl
    names = [p.name for p in c._profiles]
    seen = []
    c.on_switched = lambda name, reason: seen.append((name, reason))
    start = names.index("Red")
    for step in (1, 1, -1):
        assert c.step_profile(step)
        start = (start + step) % len(names)
        assert seen[-1] == (names[start], "command")


def test_gkeys_control_the_lighting_and_run_commands(ctl, monkeypatch):
    c, _kb = ctl
    ran = []
    monkeypatch.setattr(daemon, "launch", ran.append)
    c._gkey_actions = {0xB4: {"type": "command", "command": "konsole"},
                       0xB5: {"type": "next_profile"}, 0xB6: {"type": "previous_profile"},
                       0xB7: {"type": "brightness_down"}, 0xB8: {"type": "toggle_lights"}}
    for address in range(0xB4, 0xB9):
        c._key_pressed(address)
    assert ran == ["konsole"]
    assert c.status.current_profile == "Red"            # one step on, and one back
    assert (c.options["brightness"], c.options["lights_on"]) == (90, False)


def test_commands_really_run(tmp_path):
    from g915x_rgb.launch import launch
    launch(f"echo done > '{tmp_path}/out'")
    assert wait(lambda: (tmp_path / "out").exists() and (tmp_path / "out").read_text() == "done\n")
