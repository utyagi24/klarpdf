"""A saved file as two other PDF programs read it: PDFium and pypdf (M212, decision 17; M217.5).

KlarPDF writes with PyMuPDF, and neither of the two shares code with it. So when both read a saved
file as KlarPDF does, another reader sees the same file. PDFium is the PDF engine of Chrome. KlarPDF
has it already, to check a redaction. pypdf is a Python library, in the development lock. So both are
there on every system.

Each reader gives the same four things ``saved_file.py`` gives for KlarPDF: the label each page
shows, each page's turn, each page's shape as shown, and where each bookmark goes.
"""

from __future__ import annotations

import ctypes
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pypdfium2
import pypdfium2.raw as pdfium_c
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, Destination, DictionaryObject, FloatObject, NameObject, TextStringObject

from functional_tests import saved_file
from functional_tests.letters import PASSWORD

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


def _pypdf(path: Path) -> PdfReader:
    """The file, unlocked if it has a password."""
    reader = PdfReader(path)
    assert not reader.is_encrypted or reader.decrypt(PASSWORD), f"{path.name} has another password"
    return reader


def pypdf(path: Path) -> Reading:
    """The file as pypdf reads it."""
    reader = _pypdf(path)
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
    with pypdfium2.PdfDocument(path, PASSWORD) as doc:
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


def attached_files(path: Path) -> list[tuple[str, bytes]]:
    """The files attached to the whole document, as PDFium lists them: the name and the content of each."""
    with pypdfium2.PdfDocument(path, PASSWORD) as doc:
        files = [doc.get_attachment(number) for number in range(doc.count_attachments())]
        return [(one.get_name(), bytes(one.get_data())) for one in files]


def signatures(path: Path) -> int:
    """How many signatures PDFium finds in a file."""
    with pypdfium2.PdfDocument(path, PASSWORD) as doc:
        return int(pdfium_c.FPDF_GetSignatureCount(doc))


@dataclass(frozen=True)
class Picture:
    """One picture as a page shows it. Its place is the left, top, right and bottom edge, in points from the top left
    corner of the page."""

    place: tuple[float, float, float, float]
    width: int
    height: int
    #: How light each point of it is, row by row.
    grey: bytes

    def at(self, x: float, y: float) -> int | None:
        """How light the picture is at a point of the page, or None beside it."""
        left, top, right, bottom = self.place
        if not (left < x < right and top < y < bottom):
            return None
        across, down = int((x - left) / (right - left) * self.width), int((y - top) / (bottom - top) * self.height)
        return self.grey[down * self.width + across]


def pictures(path: Path, page: int) -> list[Picture]:
    """The pictures on a page, in the order that it draws them, as PDFium takes them out of the file. Those that are cut
    off are whole here."""
    found = []
    with pypdfium2.PdfDocument(path, PASSWORD) as doc:
        sheet = doc[page - 1]
        for one in sheet.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)):
            left, bottom, right, top = one.get_bounds()
            picture = one.get_bitmap()
            colours = picture.n_channels
            samples = bytes(picture.buffer)[min(1, colours - 1)::colours] if picture.stride == (
                picture.width * colours) else b"".join(
                    bytes(picture.buffer[row * picture.stride:][:picture.width * colours])[min(1, colours - 1)::colours]
                    for row in range(picture.height))
            high = sheet.get_height()
            found.append(Picture((left, high - top, right, high - bottom), picture.width, picture.height, samples))
    return found


def links(path: Path) -> list[list[str]]:
    """Where the links on each page go, as pypdf reads them: ``page 3``, an address, or ``file`` and its name."""
    reader = _pypdf(path)

    def goes_to(link: DictionaryObject) -> str:
        action = link.get("/A", DictionaryObject()).get_object()
        if "/URI" in action:
            return str(action["/URI"])
        if action.get("/S") in ("/GoToR", "/Launch"):
            where = action["/F"].get_object()
            return f"file {where['/F'] if isinstance(where, DictionaryObject) else where}"
        place = link["/Dest"] if "/Dest" in link else action["/D"]
        if isinstance(place, str):
            named = reader.named_destinations.get(place)
            return "nowhere" if named is None else f"page {reader.get_destination_page_number(named) + 1}"
        return f"page {reader.get_page_number(place[0].get_object()) + 1}"

    return [[goes_to(one) for item in page.get("/Annots", ()) if (one := item.get_object())["/Subtype"] == "/Link"]
            for page in reader.pages]


