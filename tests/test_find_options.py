"""Find bar match options (PLAN.md §GUI feature roadmap → R6, M75). Offscreen GUI.

Match case + Whole words on the interactive FindBar — M64's existing ``SearchController.search``
filters (built for Find and Redact), finally surfaced on the bar. Next/prev, the count label and
the List All panel all operate on the filtered hit set; both toggles off is exactly the pre-M75
behaviour. A toggle re-runs the live query in place — no retyping.

Fixture text (conftest A.pdf): one word per page — "ALPHA-zero-A0" / "ALPHA-one-A1" /
"ALPHA-two-A2" — so "ALPHA" matches inside a longer word on every page (the whole-words case)
and lowercase queries exercise the case filter.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from app import PdfApp
from store.settings import Settings


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, a_pdf, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    w = qapp.open_document(a_pdf)
    w.show()
    qapp.processEvents()
    yield w
    w.undo_stack.setClean()
    w.close()


@pytest.fixture
def phrase_pdf(tmp_path) -> str:
    """The owner's example, a page each: the phrase "electric heater", an "electric" and a "heater"
    that are not together, and the phrase inside longer words."""
    path = str(tmp_path / "phrases.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "electric heater in the hall", fontsize=11)
    doc.new_page().insert_text((72, 100), "an electric fan and a gas heater", fontsize=11)
    doc.new_page().insert_text((72, 100), "hydroelectric heaters", fontsize=11)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def phrase_win(qapp, phrase_pdf, tmp_path):
    qapp.settings = Settings(tmp_path / "vs2.json")
    w = qapp.open_document(phrase_pdf)
    w.show()
    qapp.processEvents()
    yield w
    w.undo_stack.setClean()
    w.close()


def _hits(win) -> int:
    return win.view.search.position()[1]


def test_toggles_survive_hide_and_revive_with_the_query(win):
    """hide_bar keeps the query text; reopening re-runs it under the kept toggles."""
    win.find_bar.show_bar()
    win.find_bar._case_box.setChecked(True)
    win.find_bar._edit.setText("alpha")
    assert _hits(win) == 0
    win.find_bar.hide_bar()
    win.find_bar.show_bar()                      # revives the kept query…
    assert win.find_bar._case_box.isChecked()    # …under the kept option
    assert _hits(win) == 0


def test_text_drawn_twice_in_one_place_is_one_hit(qapp, drawn_twice_pdf, tmp_path):
    qapp.settings = Settings(tmp_path / "vs3.json")
    w = qapp.open_document(drawn_twice_pdf)
    assert w.view.search.search("fast car") == 2
    w.close()


def test_an_empty_box_with_both_options_ticked_shows_no_count(phrase_win):
    """#537, the steps of the owner's TC-049 note N3. With Whole words ticked, an empty box made
    the search fail, and the bar kept the last count and its highlights."""
    bar = phrase_win.find_bar
    bar.show_bar()
    bar._word_box.setChecked(True)
    bar._case_box.setChecked(True)
    assert bar._label.text() == ""
    bar._edit.setText("electric")
    assert bar._label.text() == "1 of 2"
    assert phrase_win.view.search._items
    bar._edit.setText("")
    assert bar._label.text() == ""
    assert phrase_win.view.search.position() == (-1, 0)
    assert phrase_win.view.search._items == []     # the old highlights go too


def test_find_and_redact_dialog_is_unaffected(win, monkeypatch):
    """M64's dialog drives the same controller with its own checkboxes — the bar's toggles must
    not leak into it. (The dialog constructs its own state; this pins the seam stays separate.)"""
    from ui.redact_matches_dialog import RedactMatchesDialog

    win.find_bar.show_bar()
    win.find_bar._case_box.setChecked(True)      # bar option on…
    dialog = RedactMatchesDialog(win, win.view)
    assert dialog.case_sensitive.isChecked() is False   # …dialog default untouched
    assert dialog.whole_word.isChecked() is False
    dialog.deleteLater()
