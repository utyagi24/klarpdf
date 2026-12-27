"""KlarPDF's redaction marks in a file (M217.2).

The bridge marks and applies in two calls, and keeps nothing between them. So the marks are in a file: the marked copy
(``docs/redaction-scope.md``, decision ``bridge-marked-copy``). Each is the PDF's own kind of redaction mark (ISO
32000-1, 12.5.6.23), which other programs can apply too. On the page it is a red outline, and the words under it can
still be read.

**Its sign.** A mark that KlarPDF wrote has the key ``KlarPDF.Mark``. A file with such a mark is a marked copy.

**It does not hold the words it is for.** The page has them. The mark keeps the points that its letters stand on. With
those, a later call can say what the mark covers besides them (:func:`flags_in`), also when pages were moved or turned
in the meantime.
"""

from __future__ import annotations

import math
from collections import defaultdict
from itertools import groupby
from typing import TYPE_CHECKING, Literal, NamedTuple, get_args

import pymupdf as fitz

from klarpdf.model.apply_marks import of_kind
from klarpdf.model.crops import from_file
from klarpdf.model.find_text import ReadPage
from klarpdf.model.foreign_annots import ForeignDeletion, apply_foreign_edits
from klarpdf.model.mark_ids import new_mark_id, page_mark_ids
from klarpdf.model.page_letters import SAME_PLACE, union
from klarpdf.model.page_parts import PageParts
from klarpdf.model.redact_page import moved
from klarpdf.model.redaction_marks import Mark, Marking, bare_word
from klarpdf.model.redaction_warnings import Flags

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator, Mapping, Sequence

    from klarpdf.model.page_letters import LetterId
    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Point, Quad

_mupdf = fitz.mupdf
_SIGN = "KlarPDF.Mark"
#: The line around a mark, in points. A viewer draws nothing of a mark outside its box, so the box has room for it.
_LINE, _ROOM = 0.7, 1.0

PartOf = Literal["Word", "TagWord"]
#: Where a letter stands, in the file's own measure, and which one it is of the letters that stand there.
Spot = tuple[float, float, int]


class MarkInFile(NamedTuple):
    """A redaction mark that a file holds."""

    #: Its lasting ID (:mod:`klarpdf.model.mark_ids`).
    id: str
    #: Its page, counted from 0.
    page: int
    #: What it covers, on the unturned page.
    outlines: tuple[Quad, ...]
    #: KlarPDF wrote it.
    ours: bool
    #: Where the letters stand that it is for. ``None`` for an area, and for a mark of another program.
    spots: tuple[Spot, ...] | None = None
    #: Its match is only a part of a longer word: one that the page shows, or one that a tag gives screen readers.
    part_of: PartOf | None = None


