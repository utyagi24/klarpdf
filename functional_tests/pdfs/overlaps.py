"""overlaps.pdf: text that lies over other text (M224).

In the other test PDFs, every text box, stamp and form field is on empty paper. Here each one lies over words of the
page, and so do words of the page itself. ``make_pdfs.py`` makes it, and `README.md` says what each line holds.

two-labels.pdf, here too, has text boxes, a stamp and a field that do not show, or not all of them (M233).
"""

from __future__ import annotations

import math

import pymupdf as fitz
from documents import HEIGHT, WIDTH

Color = tuple[float, float, float]
_BLACK: Color = (0.0, 0.0, 0.0)
_WHITE: Color = (1.0, 1.0, 1.0)
_YELLOW: Color = (1.0, 0.95, 0.55)
_GREY: Color = (0.35, 0.35, 0.35)
_PALE: Color = (0.78, 0.78, 0.78)
_RED: Color = (0.75, 0.1, 0.1)
_BLUE: Color = (0.1, 0.25, 0.7)
_LEFT, _SAMPLE = 72.0, 330.0
_SIZE = 12.0

#: Page 1: what lies over each amount, how it is put there, the amount on the page, and the one over it.
_AMOUNTS = (
    ("Under a yellow text box", "box", _YELLOW, "1,101", "8,201"),
    ("Under a white form field", "field", _WHITE, "1,102", "8,202"),
    ("Under a white box, with a new amount typed on it", "page", _WHITE, "1,103", "8,203"),
    ("Under a white text box with the same amount", "box", _WHITE, "1,104", "1,104"),
    ("Under a white form field, left blank", "field", _WHITE, "1,105", ""),
    ("Under a see-through text box", "box", None, "1,106", "8,206"),
    ("Under a see-through form field", "field", None, "1,107", "8,207"),
    ("Under a see-through text box with the same amount", "box", None, "1,108", "1,108"),
    ("Under a see-through form field with the same amount", "field", None, "1,109", "1,109"),
)


def overlaps() -> fitz.Document:
    """Four pages: text of the same size, of other sizes, in other directions, and printed twice."""
    doc = fitz.open()
    _same_size(_page(doc, "The same size"))
    _other_sizes(_page(doc, "Larger and smaller"))
    _other_directions(_page(doc, "Other directions"))
    _printed_twice(_page(doc, "Printed twice, to look bold"))
    return doc


def _page(doc: fitz.Document, title: str) -> fitz.Page:
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((_LEFT, 72), title, fontsize=16)
    return page


def _describe(page: fitz.Page, y: float, text: str) -> None:
    page.insert_text((_LEFT, y), text, fontsize=9, color=_GREY)


def _long(text: str, size: float = _SIZE) -> float:
    return float(fitz.get_text_length(text, fontsize=size))


def _text_box(page: fitz.Page, at: tuple[float, float], text: str, size: float, *, fill: Color | None = None,
              color: Color = _BLACK, turn: float = 0) -> None:
    """A text box whose letters start at ``at`` and stand on its line, as ``insert_text`` would draw them.

    PyMuPDF puts a text box's letters at the top of the box, so its drawing is written here. ``turn`` is in degrees,
    around ``at``.
    """
    width, above, below = _long(text, size) + 4, size, size * 0.35
    _drawn(page, page.add_freetext_annot((*at, at[0] + 50, at[1] + 50), text, fontsize=size), at,
           _paint(text, size, width, above + below, below, fill, color), (width, above, below), turn)


def _stamp(page: fitz.Page, at: tuple[float, float], text: str, size: float, turn: float) -> None:
    """A stamp with ``text``, turned by ``turn`` degrees around ``at``."""
    width, above, below = _long(text, size) + 4, size, size * 0.35
    _drawn(page, page.add_stamp_annot((*at, at[0] + 50, at[1] + 50)), at,
           _paint(text, size, width, above + below, below, None, _RED), (width, above, below), turn)


def _paint(text: str, size: float, width: float, height: float, below: float, fill: Color | None,
           color: Color) -> str:
    """What a text box, a stamp or a field draws: its ground, if it has one, and ``text``."""
    ground = f"{_numbers(fill)} rg 0 0 {width:.2f} {height:.2f} re f " if fill else ""
    return f"{ground}BT /F1 {size} Tf {_numbers(color)} rg 1 {below:.2f} Td ({text}) Tj ET"


def _numbers(color: Color) -> str:
    return " ".join(str(part) for part in color)


