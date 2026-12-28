"""A saved file as two other PDF programs read it: PDFium and pypdf (M212, decision 17; M217.5).

KlarPDF writes with PyMuPDF, and neither of the two shares code with it. So when both read a saved
file as KlarPDF does, another reader sees the same file. PDFium is the PDF engine of Chrome. KlarPDF
has it already, to check a redaction. pypdf is a Python library, in the development lock. So both are
there on every system.

Each reader gives the same four things ``saved_file.py`` gives for KlarPDF: the label each page
shows, each page's turn, each page's shape as shown, and where each bookmark goes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pypdfium2
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, Destination, DictionaryObject, FloatObject, NameObject, TextStringObject

from functional_tests import saved_file

_LABEL = re.compile(r"\bPage (\d+)\b")


@dataclass(frozen=True)
class Reading:
    """What one program reads in a file."""

    program: str
    labels: list[str]
    turns: list[int]
    shapes: list[str]
    bookmarks: list[tuple[str, str]]


def _label(text: str) -> str:
    match = _LABEL.search(text)
    return match[0] if match else "?"


def _shape(width: float, height: float, turn: int) -> str:
    wide = width > height
    return "wide" if wide != (turn % 180 == 90) else "tall"


def klarpdf(path: Path) -> Reading:
    """The file as KlarPDF's own PDF code reads it, to compare the others with."""
    return Reading("KlarPDF", saved_file.labels(path), saved_file.turns(path), saved_file.shapes(path),
                   saved_file.bookmarks(path))


def pypdf(path: Path) -> Reading:
    """The file as pypdf reads it."""
    reader = PdfReader(path)
    labels = [_label(page.extract_text()) for page in reader.pages]
    turns = [int(page.rotation) for page in reader.pages]
    shapes = [_shape(float(page.cropbox.width), float(page.cropbox.height), turn)
              for page, turn in zip(reader.pages, turns, strict=True)]

    def walk(items: list[object]) -> list[tuple[str, str]]:
        found: list[tuple[str, str]] = []
        for item in items:
            if isinstance(item, list):
                found += walk(item)
            elif isinstance(item, Destination):
                number = reader.get_destination_page_number(item)
                found.append((str(item.title), labels[number] if 0 <= number < len(labels) else "nowhere"))
        return found

    return Reading("pypdf", labels, turns, shapes, walk(list(reader.outline)))


def pdfium(path: Path) -> Reading:
    """The file as PDFium reads it. It works for one thread at a time, and a case that asks for this does no search in
    KlarPDF meanwhile."""
    with pypdfium2.PdfDocument(path) as doc:
        pages = [doc[number] for number in range(len(doc))]
        labels = [_label(page.get_textpage().get_text_range()) for page in pages]
        turns = [page.get_rotation() for page in pages]
        shapes = ["wide" if page.get_width() > page.get_height() else "tall" for page in pages]   # as it is shown
        bookmarks = []
        for bookmark in doc.get_toc():
            goes_to = bookmark.get_dest()
            number = goes_to.get_index() if goes_to else None
            bookmarks.append((bookmark.get_title(), "nowhere" if number is None else labels[number]))
        return Reading("PDFium", labels, turns, shapes, bookmarks)


def add_redaction_mark(path: Path, out: Path, *, page: int, at: Sequence[float]) -> None:
    """Put a redaction mark on ``page`` with pypdf, as a person does in another PDF program, and save to ``out``. ``at``
    is the left, top, right and bottom edge, in points from the top left corner."""
    writer = PdfWriter(clone_from=path)
    sheet = writer.pages[page - 1]
    left, top, right, bottom = at
    height = float(sheet.cropbox.top)
    mark = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Redact"),
        NameObject("/Rect"): ArrayObject([FloatObject(n) for n in (left, height - bottom, right, height - top)])})
    sheet[NameObject("/Annots")].append(writer._add_object(mark))
    writer.write(out)


def change_highlight_note(path: Path, out: Path, *, page: int, note: str) -> None:
    """Change the note of each highlight on ``page`` with pypdf, as a person does in another PDF
    program, and save to ``out``."""
    writer = PdfWriter(clone_from=path)
    marks = [mark.get_object() for mark in writer.pages[page - 1]["/Annots"]]
    highlights = [mark for mark in marks if mark["/Subtype"] == "/Highlight"]
    assert highlights, f"page {page} has no highlight"
    for mark in highlights:
        mark[NameObject("/Contents")] = TextStringObject(note)
    writer.write(out)