def write_marks(doc: fitz.Document, marks: Mapping[int, Sequence[Mark]]) -> dict[int, list[str]]:
    """Write ``marks`` into ``doc``, by page, counted from 0. Returns the ID of each, in the same order."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    ids: dict[int, list[str]] = {}
    for number, some in marks.items():
        page = doc[number]
        to_file = from_file(page)
        to_file.invert()
        letters = _Letters(page)
        items = _mupdf.pdf_dict_gets(_mupdf.pdf_new_indirect(pdf, page.xref, 0), "Annots")
        # Two pages can share one list, so this page gets its own.
        items = (_mupdf.pdf_deep_copy_obj(_mupdf.pdf_resolve_indirect(items)) if _mupdf.pdf_is_array(items)
                 else _mupdf.pdf_new_array(pdf, len(some)))
        ids[number] = [new_mark_id() for _mark in some]
        for mark, mark_id in zip(some, ids[number], strict=True):
            xref = _write(doc, page.xref, [moved(outline, to_file) for outline in mark.outlines], mark_id,
                          _about(mark, letters))
            _mupdf.pdf_array_push(items, _mupdf.pdf_new_indirect(pdf, xref, 0))
        _mupdf.pdf_dict_puts(_mupdf.pdf_new_indirect(pdf, page.xref, 0), "Annots", items)
    _mupdf.pdf_sync_open_pages(pdf)
    return ids


def _about(mark: Mark, letters: _Letters) -> str:
    """What ``mark`` keeps about its match. An area has none."""
    if mark.is_area:
        return "<<>>"
    numbers = " ".join(f"{x:.4f} {y:.4f} {which}" for x, y, which in letters.spots(mark.own))
    word: PartOf = "TagWord" if mark.found is not None and mark.found.in_tag else "Word"
    return f"<</Letters[{numbers}]{f'/PartOf/{word}' if mark.inside else ''}>>"


def _write(doc: fitz.Document, page: int, outlines: Sequence[Quad], mark_id: str, about: str) -> int:
    """Write one mark, and give its number. ``outlines`` are in the file's own measure."""
    x0, y0, x1, y1 = union((x, y, x, y) for outline in outlines for x, y in outline)
    box = _numbers((x0 - _ROOM, y0 - _ROOM), (x1 + _ROOM, y1 + _ROOM))
    lines = "".join(f"{_numbers(ul)} m {_numbers(ur)} l {_numbers(lr)} l {_numbers(ll)} l s\n"
                    for ul, ur, ll, lr in outlines)
    shows, xref = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(shows, f"<</Type/XObject/Subtype/Form/BBox[{box}]/Resources<<>>>>")
    doc.update_stream(shows, f"1 0 0 RG {_LINE} w\n{lines}".encode())
    corners = " ".join(_numbers(*outline) for outline in outlines)   # in the order that Acrobat writes them in
    doc.update_object(xref, f"<</Type/Annot/Subtype/Redact/P {page} 0 R/Rect[{box}]/QuadPoints[{corners}]/F 4"
                            f"/C[1 0 0]/IC[0 0 0]"   # red for now, and black once it is applied
                            f"/NM{fitz.get_pdf_str(mark_id)}/{_SIGN}{about}/AP<</N {shows} 0 R>>>>")
    return int(xref)


def _numbers(*points: Point) -> str:
    return " ".join(f"{x:.4f} {y:.4f}" for x, y in points)


def marks_in(doc: fitz.Document) -> list[MarkInFile]:
    """The redaction marks that ``doc`` holds, those of another program too."""
    found = []
    for number in range(doc.page_count):
        if parts := [*of_kind(doc, number, "Redact")]:
            ids = page_mark_ids(parts[0].page)   # none for a mark that is written in the page's own list (#677)
            for part in parts:
                outlines = tuple(shape for _box, shape in part.shapes())
                found.append(MarkInFile(ids.get(part.xref, ""), number, outlines, *_kept(part)))
    return found


def _kept(part: Part) -> tuple[bool, tuple[Spot, ...] | None, PartOf | None]:
    """Whether KlarPDF wrote this mark, and what the mark keeps about its match."""
    about = _mupdf.pdf_dict_gets(part.object, _SIGN)
    if not _mupdf.pdf_is_dict(about):
        return False, None, None
    letters = _mupdf.pdf_dict_gets(about, "Letters")
    if not _mupdf.pdf_is_array(letters):
        return True, None, None
    numbers = [_mupdf.pdf_array_get_real(letters, n) for n in range(_mupdf.pdf_array_len(letters))]
    spots = tuple((x, y, int(which)) for x, y, which in zip(*[iter(numbers)] * 3, strict=False))
    word = _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(about, "PartOf"))
    return True, spots, next((one for one in get_args(PartOf) if one == word), None)


def take_out(doc: fitz.Document, marks: Iterable[MarkInFile]) -> None:
    """Take ``marks`` out of ``doc``. What is under them stays."""
    for number, some in _by_page(marks):
        apply_foreign_edits(doc[number], tuple(ForeignDeletion(one.id) for one in some))