def _drawn(page: fitz.Page, annot: fitz.Annot, at: tuple[float, float], paint: str,
           size: tuple[float, float, float], turn: float = 0) -> None:
    """Give ``annot`` the drawing ``paint``, with the start of its line of text at ``at``.

    ``size`` is the drawing's width, and its height above and below the line.
    """
    width, above, below = size
    _draw(page.parent, annot.xref, paint, width, above + below, turn)
    # The box around the turned drawing, on a page measured from its top left corner.
    angle = math.radians(turn)
    cos, sin = math.cos(angle), math.sin(angle)
    corners = [(at[0] + x * cos - y * sin, at[1] - x * sin - y * cos)
               for x in (-1.0, width - 1) for y in (-below, above)]
    rect = fitz.Rect(min(x for x, _y in corners), min(y for _x, y in corners),
                     max(x for x, _y in corners), max(y for _x, y in corners))
    rect = rect * page.transformation_matrix
    page.parent.xref_set_key(annot.xref, "Rect", f"[{rect.x0:.3f} {rect.y0:.3f} {rect.x1:.3f} {rect.y1:.3f}]")


def _draw(doc: fitz.Document, xref: int, paint: str, width: float, height: float, turn: float = 0) -> None:
    """Replace how the annotation or field ``xref`` looks with ``paint``."""
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    form = doc.get_new_xref()
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    doc.update_object(form, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {width:.2f} {height:.2f}] "
                            f"/Matrix [{cos:.5f} {sin:.5f} {-sin:.5f} {cos:.5f} 0 0] "
                            f"/Resources << /Font << /F1 {font} 0 R >> >> >>")
    doc.update_stream(form, paint.encode("latin-1"))
    doc.xref_set_key(xref, "AP", f"<< /N {form} 0 R >>")


def _field(page: fitz.Page, at: tuple[float, float], name: str, text: str, size: float, fill: Color | None,
           width: float) -> None:
    """A form field over ``width`` points, whose letters start at ``at`` and stand on its line."""
    above, below = size, size * 0.35
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.field_value = name, fitz.PDF_WIDGET_TYPE_TEXT, text
    widget.rect = fitz.Rect(at[0] - 1, at[1] - above, at[0] - 1 + width, at[1] + below)
    widget.text_fontsize, widget.fill_color, widget.border_width = size, fill, 0
    page.add_widget(widget)
    xref = next(int(w.xref) for w in page.widgets() if w.field_name == name)
    _draw(page.parent, xref, _paint(text, size, width, above + below, below, fill, _BLACK), width, above + below)


def _same_size(page: fitz.Page) -> None:
    """Page 1: an amount on each line, and another of the same size and length over it."""
    for n, (says, how, fill, under, over) in enumerate(_AMOUNTS):
        y = 120.0 + n * 40
        _describe(page, y, says)
        page.insert_text((_SAMPLE, y), f"The rent is {under} a month", fontsize=_SIZE)
        at = (_SAMPLE + _long("The rent is "), y)
        width = _long(under) + 2
        if how == "box":
            _text_box(page, at, over, _SIZE, fill=fill)
        elif how == "field":
            _field(page, at, f"rent {n + 1}", over, _SIZE, fill, width)
        else:
            page.draw_rect((at[0] - 1, y - _SIZE, at[0] - 1 + width, y + 4), color=None, fill=fill)
            page.insert_text(at, over, fontsize=_SIZE)


def _other_sizes(page: fitz.Page) -> None:
    """Page 2: large words over small ones, and small ones over large ones."""
    _describe(page, 140, "A large see-through text box over a line")
    page.insert_text((_SAMPLE, 130), "Paid by Ashdown Marine", fontsize=_SIZE)
    _text_box(page, (_SAMPLE + 14, 138), "FINAL", 36, color=_RED)

    _describe(page, 220, "A large see-through form field over a line")
    page.insert_text((_SAMPLE, 210), "Paid by Pelican Dredging", fontsize=_SIZE)
    _field(page, (_SAMPLE + 14, 218), "copy", "COPY", 36, None, _long("COPY", 36) + 2)

    _describe(page, 300, "A small see-through text box over a large word")
    page.insert_text((_SAMPLE, 302), "INVOICE", fontsize=48, color=_PALE)
    _text_box(page, (_SAMPLE + 20, 290), "see page nine", _SIZE, color=_BLUE)

    _describe(page, 375, "A small word wholly under one thick letter")
    page.insert_text((_SAMPLE + 12, 350), "tide", fontsize=4)
    page.insert_text((_SAMPLE, 400), "I", fontsize=90, fontname="hebo")

    _describe(page, 470, "A large word over the end of a line")
    page.insert_text((_SAMPLE - 40, 470), "The next rent is due on Friday", fontsize=_SIZE)
    # The upright of a "D" runs from 0.09 to 0.18 of its size, so its middle lies on the middle of the "i".
    the_i = _SAMPLE - 40 + _long("The next rent is due on Fr") + _long("i") / 2
    page.insert_text((the_i - 0.135 * 54, 484), "DRAFT", fontsize=54, color=_PALE)

    _describe(page, 570, "A large word right after the end of a line")
    page.insert_text((_SAMPLE - 40, 570), "The lease ends in October", fontsize=_SIZE)
    page.insert_text((_SAMPLE - 40 + _long("The lease ends in October") + 3, 586), "VOID", fontsize=60, color=_PALE)


