"""The app's find reads a match by its own letters, not by everything its box covers (M208, #573).
Offscreen GUI.

The bridge's and the core's side, and the shapes of the pages, are in ``test_mcp_angled_text.py``.
"""

from __future__ import annotations

import pytest

from app import PdfApp
from main_window import MainWindow
from store.settings import Settings
from tests.conftest import angled_doc


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    path = str(tmp_path / "angled.pdf")
    angled_doc().save(path)
    w = MainWindow(qapp, path, qapp.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def _hits(win, query: str, *, case: bool = False, whole: bool = False) -> list[tuple[int, str]]:
    """Each hit's page, counted from 0, and the text the results list shows for it."""
    win.view.search.search(query, case, whole)
    return [(page, snippet) for page, _boxes, snippet in win.view.search.hits()]


def test_whole_words_finds_every_line_under_an_angled_word(win):
    """#573: the find bar found one "John Smith" of three on page 1, and none on page 4."""
    assert [page for page, _snippet in _hits(win, "John Smith", whole=True)] == [0, 0, 0, 3]


def test_the_match_for_an_angled_word_shows_the_word(win):
    """#573: Find and Redact listed the match for "SAMPLE" as "John Smith, account 4417-9902-5531",
    and Match case lost it."""
    assert _hits(win, "SAMPLE", case=True) == [(0, "SAMPLE"), (3, "SAMPLE TEXT")]
    assert _hits(win, "SAMPLE", whole=True) == [(0, "SAMPLE"), (3, "SAMPLE TEXT")]


def test_lines_under_an_upright_watermark_stay_findable(win):
    assert _hits(win, "quick brown fox", whole=True) == [(1, "the quick brown fox jumps")] * 4
