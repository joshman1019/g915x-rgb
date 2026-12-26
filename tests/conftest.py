"""Keep tests away from the real configuration."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="g915x-tests-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An empty configuration directory."""
    import g915x_rgb.auto_switch as auto
    import g915x_rgb.config as config
    import g915x_rgb.gkey_actions as gkey_actions
    import g915x_rgb.login as login
    import g915x_rgb.profile as profile
    import g915x_rgb.schedule as schedule
    import g915x_rgb.tray as tray

    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(gkey_actions, "GKEYS_PATH", tmp_path / "gkeys.json")
    monkeypatch.setattr(login, "MARKER_PATH", tmp_path / "login")
    monkeypatch.setattr(profile, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(profile, "ORDER_PATH", tmp_path / "profile_order.json")
    monkeypatch.setattr(schedule, "SCHEDULE_PATH", tmp_path / "schedule.json")
    monkeypatch.setattr(tray, "AUTOSTART_PATH", tmp_path / "autostart" / "tray.desktop")
    monkeypatch.setattr(auto, "RULES_PATH", tmp_path / "auto_switch.json")
    return tmp_path


@pytest.fixture
def editor(home, monkeypatch):
    """The state behind the interface, with two profiles and no service."""
    from PySide6.QtWidgets import QApplication

    from fake_daemon import FakeDaemon
    from g915x_rgb.editor import Editor
    from g915x_rgb.keyboard_layout import KEY_GROUPS
    from g915x_rgb.login_service import LoginService
    from g915x_rgb.profile import Profile

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(LoginService, "query", lambda self: None)
    Profile(name="One", group_colors={g: (255, 0, 0) for g in KEY_GROUPS}).save()
    Profile(name="Two", group_colors={"keys": (0, 255, 0)}).save()
    e = Editor(daemon=FakeDaemon())
    yield e
    e.shutdown()
