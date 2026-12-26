"""The command line, with a stand-in for the service."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("dbus")
from g915x_rgb import ctl  # noqa: E402
from g915x_rgb.profile import Profile  # noqa: E402


class FakeService:
    def __init__(self):
        self.calls = []
        self.options = {"lights_on": True, "brightness": 80}

    def GetStatus(self):
        return json.dumps({"connected": True, "current_profile": "Red", "battery_percent": -1,
                           "options": self.options})

    def SetOption(self, name, value):
        self.options[name] = json.loads(value)
        return True

    def SwitchProfile(self, name, transition):
        self.calls.append((name, transition))
        return name != "Missing"

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args)) or True


@pytest.fixture
def service(home, monkeypatch):
    fake = FakeService()
    monkeypatch.setattr(ctl, "_service", lambda: fake)
    return fake


def test_profiles_are_listed_and_applied(service, capsys):
    Profile(name="Red").save()
    ctl.main(["list"])
    ctl.main(["apply", "Deep", "blue", "--transition", "iris"])
    assert capsys.readouterr().out == "Red\nApplied Deep blue\n"
    assert service.calls == [("ReloadProfiles",), ("Deep blue", "iris")]
    with pytest.raises(SystemExit, match="Missing"):
        ctl.main(["apply", "Missing"])


def test_brightness_is_set_or_changed(service, capsys):
    ctl.main(["brightness"])
    ctl.main(["brightness", "30%"])
    ctl.main(["brightness", "0"])               # as dark as it goes without being off
    ctl.main(["brightness", "-10"])
    ctl.main(["brightness", "+15"])
    assert capsys.readouterr().out.split()[:3] == ["80%", "30%", "5%"]
    assert service.calls == [("StepBrightness", -10), ("StepBrightness", 15)]
    with pytest.raises(SystemExit, match="Not a brightness"):
        ctl.main(["brightness", "bright"])


def test_lights_and_status(service, capsys):
    for command in ("toggle", "toggle", "off"):
        ctl.main([command])
    ctl.main(["status"])
    out = capsys.readouterr().out
    assert out.startswith("off\non\noff\n") and "Lights:     off" in out
    ctl.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["current_profile"] == "Red"
