"""pieces.pdf: lines that the file draws in pieces, and not from one end to the other (M224, #629).

A reader sees ordinary lines, and a table. ``make_pdfs.py`` makes it, and `README.md` says how each line is drawn.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

_LEFT, _SIZE = 72.0, 12.0
_GREY = (0.35, 0.35, 0.35)


def pieces() -> fitz.Document:
    """Three pages: lines in pieces; a heading, a table and a highlight on such lines; a word drawn backwards."""
    doc = fitz.open()
    _lines(doc)
    _heading_table_and_highlight(doc)
    _backwards(doc)
    return doc


def _lines(doc: fitz.Document) -> None:
    """Page 1: a line for each way to draw one in pieces, and a table row drawn from right to left."""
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


def _heading_table_and_highlight(doc: fitz.Document) -> None:
    """Page 2: a heading, a cell of a table, and a line under a highlight, each drawn in two goes."""
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    line = "What your policy covers"
    _draw(page, 72, line, _in_two_goes(line, "at", "ur", "li", "ve"), size=16)
    page.insert_text((_LEFT, 100), "The heading, one cell of the table and the highlighted line are drawn in two goes.",
                     fontsize=9, color=_GREY)

    for n, (item, amount) in enumerate((("Item", "Amount"), ("Flood cover", "120.00"), ("Fire cover", "450.00"))):
        y = 140.0 + n * 24
        _draw(page, y, item, _in_two_goes(item, "oo", "ov") if item == "Flood cover" else [(0, item)], left=80)
        page.insert_text((300, y), amount, fontsize=_SIZE)
    for n in range(4):
        page.draw_line((_LEFT, 124 + n * 24), (400, 124 + n * 24))
    for x in (_LEFT, 250, 400):
        page.draw_line((x, 124), (x, 196))

    line = "Pay the premium by Friday."
    _draw(page, 240, line, _in_two_goes(line, "ay", "re", "um", "id"))
    page.add_highlight_annot((_LEFT, 228, _LEFT + fitz.get_text_length(line, fontsize=_SIZE), 244))


def _backwards(doc: fitz.Document) -> None:
    """Page 3: the letters of one short word from the last to the first. Nothing else on the page is in pieces."""
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((_LEFT, 72), "A word drawn backwards", fontsize=16)
    _describe(page, 114, "The four letters of the second word, the last one first")
    line, word = "Clause (ii) applies.", "(ii)"
    start = line.index(word)
    end = start + len(word)
    _draw(page, 130, line, [(0, line[:start]), *((n, line[n]) for n in reversed(range(start, end))), (end, line[end:])])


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


def _draw(page: fitz.Page, y: float, line: str, pieces: list[tuple[int, str]], *, up: bool = False,
          left: float = _LEFT, size: float = _SIZE) -> None:
    """Draw ``pieces`` of ``line`` one after another, each where it stands in the line. ``up``: near the right edge,
    from ``y`` up."""
    for start, piece in pieces:
        along = float(fitz.get_text_length(line[:start], fontsize=size))
        at = (WIDTH - _LEFT, y - along) if up else (left + along, y)
        page.insert_text(at, piece, fontsize=size, rotate=90 if up else 0)
