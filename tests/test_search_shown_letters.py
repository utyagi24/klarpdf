"""The app's find and copy read the letters the page shows (M209, #579). Offscreen GUI.

The pages are ``replaced_doc``'s; the bridge's and the core's side is ``test_mcp_shown_letters.py``.
The owner's choices (2026-12-12): text the page does not draw is hidden and called "not shown",
without a reason. The find bar finds it only with Hidden text ticked, and shows one hit per place.
Find and Redact always finds it, both copies. Copying a page gives what extract_text gives.
"""

from __future__ import annotations

import pytest

from app import PdfApp
from klarpdf.mcp_bridge.queries import extract_text
from klarpdf.model.hidden_text import NOT_DRAWN, Hidden
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import replaced_doc
from viewer.search import hidden_label


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def path(tmp_path) -> str:
    path = str(tmp_path / "replaced.pdf")
    replaced_doc().save(path)
    return path


@pytest.fixture
def win(qapp, tmp_path, path):
    qapp.settings = Settings(tmp_path / "vs.json")
    w = MainWindow(qapp, path, qapp.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def _find(win, qapp, query: str, *, whole: bool = False, hidden: bool = False) -> list[tuple[int, str]]:
    """Search with the find bar, as a reader does: type, tick Whole words first if asked, and tick
    Hidden text after, since the box is greyed out until a search finds a hidden hit. Each hit's
    page, counted from 0, and its row's text."""
    bar = win.find_bar
    bar.show_bar()
    if whole:
        bar._word_box.setChecked(True)
    bar._edit.setText(query)
    qapp.processEvents()
    if hidden:
        bar._hidden_box.click()
        qapp.processEvents()
    return [(page, snippet) for page, _boxes, snippet in win.view.search.hits()]


def test_the_find_bar_finds_the_letters_the_page_shows(win, qapp):
    """#579: "No. US" was not found, in the app or the bridge."""
    assert _find(win, qapp, "No. US", whole=True) == [(0, "Patent No. US 8,301,530B2.")]
    assert win.view.search.left_out() == 0


def test_a_match_only_the_replacement_text_holds_needs_hidden_text(win, qapp):
    """#579: "United States" was found as an ordinary match, and showed nothing when clicked."""
    assert _find(win, qapp, "United States", whole=True) == []
    assert win.view.search.left_out() == 1
    assert _find(win, qapp, "United States", whole=True, hidden=True) == [(0, "Patent No. US 8,301,530B2.")]
    assert win.view.search.hidden(0) == Hidden(NOT_DRAWN, partly=False)
    assert win.find_bar._label.text() == "1 of 1 · not shown"


@pytest.mark.parametrize(("query", "page", "line"), [
    ("Registration", 5, "SEC Registration Fee 10,357,500"),
    ("ATM", 1, "make withdrawals at an ATM or financial"),
])
def test_the_find_bar_shows_one_hit_per_place(win, qapp, query, page, line):
    """The owner's choice (2026-12-12). SpaceX's invisible copy of each line is about a point from
    the line, so every word was found twice. The bank's replacement "ATM" touches the right edge of
    the "ATM" the page shows. Neither is counted as left out, so Hidden text stays greyed out."""
    assert _find(win, qapp, query) == [(page, line)]
    assert win.view.search.left_out() == 0
    assert not win.find_bar._hidden_box.isEnabled()


@pytest.mark.parametrize("query", ["Registration", "ATM"])
def test_find_and_redact_keeps_both_copies(win, qapp, query):
    """A redaction has to remove both, so Find and Redact lists both: it searches with its
    defaults, every hidden hit and no hit left out for repeating another."""
    win.view.search.search(query)
    assert [win.view.search.hidden(i) for i in range(len(win.view.search.hits()))] == [
        None, Hidden(NOT_DRAWN, partly=False)]


def test_text_the_page_does_not_draw_is_called_not_shown_without_a_reason():
    """The owner's choice (2026-12-12): the reader needs no technical reason."""
    assert hidden_label(Hidden(NOT_DRAWN, partly=False)) == "not shown"
    assert hidden_label(Hidden(NOT_DRAWN, partly=True)) == "partly shown"


def test_copying_the_page_gives_what_extract_text_gives(win, path):
    """The owner's choice (2026-12-12): the bridge's extract_text returns what selecting the text in
    the app and copying it gives. The same words, in the same order, on every page."""
    assert win.view.selection.select_all()
    copied = win.view.selection.selected_text()
    assert copied.split() == " ".join(page["text"] for page in extract_text(path)["pages"]).split()
    assert "Patent No. US 8,301,530B2." in copied
    assert copied.count("SEC Registration Fee") == 1
