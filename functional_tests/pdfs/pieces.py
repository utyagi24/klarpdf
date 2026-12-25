"""pieces.pdf: lines that the file draws in pieces, and not from one end to the other (M224, #629).

A reader sees five ordinary lines. ``make_pdfs.py`` makes it, and `README.md` says how each line is drawn.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _SIZE = 72.0, 12.0
_GREY = (0.35, 0.35, 0.35)


def pieces() -> fitz.Document:
    """One page: a line for each way to draw one in pieces, and a table row drawn from right to left."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((_LEFT, 72), "Lines drawn in pieces", fontsize=16)

    _describe(page, 114, "Most of the letters first, and then the ones between them")
    line = "Your policy number is on page one."
    _draw(page, 130, line, _in_two_goes(line, "ur", "li", "mb", " p"))

    _describe(page, 174, "The last word first, and the first word last")
    line = "Claims are paid within ten days."
    _draw(page, 190, line, [(line.index(word), word) for word in reversed(line.split())])

    _describe(page, 234, "The page number, and then the dots before it")
    line = f"Chapter one {'.' * 30} 7"
    _draw(page, 250, line, [(0, "Chapter one"), (len(line) - 1, "7"), (12, "." * 30)])

    _describe(page, 294, "A row of a table, from right to left")
    for x, cell in ((430.0, "950.00"), (250.0, "March"), (_LEFT, "Rent")):
        page.insert_text((x, 310), cell, fontsize=_SIZE)

    _describe(page, 354, "Up the right edge of the page: as the first line")
    line = "Keep this page for your records."
    _draw(page, 500, line, _in_two_goes(line, "ee", "is", "ge ", "r y", "co"), up=True)
    return doc


def _describe(page: fitz.Page, y: float, text: str) -> None:
    page.insert_text((_LEFT, y), text, fontsize=9, color=_GREY)


def _in_two_goes(line: str, *later: str) -> list[tuple[int, str]]:
    """The pieces of ``line`` around ``later``, and then those. Each has its place in the line."""
    first: list[tuple[int, str]] = []
    second: list[tuple[int, str]] = []
    at = 0
    for piece in later:
        start = line.index(piece, at)
        first.append((at, line[at:start]))
        second.append((start, piece))
        at = start + len(piece)
    return [*first, (at, line[at:]), *second]


def _draw(page: fitz.Page, y: float, line: str, pieces: list[tuple[int, str]], *, up: bool = False) -> None:
    """Draw ``pieces`` of ``line`` one after another, each where it stands in the line. ``up``: near the right edge,
    from ``y`` up."""
    for start, piece in pieces:
        along = float(fitz.get_text_length(line[:start], fontsize=_SIZE))
        at = (WIDTH - _LEFT, y - along) if up else (_LEFT + along, y)
        page.insert_text(at, piece, fontsize=_SIZE, rotate=90 if up else 0)
