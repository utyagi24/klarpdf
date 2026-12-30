"""How a row of a search looks (M216.10). That each label has a tag is in FIND-22 and REDACT-31."""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QPalette
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from app import PdfApp
from viewer.match_rows import SAID, TAGS, MatchRows, Said


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.mark.parametrize("dark", [False, True])
def test_only_the_words_of_the_file_have_the_full_colour(dark):
    """The page and the advice are paler than in a row that is chosen, where pale letters are hard to read. The tags
    suit the theme, and the advice is beside them on the second line."""
    rows = QListWidget()
    paper, ink = QColor("#1e1e1e" if dark else "#ffffff"), QColor("#ffffff" if dark else "#000000")
    colours = rows.palette()
    for role, colour in ((QPalette.ColorRole.Base, paper), (QPalette.ColorRole.Highlight, paper),
                         (QPalette.ColorRole.Text, ink), (QPalette.ColorRole.HighlightedText, ink)):
        colours.setColor(role, colour)   # a chosen row has the same colours, so only what the row does differs
    rows.setPalette(colours)
    # Its own letters: GitHub's Windows computer has none, and draws boxes in their place.
    helvetica = QFontDatabase.addApplicationFontFromData(fitz.Font("helv").buffer)
    rows.setFont(QFont(QFontDatabase.applicationFontFamilies(helvetica), 9))
    rows.setItemDelegate(MatchRows(rows, second_line=True))
    item = QListWidgetItem(rows)
    item.setData(SAID, Said("HHH", "HHHHHH", ("Stamp", "Comment"), "HHH"))
    letters = QFontMetrics(rows.font())
    item.setSizeHint(QSize(400, 2 * letters.lineSpacing() + 6))
    rows.resize(500, 100)

    def strongest_letters(left, right, *, line):
        """How far the letters in a part of the row are from the colour of the paper, at most."""
        ends = (0, high // 2 - 1) if line == 1 else (high // 2 + 3, high)
        return max(abs(looks.pixelColor(x, y).lightness() - paper.lightness())
                   for x in range(left, right) for y in range(*ends))

    found = []
    for chosen in (False, True):
        item.setSelected(chosen)
        looks = rows.viewport().grab(rows.visualItemRect(item)).toImage()
        high, words = looks.height(), letters.horizontalAdvance("HHH  ")
        tag = [x for x in range(looks.width()) if looks.pixelColor(x, high // 2 + 4) == TAGS[dark][0]]
        assert tag, "the tag has the colour for this theme"
        found.append((strongest_letters(words + 4, words + 40, line=1), strongest_letters(0, words - 4, line=1),
                      strongest_letters(tag[-1] + 5, tag[-1] + 40, line=2)))
    plain, chosen_row = found
    assert plain[0] == chosen_row[0] and min(chosen_row) > 100
    assert all(pale < 0.8 * full for pale, full in zip(plain[1:], chosen_row[1:], strict=True)), found
