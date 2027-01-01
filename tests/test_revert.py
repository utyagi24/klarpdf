"""Headless tests for M23 Revert to Saved: discard in-memory edits and reload the on-disk file,
clearing the undo history + the unsaved mark. No real display (offscreen, set in conftest)."""

from __future__ import annotations

import pytest

from app import PdfApp
from main_window import MainWindow
from store.settings import Settings


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "view_state.json")
    qapp.page_clipboard = []
    return qapp


def _win(app, path) -> MainWindow:
    return MainWindow(app, path, app.settings)


def _order(win) -> list[int]:
    return [r.source_page_index for r in win.vdoc.ordered]


def test_revert_discards_edits_and_reloads(app, a_pdf, answers):
    win = _win(app, a_pdf)
    win._delete_rows([1])  # edit: drop page 1
    assert _order(win) == [0, 2]
    assert not win.undo_stack.isClean()

    answers["Revert to saved"] = "Discard"
    win.revert()

    assert _order(win) == [0, 1, 2]  # back to the on-disk page set
    assert win.undo_stack.isClean()  # undo history cleared → nothing to undo back into
    assert win.undo_stack.count() == 0
    assert win.isWindowModified() is False  # title '*' cleared


def test_revert_cancel_keeps_edits(app, a_pdf, answers):
    win = _win(app, a_pdf)
    win._delete_rows([1])
    answers["Revert to saved"] = "Cancel"
    win.revert()
    assert _order(win) == [0, 2]  # edit preserved
    assert not win.undo_stack.isClean()


def test_revert_noop_when_clean_does_not_prompt(app, a_pdf):
    win = _win(app, a_pdf)
    win.revert()  # clean → no-op, no prompt
    assert _order(win) == [0, 1, 2]


def test_revert_action_disabled_until_dirty(app, a_pdf):
    win = _win(app, a_pdf)
    assert win._a_revert.isEnabled() is False  # clean on open
    win._delete_rows([0])
    assert win._a_revert.isEnabled() is True  # dirty → enabled
    win.undo_stack.undo()
    assert win._a_revert.isEnabled() is False  # clean again → disabled


def test_revert_is_not_what_enter_does(app, a_pdf, answers):
    """Enter chooses Cancel, because Discard cannot be undone."""
    win = _win(app, a_pdf)
    win._delete_rows([1])
    answers["Revert to saved"] = lambda box: box.defaultButton().text().replace("&", "")
    win.revert()
    assert _order(win) == [0, 2]
