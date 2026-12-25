"""Text a page holds and does not show, and why (M200, #526): ``klarpdf/model/hidden_text.py`` and
``klarpdf/model/letters_shown.py``.

The core half. The bridge's tools are checked in ``test_mcp_queries.py`` and
``test_mcp_redaction.py``, and the app's find in ``test_search_hidden.py``.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest

from klarpdf.model.find_text import Search
from klarpdf.model.hidden_text import (
    CLIPPED,
    COVERED,
    NO_INK,
    OUTSIDE,
    Hidden,
    HiddenRun,
    all_text,
    hidden_lines,
)
from klarpdf.model.letters_shown import LettersShown
from klarpdf.model.page_letters import PageLetters
from klarpdf.model.page_text import PageText, shown_area
from tests.conftest import clipped_doc, covered_doc, cropped_doc, grounded_doc, record_drawings

PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


def _reopened(doc: fitz.Document) -> fitz.Document:
    """``doc`` as a file would open, so every box it holds is read back as written."""
    return fitz.open("pdf", doc.tobytes())


def _hidden(page: fitz.Page, terms: list[str], frame=None) -> dict[str, list]:
    return {term: [found.hidden for found in Search(term).on(page, frame)] for term in terms}


def _reasons(page: fitz.Page, terms: list[str], frame=None) -> dict[str, list]:
    return {term: [hidden and hidden.reason for hidden in found]
            for term, found in _hidden(page, terms, frame).items()}


def test_pymupdfs_ordinary_reading_leaves_hidden_text_out():
    """The library fact the module stands on. If a PyMuPDF update reads such text by default, or
    stops returning it with the clip flag off, this says so first."""
    page = cropped_doc()[0]
    assert page.get_text().split() == ["Shown", "alpha"]
    assert all_text(page).split() == [
        "Shown", "alpha", "Left", "bravo", "Below", "charlie", "Beyond", "delta"]
    page = clipped_doc()[0]
    assert page.get_text().split() == ["sh", "equivalents"]
    assert all_text(page).split() == ["Cash", "equivalents"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_match_outside_the_part_shown_says_so(rotation):
    """At every rotation, and on a part shown that does not start at the page's corner. Text
    beyond the whole page (its media box) is outside too."""
    page = cropped_doc(rotation=rotation)[0]
    assert _reasons(page, ["alpha", "bravo", "charlie", "delta"]) == {
        "alpha": [None], "bravo": [OUTSIDE], "charlie": [OUTSIDE], "delta": [OUTSIDE]}


def test_boxes_are_where_the_ordinary_reading_puts_them():
    """A box for hidden text is in the coordinates of the part shown, so it is negative to the left
    of it. A shown match's box does not move."""
    page = cropped_doc()[0]
    ((shown,), (left,)) = (Search(term).on(page)[0].boxes for term in ("alpha", "bravo"))
    (ordinary,) = page.search_for("alpha")
    assert shown == pytest.approx(tuple(ordinary))
    assert left[0] < 0 and left[1] < 0
    assert shown_area(page) == (0, 0, 300, 400)


def test_a_word_across_the_edge_is_shown_up_to_its_last_character_inside():
    """MuPDF keeps a character whose ink reaches inside the part shown. So "ABC" is shown, with "C"
    across the edge, and "CDE" is not."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((270, 100), "ABCDEFGHIJ", fontsize=20, fontname="cour")   # 12 pt a letter
    page.set_cropbox(fitz.Rect(0, 0, 300, 400))
    page = _reopened(doc)[0]
    assert page.get_text().split() == ["ABC"]
    assert _reasons(page, ["ABC", "CDE"]) == {"ABC": [None], "CDE": [OUTSIDE]}
    assert hidden_lines(page, page.get_text()) == [HiddenRun("DEFGHIJ", OUTSIDE, "ABCDEFGHIJ")]


def test_a_crop_not_yet_saved_is_a_smaller_part_shown():
    """The app's crop (M48) shows less than the file does until it is saved."""
    page = cropped_doc("[0 0 612 792]")[0]
    assert _reasons(page, ["alpha", "bravo"]) == {"alpha": [None], "bravo": [None]}
    assert _reasons(page, ["alpha", "bravo"], frame=(100, 150, 400, 550)) == {
        "alpha": [None], "bravo": [OUTSIDE]}


