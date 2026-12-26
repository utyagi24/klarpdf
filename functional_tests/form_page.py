"""What a form's fields show and store, read from a file the way the cases describe it (M227).

The app's cases and the bridge's both check their saved files through this. What a field shows is read from its drawing,
as any viewer shows it. What it stores is read from the file.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz

_mupdf = fitz.mupdf

#: How many pixels to a point, when a saved page is looked at.
_ZOOM = 3
#: A place on a page, in points, and the colour there.
ColourAt = Callable[[float, float], tuple[int, int, int]]


@dataclass(frozen=True)
class Shown:
    """One field on one page."""

    page: int
    box: fitz.Rect
    #: The words in its box, line by line.
    lines: list[tuple[str, fitz.Rect]]

    @property
    def words(self) -> str:
        return "\n".join(text for text, _ in self.lines)


def shown_on(page: fitz.Page, name: str) -> Shown | None:
    """The field ``name`` on ``page``, with what its drawing says."""
    for widget in page.widgets():
        if widget.field_name == name:
            lines = [("".join(span["text"] for span in line["spans"]).strip(), fitz.Rect(line["bbox"]))
                     for block in widget._annot.get_text("dict")["blocks"] for line in block.get("lines", ())]
            return Shown(page.number + 1, fitz.Rect(widget.rect), [line for line in lines if line[0]])
    return None


def marked(shown: Shown, colour_at: ColourAt) -> list[str]:
    """The rows of a list that are white on blue. The others have to be dark on white."""
    chosen = []
    for text, where in shown.lines:
        y0, y1 = max(where.y0, shown.box.y0 + 1), min(where.y1, shown.box.y1 - 1)
        if y1 - y0 < 6:
            continue  # the box cuts this row off
        places = [(where.x0 + where.width * n / 40, y0 + (y1 - y0) * m / 10) for n in range(41) for m in range(2, 9)]
        # Beside the words, where nothing is drawn over the ground of the row.
        ground = [colour_at(shown.box.x1 - 30, y0 + (y1 - y0) * m / 10) for m in range(3, 8)]
        letters = [colour_at(*place) for place in places]
        light = [min(colour) for colour in letters]
        if all(blue(colour) for colour in ground):
            assert max(light) > 150, f"{text!r} is on blue, and its letters cannot be read"
            chosen.append(text)
        else:
            assert all(min(colour) > 200 for colour in ground), f"{text!r} is on {ground}"
            assert min(max(colour) for colour in letters) < 150, f"{text!r} is on white, and cannot be read"
    return chosen


def buttons_of(page: fitz.Page, name: str) -> dict[str, fitz.Rect]:
    """The buttons of the field ``name`` on ``page``, each by the word that stands to its right."""
    words = [(fitz.Rect(word[:4]), word[4]) for word in page.get_text("words")]
    buttons = {}
    for widget in page.widgets():
        if widget.field_name == name:
            box = fitz.Rect(widget.rect)
            beside = [(where.x0, word) for where, word in words
                      if where.x0 >= box.x1 and where.y0 < (box.y0 + box.y1) / 2 < where.y1]
            buttons[min(beside)[1]] = box
    return buttons


def chosen(page: fitz.Page, name: str, colour_at: ColourAt) -> list[str]:
    """The answers of a field's buttons that have a dot or a cross in the middle."""
    return [answer for answer, box in buttons_of(page, name).items()
            if max(colour_at((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)) < 120]


def has_cross(box: fitz.Rect, colour_at: ColourAt) -> bool:
    """Whether a box has a mark that reaches all four of its corners, which a tick mark does not."""
    return all(max(colour_at(x, y)) < 120 for x in (box.x0 + 5.5, box.x1 - 5.5) for y in (box.y0 + 5.5, box.y1 - 5.5))


def blue(colour: tuple[int, int, int]) -> bool:
    red, green, blue_part = colour
    return red < 60 and green < 100 and blue_part > red + 60


@dataclass(frozen=True)
class Saved:
    """One field of a saved file."""

    shows: str
    #: The rows of a list that are white on blue.
    marked: list[str]
    #: Its answer as stored: a text, a list of texts, or None.
    stores: str | list[str] | None


def saved(path: Path) -> dict[str, Saved]:
    """Each field of a saved file, by its name. One that is on several pages has to be the same on each."""
    fields: dict[str, Saved] = {}
    with fitz.open(path) as doc:
        for page in doc.pages():
            picture = page.get_pixmap(matrix=fitz.Matrix(_ZOOM, _ZOOM))

            def colour_at(x: float, y: float, picture: fitz.Pixmap = picture) -> tuple[int, int, int]:
                red, green, blue_part = picture.pixel(int(x * _ZOOM), int(y * _ZOOM))
                return red, green, blue_part

            for widget in page.widgets():
                shown = shown_on(page, widget.field_name)
                assert shown is not None
                is_list = widget.field_type == fitz.PDF_WIDGET_TYPE_LISTBOX
                one = Saved(shown.words, marked(shown, colour_at) if is_list else [], _stored(doc, widget.xref))
                assert fields.setdefault(widget.field_name, one) == one, f"{widget.field_name} differs between pages"
    return fields


@dataclass(frozen=True)
class Button:
    """One button of a saved file: whether it is chosen, and the picture of it."""

    chosen: bool
    picture: bytes
    has_cross: bool


def saved_buttons(path: Path, page_number: int, name: str) -> dict[str, Button]:
    """The buttons of the field ``name`` in a saved file, each by the word beside it."""
    with fitz.open(path) as doc:
        page = doc[page_number - 1]
        picture = page.get_pixmap(matrix=fitz.Matrix(_ZOOM, _ZOOM))

        def colour_at(x: float, y: float) -> tuple[int, int, int]:
            red, green, blue_part = picture.pixel(int(x * _ZOOM), int(y * _ZOOM))
            return red, green, blue_part

        picked = chosen(page, name, colour_at)
        return {answer: Button(answer in picked,
                               page.get_pixmap(matrix=fitz.Matrix(_ZOOM, _ZOOM), clip=box).samples,
                               has_cross(box, colour_at))
                for answer, box in buttons_of(page, name).items()}


def stands(path: Path, name: str) -> float:
    """How far below the top of its box the letters of the field ``name`` stand, on page 1 of a saved file."""
    with fitz.open(path) as doc:
        page = doc[0]
        widget = next(widget for widget in page.widgets() if widget.field_name == name)
        spans = [span for block in widget._annot.get_text("dict")["blocks"] for line in block["lines"]
                 for span in line["spans"]]
        return float(spans[0]["origin"][1] - widget.rect.y0)


def stars(text: str, count: int) -> bool:
    """Whether ``text`` is only ``count`` stars, or as many dots."""
    return len(text) == count and len(set(text)) == 1 and not text[0].isalnum()


def _stored(doc: fitz.Document, xref: int) -> str | list[str] | None:
    own = _mupdf.pdf_load_object(_mupdf.pdf_document_from_fz_document(doc.this), xref)
    value = _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name("V"))
    if _mupdf.pdf_is_array(value):
        return [_mupdf.pdf_to_text_string(_mupdf.pdf_array_get(value, n)) for n in range(_mupdf.pdf_array_len(value))]
    if _mupdf.pdf_is_name(value):
        return str(_mupdf.pdf_to_name(value))
    return str(_mupdf.pdf_to_text_string(value)) if _mupdf.pdf_is_string(value) else None
