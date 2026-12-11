"""Text a page holds and does not show, and why (M200, #526; M207, #564):
``klarpdf/model/hidden_text.py``.

The core half. The bridge's tools are checked in ``test_mcp_queries.py`` and
``test_mcp_redaction.py``, and the app's find in ``test_search_hidden.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model import page_text
from klarpdf.model.hidden_text import (
    CLIPPED,
    LAYER_OFF,
    NO_INK,
    OUTSIDE,
    Hidden,
    HiddenRun,
    PageMatches,
    all_text,
    hidden_lines,
    search_terms,
    shown_area,
)
from klarpdf.model.page_text import PageText, read_layers_off, read_page, read_shown_layers
from tests.conftest import (
    clipped_doc,
    covered_doc,
    cropped_doc,
    grounded_doc,
    layered_doc,
    record_drawings,
    touching_layers_doc,
)


def _reopened(doc: fitz.Document) -> fitz.Document:
    """``doc`` as a file would open, so every box it holds is read back as written."""
    return fitz.open("pdf", doc.tobytes())


def _hidden(page: fitz.Page, terms: list[str], frame=None) -> dict[str, list]:
    """Each term's matches, grouped into occurrences as ``search`` groups them, and why each is
    hidden."""
    matches = PageMatches(page, terms)
    found: dict[str, list] = {term: [] for term in terms}
    for boxes, term, text in matches.occurrences():
        found[term].append(matches.hidden(boxes, text, frame))
    return found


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
    ((_t, (shown,)), (_u, (left,))) = PageMatches(page, ["alpha", "bravo"]).found
    (ordinary,) = page.search_for("alpha")
    assert shown == pytest.approx(tuple(ordinary))
    assert left[0] < 0 and left[1] < 0
    assert shown_area(page) == (0, 0, 300, 400)


def test_a_match_the_page_cuts_off_says_so():
    page = clipped_doc()[0]
    assert _reasons(page, ["Cash", "equivalents"]) == {"Cash": [CLIPPED], "equivalents": [None]}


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


def test_white_on_white_says_so():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Plain words", fontsize=11)
    page.insert_text((72, 140), "Pale words", fontsize=11, color=(1, 1, 1))
    page = _reopened(doc)[0]
    assert _reasons(page, ["Plain", "Pale"]) == {"Plain": [None], "Pale": [NO_INK]}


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


def test_a_page_that_hides_nothing_has_no_hidden_lines():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Nothing hidden here", fontsize=11)
    page = _reopened(doc)[0]
    assert hidden_lines(page, page.get_text()) == []


# ---- text in a layer that is switched off (M207, #564) ------------------------------------------


def test_pymupdfs_readings_leave_out_text_in_a_layer_that_is_off():
    """The library fact M207 stands on. The ordinary reading leaves "Offword" out, and so does the
    reading with the clip off, which was M200's full reading. If a PyMuPDF update reads it, this
    says so first."""
    page = layered_doc()[0]
    assert "Offword" not in page.get_text()
    assert "Offword" not in page.get_text(textpage=read_shown_layers(page, fitz.TEXTFLAGS_TEXT))
    assert all_text(page).split() == [
        "Shown", "words", "Offword", "Onword", "Covered", "Partlyhidden", "Offbeyond"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_match_in_a_layer_that_is_off_says_so(rotation):
    """Text under a box in a layer that is off shows. Text in a layer that is off and outside the
    part shown is called outside: turning the layer on would not show it. A word in a layer that
    is off is matched on its own, not joined to the shown word it touches (TC-057 P1)."""
    page = layered_doc(rotation)[0]
    terms = ["Shown", "Offword", "Onword", "Covered", "Partly", "hidden", "Partlyhidden", "Offbeyond"]
    assert _hidden(page, terms) == {
        "Shown": [None],
        "Offword": [Hidden(LAYER_OFF, partly=False)],
        "Onword": [None],
        "Covered": [None],
        "Partly": [None],
        "hidden": [Hidden(LAYER_OFF, partly=False)],
        "Partlyhidden": [],
        "Offbeyond": [Hidden(OUTSIDE, partly=False)],
    }
    assert page.rotation == rotation   # turned back after each reading


def test_hidden_lines_say_which_text_is_in_a_layer_that_is_off():
    page = layered_doc()[0]
    assert hidden_lines(page, page.get_text()) == [
        HiddenRun("Offword", LAYER_OFF, "Offword"),
        HiddenRun("hidden", LAYER_OFF, "hidden"),
        HiddenRun("Offbeyond", OUTSIDE, "Offbeyond"),
    ]


def test_the_text_in_a_layer_that_is_off_is_read_on_its_own():
    """TC-057 P1: MuPDF joins text in a layer that is off into the lines of the text near it.
    "Acct" and "Number" read as one word. So it is read apart: only its own words. Each run of
    shown text taken out leaves one space, so "pre" and "up", either side of "paid", stay two
    words."""
    page = touching_layers_doc()[0]
    joined = page.get_text(textpage=read_page(page, fitz.TEXTFLAGS_TEXT))
    assert "AcctNumber" in joined and "prepaidup" in joined   # the shape the fixture claims
    off = read_layers_off(page, fitz.TEXTFLAGS_TEXT)
    assert off is not None
    assert page.get_text(textpage=off).split() == [
        "Number", "pre", "up", "Twice", "zzz", "intruding", "zzz", "Nom", "du", "titulaire", "DRAFT"]
    assert read_layers_off(layered_doc()[0], fitz.TEXTFLAGS_TEXT) is not None
    assert read_layers_off(cropped_doc()[0], fitz.TEXTFLAGS_TEXT) is None   # no layers


def _search(page: fitz.Page, query: str, *, whole_words: bool = True) -> list[tuple[str, str]]:
    """What ``search`` keeps on ``page``, as ``(reason, snippet)``: the bridge's own steps."""
    matches = PageMatches(page, search_terms(query, whole_words))
    found = []
    for boxes, _term, text in matches.occurrences():
        if whole_words and not all(text.is_whole_word(box) for box in boxes):
            continue
        hidden = matches.hidden(boxes, text)
        found.append((f"{hidden.reason}, partly" if hidden and hidden.partly else
                      hidden.reason if hidden else "shown", text.snippet_for(boxes)))
    return found


