"""The Find and Redact panel: the keys, what can be clicked when, the room for its lists, and a search that takes a
while (M216.4, M216.9).

What it finds, the marks, and what its three sections show are functional cases: REDACT-01 to REDACT-12, REDACT-31 to
REDACT-33, and REDACT-44.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractSlider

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
    """Four pages, each with "alpha" twice, and an empty one. The title of the file is "gamma"."""
    path = str(tmp_path / "pages.pdf")
    with fitz.open() as doc:
        for number in range(PAGES):
            page = doc.new_page()
            page.insert_text((72, 100), f"alpha one on page {number + 1}")
            page.insert_text((72, 140), "alpha two")
        doc.new_page()
        doc.set_metadata({"title": "gamma"})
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
    return [panel._matches.topLevelItem(row).text(0) for row in range(panel._matches.topLevelItemCount())]


def _headings(places) -> dict[str, int]:
    """The groups of a list, each with the number of its rows."""
    tops = [places.topLevelItem(row) for row in range(places.topLevelItemCount())]
    return {top.text(0): top.childCount() for top in tops}


def _marks(win) -> int:
    return sum(isinstance(edit, Redaction) for ref in win.vdoc.ordered for edit in ref.annotations)


# ---- the keys ------------------------------------------------------------------------------------


def test_the_keys_reach_everything(win, panel):
    """Enter searches from the box and from an option, and clicks the button that has the focus. Tab goes from the top
    to the bottom (M205.1). In a list, the arrow keys only move along the rows, and Enter goes to the place (M204)."""
    win._add_annotation(0, Redaction(((72, 20, 200, 40),)))
    QTest.keyClicks(panel.words, "alpha")
    assert panel.finds.last is None and panel._found.text() == "Press Enter or click Search."
    QTest.keyClick(panel.words, ENTER)
    assert len(_rows(panel)) == 2 * PAGES

    ways = [panel._search_button, panel._match_case, panel._whole_words, panel._matches, panel._all_button,
            panel._none_button, panel._mark_button, panel._marks_part.heading, panel._marks, panel._save_button,
            panel._stays_part.heading]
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
    assert _marks(win) == 2 * PAGES + 1 and panel.isVisible()

    panel._marks.setCurrentItem(panel._marks.topLevelItem(0).child(3))
    for left in (2 * PAGES - 1, 2 * PAGES - 2):   # the next row is the current one then
        QTest.keyClick(panel._marks, Qt.Key.Key_Delete)
        assert _headings(panel._marks) == {f"\u201cALPHA\u201d ({left})": left, "Areas (1)": 1}
    assert [mark.page for mark in panel.marks.places] == [0, 0, 0, 1, 2, 3, 3]
    assert panel._marks.topLevelItem(1).child(0).text(0) == "p. 1  No words under it"
    panel._marks.setCurrentItem(panel._marks.topLevelItem(0))
    QTest.keyClick(panel._marks, ENTER)
    assert not panel._marks.topLevelItem(0).isExpanded()
    QTest.keyClick(panel._marks, Qt.Key.Key_Delete)
    assert _headings(panel._marks) == {"Areas (1)": 1}


def test_space_marks_a_match_of_an_earlier_search(win, panel):
    panel.words.setText("alpha two")
    panel._search_button.click()
    panel._mark_button.click()
    win.undo_stack.undo()
    panel.finds._found[Searched("alpha two")].matches[0].ticked = False
    panel._mark_button.click()
    panel.words.setText("one")
    group = "\u201calpha two\u201d\nmatches with no mark (1)"
    assert _headings(panel._stays) == {group: 1} and not panel.finds._items
    panel._stays.setCurrentItem(panel._stays.topLevelItem(0).child(0))
    QTest.keyClick(panel._stays, Qt.Key.Key_Space)
    assert _marks(win) == PAGES and not _headings(panel._stays)


# ---- what is shown and what can be clicked --------------------------------------------------------


def test_other_words_empty_the_list_and_an_option_searches_again(panel):
    """The list always has what the words in the box find, so Mark for Redaction cannot mark anything else. Spaces alone
    are no words (#537)."""
    panel.words.setText("alph")
    panel._whole_words.click()
    assert panel.finds.last is None   # there was no search to do again
    panel._search_button.click()
    assert not _rows(panel) and "With these options" in panel._found.text()
    panel._whole_words.click()
    assert len(_rows(panel)) == 2 * PAGES
    panel.words.setText("  ")
    assert not _rows(panel) and not panel._mark_button.isVisible() and not panel._search_button.isEnabled()
    panel.words.setText("gamma")
    panel._search_button.click()
    panel._match_case.click()   # the same words with other options take the place of the first ones
    assert _headings(panel._stays) == {"\u201cgamma\u201d, match case\nno mark possible (1)": 1}
    panel.words.setText("GAMMA")
    panel._search_button.click()
    group = "\u201cGAMMA\u201d, match case\nleft out by the options (1)"
    assert group in _headings(panel._stays)
    [heading] = [row for row in panel._stays._headings.values() if row.text(0) == group]
    assert not heading.text(1) and not heading.child(0).text(1), "it is in the title, so it can get no mark"


def test_the_ticks_and_the_button_that_needs_one(win, panel):
    """A match keeps its tick while a mark lies over it, whatever Select All and Select None do meanwhile."""
    panel.words.setText("alpha")
    panel._search_button.click()
    panel._none_button.click()
    assert not panel._mark_button.isEnabled()
    panel._matches.topLevelItem(2).setCheckState(0, Qt.CheckState.Checked)
    panel._mark_button.click()
    assert _marks(win) == 1 and not panel._mark_button.isEnabled()
    panel._all_button.click()
    panel._none_button.click()
    win.undo_stack.undo()
    ticks = [panel._matches.topLevelItem(row).checkState(0) for row in range(2 * PAGES)]
    assert [tick == Qt.CheckState.Checked for tick in ticks] == [n == 2 for n in range(2 * PAGES)]
    assert panel._mark_button.isEnabled()


def test_words_that_another_mark_is_for_are_not_named(qapp, tmp_path):
    """The grey "SAMPLE" lies across three lines, each with an account number (REDACT-15)."""
    window = MainWindow(qapp, str(FUNCTIONAL_PDFS / "phrases.pdf"), Settings(tmp_path / "vs.json"))
    window.show()
    window._find_and_redact()
    panel = window.redact_panel
    for words, says in (("SAMPLE", "4417-9902-5531 / account 4417-9902-5531 / Smith account 4417-9902-5531"),
                        ("4417-9902-5531", "SAMPLE"), ("SAMPLE", "account / Smith account")):
        panel.words.setText(words)
        panel._search_button.click()
        assert _rows(panel)[0].endswith(f"Also covers {says}")
        if words != "SAMPLE":
            panel._mark_button.click()
            assert panel._marks.topLevelItem(0).child(0).text(0).endswith("Also covers SAMPLE")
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
            first = panel._matches.topLevelItem(0)
            first.setCheckState(0, Qt.CheckState.Unchecked)
    panel.finds._step()   # the empty page
    assert panel.finds.is_running()   # what belongs to no page is left
    panel.finds._step()
    assert panel._found.text() == "8 matches" and panel._mark_button.isEnabled()
    assert panel._matches.topLevelItem(0) is first and first.checkState(0) == Qt.CheckState.Unchecked


def test_a_search_that_fails_never_says_that_it_is_done(win, panel, monkeypatch):
    """Or the reader would mark what it found, and miss the rest. It is not made again by itself, because it would fail
    again, until the document changes."""
    _started(panel, monkeypatch)
    for again in (panel._again_button.click, lambda: win._rotate_pages(90)):
        panel.finds._step()
        with monkeypatch.context() as broken:
            broken.setattr("klarpdf.model.reports.RedactionSearch.on_page", lambda *_: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                panel.finds._step()
        win._add_annotation(0, Redaction(((72, 20, 200, 40),)))   # no change to what is searched
        assert not panel.finds.is_running() and not panel._mark_button.isEnabled()
        assert "match" not in panel._found.text() and panel._stays_part.heading.text() == "Stays in the file"
        assert "could not read all of the document" in panel._not_read.text() and panel._not_read_row.isVisible()
        again()
        assert panel.finds.is_running() and not panel._not_read_row.isVisible()


@pytest.mark.parametrize("stop", ["other words", "a change", "close the window", "the file again"])
def test_what_stops_a_search(win, panel, path, monkeypatch, stop):
    """After a change, it begins again with the first page. The list keeps the focus, also while it has no rows."""
    _started(panel, monkeypatch)
    panel.finds._step()
    panel._matches.setFocus()
    if stop == "other words":
        panel.words.setText("beta")
    elif stop == "a change":
        win._rotate_pages(90)
    elif stop == "close the window":
        win.close()
    else:
        win._reset_to_file(path)
    assert not panel._mark_button.isEnabled() and (stop == "close the window" or not _rows(panel))
    begins_again = stop in ("a change", "the file again")
    assert panel.finds.is_running() == panel._matches.hasFocus() == begins_again


def test_changes_one_after_the_other_lose_no_search(win, panel, monkeypatch):
    """A search with only reports is not the last one, and has no mark. It is still made again, however often a change
    stops it, and when the reader types other words."""
    for words in ("gamma", "alpha"):
        panel.words.setText(words)
        panel._search_button.click()
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)
    for steps in (1, PAGES + 3):   # the change comes during the search for "alpha", and then that for "gamma"
        win._rotate_pages(90)
        for _ in range(steps):
            panel.finds._step()
    win._rotate_pages(90)
    look = panel.finds._look
    win._add_annotation(0, Redaction(((72, 20, 200, 40),)))
    assert panel.finds._look is look, "a mark is no change"
    panel.words.setText("beta")
    while panel.finds.is_running():
        panel.finds._step()
    assert [*_headings(panel._stays)] == ["\u201cgamma\u201d\nno mark possible (1)"]


def test_a_search_that_begins_again(win, panel):
    """After a change, a list is scrolled to where it was, until the reader scrolls it. When the reader searches again,
    it begins at the top, and each match has a tick."""
    panel._matches.setFixedHeight(40)   # so that it scrolls with any letters
    panel.words.setText("alpha")
    panel._search_button.click()
    QTest.qWait(10)
    bar, slide = panel._matches.verticalScrollBar(), QAbstractSlider.SliderAction
    bar.triggerAction(slide.SliderToMaximum)
    far = bar.value()
    win._rotate_pages(90)
    QTest.qWait(10)
    assert bar.value() == far > 0
    bar.triggerAction(slide.SliderToMinimum)
    panel._matches.doItemsLayout()   # as after a change to the size of the window
    assert bar.value() == 0

    panel._none_button.click()
    panel._matches.topLevelItem(7).setCheckState(0, Qt.CheckState.Checked)
    panel._mark_button.click()
    bar.triggerAction(slide.SliderToMaximum)
    win._rotate_pages(90)
    panel._search_button.click()
    QTest.qWait(10)
    assert bar.value() == 0 and len(panel.finds.to_mark()) == 2 * PAGES - 1


def test_a_file_that_is_read_again(win, panel, path, tmp_path, monkeypatch):
    """Another program can change it. So each search is made again, and a tick that was taken off stays off."""
    panel.show_done(Done(1, 0, (), ()), show=True)
    for words in ("gamma", "alpha"):
        panel.words.setText(words)
        panel._search_button.click()
    last = panel._matches.topLevelItem(2 * PAGES - 1)
    last.setCheckState(0, Qt.CheckState.Unchecked)
    with fitz.open(path) as doc:
        doc.delete_page(0)
        doc.new_page(0).insert_image((50, 50, 90, 90), pixmap=fitz.Pixmap(fitz.csGRAY, (0, 0, 9, 9)))
        doc.save(tmp_path / "other.pdf")
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)
    shutil.copyfile(tmp_path / "other.pdf", path)
    win._reset_to_file(path)
    assert not panel._stays._rows and not panel._applied.isVisible()
    while panel.finds.is_running():
        panel.finds._step()
    assert len(_rows(panel)) == 2 * PAGES - 2 and [*_headings(panel._stays).values()] == [1]
    assert len(panel.finds.to_mark()) == 2 * PAGES - 3
    assert panel._notes._label.text().startswith("Page 1 is a picture")


