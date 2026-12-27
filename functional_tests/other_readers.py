"""A saved file as two other PDF programs read it: Poppler and pypdf (M212, decision 17).

Neither shares PDF code with KlarPDF, which reads and writes with PyMuPDF. So when both read a saved
file as KlarPDF does, another reader sees the same file. Poppler is the PDF code behind most Linux
PDF readers; its command-line tools are used here. pypdf is a Python library, in the development
lock. No new install is needed (the owner, 2026-12-22): Poppler is on GitHub's Linux machine and in
WSL, and not on GitHub's Windows machine, where only pypdf reads the file.

Each reader gives the same four things ``saved_file.py`` gives for KlarPDF: the label each page
shows, each page's turn, each page's shape as shown, and where each bookmark goes.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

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


def poppler_installed() -> bool:
    """Whether Poppler's three tools used here are on PATH."""
    return all(shutil.which(tool) for tool in ("pdfinfo", "pdftotext", "pdftohtml"))


def _run(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=True, encoding="utf-8").stdout


def poppler(path: Path) -> Reading:
    """The file as Poppler reads it: ``pdfinfo`` for each page's size and turn, ``pdftotext`` for
    each page's text, and ``pdftohtml -xml`` for the bookmarks."""
    info = _run("pdfinfo", "-f", "1", "-l", "9999", str(path))
    sizes = {int(n): (float(w), float(h))
             for n, w, h in re.findall(r"^Page +(\d+) size: +([\d.]+) x ([\d.]+)", info, re.MULTILINE)}
    rots = {int(n): int(r) for n, r in re.findall(r"^Page +(\d+) rot: +(\d+)", info, re.MULTILINE)}
    pages = re.search(r"^Pages: +(\d+)", info, re.MULTILINE)
    assert pages is not None, f"pdfinfo gave no page count: {info}"
    count = int(pages[1])
    labels = [_label(_run("pdftotext", "-f", str(n), "-l", str(n), str(path), "-")) for n in range(1, count + 1)]
    turns = [rots[n] for n in range(1, count + 1)]
    shapes = [_shape(*sizes[n], rots[n]) for n in range(1, count + 1)]
    xml = _run("pdftohtml", "-xml", "-i", "-q", "-stdout", str(path))
    outline = ElementTree.fromstring(xml).find("outline")
    bookmarks = []
    if outline is not None:
        for item in outline.iter("item"):
            number = int(item.get("page", "0"))
            bookmarks.append(((item.text or "").strip(), labels[number - 1] if 1 <= number <= count else "nowhere"))
    return Reading("Poppler", labels, turns, shapes, bookmarks)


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
