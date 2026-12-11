"""Search & redact (PLAN.md §R4, M64). Offscreen GUI + headless leak verification.

Redact every occurrence of a string. The milestone's done-when is the whole flow:
**mark-all → review → redact-checked → Save removes them**, verified cross-engine, with warnings on
image-only pages.

The review step is the point. A search for ``Smith`` also finds ``Smithsonian``, and redaction is
destructive, so the hits arrive **ticked but prunable** and the two toggles (match case, whole words)
let the common false positives be excluded wholesale rather than one at a time.

Nothing the dialog does is destructive: checked hits become ordinary ``Redaction`` descriptors that
the existing confirmed Save applies. These tests hold that line — a marked-but-unsaved redaction must
still be undoable, and only the save may destroy anything.
"""

from __future__ import annotations

import shutil
import subprocess

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import Redaction
from main_window import MainWindow
from store.settings import Settings
from ui.redact_matches_dialog import RedactMatchesDialog, image_only_pages

TARGET = "Smith"
DECOY = "Smithsonian"
KEEP = "PUBLICINFO"


@pytest.fixture
def names_pdf(tmp_path) -> str:
    """Two pages: the target twice on page 0 (one of them inside a longer word), once on page 1."""
    path = str(tmp_path / "names.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), f"{TARGET} and {DECOY} and {KEEP}", fontsize=12)
    page.insert_text((60, 140), f"SMITH shouted at {TARGET}", fontsize=12)
    page = doc.new_page()
    page.insert_text((60, 100), f"{TARGET} again, plus {KEEP}", fontsize=12)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    return qapp


@pytest.fixture
def win(app, names_pdf):
    w = MainWindow(app, names_pdf, app.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


@pytest.fixture
def dialog(win):
    d = RedactMatchesDialog(win, win.view)
    yield d
    win.view.search.clear()
    d.deleteLater()


def _redactions(win, page: int):
    return [a for a in win.vdoc.page_annotations(page) if isinstance(a, Redaction)]


def _all_boxes(win) -> list[tuple]:
    return [box for page in range(win.vdoc.page_count)
            for mark in _redactions(win, page) for box in mark.rects]


def _search(dialog: RedactMatchesDialog, text: str) -> None:
    """Type ``text`` and click Search: typing alone does not search (M205.1)."""
    dialog.query.setText(text)
    dialog.search_button.click()


# ---- searching: the toggles -----------------------------------------------------


def test_a_plain_search_finds_every_occurrence(dialog):
    """Case-insensitive, substring — MuPDF's default, and the widest possible net by design."""
    _search(dialog, TARGET)
    # page 0: Smith, Smithsonian, SMITH, Smith  ·  page 1: Smith
    assert dialog.results.count() == 5


def test_whole_words_only_excludes_the_decoy(dialog, win):
    """The "untick Smithsonian" case, handled wholesale instead of row by row.

    Asserted on the hit *boxes*, not the row text: a snippet shows its neighbouring words, so every
    row on that line mentions "Smithsonian" whether or not it is the one that matched inside it.
    """
    _search(dialog, TARGET)
    # Keyed by (page, boxes): both pages carry a "Smith" at the same coordinates, so boxes alone
    # would collapse two distinct hits into one. A single-line hit carries one box.
    before = {(page, boxes) for page, boxes, _s in win.view.search.hits()}
    dialog.whole_word.setChecked(True)
    after = {(page, boxes) for page, boxes, _s in win.view.search.hits()}
    assert len(before) == 5 and len(after) == 4
    _page, (dropped,) = (before - after).pop()
    # The excluded hit is the one sitting inside a longer word.
    ref = win.vdoc.ordered[0]
    words = win.vdoc.sources[ref.source_id][ref.source_page_index].get_text("words")
    assert any(w[4] == DECOY and w[0] <= dropped[0] and w[2] > dropped[2] for w in words)


def test_match_case_excludes_the_shouted_one(dialog):
    _search(dialog, TARGET)
    dialog.case_sensitive.setChecked(True)
    assert dialog.results.count() == 4          # SMITH drops out; Smithsonian's "Smith" stays


def test_both_toggles_narrow_to_the_exact_word(dialog):
    _search(dialog, TARGET)
    dialog.case_sensitive.setChecked(True)
    dialog.whole_word.setChecked(True)
    assert dialog.results.count() == 3          # Smith x2 on p0, Smith x1 on p1


def test_no_matches_reports_plainly(dialog):
    _search(dialog, "NOTHINGHERE")
    assert dialog.results.count() == 0
    assert "No matches" in dialog.count_label.text()
    assert dialog.redact_button.isEnabled() is False


def test_an_empty_query_marks_nothing(dialog):
    dialog.query.setText("")
    assert dialog.checked_hits() == []
    assert dialog.redact_button.isEnabled() is False


# ---- the keyboard: Enter in the list shows a match (#556) ----------------------


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_enter_in_the_list_shows_the_match_and_keeps_the_window_open(dialog, win, key):
    """#556: Enter in the list of matches goes to the highlighted match. The window stays open,
    and nothing is marked. Before, it pressed Mark for Redaction. The arrow keys move only the
    highlight. Both are the owner's choice (2026-12-09)."""
    dialog.show()
    _search(dialog, TARGET)
    rows = dialog.results
    rows.setFocus()
    for _ in range(4):
        QTest.keyClick(rows, Qt.Key.Key_Down)
    assert rows.currentRow() == 4                     # the one on page 2
    assert win.view.search.position()[0] == 0
    QTest.keyClick(rows, key)
    assert win.view.search.position()[0] == 4         # a click's goto: it also shows the match
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


# ---- searching when asked, not while typing (M205.1, #558) ----------------------


def _record_searches(win, monkeypatch) -> list[str]:
    """Each query the window searches for, in order."""
    queries: list[str] = []
    real = win.view.search.search

    def recording(query, **kw):
        queries.append(query)
        return real(query, **kw)

    monkeypatch.setattr(win.view.search, "search", recording)
    return queries


def test_typing_does_not_search(dialog, win, monkeypatch):
    """#558: every letter typed searched the whole document, and the window froze until it was
    done. The owner chose a Search button instead (2026-12-09)."""
    queries = _record_searches(win, monkeypatch)
    dialog.show()
    QTest.keyClicks(dialog.query, TARGET)
    assert queries == []
    assert dialog.results.count() == 0
    assert dialog.redact_button.isEnabled() is False
    assert dialog.count_label.text() == "Press Enter or click Search."


@pytest.mark.parametrize("focus", ["query", "case_sensitive", "whole_word"])
@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_enter_in_the_search_box_or_on_a_tick_box_searches_and_marks_nothing(
        dialog, win, monkeypatch, focus, key):
    """Where no button has the focus, Enter means Search: the owner's choice (2026-12-09). From
    M204 until M205.1, it pressed Mark for Redaction."""
    queries = _record_searches(win, monkeypatch)
    dialog.show()
    dialog.query.setText(TARGET)
    widget = getattr(dialog, focus)
    widget.setFocus()
    QTest.keyClick(widget, key)
    assert queries == [TARGET]
    assert dialog.results.count() == 5
    assert dialog.isVisible()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_tab_reaches_mark_for_redaction_and_enter_there_marks(dialog):
    """The owner's choice (2026-12-09): Enter on Mark for Redaction marks, and Tab reaches it."""
    dialog.show()
    _search(dialog, TARGET)
    dialog.query.setFocus()
    for _ in range(12):
        if dialog.focusWidget() is dialog.redact_button:
            break
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
    assert dialog.focusWidget() is dialog.redact_button
    QTest.keyClick(dialog.redact_button, Qt.Key.Key_Return)
    assert not dialog.isVisible()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_tab_from_the_search_box_goes_to_search_then_match_case(dialog):
    """TC-056 note 1: the Search button sits beside the box, but Tab from the box went to Match
    case, and Search came last, after Mark for Redaction."""
    dialog.show()
    dialog.query.setText(TARGET)
    dialog.query.setFocus()
    QTest.keyClick(dialog.query, Qt.Key.Key_Tab)
    assert dialog.focusWidget() is dialog.search_button
    QTest.keyClick(dialog.search_button, Qt.Key.Key_Tab)
    assert dialog.focusWidget() is dialog.case_sensitive


def test_changing_the_text_clears_the_matches(dialog, win):
    """The list always shows the matches for the text in the box, so Mark for Redaction cannot
    mark the matches of the text before."""
    _search(dialog, TARGET)
    assert dialog.results.count() == 5 and dialog.redact_button.isEnabled()
    dialog.query.setText(DECOY)
    assert dialog.results.count() == 0
    assert win.view.search.position()[1] == 0          # no highlight left on the page
    assert dialog.checked_hits() == []
    assert dialog.redact_button.isEnabled() is False
    assert dialog.count_label.text() == "Press Enter or click Search."


def test_a_tick_box_searches_again_only_when_matches_are_shown(dialog, win, monkeypatch):
    queries = _record_searches(win, monkeypatch)
    dialog.query.setText(TARGET)
    dialog.case_sensitive.setChecked(True)
    assert queries == []                                # no matches shown: nothing to find again
    dialog.search_button.click()
    dialog.whole_word.setChecked(True)
    assert queries == [TARGET, TARGET]
    assert dialog.results.count() == 3                  # Smith x2 on p0, Smith x1 on p1


@pytest.mark.parametrize("text", ["", "   "])
def test_search_is_greyed_out_with_no_word_to_find(dialog, text):
    """Spaces alone find nothing (#537)."""
    dialog.query.setText("x")
    dialog.query.setText(text)
    assert dialog.search_button.isEnabled() is False
    assert dialog.count_label.text() == ""


# ---- reviewing: ticked by default, prunable -------------------------------------


def test_hits_arrive_ticked(dialog):
    """Opt-out, not opt-in: the user asked for all of them, then prunes. Opt-in would make the
    common case (redact every one) a click per hit."""
    _search(dialog, TARGET)
    assert len(dialog.checked_hits()) == dialog.results.count() == 5


def test_unticking_a_row_excludes_it(dialog):
    from PySide6.QtCore import Qt

    _search(dialog, TARGET)
    decoy_row = next(r for r in range(dialog.results.count())
                     if DECOY in dialog.results.item(r).text())
    dialog.results.item(decoy_row).setCheckState(Qt.CheckState.Unchecked)
    assert len(dialog.checked_hits()) == 4


def test_select_none_and_all(dialog):
    _search(dialog, TARGET)
    dialog.results.set_all_checked(False)
    assert dialog.checked_hits() == []
    dialog.results.set_all_checked(True)
    assert len(dialog.checked_hits()) == 5


def test_mark_for_redaction_needs_a_ticked_row(dialog):
    """TC-056 P1, the owner's choice (2026-12-10): Mark for Redaction is greyed out while no row
    is ticked."""
    _search(dialog, TARGET)
    assert dialog.redact_button.isEnabled()
    dialog.select_none_button.click()
    assert not dialog.redact_button.isEnabled()
    dialog.results.item(2).setCheckState(Qt.CheckState.Checked)
    assert dialog.redact_button.isEnabled()
    dialog.results.item(2).setCheckState(Qt.CheckState.Unchecked)
    assert not dialog.redact_button.isEnabled()
    dialog.select_all_button.click()
    assert dialog.redact_button.isEnabled()


def test_hits_are_highlighted_on_the_page_while_reviewing(dialog, win):
    """The dialog drives the *real* search controller, so a doubtful hit can be inspected on the
    page before it is redacted — the reason review happens on M47's panel."""
    _search(dialog, TARGET)
    assert win.view.search.position()[1] == 5


# ---- marking: batched, undoable, not yet destructive ----------------------------


# Hit order is reading order per page, so for `names_pdf` searching "Smith" the rows are:
#   0 Smith (p0 l1) · 1 Smith-inside-Smithsonian (p0 l1) · 2 SMITH (p0 l2) · 3 Smith (p0 l2)
#   4 Smith (p1)
# Row 1 is the decoy. Unticking by row index rather than by snippet text, because every row on that
# line carries "Smithsonian" in its context snippet.
DECOY_ROW = 1


def _mark(win, monkeypatch, query: str, whole_word: bool = False, drop_rows=()):
    """Run the dialog headlessly: type, optionally untick rows, accept."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    def fake_exec(self):
        _search(self, query)
        self.whole_word.setChecked(whole_word)
        for row in drop_rows:
            self.results.item(row).setCheckState(Qt.CheckState.Unchecked)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(RedactMatchesDialog, "exec", fake_exec)
    win._redact_matches()


def test_marking_creates_one_redaction_per_page(win, monkeypatch):
    _mark(win, monkeypatch, TARGET)
    assert len(_redactions(win, 0)) == 1        # batched, not one descriptor per hit
    assert len(_redactions(win, 1)) == 1
    assert len(_redactions(win, 0)[0].rects) == 4
    assert len(_redactions(win, 1)[0].rects) == 1


def test_marking_is_one_undo_step(win, monkeypatch):
    _mark(win, monkeypatch, TARGET)
    assert _all_boxes(win)
    win.undo_stack.undo()
    assert _all_boxes(win) == []


def test_marking_is_not_yet_destructive(win, monkeypatch):
    """Only the confirmed Save may destroy anything — the marked state must stay reversible."""
    _mark(win, monkeypatch, TARGET)
    ref = win.vdoc.ordered[0]
    source = win.vdoc.sources[ref.source_id][ref.source_page_index]
    assert TARGET in source.get_text()          # the shared source is untouched
    assert win.vdoc.has_redactions() is True    # …and the save will be a point of no return


def test_cancelling_marks_nothing(win, monkeypatch):
    from PySide6.QtWidgets import QDialog

    monkeypatch.setattr(RedactMatchesDialog, "exec",
                        lambda self: (_search(self, TARGET), QDialog.DialogCode.Rejected)[1])
    win._redact_matches()
    assert _all_boxes(win) == []


def test_unticked_matches_are_left_alone(win, monkeypatch):
    _mark(win, monkeypatch, TARGET, drop_rows=(DECOY_ROW,))
    assert len(_redactions(win, 0)[0].rects) == 3   # the Smithsonian hit was pruned


# ---- saving: the text is actually gone (cross-engine) ---------------------------


def _materialize(win, tmp_path) -> str:
    out = str(tmp_path / "redacted.pdf")
    PyMuPDFEngine().materialize(win.vdoc, out)
    return out


def test_save_removes_every_marked_match(win, monkeypatch, tmp_path):
    """The done-when, end to end."""
    _mark(win, monkeypatch, TARGET, whole_word=True)
    saved = fitz.open(_materialize(win, tmp_path))
    try:
        text = "\n".join(page.get_text() for page in saved)
        assert "SMITH" not in text              # the shouted standalone one is gone
        assert DECOY in text                    # …and the longer word was never a whole-word match
        # Every standalone occurrence is gone; the only "Smith" left is inside "Smithsonian".
        assert text.count(TARGET) == 1
        assert KEEP in text                     # everything unrelated survives
    finally:
        saved.close()


def test_an_unticked_match_survives_the_save(win, monkeypatch, tmp_path):
    """The review step has to actually mean something in the output."""
    _mark(win, monkeypatch, TARGET, drop_rows=(DECOY_ROW,))
    saved = fitz.open(_materialize(win, tmp_path))
    try:
        assert DECOY in saved[0].get_text()
    finally:
        saved.close()


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="Poppler pdftotext not installed")
def test_no_leak_cross_engine(win, monkeypatch, tmp_path):
    """Verified with a *different* engine than the one that wrote the file — a PyMuPDF-only check
    could miss text its own writer hides from itself (the M21 discipline)."""
    _mark(win, monkeypatch, TARGET, whole_word=True)
    out = _materialize(win, tmp_path)
    extracted = subprocess.run(["pdftotext", out, "-"], capture_output=True, text=True, check=True).stdout
    assert "SMITH" not in extracted
    assert extracted.count(TARGET) == 1     # only the one inside "Smithsonian"
    assert KEEP in extracted


# ---- honesty: what it cannot reach ----------------------------------------------


def test_image_only_pages_are_detected(tmp_path):
    """A scanned page has nothing to search, and "0 matches" would otherwise read as "the word is
    not there" rather than "I cannot see the words at all"."""
    from klarpdf.model.virtual_document import VirtualDocument

    path = str(tmp_path / "mixed.pdf")
    doc = fitz.open()
    text_page = doc.new_page()
    text_page.insert_text((60, 100), "readable text", fontsize=12)
    scan = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 20), False)
    pix.clear_with(128)
    scan.insert_image(fitz.Rect(50, 50, 250, 150), pixmap=pix)
    doc.new_page()                              # blank: no text, no images — not a warning
    doc.save(path)
    doc.close()

    vdoc = VirtualDocument.from_path(path)
    try:
        assert image_only_pages(vdoc) == [1]
    finally:
        vdoc.close()