def test_a_search_waits_while_the_panel_is_closed(win, panel, monkeypatch):
    """Or it would put its shapes on the pages of a reader who has closed the panel."""
    _started(panel, monkeypatch)
    panel.finds._step()
    assert panel.finds._items
    panel.close()
    assert not panel.finds._items and not panel.finds._steps.isActive()
    win._find_and_redact()
    assert panel.finds._items and panel.finds._steps.isActive()
    panel.close()
    win._rotate_pages(90)
    assert not panel.finds.is_running()
    win._find_and_redact()
    assert panel.finds.is_running()


def test_the_marks_are_read_page_by_page(win, panel, monkeypatch):
    """What an area covers is known when its page is read. A document can have thousands of pages."""
    monkeypatch.setattr(search_mod, "SEARCH_IN_STEPS", True)
    for page in (0, 3):
        win._add_annotation(page, Redaction(((60, 80, 300, 110),)))
    panel.marks._steps.stop()
    first, second = (panel._marks.topLevelItem(0).child(row) for row in (0, 1))
    assert (first.text(0), second.text(0)) == ("p. 1  \u2026", "p. 4  \u2026")
    panel.marks._step()
    assert (first.text(0), second.text(0)) == ("p. 1  alpha one on page 1", "p. 4  \u2026")
    panel.marks._step()
    assert second.text(0) == "p. 4  alpha one on page 4"
    panel._marks.placeClicked.emit(panel.marks.places[1])
    assert len(panel.finds._items) == 1 and win.view.current_page == 3
    panel._marks.buttonClicked.emit([panel.marks.places[1]])
    assert not panel.finds._items and _marks(win) == 1


