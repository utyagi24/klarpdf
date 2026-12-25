"""Dropdowns and lists that the forms of the functional tests do not have (M227.2, #636).

The cases FORM-01 to FORM-04 and FORM-12 to FORM-17 cover choosing, reading and saving. These are the shapes that are
hard to come by there: codes that look like another choice's words, one code used twice, an empty code, a field with its
choices in its parent, a list turned on its side, and letters MuPDF puts in the wrong place.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.form_choices import Choices, Chosen, choices_of, stored_answer
from klarpdf.model.page_edits import apply_form_values

LIST, DROPDOWN = fitz.PDF_WIDGET_TYPE_LISTBOX, fitz.PDF_WIDGET_TYPE_COMBOBOX
BOX = fitz.Rect(60, 60, 200, 140)


def form(kind: int, options: str, keys: dict[str, str] | None = None, *, box: fitz.Rect = BOX,
         size: float = 11) -> fitz.Document:
    """A page with one field "x", with ``options`` as its ``/Opt`` and other ``keys`` of its dictionary."""
    doc = fitz.open()
    page = doc.new_page()
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.rect, widget.text_fontsize = "x", kind, box, size
    widget.choice_values = ["one"]
    page.add_widget(widget)
    xref = page.first_widget.xref
    for key, value in {"Opt": options, "V": "null", **(keys or {})}.items():
        doc.xref_set_key(xref, key, value)
    return fitz.open("pdf", doc.tobytes())


def filled(doc: fitz.Document, value: object) -> fitz.Page:
    """The page after a fill, from a saved and reopened copy."""
    apply_form_values(doc, {"x": value})
    return fitz.open("pdf", doc.tobytes(garbage=3))[0]


def ink(page: fitz.Page) -> list[tuple[str, fitz.Rect]]:
    """Each line the page draws, and where its ink is."""
    flags = fitz.TEXT_ACCURATE_BBOXES | fitz.TEXT_PRESERVE_WHITESPACE
    return [("".join(span["text"] for span in line["spans"]).strip(), fitz.Rect(line["bbox"]))
            for block in page.get_text("dict", flags=flags)["blocks"] for line in block["lines"]]


def test_an_answer_is_a_code_first_and_words_after_that() -> None:
    choices = Choices(words=("A", "B", "C"), codes=("B", "A", "c"))
    assert [choices.answer(text) for text in ("A", "B", "C")] == [Chosen((1,), ("A",)), Chosen((0,), ("B",)),
                                                                  Chosen((2,), ("c",))]


def test_an_answer_keeps_its_meaning_in_a_field_with_its_choices_in_another_order() -> None:
    """Fields of one name share an answer, and each can list its choices in its own order."""
    answer = Choices(words=("Apple", "Pear"), codes=("A", "P")).pick([1])
    assert Choices(words=("Pear", "Apple"), codes=("P", "A")).answer(answer).rows == (0,)


def test_two_choices_with_one_code_are_told_apart() -> None:
    page = filled(form(LIST, "[[(1)(Yes)] [(0)(No)] [(0)(Not known)]]"), Chosen((2,), ("0",)))
    widget = page.first_widget
    assert stored_answer(widget, choices_of(widget)).rows == (2,)


def test_a_choice_with_an_empty_code() -> None:
    """PyMuPDF raises when it writes such a field."""
    page = filled(form(DROPDOWN, "[[()(Choose one)] [(A)(Apple)]]", box=fitz.Rect(60, 60, 200, 80)), "Apple")
    assert [text for text, _ in ink(page)] == ["Apple"]


def test_a_dropdown_shown_twice_has_its_choices_and_its_answer_in_its_parent() -> None:
    doc = form(DROPDOWN, "null", {"T": "null", "FT": "null"}, box=fitz.Rect(60, 60, 200, 80))
    kid, parent = next(doc[0].widgets()).xref, doc.get_new_xref()
    doc.update_object(parent, f"<< /FT /Ch /Ff 131072 /T (x) /Opt [[(A)(Apple)] [(P)(Pear)]] /Kids [{kid} 0 R] >>")
    doc.xref_set_key(kid, "Parent", f"{parent} 0 R")
    page = filled(fitz.open("pdf", doc.tobytes()), "Pear")
    assert [text for text, _ in ink(page)] == ["Pear"]
    doc, widget = page.parent, page.first_widget
    up = int(doc.xref_get_key(widget.xref, "Parent")[1].split()[0])
    assert (doc.xref_get_key(up, "V"), doc.xref_get_key(widget.xref, "V")) == (("string", "P"), ("null", "null"))


@pytest.mark.parametrize(("words", "size", "place", "left", "right"), [
    ("Łódź", 11, 0, (61, 65), (75, 90)),
    ("Łódź", 11, 2, (170, 185), (195, 199)),
    ("Dvořák, Łódź and Şeker, on the way", 0, 0, (61, 65), (190, 199)),  # as large as its box is wide
])
def test_letters_outside_mupdfs_own_alphabets_are_in_the_box(words: str, size: float, place: int,
                                                             left: tuple[int, int], right: tuple[int, int]) -> None:
    """MuPDF puts "Łódź" below its box, and draws nothing at all when the form leaves the size open."""
    options = f"[(Lodz) <FEFF{words.encode('utf-16-be').hex()}>]"
    page = filled(form(DROPDOWN, options, {"Q": str(place)}, box=fitz.Rect(60, 60, 200, 80), size=size), words)
    (text, where), = ink(page)
    assert text == words
    assert left[0] < where.x0 < left[1] and right[0] < where.x1 < right[1]
    assert 60 < where.y0 and where.y1 < 80 and abs((where.y0 + where.y1) / 2 - 70) < 3, "not in the middle of its box"


@pytest.mark.parametrize(("turn", "place"), [(0, 2), (90, 0), (270, 0)])
def test_the_row_chosen_is_on_blue_whichever_way_the_form_turns_its_list(turn: int, place: int) -> None:
    """The size of the letters is open, one row is wider than the box, and one has a line break."""
    options = f"[(Water) <FEFF{'Łódź, for the whole length of the stay'.encode('utf-16-be').hex()}> (Re\\nfuse)]"
    page = filled(form(LIST, options, {"MK": f"<< /R {turn} >>", "Q": str(place)}, box=fitz.Rect(60, 60, 140, 140),
                       size=0), "Re\nfuse")
    lines, picture = ink(page), page.get_pixmap()
    assert [text for text, _ in lines][::2] == ["Water", "Re fuse"] and len(lines) == 3
    runs = {line["dir"] for block in page.get_text("dict")["blocks"] for line in block["lines"]}
    assert runs == {{0: (1, 0), 90: (0, -1), 270: (0, 1)}[turn]}
    assert lines[0][1].x1 > 135 or not place, "its rows are not at the right"
    colours = []
    for _, where in lines:
        x, y = (where.tl + where.br) / 2
        spots = [picture.pixel(int(min(x + across, 137)), int(min(y + down, 137)))
                 for across in range(-4, 5) for down in range(-4, 5)]
        colours.append(max(set(spots), key=spots.count))  # the ground, and not the letters
    assert colours == [(255, 255, 255)] * 2 + [(0, 51, 112)]
