"""Drawing what a form field shows, where MuPDF does not do it right (M227.2, M227.3).

MuPDF draws a field's answer when the answer is written. It is wrong in two ways that matter here:

* **It does not mark the rows chosen in a list**, and it breaks a long row in two
  (:mod:`klarpdf.model.form_choices`).
* **On one line, it puts letters outside its few built-in alphabets too low**, such as those of "Łódź" or "Dvořák".
  They fall out of the box, in part or completely. In a field with a box for each letter, it does not use the boxes.
  Where the form leaves the size of the letters open, it gives them the size 0, on several lines too.

So the pieces of a field are drawn here one by one, each as a field of its own on an empty page, and then put together.
MuPDF still draws every letter, so each looks as it does in any other field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.pymupdf_constants import (
    PDF_TX_FIELD_IS_COMB,
    PDF_TX_FIELD_IS_MULTILINE,
    PDF_WIDGET_TYPE_TEXT,
)

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

_mupdf = fitz.mupdf

#: How MuPDF starts to draw letters outside its built-in alphabets: with the page upside down.
_OTHER_LETTERS = re.compile(r"^1 0 0 -1 \S+ \S+ cm$", re.MULTILINE)
#: The size of the letters in a field of several lines when the form leaves it open, as MuPDF has it.
OPEN_SIZE_OF_SEVERAL = 12.0
#: Where MuPDF puts a line: its letters stand this far below the middle of the box, for letters of size 1.
_BELOW_MIDDLE = 0.3


@dataclass(frozen=True)
class Piece:
    """One piece of a field's drawing, and where its bottom left corner goes. ``under`` is drawn before it."""

    drawing: Any
    x: float = 0.0
    y: float = 0.0
    under: str = ""


@dataclass(frozen=True)
class FieldBox:
    """The box of a field, as its content lies in it. The form can turn the content (``/MK /R``)."""

    width: float
    height: float
    turn: int
    #: How wide its border is, and at least 1, as MuPDF has it.
    edge: float

    @property
    def inner(self) -> float:
        """The width there is for letters."""
        return max(1.0, self.width - 4 * self.edge)


def field_turn(widget: fitz.Widget) -> int:
    """How far a page has to be turned, clockwise, for the field to read upright."""
    return _mupdf.pdf_to_int(_mupdf.pdf_dict_getp(field_dictionary(widget), "MK/R")) // 90 * 90 % 360


def field_box(widget: fitz.Widget) -> FieldBox:
    turn = field_turn(widget)
    rect = fitz.Rect(widget.rect)
    width, height = rect.width, rect.height
    if turn % 180 == 90:
        width, height = height, width
    return FieldBox(width, height, turn, max(1.0, widget.border_width or 0.0))


def frame(widget: fitz.Widget, box: FieldBox) -> Piece:
    """The border and the background of ``widget``."""
    one: Any = fitz.Widget()
    one.border_color, one.fill_color, one.border_width = widget.border_color, widget.fill_color, widget.border_width
    one.border_style, one.border_dashes = widget.border_style, widget.border_dashes
    with fitz.open() as sheet:
        return Piece(_kept(widget, _drawn(sheet, one, "", box.width, box.height)))


def line(widget: fitz.Widget, text: str, box: FieldBox, middle: float, size: float,
         color: tuple[float, ...] | None = None, place: int | None = None) -> Piece:
    """``text`` on one line of ``box``, whose middle is ``middle`` points from the bottom, in the letters of
    ``widget``. It goes to the left (0), in the middle (1) or to the right (2), as the form says unless ``place`` does.
    """
    def field(flags: int = 0) -> fitz.Widget:
        one: Any = fitz.Widget()
        one.text_font, one.text_fontsize, one.field_flags = widget.text_font, size, flags
        one.text_color = color or widget.text_color or (0, 0, 0)
        return one

    text = " ".join(text.split())
    if place is None:
        place = _mupdf.pdf_to_int(_mupdf.pdf_dict_get_inheritable(field_dictionary(widget), _mupdf.pdf_new_name("Q")))
    stands = middle - _BELOW_MIDDLE * size  # where the letters stand
    with fitz.open() as sheet:
        # Higher than the line, so that the field does not cut off a letter that reaches below it.
        page = _drawn(sheet, field(), text, box.inner, 2 * size, place)
        if not _has_other_letters(page.first_widget):
            return Piece(_kept(widget, page), 2 * box.edge, stands - (1 - _BELOW_MIDDLE) * size)
    with fitz.open() as sheet:
        height = 4 * size
        # So wide that it stays on one line. What does not fit then starts at the left and runs out of the box.
        page = _drawn(sheet, field(PDF_TX_FIELD_IS_MULTILINE), text, 2 * size * (len(text) + 1), height)
        stood, end = _extent(page)
        free = max(0.0, box.inner - end)
        return Piece(_kept(widget, page), 2 * box.edge + free * place / 2, stands - (height - stood))