def test_the_pages_the_second_check_could_not_read(win, panel, monkeypatch):
    """No functional case has such a page. The note about it is the only one: an empty page is not a picture. The
    message after a save has it too."""
    text = SecondReader.text
    monkeypatch.setattr(SecondReader, "text", lambda self, page: None if page != 1 else text(self, page))
    panel.words.setText("alpha")
    panel._search_button.click()
    note = "The second check could not read pages 1 and 3\u20135. Only KlarPDF looked for the words there."
    assert panel._notes._label.text() == note
    panel._notes.setText("")
    panel.show_done(Done(1, 0, (), (Searched("alpha"),)), show=True)
    assert panel._notes._label.text() == note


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


def test_the_sections_share_the_height(qapp, tmp_path):
    """A short list has room for all its rows, and a long one has the rest. The words that the options leave out can be
    hundreds. They scroll, and the window does not grow (M216.4). A line that the reader dragged stays where it is
    until a list comes or goes. A heading is as wide as its words, or Windows 11 puts them in the middle (M216.10)."""
    with fitz.open() as doc:
        for page in range(6):
            doc.new_page().insert_textbox((50, 50, 550, 800), " ".join(["alpha"] + [
                f"alpha{100 * page + n}" for n in range(100)]))
        doc.save(tmp_path / "words.pdf")
    window = MainWindow(qapp, str(tmp_path / "words.pdf"), Settings(tmp_path / "vs.json"))
    window.resize(1100, 800)
    window.show()
    window._find_and_redact()
    qapp.processEvents()
    panel = window.redact_panel
    panel.words.setText("alpha")
    panel._whole_words.setChecked(True)
    panel._search_button.click()
    panel._names_button.click()
    qapp.processEvents()

    def scrolls(places) -> bool:
        return places.verticalScrollBar().maximum() > 0

    assert window.height() == 800 and not scrolls(panel._matches) and scrolls(panel._stays)
    headings = [part.heading for part in panel._parts._parts]
    assert [heading.width() for heading in headings] == [heading.sizeHint().width() for heading in headings]
    panel._parts.moveSplitter(panel._parts.handle(1).pos().y() - 60, 1)
    qapp.processEvents()
    dragged = panel._parts.sizes()
    panel._none_button.click()
    qapp.processEvents()
    assert scrolls(panel._matches) and panel._parts.sizes() == dragged
    panel._all_button.click()
    panel._mark_button.click()
    qapp.processEvents()
    assert not panel._matches.isVisible() and not scrolls(panel._marks)
    panel._stays_part.heading.click()
    qapp.processEvents()
    assert not panel._stays.isVisible() and panel._stays_part.height() < 40
    window.undo_stack.setClean()
    window.close()