def test_the_dialog_warns_about_image_only_pages(app, tmp_path):
    from PySide6.QtWidgets import QApplication

    path = str(tmp_path / "scan.pdf")
    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 20), False)
    pix.clear_with(128)
    page.insert_image(fitz.Rect(50, 50, 250, 150), pixmap=pix)
    doc.save(path)
    doc.close()

    window = MainWindow(app, path, app.settings)
    try:
        dlg = RedactMatchesDialog(window, window.view)
        try:
            assert dlg.warning.isHidden() is False
            assert "no text layer" in dlg.warning.text()
        finally:
            dlg.deleteLater()
            QApplication.processEvents()
    finally:
        window.undo_stack.setClean()
        window.close()


def test_no_warning_on_an_ordinary_text_document(dialog):
    assert dialog.warning.isHidden() is True


def test_the_dialog_states_its_limits(dialog):
    """The honesty budget is a UI requirement, not a docs one — assert the wording is on screen."""
    from PySide6.QtWidgets import QLabel

    shown = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert "text layer only" in shown
    assert "form-field" in shown
    assert "permanently when you save" in shown


# ---- the whole-word predicate (headless) ----------------------------------------


def test_is_whole_word_rejects_a_substring_hit():
    from viewer.search import is_whole_word

    words = [(100.0, 10.0, 180.0, 22.0, DECOY, 0, 0, 0)]
    assert is_whole_word(words, (100.0, 10.0, 130.0, 22.0)) is False   # "Smith" inside it
    assert is_whole_word(words, (100.0, 10.0, 180.0, 22.0)) is True    # the whole word


