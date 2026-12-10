"""Search-all results panel (PLAN.md §GUI feature roadmap, M47). Offscreen GUI.

Every hit gets a context snippet; the FindBar's List All toggle shows a doc-wide hit list
("p. N   …snippet…"), a click jumps to that hit, and the panel follows the query, next/prev,
and edits. Hidden until asked for (no dead chrome); M64 later extends it with checkboxes.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app import PdfApp
from klarpdf.model.page_text import PageText
from store.settings import Settings


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    for w in list(qapp._windows.values()):
        w.close()
    qapp._windows.clear()
    yield qapp
    for w in list(qapp._windows.values()):
        w.undo_stack.setClean()
        w.close()
    qapp._windows.clear()


@pytest.fixture
def prose_pdf(tmp_path) -> str:
    """3 pages; 'needle' appears on pages 1 and 3 (page 3 twice, one inside a long line)."""
    path = str(tmp_path / "prose.pdf")
    doc = fitz.open()
    p0 = doc.new_page()
    p0.insert_text((72, 100), "a needle in the first haystack", fontsize=12)
    doc.new_page().insert_text((72, 100), "nothing to see on this page", fontsize=12)
    p2 = doc.new_page()
    p2.insert_text((72, 100), "one two three four five six needle seven eight nine ten", fontsize=9)
    p2.insert_text((72, 140), "needle again", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def _win(app, path):
    w = app.open_document(path)
    app.processEvents()
    return w


def _rows(win) -> list[str]:
    return [win.search_results.item(i).text() for i in range(win.search_results.count())]


# ---- snippets -------------------------------------------------------------------


def test_hits_carry_line_snippets(app, prose_pdf):
    win = _win(app, prose_pdf)
    assert win.view.search.search("needle") == 3
    snippets = [s for _p, _b, s in win.view.search.hits()]
    assert snippets[0] == "a needle in the first haystack"  # whole (short) line, no ellipses
    assert "needle" in snippets[1]
    assert snippets[2] == "needle again"


def test_long_line_snippet_is_windowed_with_ellipses(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.view.search.search("needle")
    long_snippet = win.view.search.hits()[1][2]
    # ±4 words around the match, both sides trimmed: "… three four five six needle seven eight nine ten"
    assert long_snippet.startswith("… ")
    assert "three four five six needle seven eight nine ten" in long_snippet
    assert "one two" not in long_snippet


def test_page_text_with_neither_a_page_nor_words_says_what_it_needs():
    with pytest.raises(ValueError, match="a page or a list of words"):
        PageText()


def test_text_built_from_words_alone_is_never_called_invisible():
    """There is no page to draw, so there is nothing to judge, and nothing is claimed hidden."""
    assert PageText(words=[(0, 0, 10, 10, "word", 0, 0, 0)]).unseen((0, 0, 10, 10)) == ([], True)


def test_snippet_is_empty_when_the_box_misses_every_word():
    assert PageText(words=[(0, 0, 10, 10, "word", 0, 0, 0)]).snippet((500, 500, 520, 520)) == ""


# ---- the results panel ----------------------------------------------------------


def test_list_all_populates_and_click_jumps(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")     # types the query → live search
    win.find_bar._list_btn.setChecked(True)  # List All → the panel appears, populated
    assert win.search_results.isVisible()
    rows = _rows(win)
    assert len(rows) == 3
    assert rows[0].startswith("p. 1") and rows[1].startswith("p. 3") and rows[2].startswith("p. 3")
    win.search_results._on_item_clicked(win.search_results.item(1))  # a row click
    assert win.view.search.position()[0] == 1  # that hit is now current…
    page_index, (box, *_rest), _ = win.view.search.hits()[1]
    viewport_scene = win.view.mapToScene(win.view.viewport().rect()).boundingRect()
    # …and revealed: the same contract as next/prev. **Containment, not intersection** — an
    # `intersects` assertion passes on a hit one pixel inside the edge, which is exactly how the
    # reveal came to park every Next-hit hard against the bottom of the window unnoticed.
    assert viewport_scene.contains(win.view.scene_rect_for_box(page_index, box))


def test_a_click_on_a_row_moves_the_find_bars_count(app, prose_pdf):
    """#531: the page moved to the clicked match, and the count still named the one before."""
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar._list_btn.setChecked(True)
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 3"
    panel = win.search_results
    QTest.mouseClick(panel.viewport(), Qt.MouseButton.LeftButton,
                     pos=panel.visualItemRect(panel.item(2)).center())
    assert win.view.search.position() == (2, 3)
    assert win.find_bar._label.text() == "3 of 3"


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_the_arrow_keys_move_the_highlight_and_enter_goes_to_its_match(app, prose_pdf, key):
    """#556: Enter on a row goes to its match and moves the count, as a click does. The arrow keys
    move only the highlight, and the page and the count stay: the owner's choice (2026-12-09)."""
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar._list_btn.setChecked(True)
    panel = win.search_results
    panel.setFocus()
    QTest.keyClick(panel, Qt.Key.Key_Down)
    QTest.keyClick(panel, Qt.Key.Key_Down)
    assert panel.currentRow() == 2
    assert win.view.search.position() == (0, 3)
    assert win.find_bar._label.text() == "1 of 3"
    assert win.view.current_page == 0
    QTest.keyClick(panel, key)
    assert win.view.search.position() == (2, 3)
    assert win.find_bar._label.text() == "3 of 3"
    assert win.view.current_page == 2
    assert win.focusWidget() is panel   # so the next Down and Enter still work in the list


