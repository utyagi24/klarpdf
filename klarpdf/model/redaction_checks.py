"""Checks a file after a redaction, before anyone gets it (M215.5; ``docs/redaction-scope.md``, "Checks").

They read the file as it was written, and compare it with the document as it was. None of them needs the words that
were redacted:

* No text is left under a mark, but for the words that the mark asks for. Two programs look: MuPDF, which took it out,
  and PDFium, which did not.
* The text beside the marks is still there.
* No comment, form field or link is left under a mark.
* Each mark is painted: every point inside its edge has its colour, or shows the words that the mark asks for.
* The file is clean: no part that nothing points to, no earlier version, and nothing after its end.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.apply_marks import item_of
from klarpdf.model.crops import from_file
from klarpdf.model.mark_words import PutIn
from klarpdf.model.page_items import kind_of
from klarpdf.model.page_letters import box_outline, drawn_letters, drawn_text
from klarpdf.model.page_parts import Part, parts_of
from klarpdf.model.page_text import shown_area
from klarpdf.model.redact_page import GO_WHOLE, links_under, painted
from klarpdf.model.redaction_marks import Outlines
from klarpdf.model.second_reader import SecondReader

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator, Mapping, Sequence

    from klarpdf.model.apply_marks import Item
    from klarpdf.model.redact_page import Area
    from klarpdf.model.tuples import Point, Quad

_mupdf = fitz.mupdf
_What = Literal["text under a mark", "no text beside a mark", "an item under a mark", "a mark is not painted",
                "PDFium reads text under a mark", "PDFium cannot read it", "a part that nothing uses",
                "an earlier version", "something after the end"]


#: A mark is drawn at this scale. It is larger when the mark would be fewer points across than this, and smaller when it
#: would have more points in all.
_SCALE, _ACROSS, _POINTS = 2, 8, 4_000_000
#: How far a letter may have moved, in points. It moves a little when its page is written again. The most that was
#: measured on 1,065 files is a tenth of this.
_MOVED = 0.01
_END = re.compile(rb"startxref\s+\d+\s+%%EOF\s*\Z")
_POINTER = re.compile(r"\b(\d+) \d+ R\b")
#: The parts that hold other parts, and the list of all parts. Nothing points to them.
_OF_THE_FILE = ("/ObjStm", "/XRef")


#: What each fault means, for the reader.
_SAYS: dict[_What, str] = {
    "text under a mark": "there is still text under a mark",
    "no text beside a mark": "some text that is not under a mark is gone",
    "an item under a mark": "there is still a comment, a form field or a link under a mark",
    "a mark is not painted": "a mark does not cover all of its place",
    "PDFium reads text under a mark": "a second PDF program still reads text under a mark",
    "PDFium cannot read it": "the second PDF program cannot read the page",
    "a part that nothing uses": "the file still holds a part that nothing uses",
    "an earlier version": "the file still holds an earlier version of the document",
    "something after the end": "the file has something after its end",
}


class Fault(NamedTuple):
    """What a check found."""

    what: _What
    #: The page, counted from 0. ``None`` when it is about the whole file.
    page: int | None = None

    @property
    def sentence(self) -> str:
        """What it means, for the reader."""
        said = _SAYS[self.what]
        return f"{said[0].upper()}{said[1:]}." if self.page is None else f"Page {self.page + 1}: {said}."


def faults_in(data: bytes, password: str | None, before: fitz.Document, areas: Mapping[int, Sequence[Area]],
              removed: Sequence[Item]) -> list[Fault]:
    """What is wrong with the file that ``data`` was read from. ``before`` is the document without the redaction. It has
    ``areas`` on its pages, and the items in ``removed`` were said to go."""
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        doc.authenticate(password or "")
        faults = [Fault(what) for what in _in_file(doc, data)]
        second = SecondReader(doc, password)
        for number in range(before.page_count):
            page, old = doc[number], before[number]
            here = areas.get(number, ())
            outlines = Outlines(area.outline for area in here)
            words = _Places()
            if here:
                marks = _MarksOnly(page, here)
                words = marks.letters
                faults += (Fault(what, number) for what in _under(page, here, outlines, marks))
                faults += (Fault(what, number) for what in _read_by(second, page, outlines, marks.read_by_the_second()))
            faults += (Fault(what, number) for what in _text(page, old, outlines, removed, words))
        return faults
    finally:
        doc.close()


def faults_in_file(data: bytes, password: str | None) -> list[Fault]:
    """What is wrong with the file that ``data`` was read from, apart from its pages: is it a clean one?"""
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        doc.authenticate(password or "")
        return [Fault(what) for what in _in_file(doc, data)]
    finally:
        doc.close()


# ---- the text --------------------------------------------------------------------------------------


def _text(page: fitz.Page, old: fitz.Page, marks: Outlines, removed: Sequence[Item],
          words: _Places) -> Iterator[_What]:
    """Compares the text of ``page`` with what ``old`` had. ``words`` are those that its ``marks`` ask for."""
    number = page.number
    gone = {item for item in removed if number in item.pages}
    if not marks.all and _all_text(page) == _all_text(old):
        return
    under, beside = _Places(), _Places()
    for char, at, ink in _letters(old, gone, that_show=True):
        (under if marks.any_over(ink) else beside).add(char, at)
    now = list(_letters(page, gone))
    in_file = _Places()
    for char, at, _ink in now:
        in_file.add(char, at)
    # Text can lie twice on a page: as print, and as a hidden copy with other shapes. Both go when a mark touches one.
    if not all(in_file.has(char, at) or under.has(char, at) for char, at in beside.all):
        yield "no text beside a mark"
    # One that stood right beside a mark can have moved into it.
    if any(marks.any_over(ink) and not beside.has(char, at) and not words.has(char, at) for char, at, ink in now):
        yield "text under a mark"


class _Places:
    """Which letters are where. It does not count them: when the same letter comes twice in one place, MuPDF can read it
    once."""

    def __init__(self) -> None:
        self.all: list[tuple[str, Point]] = []
        self._places: dict[tuple[str, int, int], list[Point]] = defaultdict(list)

    def add(self, char: str, at: Point) -> None:
        self.all.append((char, at))
        self._places[char, math.floor(at[0]), math.floor(at[1])].append(at)

    def has(self, char: str, at: Point) -> bool:
        across, down = map(math.floor, at)
        return any(math.dist(at, place) <= _MOVED for x in (-1, 0, 1) for y in (-1, 0, 1)
                   for place in self._places.get((char, across + x, down + y), ()))


def _all_text(page: fitz.Page) -> list[str]:
    """Quick to read, and enough to see that a page has changed nothing."""
    return [drawn_text(part) for part in _parts(page, set())]


def _letters(page: fitz.Page, gone: set[Item], *, that_show: bool = False) -> Iterator[tuple[str, Point, Quad]]:
    """The letters of ``page`` that have ink, and those its items show, but for the ones that are ``gone``."""
    for part in _parts(page, gone):
        for char, at, ink in drawn_letters(part, in_view=that_show or part.annot is not None):
            if not char.isspace():
                yield char, at, ink


def _parts(page: fitz.Page, gone: set[Item]) -> Iterator[Part]:
    yield Part("page", page, every_layer=True)
    for part in parts_of(page):
        if part.annot is not None and kind_of(part) not in GO_WHOLE and item_of(part) not in gone:
            yield part


def _read_by(second: SecondReader, page: fitz.Page, marks: Outlines, words: _Places) -> Iterator[_What]:
    """What PDFium reads under a mark, besides the ``words`` that it asks for. The two programs do not measure a letter
    quite the same, and one that stands beside a mark can reach a little into it for PDFium. So the middle of the letter
    counts."""
    letters = _middles(second, page.number)
    if letters is None:
        yield "PDFium cannot read it"
    elif any(marks.any_over((middle,) * 4) and not words.has(char, middle) for char, middle in letters):
        yield "PDFium reads text under a mark"


def _middles(second: SecondReader, number: int) -> list[tuple[str, Point]] | None:
    """Each letter that PDFium reads on page ``number``, and the middle of its ink."""
    text = second.text(number)
    if text is None:
        return None
    boxes = second.boxes(number, [n for n, char in enumerate(text) if not char.isspace()])
    return [(text[n], ((x0 + x1) / 2, (y0 + y1) / 2)) for n, (x0, y0, x1, y1) in boxes.items()]


# ---- the marks -------------------------------------------------------------------------------------


class _MarksOnly:
    """``page`` with nothing on it but the marks: how it would look, and the letters of the words that they ask for."""

    def __init__(self, page: fitz.Page, areas: Sequence[Area]) -> None:
        self._page = page
        self._areas = areas
        self._to_file = from_file(page)
        self._to_file.invert()
        self._has_words = any(area.look is not None for area in areas)
        self.letters = _Places()
        own = _mupdf.pdf_page_from_fz_page(page.this).obj()
        before = {key: _mupdf.pdf_dict_gets(own, key) for key in ("Contents", "Resources")}
        # The page's own list says what its colours look like.
        names = _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name("Resources"))
        self._draw_on(page, _mupdf.pdf_copy_dict(names))
        try:
            self.drawing = _drawing(page)
            if self._has_words:
                for char, at, _ink in drawn_letters(Part("page", page, every_layer=True)):
                    self.letters.add(char, at)
        finally:
            for key, value in before.items():
                _mupdf.pdf_dict_puts(own, key, value)

    def _draw_on(self, page: fitz.Page, resources: Any) -> None:
        """Have ``page`` draw the marks, and nothing else."""
        doc = page.parent
        own = _mupdf.pdf_page_from_fz_page(page.this).obj()
        pdf = _mupdf.pdf_get_bound_document(own)
        _mupdf.pdf_dict_dels(resources, "XObject")
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, painted(self._areas, self._to_file, resources, PutIn(pdf)))
        _mupdf.pdf_dict_puts(own, "Contents", _mupdf.pdf_new_indirect(pdf, xref, 0))
        _mupdf.pdf_dict_puts(own, "Resources", resources)

    def read_by_the_second(self) -> _Places:
        """The letters that PDFium reads on the marks, by the middle of each. It reads them in a file with only this
        page."""
        letters = _Places()
        if self._has_words:
            doc = fitz.open()
            page = doc.new_page()
            pdf = _mupdf.pdf_document_from_fz_document(doc.this)
            own, copy = (_mupdf.pdf_page_from_fz_page(one.this).obj() for one in (self._page, page))
            for key in ("MediaBox", "CropBox", "Rotate", "UserUnit"):
                value = _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name(key))
                _mupdf.pdf_dict_puts(copy, key, _mupdf.pdf_graft_object(pdf, value))
            page = doc.reload_page(page)
            self._draw_on(page, _mupdf.pdf_new_dict(pdf, 1))
            for char, middle in _middles(SecondReader(doc), 0) or ():
                letters.add(char, middle)
            doc.close()
        return letters


def _under(page: fitz.Page, areas: Sequence[Area], outlines: Outlines, marks: _MarksOnly) -> Iterator[_What]:
    """Looks at the items of ``page``, and at how the marks are painted."""
    shapes = (shape for part in parts_of(page) if part.annot is not None for _box, shape in part.shapes())
    if any(map(outlines.any_over, shapes)) or any(links_under(page, areas)):
        yield "an item under a mark"
    drawn = _drawing(page)
    shown = box_outline(shown_area(page))   # nothing is drawn outside it
    if not all(_same_inside(drawn, marks.drawing, area.outline, shown) for area in areas):
        yield "a mark is not painted"


def _drawing(page: fitz.Page) -> fitz.DisplayList:
    """What the page itself draws, with every layer on, read once so that it can be drawn in pieces."""
    drawing = fitz.DisplayList(_mupdf.FzRect(_mupdf.FzRect.Fixed_INFINITE))
    into = _mupdf.fz_new_list_device(drawing.this)
    Part("page", page, every_layer=True).draw(into)
    _mupdf.fz_close_device(into)
    return drawing


def _same_inside(drawn: fitz.DisplayList, marks_only: fitz.DisplayList, outline: Quad, shown: Quad) -> bool:
    """Do the two have the same colour at each point inside both ``outline`` and ``shown``, and does the second have one
    there?"""
    ul, ur, ll, lr = outline
    thinnest = min(math.dist(ul, ur), math.dist(ul, ll))
    if not thinnest:
        return True
    xs, ys = zip(*outline, strict=True)
    clip = fitz.Rect(min(xs), min(ys), max(xs), max(ys))
    scale = min(max(_SCALE, _ACROSS / thinnest), math.sqrt(_POINTS / clip.width / clip.height))
    one, other = (drawing.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=1, clip=clip)
                  for drawing in (drawn, marks_only))
    mark, page = ([(x * scale - one.x, y * scale - one.y) for x, y in (ul, ur, lr, ll)]
                  for ul, ur, ll, lr in (outline, shown))
    for row in range(one.height):
        first, last = zip(_inside(mark, row), _inside(page, row), strict=True)
        start, end = (one.stride * row + one.n * column for column in (max(first), min(last)))
        if start < end:
            colours = other.samples_mv[start:end]
            if colours != one.samples_mv[start:end] or min(colours[other.n - 1::other.n]) < 255:
                return False
    return True


def _inside(corners: Sequence[Point], row: int) -> tuple[int, int]:
    """The points of ``row`` that lie inside, with all the points around them: the first, and the one after the last.
    The points on the edge itself have a colour in between."""
    starts, ends = [0.0], [math.inf]
    for height in (row, row + 1):
        across = [x0 + (x1 - x0) * (height - y0) / (y1 - y0)
                  for (x0, y0), (x1, y1) in zip(corners, (*corners[1:], corners[0]), strict=True)
                  if y0 != y1 and min(y0, y1) <= height <= max(y0, y1)]
        if not across:
            return 0, 0
        starts.append(min(across))
        ends.append(max(across))
    return math.ceil(max(starts)) + 1, math.floor(min(ends)) - 1


# ---- the file --------------------------------------------------------------------------------------


def _in_file(doc: fitz.Document, data: bytes) -> Iterator[_What]:
    if "Prev" in doc.xref_get_keys(-1):
        yield "an earlier version"
    if not _END.search(data, max(0, len(data) - 100)):
        yield "something after the end"
    used: set[int] = set()
    found = _points_to(doc, -1)
    while found:
        number = found.pop()
        used.add(number)
        found |= _points_to(doc, number) - used
    rest = set(range(1, doc.xref_length())) - used
    if any(doc.xref_get_key(number, "Type")[1] not in _OF_THE_FILE for number in rest):
        yield "a part that nothing uses"


def _points_to(doc: fitz.Document, number: int) -> set[int]:
    """The numbers of the parts of the file that part ``number`` points to. A text can look like a pointer too."""
    return {int(one) for one in _POINTER.findall(doc.xref_object(number, compressed=True))
            if 0 < int(one) < doc.xref_length()}
