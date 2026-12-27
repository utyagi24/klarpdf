"""The Find and Redact panel: the keys, what can be clicked when, and a search that takes a while (M216.4).

What it finds, the marks and the undo step are functional cases: REDACT-01 to REDACT-12, and REDACT-31 to REDACT-33.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app import PdfApp
from klarpdf.model.page_edits import Redaction, Searched
from klarpdf.model.second_reader import SecondReader
from main_window import MainWindow
from store.settings import Settings
from viewer import search as search_mod
from viewer.redacting import Done

FUNCTIONAL_PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"
PAGES = 4
ENTER = Qt.Key.Key_Return


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def path(tmp_path) -> str:
    """Four pages, each with "alpha" twice, and an empty one."""
    path = str(tmp_path / "pages.pdf")
    with fitz.open() as doc:
        for number in range(PAGES):
            page = doc.new_page()
            page.insert_text((72, 100), f"alpha one on page {number + 1}")
            page.insert_text((72, 140), "alpha two")
        doc.new_page()
        doc.save(path)
    return path


@pytest.fixture
def win(qapp, path, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    window = MainWindow(qapp, path, qapp.settings)
    window.show()
    window.activateWindow()
    window._find_and_redact()
    qapp.processEvents()
    yield window
    window.redact_panel.finds.clear()
    window.undo_stack.setClean()
    window.close()


@pytest.fixture
def panel(win):
    return win.redact_panel


def _started(panel, monkeypatch) -> None:
    """Search for "alpha", and read no page yet. ``finds._step`` reads one."""
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)
    panel.words.setText("alpha")
    panel._search_button.click()
    panel.finds._steps.stop()


def _rows(panel) -> list[str]:
    return [panel._matches.item(row).text() for row in range(panel._matches.count())]


def _marks(win) -> int:
    return sum(isinstance(edit, Redaction) for ref in win.vdoc.ordered for edit in ref.annotations)


# ---- the keys ------------------------------------------------------------------------------------


def test_the_keys_reach_everything(win, panel):
    """Enter searches from the box and from an option, and clicks the button that has the focus. Tab goes from the top
    to the bottom (M205.1). In a list, the arrow keys only move along the rows, and Enter goes to the place (M204)."""
    QTest.keyClicks(panel.words, "alpha")
    assert not panel.finds.searched and panel._found.text() == "Press Enter or click Search."
    QTest.keyClick(panel.words, ENTER)
    assert len(_rows(panel)) == 2 * PAGES

    ways = [panel._search_button, panel._match_case, panel._whole_words, panel._matches, panel._all_button,
            panel._none_button, panel._mark_button]
    for thing in ways:
        QTest.keyClick(panel.focusWidget(), Qt.Key.Key_Tab)
        assert panel.focusWidget() is thing
    panel.words.setText("ALPHA")
    panel._match_case.setFocus()
    QTest.keyClick(panel._match_case, ENTER)
    assert len(_rows(panel)) == 2 * PAGES

    panel._matches.setFocus()
    for _ in range(7):
        QTest.keyClick(panel._matches, Qt.Key.Key_Down)
    assert win.view.current_page == 0
    QTest.keyClick(panel._matches, ENTER)
    assert win.view.current_page == PAGES - 1
    panel._mark_button.setFocus()
    QTest.keyClick(panel._mark_button, ENTER)
    assert _marks(win) == 2 * PAGES and panel.isVisible()
    QTest.keyClick(panel.words, Qt.Key.Key_Escape)
    assert not panel.isVisible() and not panel.finds.matches


# ---- what is shown and what can be clicked --------------------------------------------------------


def test_other_words_empty_the_list_and_an_option_searches_again(panel):
    """The list always has what the words in the box find, so Mark for Redaction cannot mark anything else. Spaces alone
    are no words (#537)."""
    panel.words.setText("alph")
    panel._whole_words.click()
    assert not panel.finds.searched   # there was no search to do again
    panel._search_button.click()
    assert not panel.finds.matches and "With these options" in panel._found.text()
    panel._whole_words.click()
    assert len(_rows(panel)) == 2 * PAGES
    panel.words.setText("  ")
    assert not panel._matches.count() and not panel._mark_button.isVisible() and not panel._search_button.isEnabled()


def test_the_ticks_and_the_button_that_needs_one(win, panel):
    """A match keeps its tick while a mark lies over it, whatever Select All and Select None do meanwhile."""
    panel.words.setText("alpha")
    panel._search_button.click()
    panel._none_button.click()
    assert not panel._mark_button.isEnabled()
    panel._matches.item(2).setCheckState(Qt.CheckState.Checked)
    panel._mark_button.click()
    assert _marks(win) == 1 and not panel._mark_button.isEnabled()
    panel._all_button.click()
    panel._none_button.click()
    win.undo_stack.undo()
    assert [match.ticked for match in panel.finds.matches] == [n == 2 for n in range(2 * PAGES)]
    assert panel._mark_button.isEnabled()


def test_words_that_another_mark_is_for_are_not_named(qapp, tmp_path):
    """The grey "SAMPLE" lies across three lines, each with an account number (REDACT-15)."""
    window = MainWindow(qapp, str(FUNCTIONAL_PDFS / "phrases.pdf"), Settings(tmp_path / "vs.json"))
    panel = window.redact_panel
    for words, says in (("SAMPLE", "4417-9902-5531 / account 4417-9902-5531 / Smith account 4417-9902-5531"),
                        ("4417-9902-5531", "SAMPLE"), ("SAMPLE", "account / Smith account")):
        panel.words.setText(words)
        panel._search_button.click()
        assert _rows(panel)[0].endswith(f"Also covers {says}")
        if words != "SAMPLE":
            panel._mark_button.click()
    window.undo_stack.setClean()
    window.close()


# ---- a search that takes a while ------------------------------------------------------------------


def test_nothing_can_be_marked_before_every_page_is_read(panel, monkeypatch):
    """The rows come page by page, and those that are there keep their place in the list (M205.3)."""
    _started(panel, monkeypatch)
    for page in range(PAGES):
        assert panel._found.text() == f"Searching… {2 * page} matches so far"
        assert not any(b.isEnabled() for b in (panel._all_button, panel._none_button, panel._mark_button))
        panel.finds._step()
        assert len(_rows(panel)) == 2 * (page + 1)
        if not page:
            first = panel._matches.item(0)
            first.setCheckState(Qt.CheckState.Unchecked)
    panel.finds._step()   # the empty page
    assert panel.finds.is_running()   # what belongs to no page is left
    panel.finds._step()
    assert panel._found.text() == "8 matches" and panel._mark_button.isEnabled()
    assert panel._matches.item(0) is first and first.checkState() == Qt.CheckState.Unchecked


def test_a_search_that_fails_never_says_that_it_is_done(panel, monkeypatch):
    """Or the reader would mark what it found, and miss the rest."""
    _started(panel, monkeypatch)
    panel.finds._step()
    monkeypatch.setattr("klarpdf.model.reports.RedactionSearch.on_page", lambda *_: 1 / 0)
    for _ in range(PAGES + 2):
        with pytest.raises(ZeroDivisionError):
            panel.finds._step()
    assert panel._found.text().startswith("Searching") and not panel._mark_button.isEnabled()


@pytest.mark.parametrize("stop", ["other words", "a change", "close", "close the window", "the file again"])
def test_what_stops_a_search(win, panel, path, monkeypatch, stop):
    _started(panel, monkeypatch)
    panel.finds._step()
    if stop == "other words":
        panel.words.setText("beta")
    elif stop == "a change":
        win._rotate_pages(90)
    elif stop == "close":
        panel.close()
    elif stop == "close the window":
        win.close()
    else:
        win._reset_to_file(path)
    assert not panel.finds.is_running() and not panel.finds.matches
    assert ("changed" in panel._found.text()) == (stop in ("a change", "the file again"))


def test_the_pages_the_second_check_could_not_read(win, panel, monkeypatch):
    """No functional case has such a page. The note about it is the only one: an empty page is not a picture. The
    message after a save has it too."""
    text = SecondReader.text
    monkeypatch.setattr(SecondReader, "text", lambda self, page: None if page != 1 else text(self, page))
    panel.words.setText("alpha")
    panel._search_button.click()
    note = "The second check could not read pages 1 and 3\u20135. Only KlarPDF looked for the words there."
    assert panel._notes._label.text() == note
    panel.show_done(Done(1, 0, (), (Searched("alpha"),)), show=True)
    assert panel.message._notes._label.text() == note


# ---- the rest of the window -----------------------------------------------------------------------


def test_the_find_bar_and_the_panel_are_not_open_together(win, panel):
    win._show_find()
    assert win.find_bar.isVisible() and not panel.isVisible()
    win._find_and_redact()
    assert panel.isVisible() and not win.find_bar.isVisible() and panel.words.hasFocus()


def test_full_screen_hides_the_panel_and_brings_it_back(win, panel):
    panel.words.setText("alpha")
    panel._search_button.click()
    win._enter_chromeless(slideshow=False)
    assert not panel.isVisible()
    win._exit_chromeless()
    assert panel.isVisible() and len(_rows(panel)) == 2 * PAGES


def test_a_long_list_of_words_leaves_room_for_the_matches(qapp, win, panel):
    """The words that the options leave out can be hundreds. They scroll, and the window does not grow (M216.4)."""
    panel.words.setText("alpha")
    panel._search_button.click()
    before = win.height()
    panel._left_out.setText(", ".join(f"word{n}" for n in range(900)))
    qapp.processEvents()
    assert win.height() == before and panel._matches.height() > 200