def test_hidden_lines_keep_hidden_text_apart_in_reading_order():
    page = cropped_doc()[0]
    assert hidden_lines(page, page.get_text()) == [
        HiddenRun("Left bravo", OUTSIDE, "Left bravo"),
        HiddenRun("Below charlie", OUTSIDE, "Below charlie"),
        HiddenRun("Beyond delta", OUTSIDE, "Beyond delta"),
    ]
    page = clipped_doc()[0]
    assert hidden_lines(page, page.get_text()) == [HiddenRun("Ca", CLIPPED, "Cash equivalents")]
    page = fitz.open(PDFS / "downwards.pdf")[0]   # MuPDF gives letters written from top to bottom another place (#642)
    page.insert_text((700, 300), "Outside")
    assert hidden_lines(page, page.get_text()) == [HiddenRun("Outside", OUTSIDE, "Outside")]


def test_a_page_that_hides_nothing_has_no_hidden_lines():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Nothing hidden here", fontsize=11)
    page = _reopened(doc)[0]
    assert hidden_lines(page, page.get_text()) == []


def test_the_ordinary_page_text_reads_only_what_the_page_shows():
    """A mark's text and a link's text are what the reader sees. Only search and redaction pass
    ``hidden``."""
    page = clipped_doc()[0]
    assert PageText(page).text_under((0, 0, 300, 200)) == "sh equivalents"
    assert PageText(page, hidden=True).text_under((0, 0, 300, 200)) == "Cash equivalents"


def test_a_match_partly_shown_says_so():
    """TC-048 N1. "Straddleword" crossed the edge of the part shown, and the page showed "Straddle",
    but the match was reported as wholly hidden. A match is partly shown when the ordinary reading
    has any of its characters."""
    assert _hidden(clipped_doc()[0], ["Cash"]) == {"Cash": [Hidden(CLIPPED, partly=True)]}   # "sh" shows
    assert _hidden(cropped_doc()[0], ["bravo"]) == {"bravo": [Hidden(OUTSIDE, partly=False)]}
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((270, 100), "ABCDEFGHIJ", fontsize=20, fontname="cour")   # 12 pt a letter
    page.set_cropbox(fitz.Rect(0, 0, 300, 400))
    page = _reopened(doc)[0]
    assert _hidden(page, ["CDE", "FGH"]) == {
        "CDE": [Hidden(OUTSIDE, partly=True)],    # "C", across the edge, shows
        "FGH": [Hidden(OUTSIDE, partly=False)],
    }


def test_a_match_partly_inside_a_crop_not_yet_saved_says_so():
    page = cropped_doc("[0 0 612 792]")[0]   # "Shown alpha" at x 150; "Shown" ends near x 184
    assert _hidden(page, ["Shown", "alpha"], frame=(100, 150, 170, 550)) == {
        "Shown": [Hidden(OUTSIDE, partly=True)], "alpha": [Hidden(OUTSIDE, partly=False)]}


def test_a_wholly_white_match_is_wholly_hidden():
    doc = fitz.open()
    doc.new_page().insert_text((72, 140), "Pale words", fontsize=11, color=(1, 1, 1))
    assert _hidden(_reopened(doc)[0], ["Pale"]) == {"Pale": [Hidden(NO_INK, partly=False)]}


# ---- text drawn so that nothing shows, letter by letter (M201) ----------------------------------

