"""What the Redact tools do with a drag or a selection that marks nothing (PLAN.md, M21). Offscreen GUI.

That they mark, and what a save then does, is in ``functional_tests/cases/REDACT.md``.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF

from app import PdfApp
from store.settings import Settings
from viewer.tools import ArmedTool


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
    w.undo_stack.setClean()  # avoid the dirty-close prompt blocking teardown
    w.close()


_BOX = (72, 66, 160, 86)  # a region over page-0 text, in unrotated page points


def test_redact_begin_off_page_returns_false(win):
    win.view.arm(ArmedTool.REDACT_REGION)
    assert win.view.annotations.begin_redaction(QPointF(5, 2)) is False  # the top gap


def test_tiny_drag_adds_nothing(win):
    win.view.arm(ArmedTool.REDACT_REGION)
    pt = win.view.scene_rect_for_box(0, _BOX).topLeft()
    ov = win.view.annotations
    ov.begin_redaction(pt)
    ov.update_redaction(pt)        # never moved → sub-threshold
    ov.finish_redaction()
    assert win.vdoc.page_annotations(0) == ()


# ---- text-flow redaction (select then Redact Selection) -------------------------


def _first_word(win):
    ref = win.vdoc.ordered[0]
    page = win.vdoc.sources[ref.source_id][ref.source_page_index]
    return page.get_text("words")[0]


def test_redact_selection_takes_the_selection_once(win):
    win.view.selection.select_word_at(win.view.scene_rect_for_box(0, _first_word(win)[:4]).center())
    win._redact_selection()
    assert win.view.selection.selected_words() == []   # so the mark shows, not the blue over it
    win._redact_selection()                             # nothing is selected now
    assert len(win.vdoc.page_annotations(0)) == 1
