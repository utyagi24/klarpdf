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
from functional_tests.redacted_file import changed_beside, corners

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


def parts_with(path: Path, *words: str) -> list[str]:
    """Each of ``words`` that any part of the file holds: in its text, in an answer, or anywhere else. A file can write
    a letter as it is, as a number of two digits, or with a zero before it."""
    with fitz.open(path) as doc:
        parts = [doc.xref_object(xref, compressed=True).encode() for xref in range(1, doc.xref_length())]
        parts += [doc.xref_stream(xref) or b"" for xref in range(1, doc.xref_length()) if doc.xref_is_stream(xref)]
    spelled = {word: (word.encode("latin-1"), word.encode("utf-16-be")) for word in words}
    return [word for word, codes in spelled.items()
            if any(code in part or code.hex().encode() in part.lower() for part in parts for code in codes)]


def pages_not_shown(path: Path) -> int:
    """How many pages are in the file and not in its list of pages, so that no program shows them."""
    with fitz.open(path) as doc:
        listed = {doc.page_xref(n) for n in range(doc.page_count)}
        pages = {xref for xref in range(1, doc.xref_length()) if doc.xref_get_key(xref, "Type") == ("name", "/Page")}
    return len(pages - listed)


def answers(path: Path, page: int) -> dict[str, str]:
    """The fields on a page, each with its answer."""
    with fitz.open(path) as doc:
        return {widget.field_name: widget.field_value for widget in doc[page - 1].widgets()}


def button_jumps_to(path: Path, page: int, name: str) -> int | None:
    """The page that the button ``name`` on ``page`` jumps to, or None when it does nothing."""
    with fitz.open(path) as doc:
        sheet = doc[page - 1]
        button = next(widget.xref for widget in sheet.widgets() if widget.field_name == name)
        if doc.xref_get_key(button, "A")[0] == "null":
            return None
        target = int(doc.xref_get_key(button, "A/D")[1].strip("[ ").split()[0])
        return [doc.page_xref(n) for n in range(doc.page_count)].index(target) + 1


def layers(path: Path) -> dict[str, str]:
    """The list of layers, each with "on" or "off"."""
    with fitz.open(path) as doc:
        off = doc.get_layer().get("off", [])
        return {layer["name"]: "off" if xref in off else "on" for xref, layer in doc.get_ocgs().items()}


def looks_different(path: Path, page: int, given: Path, given_page: int) -> fitz.Rect | None:
    """The box around all that looks different on a page than on a page of the file it came from, or None.

    The icons of sticky notes are left out. A note and its reply lie on top of each other in some files, and a new file
    does not have the reply (#606)."""
    with fitz.open(path) as doc, fitz.open(given) as old:
        was = old[given_page - 1]
        notes = [corners(annot.rect) for annot in was.annots() if annot.type[0] == fitz.PDF_ANNOT_TEXT]
        return changed_beside(was, doc[page - 1], notes)