def test_text_in_a_layer_that_is_off_leaves_the_shown_text_beside_it_found():
    """TC-057 P1. Read as one text with the text in a layer that is off, "Acct" was part of
    "AcctNumber", the wrapped phrase had a line between its halves, and "DRAFT" made a word whose
    box covered the "John Smith" lines below it. Whole-word and phrase searches found none of
    them, and Find and Redact saved a file with the account number still on the page."""
    page = touching_layers_doc()[0]
    line = "John Smith, account 4417-9902-5531"
    assert _search(page, "Acct") == [("shown", "Acct")]
    assert _search(page, "paid") == [("shown", "paid")]
    assert _search(page, "alpha beta") == [("shown", "agree to the alpha beta schedule")]
    assert _search(page, "John Smith") == [("shown", line)] * 3
    assert _search(page, "4417-9902-5531") == [("shown", line)] * 3
    assert _search(page, "preup") == []


def test_a_word_shown_and_in_a_layer_that_is_off_at_the_same_place_is_shown():
    """Both copies are found, the shown one first, so a caller that keeps one match for each place
    keeps the shown one. A redaction box over it removes both."""
    page = touching_layers_doc()[0]
    found = _search(page, "Twice")
    assert found == [("shown", "Twice"), (LAYER_OFF, "Twice")]


def test_a_word_in_a_layer_that_is_off_is_quoted_and_not_called_partly_shown():
    """TC-057 P2. A word in a layer that is off, on top of shown text, was called partly shown and
    quoted with the shown line under it. None of it shows."""
    page = touching_layers_doc()[0]
    assert _search(page, "titulaire") == [(LAYER_OFF, "Nom du titulaire")]
    assert _search(page, "Account holder name") == [("shown", "Account holder name")]
    assert _search(page, "DRAFT") == [(LAYER_OFF, "DRAFT")]
    assert _search(page, "zzz intruding zzz") == [(LAYER_OFF, "zzz intruding zzz")]
    assert _search(page, "Number") == [(LAYER_OFF, "Number")]
    assert _search(page, "pre") == [(LAYER_OFF, "pre up")]   # "paid" between them shows


def _letters_and_boxes(page: fitz.Page, textpage: fitz.TextPage) -> list[tuple]:
    raw = page.get_text("rawdict", textpage=textpage)
    return [(line["dir"], span["font"], span["color"], ch["c"], ch["bbox"], ch["origin"])
            for block in raw["blocks"] if block["type"] == 0 for line in block["lines"]
            for span in line["spans"] for ch in span["chars"]]


