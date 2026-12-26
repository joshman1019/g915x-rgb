"""The tray icon, and running with only that."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from shutil import which

import pytest

pytest.importorskip("PySide6.QtQuick")
from PySide6.QtQml import QQmlExpression, qmlContext  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g915x_rgb import tray  # noqa: E402
from g915x_rgb.app import App  # noqa: E402

SRC = Path(__file__).resolve().parent.parent / "src"


def evaluate(item, code):
    return QQmlExpression(qmlContext(item), item, code).evaluate()[0]


def entries(menu):
    return {a.text(): a for a in menu.actions() if a.text()}


@pytest.fixture
def icon(editor):
    shown, quits = [], []
    t = tray.Tray(editor, lambda: shown.append(1), lambda: quits.append(1), editor)
    return t, shown, quits


def test_the_setting_is_an_autostart_file(editor):
    assert not editor.tray.enabled
    editor.tray.setEnabled(True)
    assert editor.tray.enabled
    assert "Exec=g915x-rgb --tray\n" in tray.AUTOSTART_PATH.read_text()
    editor.tray.setEnabled(False)
    assert not editor.tray.enabled and not tray.AUTOSTART_PATH.exists()


def test_the_menu_controls_the_lighting(icon, editor):
    t, shown, quits = icon
    menu = entries(t._menu)
    assert menu["One"].isChecked() and not menu["Two"].isChecked()
    menu["Two"].trigger()
    assert editor.profile["name"] == "Two" and entries(t._menu)["Two"].isChecked()
    entries(entries(t._menu)["Brightness: 100%"].menu())["50%"].trigger()
    entries(t._menu)["Lights on"].trigger()
    assert (editor.options["brightness"], editor.options["lights_on"]) == (50, False)
    menu = entries(t._menu)
    assert not menu["Lights on"].isChecked() and not menu["Brightness: 50%"].isEnabled()
    menu["Open"].trigger()
    menu["Quit"].trigger()
    assert (shown, quits) == ([1], [1])


def test_the_menu_is_only_made_again_when_it_changes(icon, editor):
    t, *_ = icon
    before = t._menu.actions()
    editor.fill("#123456")
    editor._daemon.status.emit({"battery_percent": 50})
    assert t._menu.actions() == before


def test_discarding_returns_to_what_is_saved(editor):
    editor.selectAll()
    editor.fill("#0000ff")
    editor.addProfile()
    assert editor.anyDirty
    editor.discardAll()
    assert not editor.anyDirty
    assert [p["name"] for p in editor.profiles] == ["One", "Two"]


def test_the_window_closes_to_the_tray_and_opens_again(editor, monkeypatch):
    app = QApplication.instance()
    quits = []
    monkeypatch.setattr(QApplication, "quit", lambda *_: quits.append(1))
    monkeypatch.setattr("g915x_rgb.app.Editor", lambda _app: editor)
    editor.setup.finish()
    editor.tray.setEnabled(True)
    main = App(app)
    assert main.window is None                  # nothing is loaded until it is needed
    main.show_window()
    window = main.window
    window.close()
    assert not window.isVisible()
    assert ("stop_preview",) in editor._daemon.calls
    editor.screen.setPage("effects")
    editor.setEffect("ambient", "name", "fire")
    assert not editor.screen._frames.isActive()     # nobody would see it
    editor.undo()

    main.show_window()
    editor.setEffect("ambient", "name", "fire")
    assert editor.screen._frames.isActive()
    editor.undo()
    editor.addProfile()
    window.close()
    assert window.isVisible() and evaluate(window, "closeDialog.visible")
    evaluate(window, "closeDialog.discarded()")
    assert not window.isVisible() and not editor.anyDirty

    editor.addProfile()
    main.quit()                                 # asks first
    assert window.isVisible() and evaluate(window, "closeDialog.visible") and quits == []
    evaluate(window, "closeDialog.reject()")
    assert not window.property("quitting")
    main.quit()
    evaluate(window, "closeDialog.discarded()")
    assert not window.isVisible() and window.property("quitting")
    main.quit()
    assert quits == [1]
    main._engine = None
    app.setQuitOnLastWindowClosed(True)


@pytest.mark.skipif(not which("dbus-run-session"), reason="needs a private bus")
def test_a_second_copy_shows_the_first(tmp_path):
    """Two real processes: the second hands over and ends, and the first gets a window."""
    script = """
import sys, subprocess
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from g915x_rgb.instance import Instance
app = QApplication(sys.argv)
one = Instance(lambda: (print("shown"), app.quit()), app)
if not one.claim():
    Instance.show_other()
    sys.exit(3)
if len(sys.argv) == 1:
    other = subprocess.Popen([sys.executable, __file__, "second"])
    QTimer.singleShot(20000, app.quit)
    app.exec()
    print("second ended with", other.wait())
"""
    (tmp_path / "two.py").write_text(script)
    result = subprocess.run(
        ["dbus-run-session", "--", sys.executable, str(tmp_path / "two.py")],
        env={**os.environ, "PYTHONPATH": str(SRC), "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True, text=True, timeout=40)
    assert result.stdout == "shown\nsecond ended with 3\n", result.stderr
