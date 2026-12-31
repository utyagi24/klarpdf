"""What a saved file holds, read the way the cases describe it (M212).

The app's cases and the bridge's both check their files through these, so a case reads the same on
both surfaces. They read the file with PyMuPDF, but only what any viewer shows or keeps: the text on
each page, each page's turn and shape, and where each bookmark goes.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pymupdf as fitz

from functional_tests.letters import box, letters_under, plain

_LABEL = re.compile(r"\bPage (\d+)\b")


def labels(path: Path) -> list[str]:
    """The label each page shows, such as "Page 3", in the file's order. "?" for a page with none."""
    with fitz.open(path) as doc:
        return [_label(page) for page in doc.pages()]


def _label(page: fitz.Page) -> str:
    match = _LABEL.search(page.get_text())
    return match[0] if match else "?"


def turns(path: Path) -> list[int]:
    """The turn the file stores for each page, as written: 450 stays 450.

    PyMuPDF's ``Page.rotation`` reduces it to 0–270, which would hide a file that stores 450. A page
    with no ``/Rotate`` of its own takes its parent's, as every viewer does.
    """
    with fitz.open(path) as doc:
        return [_stored_turn(doc, page.xref) for page in doc.pages()]


def _stored_turn(doc: fitz.Document, xref: int) -> int:
    while xref:
        kind, value = doc.xref_get_key(xref, "Rotate")
        if kind == "int":
            return int(value)
        kind, parent = doc.xref_get_key(xref, "Parent")
        xref = int(parent.split()[0]) if kind == "xref" else 0
    return 0


def shapes(path: Path) -> list[str]:
    """Each page's shape as a viewer shows it, turn included: "tall" or "wide"."""
    with fitz.open(path) as doc:
        return ["wide" if page.rect.width > page.rect.height else "tall" for page in doc.pages()]


def bookmarks(path: Path) -> list[tuple[str, str]]:
    """Each bookmark's title and the label of the page it goes to, in the outline's order."""
    with fitz.open(path) as doc:
        pages = [_label(page) for page in doc.pages()]
        return [(title, pages[number - 1] if 1 <= number <= len(pages) else "nowhere")
                for _level, title, number, *_rest in doc.get_toc(simple=False)]


def bookmarks_astray(path: Path) -> list[tuple[str, str]]:
    """Each bookmark that goes to a page other than the one with its name: its title, and the label
    of the page it goes to. Empty when every bookmark goes to its page."""
    return [(title, page) for title, page in bookmarks(path) if title != page]


def bookmark_pages(path: Path) -> dict[str, int]:
    """Each bookmark's title and the position of the page it goes to, from 1. It tells two copies of a
    page apart, which show the same label."""
    with fitz.open(path) as doc:
        return {title: number for _level, title, number, *_rest in doc.get_toc(simple=False)}


def page_reads(path: Path, page: int) -> str:
    """The text of a page, without spaces."""
    with fitz.open(path) as doc:
        return plain(doc[page - 1].get_text())


def marks_on_paper(path: Path, page: int) -> dict[str, tuple[int, int]]:
    """The highlights and text boxes on a page, by the words that each is on or has, without spaces. Each is with its
    top left corner, in points from the corner of the paper, whatever part of it shows."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        sheet.set_rotation(0)
        x, y = sheet.cropbox_position
        marks = [(annot.info["content"] if annot.type[0] == fitz.PDF_ANNOT_FREE_TEXT
                  else letters_under(path, page, [box(*annot.rect)]), annot.rect) for annot in sheet.annots()]
        return {words: (round(rect.x0 + x), round(rect.y0 + y)) for words, rect in marks}


def marks_of(path: Path, page: int) -> list[str]:
    """The kind of each mark on a page, such as "Square" for a rectangle."""
    with fitz.open(path) as doc:
        return [annot.type[1] for annot in doc[page - 1].annots()]


def places_on_paper(path: Path, page: int) -> dict[str, list[fitz.Rect]]:
    """Where the marks and the stamps on a page are, in points from the corner of the paper: by the kind of a mark, such
    as "Square" for a rectangle, or by the word of a stamp."""
    found: dict[str, list[fitz.Rect]] = {}
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        corner = (*sheet.cropbox_position, *sheet.cropbox_position)
        for annot in sheet.annots():
            found.setdefault(annot.type[1], []).append(annot.rect + corner)
        for *place, word, _block, _line, _number in sheet.get_text("words"):
            if word in ("CONFIDENTIAL", "DRAFT"):
                found.setdefault(word, []).append(fitz.Rect(place) + corner)
    return found


def as_shown(path: Path, page: int) -> list[tuple[str, str, fitz.Rect]]:
    """Each line of a page as a viewer shows it, those of marks and fields too: its words, how it reads, and where it
    is, in points from the top left corner of the page. It reads "upright", "down", "upside down", "up" or at an angle,
    such as "45", which is from the lower left to the upper right."""
    lines = []
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        turn = sheet.rotation_matrix
        for block in sheet.get_text("dict")["blocks"]:
            for line in block.get("lines", ()):
                x, y = fitz.Point(line["dir"]) * fitz.Matrix(turn.a, turn.b, turn.c, turn.d, 0, 0)
                angle = round(math.degrees(math.atan2(-y, x))) % 360
                reads = {0: "upright", 270: "down", 180: "upside down", 90: "up"}.get(angle, str(angle))
                words = "".join(span["text"] for span in line["spans"]).strip()
                lines.append((words, reads, fitz.Rect(line["bbox"]) * turn))
    return lines


def text_boxes(path: Path, page: int) -> list[str]:
    """What each text box on a page shows, without spaces: the words that its drawing has room for."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        return [plain(annot.get_text()) for annot in sheet.annots() if annot.type[0] == fitz.PDF_ANNOT_FREE_TEXT]


def stored(path: Path, name: str) -> str:
    """The answer that the file has for a form field on its first page."""
    with fitz.open(path) as doc:
        [answer] = [str(field.field_value) for field in doc[0].widgets() if field.field_name == name]
        return answer


def highlight_notes(path: Path) -> list[str]:
    """The note of each highlight, page by page."""
    with fitz.open(path) as doc:
        return [annot.info["content"] for page in doc.pages() for annot in page.annots()
                if annot.type[0] == fitz.PDF_ANNOT_HIGHLIGHT]
