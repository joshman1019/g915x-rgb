"""First-run setup and the permission to read key presses."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6.QtQuick")
from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from shiboken6 import delete  # noqa: E402

import g915x_rgb.login_service as login_service  # noqa: E402
import g915x_rgb.setup as setup  # noqa: E402
from fake_daemon import FakeDaemon  # noqa: E402
from g915x_rgb.commands import run  # noqa: E402
from g915x_rgb.editor import Editor  # noqa: E402


@pytest.fixture
def paths(tmp_path, monkeypatch):
    """A keyboard device and a rule, none of them real."""
    device, source, rule = (tmp_path / n for n in ("event", "source.rules", "rule.rules"))
    source.touch()
    monkeypatch.setattr(setup, "HAVE_EVDEV", True)
    monkeypatch.setattr(setup, "RULE_SOURCE", source)
    monkeypatch.setattr(setup, "RULE_PATH", rule)
    monkeypatch.setattr(setup, "find_keyboard_event_devices",
                        lambda: [str(device)] if device.exists() else [])
    return device, rule


@pytest.fixture
def commands(monkeypatch):
    """Commands are recorded and finish at once with the code in results."""
    calls, results = [], []

    def fake(_parent, program, args, done):
        calls.append([program, *args])
        done(*(results.pop(0) if results else (0, "")))
    monkeypatch.setattr(setup, "run", fake)
    monkeypatch.setattr(login_service, "run", fake)
    return calls, results


def test_key_access_names_what_is_in_the_way(paths, monkeypatch):
    device, rule = paths
    assert setup.key_access() == "denied"
    rule.touch()
    assert setup.key_access() == "reconnect"
    device.touch()
    assert setup.key_access() == "allowed"
    monkeypatch.setattr(setup, "HAVE_EVDEV", False)
    assert setup.key_access() == "no_evdev"


def test_allowing_and_taking_back(editor, paths, commands):
    calls, results = commands
    _device, rule = paths
    messages = []
    editor.message.connect(messages.append)
    editor.setup.allowKeys()
    editor.setup.disallowKeys()
    assert calls == [
        ["pkexec", "/usr/bin/install", "-Dm644", str(setup.RULE_SOURCE), str(rule)],
        ["pkexec", "/usr/bin/rm", "-f", str(rule)]]
    assert messages == ["Reconnect the keyboard to finish."]

    results += [(setup.PKEXEC_DISMISSED, "dismissed"), (127, "not authorized")]
    editor.setup.allowKeys()                    # closing the password prompt is no error
    editor.setup.allowKeys()
    assert messages[1:] == ["not authorized"]

    calls.clear()
    setup.RULE_SOURCE.unlink()
    editor.setup.allowKeys()
    assert calls == [] and "missing" in messages[-1]


def test_turning_the_service_on_asks_for_its_status(editor, commands):
    calls, results = commands
    editor._daemon.calls.clear()
    results += [(0, ""), (1, "no such unit"), (0, ""), (0, "")]
    editor.login.turnOn()
    assert ("refresh",) not in editor._daemon.calls
    editor.login.turnOn()
    assert calls[:2] == [["systemctl", "--user", "daemon-reload"],
                         ["systemctl", "--user", "enable", "--now", login_service.UNIT]]
    assert ("refresh",) in editor._daemon.calls


def test_setup_opens_until_it_is_finished(home, paths, commands, editor):
    assert not editor.setup.needed              # already has profiles of their own
    for profile in (home / "profiles").iterdir():
        profile.unlink()

    def start():
        e = Editor(daemon=FakeDaemon())
        e.shutdown()
        return e
    first = start()
    assert first.setup.needed
    assert start().setup.needed                 # the default profile exists by now
    first.setup.finish()
    assert not start().setup.needed


def test_commands_report_how_they_ended(editor):
    ended = []

    def wait_for(count):
        for _ in range(300):
            if len(ended) >= count:
                break
            QTest.qWait(10)
        assert len(ended) == count
    run(editor, "sh", ["-c", "echo no >&2; exit 3"], lambda *result: ended.append(result))
    wait_for(1)
    assert ended == [(3, "no")]
    run(editor, "/nonexistent", [], lambda *result: ended.append(result))
    wait_for(2)
    assert ended[1][0] == -1 and ended[1][1]


def test_closing_during_a_command_is_quiet(editor, capfd):
    parent, ended = QObject(), []
    run(parent, "sleep", ["5"], lambda *result: ended.append(result))
    QTest.qWait(50)
    delete(parent)
    QTest.qWait(50)
    assert ended == [] and "Traceback" not in capfd.readouterr().err
