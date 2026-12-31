"""Tips with words from a document (M236, #715): how they break into lines. That they leave no letter out is in
``functional_tests/cases/NOTE.md`` and ``LINK.md``."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QLabel

from app import PdfApp
from viewer.tips import as_written


@pytest.fixture(scope="module")
def qapp():
    return PdfApp.instance() or PdfApp([])


def _height(text: str) -> int:
    label = QLabel(as_written(text))   # a tip is a label that Qt lets break, if it reads it as HTML
    label.setWordWrap(True)
    return label.sizeHint().height()


def test_a_short_line_stays_whole_and_a_long_one_is_broken(qapp):
    """Without a break, the end of a long comment is past the edge of the screen."""
    line = _height("<b>")   # Qt may give a line of ordinary text another height
    assert _height("Use <b> here, not <i>.") == line
    assert _height("Use <b> here, not <i>.\nSam agrees.") > line
    assert _height("Use <b> here, not <i>. " * 20) > 3 * line
