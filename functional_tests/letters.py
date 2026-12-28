"""Which letters a search match covers (M213).

A find case says what is highlighted in the app, and what a hit's boxes cover in the bridge. Both ask
the same question of the page: which of the letters it draws are inside this shape? The answer is read
from the PDF itself, with PyMuPDF, and not through KlarPDF's search or its drawing.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import pymupdf as fitz

#: A shape on the page: its corners in order around it, in points on the unturned page.
Shape = Sequence[tuple[float, float]]

#: The password of every locked file in the cases.
PASSWORD = "harbour-27"

_SOFT_HYPHEN = "\N{SOFT HYPHEN}"


def opened(path: Path) -> fitz.Document:
    """The file at ``path``, unlocked if it has a password."""
    doc = fitz.open(path)
    assert not doc.needs_pass or doc.authenticate(PASSWORD), f"{path.name} has another password"
    return doc


def letters_under(path: Path, page: int, shapes: Sequence[Shape]) -> str:
    """The letters that page ``page`` of the file draws inside ``shapes``, without spaces.

    A letter is inside a shape if its middle is. Letters that do not show count too: cut off, covered,
    outside the page, or in the page's own colour. The words a file gives to screen readers do not.
    """
    letters = _letters(path, path.stat().st_mtime_ns, page)
    return "".join(letter for shape in shapes for letter, x, y in letters if _inside(shape, x, y))


def letters_on(path: Path, page: int) -> str:
    """All the letters that page ``page`` of the file draws, without spaces, also those that do not show."""
    return "".join(letter for letter, _x, _y in _letters(path, path.stat().st_mtime_ns, page))


def plain(text: str) -> str:
    """``text`` as ``letters_under`` gives it: without spaces and invisible characters, and with an
    ordinary hyphen for one the file marks as there only because the line ended."""
    text = text.replace(_SOFT_HYPHEN, "-")
    return "".join(c for c in text if not c.isspace() and unicodedata.category(c) != "Cf")


def box(x0: float, y0: float, x1: float, y1: float) -> Shape:
    """An upright box as a shape."""
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def in_column(shape: Shape, place: tuple[float, float, float], within: float = 1.5) -> bool:
    """Whether ``shape`` is on a column of letters written from top to bottom, and goes from one height to another.
    ``place`` is the middle of the column and the two heights. PyMuPDF gives each of those letters the place of the one
    below it, so :func:`letters_under` cannot say this (#642)."""
    middle, top, bottom = place
    across, down = zip(*shape, strict=True)
    return (min(across) < middle < max(across)
            and abs(min(down) - top) <= within and abs(max(down) - bottom) <= within)


def tilted_word(path: Path, page: int, word: str) -> Shape:
    """The shape of a word drawn at an angle, which page ``page`` holds once."""
    with opened(path) as doc:
        [quad] = doc[page - 1].search_for(word, quads=True)
    return [(p.x, p.y) for p in (quad.ul, quad.ur, quad.lr, quad.ll)]


def same_place(shape: Shape, other: Shape, within: float = 1.5) -> bool:
    """Whether two shapes have the same corners, whichever comes first, to within a few points."""
    return len(shape) == len(other) and all(
        any(abs(x - a) <= within and abs(y - b) <= within for a, b in other) for x, y in shape
    )


def line_at(path: Path, page: int, text: str) -> fitz.Rect:
    """Where page ``page`` draws ``text``, which it holds once, on one line."""
    with opened(path) as doc:
        sheet = doc[page - 1]
        found = sheet.search_for(text, textpage=sheet.get_textpage(flags=fitz.TEXT_IGNORE_ACTUALTEXT))
    assert len(found) == 1, f"{path.name}, page {page}: {text!r} is there {len(found)} times"
    return found[0]


def drawings(path: Path, page: int = 1) -> list[fitz.Rect]:
    """The box around each shape that page ``page`` draws, in the order it draws them."""
    with opened(path) as doc:
        return [drawn["rect"] for drawn in doc[page - 1].get_drawings()]


def pictures(path: Path, page: int = 1) -> list[fitz.Rect]:
    """The box around each picture that page ``page`` shows, in the order it draws them."""
    with opened(path) as doc:
        return [fitz.Rect(shown["bbox"]) for shown in doc[page - 1].get_image_info()]


@lru_cache(maxsize=64)
def _letters(path: Path, _changed: int, page: int) -> list[tuple[str, float, float]]:
    """Each letter the page draws, and its middle. ``_changed`` is when the file was last written, so
    a file saved again is read again."""
    with opened(path) as doc:
        sheet = doc[page - 1]
        shown = sheet.cropbox_position
        sheet.set_cropbox(sheet.mediabox)  # or the letters outside the part shown are left out
        left, top = shown - sheet.cropbox_position  # a place is measured from the corner of the part shown
        blocks = sheet.get_text("rawdict", flags=fitz.TEXT_IGNORE_ACTUALTEXT)["blocks"]
    letters = []
    for char in (c for b in blocks for line in b.get("lines", []) for s in line["spans"] for c in s["chars"]):
        if letter := plain(char["c"]):
            x0, y0, x1, y1 = char["bbox"]
            letters.append((letter, (x0 + x1) / 2 - left, (y0 + y1) / 2 - top))
    return letters


def _inside(shape: Shape, x: float, y: float) -> bool:
    """Whether a point is inside a shape with no dents: it is on the same side of every edge."""
    sides = [(x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
             for (x0, y0), (x1, y1) in zip(shape, [*shape[1:], shape[0]], strict=True)]
    return all(s >= 0 for s in sides) or all(s <= 0 for s in sides)
