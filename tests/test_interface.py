"""The interface files load, and every page shows without a warning."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6.QtQuick")
from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtQml import QQmlExpression, qmlContext  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from g915x_rgb.app import load_interface  # noqa: E402

PAGES = ("colors", "effects", "typing", "gkeys", "rules", "device")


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
    evaluate(window, "deleteDialog.open()")
    assert evaluate(window, "deleteDialog.effects.join('|')") == (
        "App rules removed: konsole|G keys cleared: G1")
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
        item = f"rules.itemAt(0).children[0].children[{field}]"     # after two labels
        evaluate(page, f"{item}.text = '{text}'")
        evaluate(page, f"{item}.editingFinished()")
        return evaluate(page, f"{item}.text")

    assert finish(2, "") == "konsole"           # nothing else to match: refused
    assert finish(3, "vim") == "vim"
    assert finish(2, "") == ""
    assert finish(3, "") == "vim"
    assert evaluate(page, "rules.itemAt(0)") == row
    assert warnings == []