_COVERED = ["Shown", "Whitecovered", "Greycovered", "Imagecovered", "Halfwhite",
            "Visibleword Whiteword", "Onbanner", "Onground", "Onblack"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_text_under_a_box_or_a_picture_is_not_shown(rotation):
    """#533: black text under a white box, a grey box or a picture was called shown, because only
    pale text was ever drawn. A box over half a word leaves the other half showing.

    At every rotation (#547): the text's boxes are measured on the unturned page and the drawing
    is of the page as displayed, so on a turned page the check looked at another part of it, and
    called "Onbanner", white on a black box, not shown.

    Dark text on a dark ground is found as white text on the white page is (the owner,
    2026-12-06): "Onblack" is black on a black box drawn before it. "Onground", black on a white box
    drawn before it, shows."""
    assert _hidden(covered_doc(rotation)[0], _COVERED) == {
        "Shown": [None],
        "Whitecovered": [Hidden(COVERED, partly=False)],
        "Greycovered": [Hidden(COVERED, partly=False)],
        "Imagecovered": [Hidden(COVERED, partly=False)],
        "Halfwhite": [Hidden(COVERED, partly=True)],   # "Half" shows
        "Visibleword Whiteword": [Hidden(NO_INK, partly=True)],
        "Onbanner": [None],
        "Onground": [None],
        "Onblack": [Hidden(NO_INK, partly=False)],
    }


def test_a_word_part_black_and_part_white_is_partly_shown():
    """#536: a word drawn in two colours drew as more than one colour, so it was called shown."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Black", fontsize=12)
    page.insert_text((72 + fitz.get_text_length("Black", fontsize=12), 100), "white", fontsize=12,
                     color=(1, 1, 1))
    page = _reopened(doc)[0]
    assert _hidden(page, ["Blackwhite"]) == {"Blackwhite": [Hidden(NO_INK, partly=True)]}


def test_a_word_is_covered_only_when_it_would_show_without_what_is_over_it():
    """A photograph is not one flat colour, so over a word it reads as ink. The page without its text looks the
    same there, so the word is covered. Text that is not painted, as a scan's text layer is, is not: the reader
    sees the same words in the picture (scope table, `ocr-text`). White words on the page, or on a white box, would
    not show without the box over them. On a black box they would."""
    black, white, grey = (0, 0, 0), (1, 1, 1), (0.5, 0.5, 0.5)
    photograph = fitz.Pixmap(fitz.csGRAY, 64, 8, bytes(x * 97 % 256 for x in range(512)), False)
    doc = fitz.open()
    page = doc.new_page()
    for y, word, color, ground in ((100, "Painted", black, None), (150, "Scanned", None, None),
                                   (200, "Pale", white, None), (250, "Onwhite", white, white),
                                   (300, "Onblack", white, black)):
        area = fitz.Rect(60, y - 20, 200, y + 10)
        if ground:
            page.draw_rect(area, color=None, fill=ground)
        page.insert_text((72, y), word, fontsize=12, color=color, render_mode=0 if color else 3)
        if y > 150:
            page.draw_rect(area, color=None, fill=grey)
        else:
            page.insert_image(area, pixmap=photograph, keep_proportion=False)
        if word == "Onblack":   # the same, with older text under it and newer text over it (#621)
            page.insert_text((72, y + 50), "Older", fontsize=12)
            for box, ink, text in ((black, white, "Mid"), (grey, black, "Newest")):
                page.draw_rect(area + (0, 50, 0, 50), color=None, fill=box)
                page.insert_text((72, y + 50), text, fontsize=12, color=ink)
    assert _reasons(_reopened(doc)[0], ["Painted", "Scanned", "Pale", "Onwhite", "Onblack", "Mid", "Newest"]) == {
        "Painted": [COVERED], "Scanned": [None], "Pale": [NO_INK], "Onwhite": [NO_INK], "Onblack": [COVERED],
        "Mid": [COVERED], "Newest": [None]}


def test_a_word_under_the_letters_of_a_watermark_is_covered():
    """M213.3: "Small" lies wholly under the upright of a large red "I", and the core called it white on white or
    too small. "Same" is red on the upright, so it would not show whatever was drawn after it."""
    red = (0.8, 0.1, 0.1)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((101, 200), "Small", fontsize=5)
    page.insert_text((60, 300), "I", fontsize=400, fontname="hebo", color=red)
    page.insert_text((101, 250), "Same", fontsize=5, color=red)
    assert _reasons(_reopened(doc)[0], ["Small", "Same"]) == {"Small": [COVERED], "Same": [NO_INK]}


def test_plain_text_on_the_page_is_not_drawn(monkeypatch):
    """Drawing every letter of every match made `search` two to two and a half times slower on
    large files. Dark text on the bare page, with nothing drawn under or over it, shows, so its page
    is never drawn."""
    drawn = []
    monkeypatch.setattr(fitz.Page, "get_displaylist", lambda self, *a, **k: drawn.append(self) or None)
    page = covered_doc()[0]
    assert _hidden(page, ["Shown"]) == {"Shown": [None]}
    assert drawn == []


def test_a_word_almost_wholly_above_the_page_is_outside_it():
    """At the top of page 86 of the SpaceX prospectus, "the" has 0.06 pt of ink inside the page, on
    a white box the size of the page. The ordinary reading keeps it, and its drawing shows nothing
    but slivers. The reason is the edge, not its ink."""
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((72, 0.06), "the", fontsize=12)
    page = _reopened(doc)[0]
    assert page.get_text().split() == ["the"]
    assert _hidden(page, ["the"]) == {"the": [Hidden(OUTSIDE, partly=True)]}


def test_a_letter_with_no_width_is_neither_shown_nor_hidden():
    """A box with no width holds no pixels. On a page of the test corpus, an "f" like that made a
    match that showed nothing look partly shown."""
    page = covered_doc()[0]
    letters = PageLetters(page)
    start = "".join(letters.chars).index("Whitecovered")
    x0, y0, _x1, y1 = letters.boxes[start]
    letters.boxes[start] = (x0, y0, x0, y1)
    match = range(start, start + len("Whitecovered"))
    assert LettersShown(letters).hidden(match) == Hidden(COVERED, partly=False)


def test_a_page_with_a_ground_under_its_text_is_drawn_once_at_its_own_size(monkeypatch):
    """#558: some files draw a white box the size of the page under its text. Every match on such
    a page could vanish against it, so each was drawn at 288 dpi: 15,474 drawings for "c" on a
    128-page annual report. Now the page is drawn once at its own size, and a letter whose pixels
    vary there shows with no other drawing. The white "c" does not vary there, so it alone is drawn
    at 288 dpi, and it does not show (M205.2)."""
    zooms = record_drawings(monkeypatch)
    found = _hidden(grounded_doc()[0], ["c"])["c"]
    assert found == [None] * 15 + [Hidden(NO_INK, partly=False)]
    assert zooms == [1.0, 4.0]


def test_a_page_too_large_to_draw_whole_is_judged_at_288_dpi_alone(monkeypatch):
    """TC-055 P1: drawn whole at its own size, a page 200 inches square took 1.2 GB and 1.0 s for
    two matches. A page larger than 2048 by 2048 points is judged at 288 dpi alone, one drawing
    for each match, as before M205.2. The answers are the same."""
    zooms = record_drawings(monkeypatch)
    found = _hidden(grounded_doc(3000, 3000)[0], ["c"])["c"]
    assert found == [None] * 15 + [Hidden(NO_INK, partly=False)]
    assert zooms == [4.0] * 16


def test_a_letter_flat_at_the_pages_own_size_is_drawn_at_288_dpi(monkeypatch):
    """The drawing at the page's own size can only say that a letter shows (M205.2). On a statement in
    the test corpus, an "e" of 5 pt text covered three pixels at 72 dpi, all one grey, and a page that
    showed it was said to hide it. Its font's letter boxes hug the ink, as the ink box stands in for
    here. At 288 dpi the letter's own pixels show its ink and ground."""
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((72.125, 100), "e", fontsize=5)
    page = _reopened(doc)[0]
    letters = PageLetters(page)
    (letters.boxes[0],) = PageLetters(page).inks
    zooms = record_drawings(monkeypatch)
    assert LettersShown(letters).hidden([0]) is None
    assert zooms == [1.0, 4.0]


def test_a_letter_over_the_edge_is_judged_on_the_page_only():
    """The drawing at the page's own size holds only the page. A letter that reaches past its
    edge is judged on its pixels on the page. Read without that limit, the rows above the top came
    from the bottom of the page, where black text made the white word look shown (M205.2)."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    page.insert_text((72, 6), "Topwhite", fontsize=12, color=(1, 1, 1))
    page.insert_text((72, 795), "Bottomblack line of black text", fontsize=12)
    assert _hidden(_reopened(doc)[0], ["Topwhite"]) == {"Topwhite": [Hidden(OUTSIDE, partly=False)]}


def _below_the_edge() -> fitz.Document:
    """A line just below a part shown 400 pt tall. Its letters' boxes reach 1.8 pt inside; their ink
    starts 2 pt below the edge, so MuPDF leaves the line out (TC-049 N2)."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 380), "Above edge", fontsize=11)
    page.insert_text((72, 410), "wrapend here", fontsize=11)
    page.set_cropbox(fitz.Rect(0, 0, 300, 400))
    return _reopened(doc)


def test_text_whose_ink_is_wholly_outside_is_outside_though_its_boxes_reach_in():
    """TC-049 N2: judged by its letters' boxes, which reach inside, the line was called cut off."""
    page = _below_the_edge()[0]
    assert page.get_text().split() == ["Above", "edge"]
    (top,) = {round(w[1], 1) for w in page.get_text("words", clip=fitz.INFINITE_RECT(),
                                                     flags=fitz.TEXTFLAGS_WORDS & ~fitz.TEXT_MEDIABOX_CLIP)
              if w[4] == "wrapend"}
    assert top < 400   # the fixture is the shape it claims: the box reaches inside
    assert _reasons(page, ["wrapend"]) == {"wrapend": [OUTSIDE]}
    assert hidden_lines(page, page.get_text()) == [HiddenRun("wrapend here", OUTSIDE, "wrapend here")]