def layers(path: Path) -> list[str]:
    """The names in the list of layers, as pypdf reads them."""
    held = _pypdf(path).root_object.get("/OCProperties")
    return [str(layer.get_object()["/Name"]) for layer in held["/OCGs"]] if held is not None else []


@dataclass(frozen=True)
class Tag:
    """One tag for screen readers that leads to something on page 1."""

    kind: str
    #: Its description, or "".
    says: str
    #: Where the thing is that it leads to: left, bottom, right and top, in points from the bottom left corner.
    place: tuple[float, ...] | None
    #: The kind of the annotation it leads to, or None for what the page itself draws.
    item: str | None


def tags(path: Path) -> list[Tag]:
    """The tags of page 1 that lead to something, in their order. pypdf reads the tags, and PDFium says where the page
    draws what they lead to."""
    drawn = _places_by_number(path)
    found = []

    def walk(tag: DictionaryObject) -> None:
        kids = tag.get("/K", [])
        for kid in kids if isinstance(kids, list) else [kids]:
            one = kid.get_object()
            if isinstance(one, int):
                found.append(Tag(tag["/S"], str(tag.get("/Alt", "")), drawn.get(one), None))
            elif one.get("/Type") == "/OBJR":
                item = one["/Obj"]
                place = tuple(float(edge) for edge in item["/Rect"])
                found.append(Tag(tag["/S"], str(tag.get("/Alt", "")), place, item["/Subtype"][1:]))
            else:
                walk(one)

    walk(_pypdf(path).root_object["/StructTreeRoot"])
    return found


def _places_by_number(path: Path) -> dict[int, tuple[float, ...]]:
    """Where page 1 draws each of its numbered pieces."""
    places = {}
    with pypdfium2.PdfDocument(path, PASSWORD) as doc:
        page = doc[0]
        for n in range(pdfium_c.FPDFPage_CountObjects(page)):
            piece = pdfium_c.FPDFPage_GetObject(page, n)
            number = pdfium_c.FPDFPageObj_GetMarkedContentID(piece)
            edges = [ctypes.c_float() for _ in range(4)]
            if number >= 0 and pdfium_c.FPDFPageObj_GetBounds(piece, *edges):
                places[number] = tuple(edge.value for edge in edges)
    return places


def replies(path: Path, page: int) -> list[tuple[str, str]]:
    """Each reply on a page, as pypdf reads it: what it says, and what the mark on the same page says that it answers.
    That is empty for a mark without a note, and "not on the page" when the mark is not there."""
    marks = {mark.idnum: mark.get_object() for mark in _pypdf(path).pages[page - 1].get("/Annots", ())}
    answered = {number: mark.raw_get("/IRT").idnum for number, mark in marks.items() if "/IRT" in mark}
    says = {number: str(mark.get("/Contents", "")) for number, mark in marks.items()}
    return [(says[number], says.get(to, "not on the page")) for number, to in answered.items()]


def reply_to_highlight(path: Path, *, page: int, by: str, says: str, at: tuple[float, float]) -> None:
    """Answer the first highlight on ``page`` with pypdf, as a person does in another PDF program, and save. ``at`` is
    the middle of the reply's icon, in points from the top left corner."""
    writer = PdfWriter(clone_from=path)
    sheet = writer.pages[page - 1]
    marks, x, y = sheet["/Annots"], at[0], float(sheet.cropbox.top) - at[1]
    highlight = next(mark for mark in marks if mark.get_object()["/Subtype"] == "/Highlight")
    marks.append(writer._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Text"),
        NameObject("/Rect"): ArrayObject([FloatObject(n) for n in (x - 10, y - 10, x + 10, y + 10)]),
        NameObject("/T"): TextStringObject(by),
        NameObject("/Contents"): TextStringObject(says), NameObject("/IRT"): highlight})))
    writer.write(path)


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