def show(widget: fitz.Widget, box: FieldBox, pieces: Iterable[Piece]) -> None:
    """Make ``pieces`` what ``widget`` shows. The first is its frame."""
    doc = document_of(widget)
    kept = list(pieces)
    edge = box.edge
    lines = ["/Tx BMC", "q", "/P0 Do", f"{edge:g} {edge:g} {box.width - 2 * edge:g} {box.height - 2 * edge:g} re W n"]
    for n, piece in enumerate(kept[1:], 1):
        lines += [f"q {piece.under} Q"] if piece.under else []
        lines.append(f"q 1 0 0 1 {piece.x:g} {piece.y:.3f} cm /P{n} Do Q")
    names = " ".join(f"/P{n} {_mupdf.pdf_to_num(piece.drawing)} 0 R" for n, piece in enumerate(kept))
    cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[box.turn]
    drawing = doc.get_new_xref()
    doc.update_object(drawing, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {box.width:g} {box.height:g}] "
                               f"/Matrix [{cos} {sin} {-sin} {cos} 0 0] /Resources << /XObject << {names} >> >> >>")
    doc.update_stream(drawing, "\n".join([*lines, "Q", "EMC"]).encode("ascii"))
    doc.xref_set_key(widget.xref, "AP", f"<< /N {drawing} 0 R >>")


def draw_answer(widget: fitz.Widget, text: str) -> None:
    """Make ``text`` what ``widget`` holds and shows, a text field or a dropdown."""
    widget.field_value = text
    widget.choice_values = None  # leave them as they are. PyMuPDF cannot write one with an empty code
    widget.update()
    if not _has_other_letters(widget):
        return
    box, size, flags = field_box(widget), widget.text_fontsize or 0.0, widget.field_flags or 0
    is_text = widget.field_type == PDF_WIDGET_TYPE_TEXT
    if is_text and flags & PDF_TX_FIELD_IS_MULTILINE:
        if not size:  # with a size, MuPDF does it right
            doc = document_of(widget)
            _, look = doc.xref_get_key(widget.xref, "DA")
            widget.text_fontsize = OPEN_SIZE_OF_SEVERAL  # type: ignore[assignment]  # it takes a float
            widget.update()
            doc.xref_set_key(widget.xref, "DA", fitz.get_pdf_str(look))  # the form still leaves the size open
        return
    if is_text and flags & PDF_TX_FIELD_IS_COMB and widget.text_maxlen:
        cell = FieldBox(box.width / widget.text_maxlen, box.height, 0, 0)  # a box for each letter
        letters = [line(widget, letter, cell, box.height / 2, size or box.height, place=1) for letter in text]
        letters = [replace(letter, x=letter.x + n * cell.width) for n, letter in enumerate(letters)]
    else:
        letters = [line(widget, text, box, box.height / 2, size or _open_size(widget, text, box))]
    show(widget, box, [frame(widget, box), *letters])


def document_of(widget: fitz.Widget) -> fitz.Document:
    document: fitz.Document = widget.parent.parent  # type: ignore[attr-defined]  # PyMuPDF sets it as it reads a field
    return document


def field_dictionary(widget: fitz.Widget) -> Any:
    """MuPDF's dictionary of ``widget``."""
    return _mupdf.pdf_load_object(_mupdf.pdf_document_from_fz_document(document_of(widget).this), widget.xref)


def named_dictionary(widget: fitz.Widget) -> Any:
    """The dictionary with the name of ``widget``. A field shown in several places keeps its answer there."""
    own = field_dictionary(widget)
    while _mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(own, "Parent")) and not _mupdf.pdf_is_string(
            _mupdf.pdf_dict_gets(own, "T")):
        own = _mupdf.pdf_dict_gets(own, "Parent")
    return own


def _open_size(widget: fitz.Widget, text: str, box: FieldBox) -> float:
    """The size of the letters where the form leaves it open: the largest that fits, as MuPDF has it."""
    highest = max(1.0, box.height - 4 * box.edge)
    one: Any = fitz.Widget()
    one.text_font, one.text_fontsize, one.field_flags = widget.text_font, 10.0, PDF_TX_FIELD_IS_MULTILINE
    with fitz.open() as sheet:
        _, end = _extent(_drawn(sheet, one, " ".join(text.split()), 20.0 * (len(text) + 1), 40.0))
    return min(highest, 10 * box.inner / end) if end else highest


def _drawn(sheet: fitz.Document, one: fitz.Widget, text: str, width: float, height: float,
           place: int = 0) -> fitz.Page:
    """A new page of ``sheet`` that ``one`` fills, as a text field with ``text`` in it."""
    page = sheet.new_page(width=width, height=height)
    one.field_name, one.field_type, one.field_value = "piece", PDF_WIDGET_TYPE_TEXT, text
    one.rect = page.rect
    page.add_widget(one)
    if place:
        drawn = page.first_widget
        sheet.xref_set_key(drawn.xref, "Q", str(place))
        drawn.update()
    return page


def _extent(page: fitz.Page) -> tuple[float, float]:
    """Where the one line of ``page`` stands, from the top, and where it ends, from the left."""
    spans = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", ())
             for span in line["spans"]]
    return (max((span["origin"][1] for span in spans), default=0.0),
            max((span["bbox"][2] for span in spans), default=0.0))


def _has_other_letters(widget: fitz.Widget) -> bool:
    kind, value = document_of(widget).xref_get_key(widget.xref, "AP/N")
    if kind != "xref":
        return False
    return bool(_OTHER_LETTERS.search(document_of(widget).xref_stream(int(value.split()[0])).decode("latin-1")))


def _kept(widget: fitz.Widget, page: fitz.Page) -> Any:
    """The drawing of the field on ``page``, copied into the document of ``widget``."""
    pdf = _mupdf.pdf_document_from_fz_document(document_of(widget).this)
    return _mupdf.pdf_graft_object(pdf, _mupdf.pdf_dict_getp(field_dictionary(page.first_widget), "AP/N"))