def flags_in(doc: fitz.Document, marks: Iterable[MarkInFile]) -> list[Flags]:
    """What is to be said about each of ``marks``, all those of ``doc``, one by one and page by page. About an area and
    a mark of another program, there is nothing."""
    flags = []
    for number, some in _by_page(marks):
        letters = _Letters(doc[number])
        own = [letters.at(one.spots or ()) for one in some]
        made = [Mark(one.outlines, own=mine, is_area=one.spots is None) for one, mine in zip(some, own, strict=True)]
        for one, mark in zip(some, letters.marking.flagged(made), strict=True):
            # The mark cannot say what it was for: it does not hold the words.
            gone = "" if one.spots and not mark.own else None
            inside = letters.word_of(mark, one.part_of) if one.part_of and gone is None else None
            flags.append(Flags(number, inside, mark.also_covers, gone))
    return flags


def words_of(doc: fitz.Document, marks: Iterable[MarkInFile]) -> list[str]:
    """The words that each of ``marks`` is for, page by page. For an area and a mark of another program, those that show
    under it."""
    words = []
    for number, some in _by_page(marks):
        letters = _Letters(doc[number])
        for one in some:
            mark = Mark(one.outlines, own=letters.at(one.spots or ()))
            found = letters.word_of(mark, one.part_of or "Word") if one.spots is not None else None
            words.append(found or letters.marking.words_under(mark))
    return words


def _by_page(marks: Iterable[MarkInFile]) -> Iterator[tuple[int, list[MarkInFile]]]:
    for number, some in groupby(sorted(marks, key=lambda one: one.page), key=lambda one: one.page):
        yield number, list(some)


class _Letters:
    """The letters of ``page``, by where they stand."""

    def __init__(self, page: fitz.Page) -> None:
        self._read = ReadPage(PageParts(page))
        self._from_file = from_file(page)
        self.marking = Marking(self._read)
        #: The letters in each square of the page, a point wide, in reading order.
        self._squares: dict[tuple[int, int], list[LetterId]] = defaultdict(list)
        #: The part of the page that each letter is in, and its number there.
        self._number: dict[LetterId, tuple[Part, int]] = {}
        for part in self._read.parts.parts:
            for i, one in enumerate(self._read.of(part).letters.ids):
                self._squares[math.floor(one[1][0]), math.floor(one[1][1])].append(one)
                self._number.setdefault(one, (part, i))

    def _near(self, x: float, y: float) -> list[LetterId]:
        """The letters that stand at one point."""
        squares = {(math.floor(x + dx), math.floor(y + dy)) for dx in (-SAME_PLACE, SAME_PLACE)
                   for dy in (-SAME_PLACE, SAME_PLACE)}
        near = dict.fromkeys(one for square in sorted(squares) for one in self._squares.get(square, ())
                             if math.dist(one[1], (x, y)) < SAME_PLACE)
        return list(near)

    def spots(self, letters: Iterable[LetterId]) -> Iterator[Spot]:
        """Where ``letters`` stand."""
        for one in sorted(letters, key=lambda one: (one[1][1], one[1][0], one)):
            at = fitz.Point(one[1]) * ~self._from_file
            yield at.x, at.y, self._near(*one[1]).index(one)

    def at(self, spots: Iterable[Spot]) -> frozenset[LetterId]:
        """The letters that stand at ``spots``. One that is gone is left out."""
        found = set()
        for x, y, which in spots:
            at = fitz.Point(x, y) * self._from_file
            found.update(self._near(at.x, at.y)[which:which + 1])
        return frozenset(found)

    def word_of(self, mark: Mark, word: PartOf) -> str | None:
        """The words that the match of ``mark`` is in. For a match in a tag, that is all the words of the tag: the mark
        covers what the tag stands for, and does not say which of its words was found."""
        found = [self._number[one] for one in mark.own]
        if found:
            part = min(found, key=lambda one: one[1])[0]
            words = self._read.of(part).words_around({i for one, i in found if one is part}, in_tag=word == "TagWord")
        else:   # the tag stands for a drawing
            words = next((tag.words for part in self._read.page_itself for tag in self._read.of(part).tags.in_place
                          if tag.drawing and any(math.dist(outline[0], tag.drawing[:2]) < SAME_PLACE
                                                 for outline in mark.outlines)), None)
        return bare_word(words) if words else None
