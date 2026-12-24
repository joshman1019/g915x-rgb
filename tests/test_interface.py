"""The interface files load, and every page shows without a warning."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6.QtQuick")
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
    editor.addRule("konsole", "Two")    # so the rules page has a row to draw
    QTest.qWait(50)
    assert editor._page == page
    assert warnings == []


def test_deleting_says_what_else_changes(interface, editor):
    window, warnings = interface

    def evaluate(code):
        return QQmlExpression(qmlContext(window), window, code).evaluate()[0]

    evaluate("deleteDialog.open()")
    assert evaluate("deleteDialog.effects.join('|')") == ""
    evaluate("deleteDialog.close()")

    editor.addRule("konsole", "One")
    editor.setGKeyAction(0xB4, "switch_profile", "One")
    evaluate("deleteDialog.open()")
    assert evaluate("deleteDialog.effects.join('|')") == (
        "App rules removed: konsole|G keys cleared: G1")
    evaluate("deleteDialog.accept()")
    assert editor.profile["name"] == "Two"
    assert warnings == []
