"""Changes at set times: when they are due, and what they do."""

from __future__ import annotations

from datetime import datetime

import pytest

from g915x_rgb.schedule import LIGHTS_OFF, UNCHANGED, Entry, Schedule, parse_time
from test_service import ctl  # noqa: F401 (a fixture)


def at(day, time):
    return datetime.fromisoformat(f"2026-05-{day:02d}T{time}")


@pytest.mark.parametrize("text, time", [
    ("8:05", "08:05"), (" 23:59 ", "23:59"), ("24:00", None), ("8", None), ("08:60", None)])
def test_times(text, time):
    assert parse_time(text) == time


def test_what_is_due_comes_once_and_in_order():
    s = Schedule(True, [Entry("07:00", "Day"), Entry("22:00", "Night")], at(1, "12:00"))
    assert s.due(at(1, "21:59")) == []
    assert [e.profile for e in s.due(at(1, "22:00"))] == ["Night"]
    # The computer was off overnight: both were missed, and the last one wins.
    assert [e.profile for e in s.due(at(2, "09:00"))] == ["Night", "Day"]
    assert [e.profile for e in s.due(at(9, "06:00"))] == ["Day", "Night"]
    s.done = at(2, "09:00")
    assert s.due(at(2, "09:01")) == []
    s.enabled, s.done = False, at(1, "12:00")
    assert s.due(at(2, "09:00")) == []


def test_the_schedule_is_saved(home):
    s = Schedule(True, [Entry("07:00", "Day", 80), Entry("22:00", "", LIGHTS_OFF)], at(1, "12:00"))
    s.save()
    assert Schedule.load() == s
    (home / "schedule.json").write_text('{"entries": [1]}')
    assert Schedule.load() == Schedule()


def test_a_change_is_made_once_but_not_during_a_preview(ctl):  # noqa: F811
    c, _kb = ctl
    Schedule(True, [Entry("22:00", "Blue", 30)], at(1, "12:00")).save()
    c.reload_schedule()
    c.preview('{"version": 2}')
    c.check_schedule(at(1, "22:01"))
    assert c.status.current_profile == "Red"
    c.stop_preview()
    c.check_schedule(at(1, "22:02"))
    assert (c.status.current_profile, c.options["brightness"]) == ("Blue", 30)
    c.set_profile("Red")                            # a choice made since stays, after a restart too
    c.reload_schedule()
    c.check_schedule(at(1, "22:30"))
    assert c.status.current_profile == "Red"


def test_an_application_keeps_its_profile(ctl):  # noqa: F811
    from g915x_rgb.auto_switch import AutoSwitchRules, Rule
    c, _kb = ctl
    c.rules = AutoSwitchRules(enabled=True, rules=[Rule("Red", "game")])
    c.window_changed("game", "")
    c._schedule = Schedule(True, [Entry("22:00", "Blue", LIGHTS_OFF)], at(1, "12:00"))
    c.check_schedule(at(1, "22:00"))
    assert c.status.current_profile == "Red" and not c.options["lights_on"]
    c.window_changed("editor", "")
    assert c.status.current_profile == "Blue"


def test_the_schedule_is_edited_and_follows_profiles(editor):
    s = editor.schedule
    assert s.add("22:00", "Two", UNCHANGED) and s.add("7:30", "", 100)
    assert not s.add("7:30", "", UNCHANGED) and not s.add("noon", "Two", 50)
    assert [e["time"] for e in s.items] == ["07:30", "22:00"]
    assert not s.update(1, "profile", "")           # it would change nothing
    assert not s.update(1, "time", "99:00")
    assert s.update(0, "profile", "Two")
    editor.selectProfile(1)
    editor.renameProfile("Night")
    editor.save()
    assert [e["profile"] for e in s.items] == ["Night", "Night"]
    editor.deleteProfile()
    assert [(e["time"], e["profile"], e["brightness"]) for e in s.items] == [("07:30", "", 100)]
    editor.undoDelete()
    assert [e["profile"] for e in s.items] == ["Night", "Night"]
