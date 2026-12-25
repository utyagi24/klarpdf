"""Lines that a file draws in pieces (M224.4, #629): ``klarpdf/model/line_in_pieces.py``.

FIND-46 and TEXT-06 show what the reader gets. These are the details those cases do not reach.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.page_letters import PageLetters


def drawn(line, pieces, *, turn=0):
    """A page with ``pieces`` of ``line`` in Helvetica, one after another, each where it stands in the line. A piece is
    its place in the line and its text, and can have a font of its own. ``turn`` 90 is up the page."""
    page = fitz.open().new_page()
    for start, piece, *font in pieces:
        along = fitz.get_text_length(line[:start], fontsize=12)
        at = (300, 500 - along) if turn else (72 + along, 100)
        page.insert_text(at, piece, fontname=font[0] if font else "helv", fontsize=12, rotate=turn)
    return page


@pytest.mark.parametrize(("line", "pieces", "turn"), [
    # It goes back by two narrow letters, so MuPDF keeps all on one line: "wi ll".
    ("will", [(0, "wi"), (3, "l"), (2, "l")], 0),
    # MuPDF adds a space where the two letters go. Its middle is where one of them ends and the other starts.
    ("filled", [(0, "fi"), (4, "ed"), (2, "ll")], 0),
    # The file has a space where the letter goes.
    ("How", [(0, "H "), (2, "w"), (1, "o")], 0),
    # The two pieces both have the space between the words.
    ("ten days", [(3, " days"), (0, "ten ")], 0),
    # It goes back for a space alone. MuPDF starts a new line at it, with the next word, and no word goes back.
    ("l I I", [(0, "l"), (2, "I "), (1, " "), (4, "I")], 0),
    # A piece with a wide gap of spaces in it is one piece.
    ("Paid             Yes now", [(21, "now"), (0, "Paid             Yes ")], 0),
    # Up the page, with no word taller than wide, and then with the second piece in another font.
    ("too", [(1, "oo"), (0, "t")], 90),
    ("policy number", [(6, " number"), (0, "policy", "heit")], 90),
], ids=["a little back", "two letters", "a space under a letter", "two spaces", "a space alone", "a wide gap", "up",
        "up, in two fonts"])
def test_a_line_in_pieces_reads_as_one_drawn_in_order(line, pieces, turn):
    """``text`` first asks whether the page may have such a line, and the search asks ``text``."""
    letters = PageLetters(drawn(line, pieces, turn=turn))
    assert [text for text in letters.text().split("\n") if text.strip()] == [line]


def test_a_word_down_the_page_after_a_line_stays_apart():
    """The line ends 100 points from the left, and the word starts 100 points from the top."""
    page = drawn("Total", [(0, "Total")])
    page.insert_text((110, 100), "aside", fontsize=12, rotate=270)
    assert PageLetters(page).text().split() == ["Total", "aside"]


def test_each_letter_of_a_line_in_pieces_has_its_own_ink():
    """The ink comes from a reading of its own, in the order the file draws the letters. A word printed twice is on the
    page too, and its ink is that of both prints."""
    page = drawn("Will it", [(0, "W"), (3, "l it"), (1, "il")])
    for x in (72, 73):
        page.insert_text((x, 140), "twice", fontsize=12)
    page.insert_text((72, 180), "more", fontsize=12)
    letters = PageLetters(page)
    assert "".join(letters.chars) == "Will ittwicemore"
    for ch, (left, _t, right, _b), (ink_left, _it, ink_right, _ib) in zip(letters.chars, letters.boxes, letters.inks,
                                                                          strict=True):
        assert ch == " " or left - 1 < ink_left < ink_right < right + 1
