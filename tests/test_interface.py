"""The interface files load, and every page shows without a warning."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtQuick")
from PySide6.QtCore import QObject, QPoint, Qt  # noqa: E402
from PySide6.QtQml import QQmlExpression, qmlContext  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from g915x_rgb import login_service, setup  # noqa: E402
from g915x_rgb.app import load_interface  # noqa: E402
from g915x_rgb.auto_switch import AutoSwitchRules  # noqa: E402
from g915x_rgb.keyboard_layout import G915X_KEYS  # noqa: E402

PAGES = ("colors", "effects", "typing", "gkeys", "rules", "schedule", "device")


@pytest.fixture
def interface(editor):
    """The main window, and the warnings raised by its files so far."""
    warnings = []
    engine = load_interface(editor, lambda found: warnings.extend(w.toString() for w in found))
    assert engine.rootObjects(), warnings
    yield engine.rootObjects()[0], warnings
    del engine                          # before the editor its files refer to


def test_the_main_window_lists_every_page(interface):
    window, _warnings = interface
    assert tuple(window.property("pages").toVariant()) == PAGES


@pytest.mark.parametrize("page", PAGES)
def test_page_shows_without_warnings(interface, editor, page):
    window, warnings = interface
    window.setProperty("page", PAGES.index(page))
    editor.rules.add("konsole", "", "Two")    # so the rules page has a row to draw
    QTest.qWait(50)
    assert editor.screen.page == page
    assert warnings == []


def evaluate(item, code):
    return QQmlExpression(qmlContext(item), item, code).evaluate()[0]


def test_deleting_says_what_else_changes(interface, editor):
    window, warnings = interface

    evaluate(window, "deleteDialog.open()")
    assert evaluate(window, "deleteDialog.effects.join('|')") == ""
    evaluate(window, "deleteDialog.close()")

    editor.rules.add("konsole", "", "One")
    editor.gkeys.setAction(0xB4, "switch_profile", "One")
    editor.schedule.add("8:00", "One", -1)
    evaluate(window, "deleteDialog.open()")
    assert evaluate(window, "deleteDialog.effects.join('|')") == (
        "App rules removed: konsole|G keys cleared: G1|Removed from the schedule: 08:00")
    evaluate(window, "deleteDialog.accept()")
    assert editor.profile["name"] == "Two"
    assert warnings == []


def test_colors_page_offers_to_turn_off_a_covering_effect(interface, editor):
    window, warnings = interface
    message = window.findChild(QObject, "coveringEffect")
    assert not message.property("visible")
    editor.setEffect("ambient", "name", "plasma")
    assert message.property("visible") and "Plasma" in message.property("text")
    evaluate(message, "actions[0].trigger()")
    assert editor.profile["ambient"]["name"] == ""
    assert not message.property("visible")
    assert warnings == []


def test_a_rule_edits_in_place_and_never_goes_empty(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("rules"))
    editor.rules.add("konsole", "", "Two")
    # An item inside the page, from where the page's own ids can be seen.
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")
    row = evaluate(page, "rules.itemAt(0)")
    assert row is not None

    def finish(field, text):
        """Type into a field of the rule and leave it; what it shows then."""
        item = f"rules.itemAt(0).children[{field}].children[1]"     # after its label
        evaluate(page, f"{item}.text = '{text}'")
        evaluate(page, f"{item}.editingFinished()")
        return evaluate(page, f"{item}.text")

    assert finish(0, "") == "konsole"           # nothing else to match: refused
    assert finish(1, "vim") == "vim"
    assert finish(0, "") == ""
    assert finish(1, "") == "vim"
    assert evaluate(page, "rules.itemAt(0)") == row
    assert warnings == []


def middle(scope, item):
    """The middle of an item, in window coordinates."""
    return QPoint(*(int(evaluate(scope, f"{item}.mapToItem(null, {item}.width / 2,"
                                         f" {item}.height / 2).{axis}")) for axis in "xy"))


def test_profiles_are_selected_with_keys_and_dragged_into_order(interface, editor):
    window, warnings = interface
    QTest.qWait(50)
    first, second = (middle(window, f"profileList.itemAtIndex({i})") for i in (0, 1))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, second)
    assert editor.profile["name"] == "Two"
    QTest.keyClick(window, Qt.Key_Up)
    assert editor.profile["name"] == "One"

    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, first)
    for step in range(1, 11):
        QTest.mouseMove(window, first + (second - first) * step / 10)
        QTest.qWait(5)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, second)
    assert [p.name for p in editor._profiles] == ["Two", "One"]
    assert editor.profile["name"] == "One"
    QTest.keyClick(window, Qt.Key_Up, Qt.ControlModifier)
    assert [p.name for p in editor._profiles] == ["One", "Two"]
    assert warnings == []


def test_keys_are_selected_with_the_mouse_and_arrow_keys(interface, editor):
    window, warnings = interface
    QTest.qWait(50)
    names = {k.address: k.name for k in G915X_KEYS}
    # An item inside the keyboard, from where its own ids can be seen.
    keyboard = evaluate(window, "keyboard.children[0]")

    def click(name, modifier=Qt.NoModifier):
        index = [k.name for k in G915X_KEYS].index(name)
        QTest.mouseClick(window, Qt.LeftButton, modifier,
                         middle(keyboard, f"caps.itemAt({index})"))

    def selected():
        return {names[a] for a in editor._keys.selection}

    click("S")
    click("F")
    assert selected() == {"F"}
    click("S", Qt.ControlModifier)
    assert selected() == {"S", "F"}
    QTest.keyClick(window, Qt.Key_Right)
    assert selected() == {"D"}
    QTest.keyClick(window, Qt.Key_Up, Qt.ShiftModifier)
    assert selected() == {"D", "E"}
    QTest.keyClick(window, Qt.Key_Escape)
    assert selected() == set()
    QTest.keyClick(window, Qt.Key_A, Qt.ControlModifier)
    assert selected() == set(names.values())
    assert warnings == []


def test_a_g_key_is_chosen_on_the_keyboard_and_keeps_its_own_text(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("gkeys"))
    editor.gkeys.setAction(0xB4, "text", "one")
    QTest.qWait(50)
    keyboard = evaluate(window, "keyboard.children[0]")
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")

    def click(name):
        index = [k.name for k in G915X_KEYS].index(name)
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                         middle(keyboard, f"caps.itemAt({index})"))

    assert evaluate(page, "textField.text") == "one"
    evaluate(page, "textField.forceActiveFocus()")
    evaluate(page, "textField.text = 'changed'")
    click("G3")                                 # leaving the field saves it for G1
    assert editor.gkeys.current["name"] == "G3"
    assert [item["value"] for item in editor.gkeys.items[:3]] == ["changed", "", ""]
    assert evaluate(page, "typeBox.currentValue") == ""
    click("A")                                  # not a G key
    assert editor.gkeys.current["name"] == "G3"
    click("G1")
    assert evaluate(page, "typeBox.currentValue") == "text"
    assert evaluate(page, "textField.text") == "changed"
    assert warnings == []


def test_choosing_a_profile_leaves_the_settings_for_all_profiles(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("device"))
    QTest.qWait(50)
    assert not window.property("editingProfile")
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                     middle(window, "profileList.itemAtIndex(1)"))
    assert editor.profile["name"] == "Two"
    assert editor.screen.page == "colors"
    assert warnings == []


def test_the_setup_window_offers_what_is_missing(interface, editor, monkeypatch):
    window, warnings = interface
    access, commands = ["denied"], []
    monkeypatch.setattr(setup, "key_access", lambda: access[0])
    for module in (setup, login_service):
        monkeypatch.setattr(module, "run", lambda _parent, *command: commands.append(command[:2]))
    monkeypatch.setattr(setup, "RULE_SOURCE", Path(__file__))
    monkeypatch.setattr(setup, "RULE_PATH", Path("/nonexistent"))

    editor._daemon.status.emit({"error": "gone"})
    assert not evaluate(window, "setupDialog.visible")
    editor.setup.open()
    QTest.qWait(300)                            # until it has finished opening
    turn_on, allow = (window.findChild(QObject, name) for name in ("turnOn", "allowKeys"))
    for button in (turn_on, allow):
        assert button.property("visible")
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, middle(button, "this"))
    assert [program for program, _args in commands] == ["systemctl", "pkexec"]

    editor._daemon.status.emit({"connected": True})
    assert turn_on.property("visible")          # running, but not at login
    editor.login._enabled = True
    editor.login.changed.emit()
    access[0] = "allowed"
    editor.setup.refresh()
    assert not turn_on.property("visible") and not allow.property("visible")
    evaluate(window, "setupDialog.close()")
    assert warnings == []


def test_a_new_set_can_be_chosen_in_a_rule(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("gkeys"))
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")
    evaluate(page, "addDialog.open()")
    evaluate(page, "addDialog.named('Shell')")
    evaluate(page, "addDialog.close()")
    editor.rules.add("konsole", "", "Two", "Shell")
    window.setProperty("page", PAGES.index("rules"))
    QTest.qWait(50)
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")

    def shown():
        """What the profile and G keys fields of the rule say."""
        return [evaluate(page, f"rules.itemAt(0).children[{field}].children[1].displayText")
                for field in (2, 3)]
    assert shown() == ["Two", "Shell"]
    editor.rules.update(0, "profile", "")
    editor.rules.update(0, "gkeys", "")
    assert shown() == ["Unchanged", "Disabled"]
    editor.rules.update(0, "gkeys", "Shell")
    editor.gkeys.deleteSet()
    assert shown() == ["Unchanged", "Default"]
    assert warnings == []


def test_transitions_are_chosen_with_the_keyboard(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("rules"))
    editor.rules.add("konsole", "", "Two")
    QTest.qWait(50)
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")
    evaluate(page, "rules.itemAt(0).children[4].children[1].forceActiveFocus()")
    QTest.keyClick(window, Qt.Key_Down)
    saved = AutoSwitchRules.load()
    assert (saved.rules[0].transition, saved.fallback_transition) == ("horizontal_wipe", "fade")
    editor.rules.setFallbackTransition("iris")
    saved = AutoSwitchRules.load()
    assert (saved.rules[0].transition, saved.fallback_transition) == ("horizontal_wipe", "iris")
    assert warnings == []


def test_a_picked_window_shows_its_title(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("rules"))
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")
    editor.rules.windowPicked.emit("org.kde.konsole", "<b>app</b> : claude")
    QTest.qWait(50)
    assert evaluate(page, "pattern.text") == r"^org\.kde\.konsole$"
    assert evaluate(page, "title.text") == ""       # the person chooses the part to match
    assert evaluate(page, "pickedTitle.visible")
    assert evaluate(page, "pickedTitle.text") == "<b>app</b> : claude"
    assert evaluate(page, "pickedTitle.textFormat === Text.PlainText")
    evaluate(page, "add.clicked()")
    QTest.qWait(50)
    assert not evaluate(page, "pickedTitle.visible")
    assert warnings == []


def test_a_layer_is_added_edited_and_removed(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("effects"))
    page = evaluate(window, "scroll.contentChildren[0].item")
    window.findChild(QObject, "addLayer").clicked.emit()
    QTest.qWait(50)
    assert evaluate(page, "slot") == "layer0"
    assert window.findChild(QObject, "layerArea").property("displayText") == "All keys"
    window.findChild(QObject, "removeLayer").clicked.emit()
    QTest.qWait(50)
    assert evaluate(page, "slot") == "ambient" and editor.profile["layers"] == []
    assert warnings == []


def test_a_new_profile_asks_for_its_name_first(interface, editor):
    window, warnings = interface
    evaluate(window, "setupDialog.close()")
    evaluate(window, "newDialog.open()")
    QTest.qWait(400)
    assert len(editor.profiles) == 2                    # nothing is made yet
    assert evaluate(window, "newDialog.starter") == "Plain"
    # The suggested name is selected, so typing replaces it.
    for key in "Game":
        QTest.keyClick(window, key)
    QTest.keyClick(window, Qt.Key_Return)
    QTest.qWait(50)
    assert editor.profile["name"] == "Game"
    assert not evaluate(window, "newDialog.opened")
    assert warnings == []


def test_a_time_is_added_and_edited(interface, editor):
    window, warnings = interface
    window.setProperty("page", PAGES.index("schedule"))
    QTest.qWait(50)
    page = evaluate(window, "scroll.contentChildren[0].item.children[0]")
    button = window.findChild(QObject, "addTime")
    assert not button.property("enabled")               # it would change nothing
    evaluate(page, "newLevel.currentIndex = 4")
    evaluate(page, "newTime.text = '21:30'")
    button.clicked.emit()
    QTest.qWait(50)
    assert editor.schedule.items == [{"time": "21:30", "profile": "", "brightness": 25}]
    row = evaluate(page, "rows.itemAt(0)")
    evaluate(row, "time.text = '6:15'")
    evaluate(row, "time.editingFinished()")
    evaluate(row, "level.currentIndex = 0")
    evaluate(row, "level.activated(0)")                 # nothing left to change: refused
    assert editor.schedule.items == [{"time": "06:15", "profile": "", "brightness": 25}]
    assert (evaluate(row, "time.text"), evaluate(row, "level.currentText")) == ("06:15", "25%")
    assert warnings == []