def _other_directions(page: fitz.Page) -> None:
    """Page 3: words turned on their side, slanted, upside down and crossing, over ordinary lines."""
    for top, name in ((120.0, "Mary Jones, account 7781"), (240.0, "Peter Brown, account 6612"),
                      (360.0, "Alice Green, account 5543")):
        for n in range(3):
            page.insert_text((_SAMPLE, top + n * 18), f"{name}-{n + 1}", fontsize=_SIZE)
    _describe(page, 120, "A text box on its side, over three lines")
    _text_box(page, (_SAMPLE + 45, 164), "CHECKED", _SIZE, color=_RED, turn=90)
    _describe(page, 240, "A slanted stamp, over three lines")
    _stamp(page, (_SAMPLE + 22, 290), "RECEIVED", 28, 22)
    _describe(page, 360, "Upside down, over the second line")
    page.insert_text((_SAMPLE + 130, 370), "FLIPPED", fontsize=_SIZE, rotate=180, color=_BLUE)
    _describe(page, 480, "Two words that cross")
    page.insert_text((_SAMPLE, 480), "ACROSS", fontsize=_SIZE)
    page.insert_text((_SAMPLE + 27, 502), "UPWARD", fontsize=_SIZE, rotate=90)


def _printed_twice(page: fitz.Page) -> None:
    """Page 4: a word printed twice, the second time 0.3 points to the right, in three ways."""
    def again(y: float, pieces: list[tuple[str, bool]]) -> None:
        x = _SAMPLE
        for text, twice in pieces:
            for step in (0.0, 0.3) if twice else (0.0,):
                page.insert_text((x + step, y), text, fontsize=_SIZE)
            x += _long(text)

    _describe(page, 120, "One word, and then the same word again")
    again(120, [("My ", False), ("PHONE", True), (" is lost", False)])
    _describe(page, 160, "Each letter twice, one after the other")
    again(160, [(letter, True) for letter in "My WALLET is lost"])
    _describe(page, 200, "The whole line, and then the line again")
    again(200, [("My PASSPORT is lost", True)])


def two_labels() -> fitz.Document:
    """One page. Each line has the word "quay" once: first in plain text, and then where the reader does not see it."""
    doc = fitz.open()
    page = _page(doc, "Notes on the quay")

    _describe(page, 120, "A text box under a black box")
    _text_box(page, (_SAMPLE, 120), "The owner of the quay has heard nothing yet", _SIZE)
    box = page.add_rect_annot((_SAMPLE - 4, 106, _SAMPLE + 240, 126))
    box.set_colors(stroke=_BLACK, fill=_BLACK)
    box.update()

    _describe(page, 160, "White letters in a text box")
    _text_box(page, (_SAMPLE, 160), "The tenant of the quay", _SIZE, color=_WHITE)

    _describe(page, 200, "A stamp under a yellow text box")
    _stamp(page, (_SAMPLE, 200), "QUAY CLOSED", _SIZE, 0)
    _text_box(page, (_SAMPLE - 1, 200), "See page nine for this", _SIZE, fill=_YELLOW)

    _describe(page, 240, "A form field too narrow for its answer")
    says = "Mooring at the north quay"
    _field(page, (_SAMPLE, 240), "place", says, _SIZE, None, _long(says) - _long("ay") / 2)

    _describe(page, 280, "Words for screen readers, under a black box")
    stream = (f"/Span << /ActualText (Quay eighty-eight) >> BDC BT /helv {_SIZE} Tf {_SAMPLE} {HEIGHT - 280} Td "
              f"(Q. 88) Tj ET EMC")
    page.insert_text((_SAMPLE + 60, 280), "is let", fontsize=_SIZE)
    doc.update_stream(page.get_contents()[-1], doc.xref_stream(page.get_contents()[-1]) + b"\n" + stream.encode())
    page.draw_rect((_SAMPLE - 4, 266, _SAMPLE + 50, 286), color=None, fill=_BLACK)
    return doc