def _with_marks(rotation: int) -> fitz.Document:
    """:func:`cropped_doc` with a text box and a form field on it: their text is read too."""
    doc = cropped_doc(rotation=rotation)
    page = doc[0]
    page.add_freetext_annot(fitz.Rect(150, 300, 300, 330), "Boxed words", fontsize=11)
    field = fitz.Widget()
    field.field_name, field.field_type = "name", fitz.PDF_WIDGET_TYPE_TEXT
    field.rect, field.field_value = fitz.Rect(150, 350, 300, 370), "Field words"
    page.add_widget(field)
    return _reopened(doc)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("make", [cropped_doc, covered_doc, _with_marks])
def test_the_full_reading_is_unchanged_where_no_layer_is_off(make, rotation):
    """M207 reads a page's content with every layer on, by its own steps. Where no layer is off, it
    reads every letter at the same place as the reading it replaced, at every rotation, with the
    text of a text box and a form field."""
    page = make(rotation=rotation)[0]
    before = _letters_and_boxes(page, read_shown_layers(page, fitz.TEXTFLAGS_TEXT))
    assert before
    assert _letters_and_boxes(page, read_page(page, fitz.TEXTFLAGS_TEXT)) == before
    assert page.rotation == rotation


def test_a_file_with_no_layers_is_not_read_again_for_them(monkeypatch):
    """Reading the text in a layer that is off costs one more reading, only in a file with layers."""
    def refuse(*_args):
        raise AssertionError("read for layers in a file that has none")

    monkeypatch.setattr(page_text, "_read_every_layer", refuse)
    page = clipped_doc()[0]
    assert _reasons(page, ["Cash"]) == {"Cash": [CLIPPED]}
    assert hidden_lines(page, page.get_text()) == [HiddenRun("Ca", CLIPPED, "Cash equivalents")]


def test_the_ordinary_page_text_reads_only_what_the_page_shows():
    """A mark's text and a link's text are what the reader sees. Only search and redaction pass
    another ``reading``."""
    page = clipped_doc()[0]
    assert PageText(page).text_under((0, 0, 300, 200)) == "sh equivalents"
    assert PageText(page, reading="layers_on").text_under((0, 0, 300, 200)) == "Cash equivalents"
    assert PageText(page, reading="all").text_under((0, 0, 300, 200)) == "Cash equivalents"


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


def _occurrences(page: fitz.Page, terms: list[str]) -> dict[str, list]:
    """Each term's matches, grouped into occurrences as ``search`` groups them."""
    return _hidden(page, terms)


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
    assert _occurrences(covered_doc(rotation)[0], _COVERED) == {
        "Shown": [None],
        "Whitecovered": [Hidden(NO_INK, partly=False)],
        "Greycovered": [Hidden(NO_INK, partly=False)],
        "Imagecovered": [Hidden(NO_INK, partly=False)],
        "Halfwhite": [Hidden(NO_INK, partly=True)],   # "Half" shows
        "Visibleword Whiteword": [Hidden(NO_INK, partly=True)],
        "Onbanner": [None],
        "Onground": [None],
        "Onblack": [Hidden(NO_INK, partly=False)],
    }


def test_a_word_part_black_and_part_white_is_partly_shown():
    """#536 on one box. "Visibleword Whiteword" comes back as two boxes, one a word, and the first
    version called the match wholly hidden because one box was. A word drawn in two colours is one
    box, and the box as a whole drew as more than one colour, so it was called shown."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Black", fontsize=12)
    page.insert_text((72 + fitz.get_text_length("Black", fontsize=12), 100), "white", fontsize=12,
                     color=(1, 1, 1))
    page = _reopened(doc)[0]
    ((_term, boxes),) = PageMatches(page, ["Blackwhite"]).found
    assert len(boxes) == 1
    assert _occurrences(page, ["Blackwhite"]) == {"Blackwhite": [Hidden(NO_INK, partly=True)]}


def test_plain_text_on_the_page_is_not_drawn(monkeypatch):
    """Drawing every letter of every match made `search` two to two and a half times slower on
    large files. Dark text on the bare page, with nothing drawn under or over it, shows, so its page
    is never drawn."""
    drawn = []
    monkeypatch.setattr(fitz.Page, "get_displaylist", lambda self, *a, **k: drawn.append(self) or None)
    page = covered_doc()[0]
    assert _occurrences(page, ["Shown"]) == {"Shown": [None]}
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


def test_small_print_is_drawn_large_enough_to_see_its_ink():
    """On a statement in the test corpus, an "e" of 5 pt text covered three pixels at 72 dpi, all
    one grey, and a page that showed it was said to hide it. Its font's letter boxes hug the ink,
    as the ink box stands in for here. At 288 dpi the letter's own pixels show its ink and ground."""
    doc = fitz.open()
    doc.new_page().insert_text((72.125, 100), "e", fontsize=5)
    page = _reopened(doc)[0]
    text = PageText(page, reading="layers_on")
    (char,) = text.chars_under((0, 0, 600, 800))
    assert text._letters_shown([(*text.ink_of(char), char[4])]) == [True]


