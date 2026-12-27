"""A page's text in the order it is read, with replacement text in place of what the page draws (M213.5, #579, #611).

The functional cases TEXT-01 to TEXT-05 and FIND-39 check what a reader gets from a whole page. These check the rules
that page does not reach.
"""

from __future__ import annotations

import pytest

from klarpdf.model.page_parts import Part
from klarpdf.model.page_reading import as_text, page_text, page_words
from tests.conftest import drawn_doc, spoken_doc


def _drawing(says: str, x: float) -> str:
    """A square of 6 pt on the line at 700, with replacement text."""
    return f"/Span << /ActualText ({says}) >> BDC {x} 700 6 6 re f EMC "


def _text(shown: str, x: float) -> str:
    return f"BT /F1 12 Tf {x} 700 Td {shown} Tj ET "


def test_a_page_without_replacement_text_has_mupdfs_words():
    """A thin space does not end a word, and a no-break one does. MuPDF gives a character that does not show as a word
    too, and that is left out."""
    page = drawn_doc(_text("(20Qmin on 3ZMay, Y and) Tj 0 -14 Td (after)", 72),
                     {"Q": "\u2009", "Z": "\xa0", "Y": "\u200b"})[0]
    mupdf = [word for word in page.get_text("words") if word[4] != "\u200b"]
    assert [word[4] for word in mupdf] == ["20\u2009min", "on", "3", "May,", "and", "after"]
    assert [word[:3] for word in page_words(page)] == [
        (word[4], word[6], ((word[6], pytest.approx(word[:4])),)) for word in mupdf]


@pytest.mark.parametrize(("sizes_apart", "turn", "reads"), [
    (0.7, "", "Once"),
    (0.9, "", "O\nnce"),
    (0.7, "0 1 -1 0 800 0 cm ", "Once"),
])
def test_a_drawing_is_on_the_line_a_letter_in_its_place_would_be_on(sizes_apart, turn, reads):
    """MuPDF starts a new line for a letter 0.8 font sizes away, and a drawing follows that. On one line, the two are
    one word however far apart, because the file has no space between them (ISO 32000-1, 14.8.2.5). The last page is
    drawn upwards."""
    gap = sizes_apart * 12
    drawing = drawn_doc(turn + _drawing("O", 100 - gap - 6) + _text("(nce)", 100))[0]
    letter = drawn_doc(turn + _text("(I)", 100 - gap - 3.336) + _text("(nce)", 100))[0]
    assert page_text(drawing) == reads
    assert len(letter.get_text("text").splitlines()) == len(reads.splitlines())


def test_drawings_inside_a_word_join_its_two_ends():
    """The ends are too far apart for MuPDF to read them as one line."""
    page = drawn_doc(_text("(J)", 100) + _drawing("o", 107) + _drawing("h", 114) + _text("(n paid)", 121))[0]
    assert page.get_text("text") == "J\nn paid\n"
    assert page_text(page) == "John paid"


def test_the_outer_of_two_replacement_texts_is_read():
    """It takes the place of all that its tag holds (ISO 32000-1, 14.9.4), so the inner one is not copied as well. The
    space before "today" is in the tag that says "Monday", so it goes too."""
    doc = spoken_doc()
    (whole,) = [xref for xref in range(1, doc.xref_length()) if doc.xref_get_key(xref, "E")[1] == "Doctor Smith"]
    doc.xref_set_key(whole, "ActualText", "(Our doctor)")
    doc.xref_set_key(int(doc.xref_get_key(whole, "K")[1].strip("[").split()[0]), "ActualText", "(Dear)")
    assert page_text(doc[0]).splitlines()[0] == "Our doctorMonday"


def test_a_letter_drawn_where_a_replaced_space_is_stays():
    """In four of the documents tried for M213.5, the dots to a page number begin so: a space of no width that reads
    as a dot, and the next dot on the same point."""
    page = drawn_doc(_text("(Fees) Tj -3.336 Tw /Span << /ActualText (.) >> BDC ( ) Tj EMC (..7)", 72))[0]
    assert page_text(page) == "Fees...7"


def test_only_what_the_page_itself_says_is_read():
    """The page has a character that cannot be printed, beside a bullet, and a stamp drawn as a shape that reads as
    "Seal". Copying gives neither (#626). And the one line of a page and the one line of the next are two lines."""
    page = drawn_doc(_text(r"(*\007Pay)", 72), {"*": "\u2022"})[0]
    stamp = page.add_stamp_annot((300, 300, 400, 340))
    look = int(page.parent.xref_get_key(stamp.xref, "AP/N")[1].split()[0])
    page.parent.update_stream(look, b"/Span << /ActualText (Seal) >> BDC 0 0 9 9 re f EMC")
    assert page_text(page) == "\u2022 Pay"
    words = page_words(page)
    assert as_text([(0, words[0]), (1, words[0])]) == "\u2022\n\u2022"


def test_a_drawing_that_an_unsaved_crop_cuts_off_is_not_read():
    """PAGES-20 checks the letters."""
    page = drawn_doc(_drawing("Our", 72) + _text("(ferry)", 80))[0]
    assert page_text(page) == "Ourferry"
    assert page_text(page, Part("page", page, frame=(79, 0, *page.rect.br))) == "ferry"