# ---- a wrapped match is one row that redacts two rectangles ---------------------


@pytest.fixture
def wrapped_win(app, tmp_path):
    """"electric heater" broken across a line break, plus one that fits on a single line."""
    path = str(tmp_path / "wrapped.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), "the hall contains one electric", fontsize=11)
    page.insert_text((60, 120), "heater and nothing else.", fontsize=11)
    page.insert_text((60, 160), "a second electric heater upstairs", fontsize=11)
    doc.save(path)
    doc.close()
    w = MainWindow(app, path, app.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def test_one_row_redacts_both_halves_of_a_wrapped_match(wrapped_win, monkeypatch):
    """The review list is in occurrences, but redaction works in rectangles. Ticking the one row a
    wrapped match produces has to cover both lines — covering only the first is what leaves the
    tail of the phrase legible beside a black box.
    """
    _mark(wrapped_win, monkeypatch, "electric heater", whole_word=True)
    boxes = _all_boxes(wrapped_win)
    assert len(boxes) == 3          # 2 for the wrapped occurrence + 1 for the single-line one
    # The two halves sit on different lines, which is the thing being asserted.
    tops = sorted({round(box[1], 1) for box in boxes})
    assert len(tops) == 3


def test_unticking_a_wrapped_row_drops_both_of_its_boxes(wrapped_win, monkeypatch):
    """The converse: a row is one decision, so unticking it must not leave half a redaction."""
    _mark(wrapped_win, monkeypatch, "electric heater", whole_word=True, drop_rows=(0,))
    assert len(_all_boxes(wrapped_win)) == 1   # only the single-line occurrence remains