def test_a_letter_with_no_width_is_neither_shown_nor_hidden():
    """A box with no width holds no pixels. On a page of the test corpus, an "f" like that made a
    match that showed nothing look partly shown."""
    page = covered_doc()[0]
    text = PageText(page, reading="layers_on")
    letters = [char for char in text.chars_under(page.search_for("Whitecovered")[0])]
    x0, y0, _x1, y1, _c = letters[0]
    assert text._letters_shown([*letters, (x0, y0, x0, y1, "f")]) == [False] * len(letters) + [None]


def test_a_page_with_a_ground_under_its_text_is_drawn_once_at_its_own_size(monkeypatch):
    """#558: some files draw a white box the size of the page under its text. Every match on such
    a page could vanish against it, so each was drawn at 288 dpi: 15,474 drawings for "c" on a
    128-page annual report. Now the page is drawn once at its own size, and a letter whose pixels
    vary there shows with no other drawing. The white "c" does not vary there, so it alone is drawn
    at 288 dpi, and it does not show (M205.2)."""
    zooms = record_drawings(monkeypatch)
    found = _occurrences(grounded_doc()[0], ["c"])["c"]
    assert found == [None] * 15 + [Hidden(NO_INK, partly=False)]
    assert zooms == [1.0, 4.0]


def test_a_page_too_large_to_draw_whole_is_judged_at_288_dpi_alone(monkeypatch):
    """TC-055 P1: drawn whole at its own size, a page 200 inches square took 1.2 GB and 1.0 s for
    two matches. A page larger than 2048 by 2048 points is judged at 288 dpi alone, one drawing
    for each match, as before M205.2. The answers are the same."""
    zooms = record_drawings(monkeypatch)
    found = _occurrences(grounded_doc(3000, 3000)[0], ["c"])["c"]
    assert found == [None] * 15 + [Hidden(NO_INK, partly=False)]
    assert zooms == [4.0] * 16


def test_a_letter_flat_at_the_pages_own_size_is_drawn_at_288_dpi(monkeypatch):
    """The drawing at the page's own size can only say that a letter shows (M205.2). Small print
    can draw there as one flat grey and still show at 288 dpi: the "e" of 5 pt text in
    `test_small_print_is_drawn_large_enough_to_see_its_ink`. Such a letter is drawn again."""
    doc = fitz.open()
    doc.new_page().insert_text((72.125, 100), "e", fontsize=5)
    page = _reopened(doc)[0]
    text = PageText(page, reading="layers_on")
    (char,) = text.chars_under((0, 0, 600, 800))
    letter = (*text.ink_of(char), char[4])
    zooms = record_drawings(monkeypatch)
    assert text._shown_at_page_size([letter]) == [False]   # the fixture is the shape it claims
    assert text._letters_shown([letter]) == [True]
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


# ---- the terms a search looks for (M203, #537) -----------------------------------------------


def test_a_query_with_no_word_has_no_term_to_look_for():
    """``page.search_for("")`` returns ``None``, so an empty phrase made every search fail (#537),
    and a phrase of spaces found the gaps between words."""
    for query in ("", "   "):
        assert search_terms(query, whole_words=True) == []
        assert search_terms(query, whole_words=False) == []


def test_whole_words_looks_for_the_phrase_and_otherwise_for_each_word():
    assert search_terms("electric heater", whole_words=True) == ["electric heater"]
    assert search_terms(" electric  heater ", whole_words=False) == ["electric", "heater"]