def test_panel_follows_the_query_as_typed(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._list_btn.setChecked(True)
    win.find_bar._edit.setText("needle")
    assert len(_rows(win)) == 3
    win.find_bar._edit.setText("haystack")
    assert len(_rows(win)) == 1
    win.find_bar._edit.setText("zzz-no-match")
    assert _rows(win) == []


def test_next_prev_track_the_current_row(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar._list_btn.setChecked(True)
    assert win.search_results.currentRow() == 0
    win.find_bar.find_next()
    assert win.search_results.currentRow() == 1
    win.find_bar.find_prev()
    assert win.search_results.currentRow() == 0


def test_closing_the_bar_hides_the_panel(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar._list_btn.setChecked(True)
    assert win.search_results.isVisible()
    win.find_bar.hide_bar()
    assert not win.search_results.isVisible()
    assert not win.find_bar._list_btn.isChecked()  # reopening starts without the panel


def test_panel_hidden_until_list_all(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")  # plain next/prev flow — no panel
    assert not win.search_results.isVisible()


def test_reopening_the_bar_shows_the_kept_hits(app, prose_pdf, monkeypatch):
    """Close the bar, reopen it: the hits and the current one come back as they were, without a
    search. The owner's choice (2026-12-10, M205.4). Before, closing cleared them, and reopening
    searched again (M47)."""
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar.find_next()
    assert win.view.search.position() == (1, 3)
    win.find_bar.hide_bar()
    assert win.view.search._items == []            # no highlight on the page while it is closed
    searches = []
    real = win.view.search.search
    monkeypatch.setattr(win.view.search, "search", lambda *a, **k: (searches.append(a), real(*a, **k))[1])
    win.find_bar.show_bar()
    assert searches == []
    assert win.find_bar._edit.text() == "needle"
    assert win.view.search.position() == (1, 3)
    assert win.find_bar._label.text() == "2 of 3"
    assert len(win.view.search._items) == 3        # the highlights are back
    win.find_bar._list_btn.setChecked(True)
    assert len(_rows(win)) == 3                    # the panel sees them too


def test_reopening_an_already_open_bar_keeps_the_position(app, prose_pdf):
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar.find_next()
    assert win.view.search.position()[0] == 1
    win.find_bar.show_bar()  # Ctrl+F while open — must not reset the current hit
    assert win.view.search.position() == (1, 3)


def test_an_edit_brings_a_visible_panel_up_to_date(app, prose_pdf):
    """Deleting a page moves the hits after it, so the bar searches again (#553): no row points at
    a page that moved."""
    win = _win(app, prose_pdf)
    win.find_bar.show_bar()
    win.find_bar._edit.setText("needle")
    win.find_bar._list_btn.setChecked(True)
    assert [row[:4] for row in _rows(win)] == ["p. 1", "p. 3", "p. 3"]
    win._delete_rows([1])   # page 2, which has no "needle"
    assert [row[:4] for row in _rows(win)] == ["p. 1", "p. 2", "p. 2"]
