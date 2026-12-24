"""A page's drawn letters, one by one: what each is, where it is, and how it is painted (M213).

The search reads a page through this. It holds every letter the page draws, or one part of it, whether a viewer
shows it or not, and in the order MuPDF reads them. The letters are the drawn ones. Where a tag gives other words for
them, those are left out (``TEXT_IGNORE_ACTUALTEXT``, #579), and :mod:`klarpdf.model.tag_words` reads them.

:class:`~klarpdf.model.page_text.PageText` answers another question: which text is under a box.
"""

from __future__ import annotations

import math
from functools import cached_property
from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.page_text import box_outline, read_page, shown_area

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point, Quad

_mupdf = fitz.mupdf
#: The drawn letters, as ``extract_text`` reads them, but never the words a tag gives instead.
_DRAWN = fitz.TEXTFLAGS_TEXT | fitz.TEXT_IGNORE_ACTUALTEXT
#: How far a line's direction may be from level or upright, as a sine, before it counts as tilted. It only
#: takes up the rounding in a direction MuPDF worked out.
_LEVEL = 1e-3


class PageLetters:
    """The letters of ``page``, or of one ``part`` of it (:mod:`klarpdf.model.page_parts`).

    ``everything`` reads the text outside the visible area and the text the page cuts off too, as
    :func:`~klarpdf.model.page_text.read_page` does. ``inks`` gives each letter the box of its ink, in
    place of its ordinary box, which reaches above and below it.

    A letter is known by its number: its place in :attr:`chars`, :attr:`boxes` and the rest.
    """

    def __init__(self, page: fitz.Page, part: Part | None = None, *, everything: bool = True,
                 inks: bool = False) -> None:
        self.page = page
        self.part = part
        #: What a letter reads as in a line of text, where a tag gives one letter for that one letter: some
        #: fonts call a dash or a bracket by another letter's name (:mod:`klarpdf.model.tag_words`).
        self.read_as: dict[int, str] = {}
        #: A tag has corrected some of :attr:`chars`, so :meth:`text` is not the page's letters any more.
        self.mended = False
        flags = _DRAWN | (fitz.TEXT_ACCURATE_BBOXES if inks else 0)
        self._textpage = (read_page(page, flags, everything=everything) if part is None
                          else _read_part(part, flags, everything=everything))

    def text(self) -> str:
        """All the letters as one string. MuPDF writes it, so it is far quicker than :attr:`chars`."""
        buffer = fitz.mupdf.fz_new_buffer_from_stext_page(self._textpage.this)
        return str(buffer.fz_buffer_extract().decode("utf-8", "replace"))

    @cached_property
    def _read(self) -> _Read:
        return _Read(self._textpage)

    @property
    def chars(self) -> list[str]:
        """Each letter, as the page's fonts name it: one character."""
        return self._read.chars

    @property
    def boxes(self) -> list[Box]:
        """Each letter's box, on the unturned page."""
        return self._read.boxes

    @property
    def origins(self) -> list[Point]:
        """Where each letter stands on its line."""
        return self._read.origins

    @property
    def paints(self) -> list[tuple[int, int]]:
        """Each letter's colour, as ``0xRRGGBB``, and how solid it is, from 0 to 255. Text that is not
        painted at all has 0."""
        return self._read.paints

    @property
    def sizes(self) -> list[float]:
        """Each letter's font size."""
        return self._read.sizes

    @property
    def lines(self) -> list[range]:
        """The letters of each line, in reading order."""
        return self._read.lines

    def line_of(self, letter: int) -> range:
        """The line ``letter`` is on."""
        return self.lines[self._read.line_of[letter]]

    def number_of_line(self, letter: int) -> int:
        """Which of :attr:`lines` ``letter`` is on."""
        return self._read.line_of[letter]

    def direction_of(self, letter: int) -> Point:
        """The direction the line of ``letter`` runs in: ``(1, 0)`` for ordinary text."""
        return self._read.directions[self._read.line_of[letter]]

    def runs(self, letters: Iterable[int]) -> list[list[int]]:
        """``letters``, in order, as one list for each line they are on."""
        runs: list[list[int]] = []
        line = -1
        for i in letters:
            if self._read.line_of[i] != line:
                line = self._read.line_of[i]
                runs.append([])
            runs[-1].append(i)
        return runs

    def shapes(self, run: list[int]) -> list[tuple[Box, Quad]]:
        """The box and the outline of ``run``, letters of one line. The outline tilts with a line drawn at
        an angle, and covers only its letters (M208.2, #573)."""
        line = self._read.line_of[run[0]]
        along = self._read.directions[line]
        if min(abs(along[0]), abs(along[1])) < _LEVEL:
            box = union(self.boxes[i] for i in run)
            return [(box, box_outline(box))]
        first = self.lines[line].start
        outline = _around([self._quads[line][i - first] for i in run], along)
        box = union((x, y, x, y) for x, y in outline)
        return [(box, outline)]

    @cached_property
    def _quads(self) -> list[list[Quad]]:
        """Each line's letters as outlines. Read only for a page with a match on a tilted line."""
        lines: list[list[Quad]] = []
        for line in _text_lines(self._textpage):
            quads: list[Quad] = []
            for letter in line:
                quad = _corners(letter.m_internal.quad)
                quads.append(quads[-1] if quads and quad[0] == quad[1] else quad)   # as in _Read._add
            lines.append(quads)
        return lines


def _read_part(part: Part, flags: int, *, everything: bool) -> fitz.TextPage:
    """One reading of ``part``, as :func:`~klarpdf.model.page_text.read_page` reads a page."""
    area = fitz.INFINITE_RECT() if everything else fitz.Rect(shown_area(part.page))
    textpage = _mupdf.FzStextPage(_mupdf.FzRect(area.x0, area.y0, area.x1, area.y1))
    options = _mupdf.FzStextOptions(flags & ~fitz.TEXT_MEDIABOX_CLIP if everything else flags)
    device = _mupdf.fz_new_stext_device(textpage, options)
    part.draw(device)
    _mupdf.fz_close_device(device)
    return fitz.TextPage(textpage)


class _Read:
    """What a text page holds, as lists with one entry for each letter."""

    def __init__(self, textpage: fitz.TextPage) -> None:
        self.chars: list[str] = []
        self.boxes: list[Box] = []
        self.origins: list[Point] = []
        self.paints: list[tuple[int, int]] = []
        self.sizes: list[float] = []
        self.lines: list[range] = []
        self.line_of: list[int] = []
        self.directions: list[Point] = []
        empty: dict[int, int] = {}
        number = 0
        for block in textpage.extractRAWDICT()["blocks"]:
            for line in block.get("lines", []):
                start = len(self.chars)
                for span in line["spans"]:
                    paint = (span["color"], span["alpha"])
                    for char in span["chars"]:
                        self._add(char["c"], tuple(char["bbox"]), tuple(char["origin"]), paint,
                                  joined=len(self.chars) > start)
                    self.sizes += [span["size"]] * len(span["chars"])
                if len(self.chars) == start:
                    empty[number] = len(self.lines)
                self.lines.append(range(start, len(self.chars)))
                self.directions.append(tuple(line["dir"]))
                number += 1
        if empty:
            self._add_unsized(textpage, empty)
        for n, letters in enumerate(self.lines):
            self.line_of += [n] * len(letters)

    def _add(self, char: str, box: Box, origin: Point, paint: tuple[int, int], *, joined: bool = False) -> None:
        """Add a letter. ``joined``: it can be part of the shape of the letter before it.

        A font can spell one shape as several letters: the ``fi`` of ``first``. MuPDF gives the first of them the
        whole shape, and puts the others at its right edge, with no width. Each is where the shape is. An accent
        stored as a character of its own has no width either, and can stand just past its letter's edge. Its box
        reaches that far, or a redaction leaves the accent in the file.
        """
        if joined and (box[0] == box[2] or box[1] == box[3]):
            (x0, y0, x1, y1), (x, y) = self.boxes[-1], origin
            box, origin = (min(x0, x), min(y0, y), max(x1, x), max(y1, y)), self.origins[-1]
        self.chars.append(char)
        self.boxes.append(box)
        self.origins.append(origin)
        self.paints.append(paint)

    def _add_unsized(self, textpage: fitz.TextPage, empty: dict[int, int]) -> None:
        """Add the letters of size 0, and those squeezed to no width, at the end.

        PyMuPDF gives such a letter a line of its own, and leaves the letter out of it. Its place is the
        point it stands on. Letters at one height are one line again. So are letters straight above each
        other, unless two of them stand on one point: those have no room between them, so the next line starts.
        """
        line: list[tuple[str, Point]] = []
        stacked = False
        for number, letters in enumerate(_text_lines(textpage)):
            for letter in letters if number in empty else ():
                char, at = letter.m_internal.c, letter.m_internal.origin
                here = (at.x, at.y)
                if line:
                    last = line[-1][1]
                    if here[1] != last[1] and (stacked or here[0] != last[0]):
                        self._add_line(line)
                        line, stacked = [], False
                    else:
                        stacked = stacked or here == last
                line.append((chr(char), here))
        self._add_line(line)

    def _add_line(self, line: list[tuple[str, Point]]) -> None:
        start = len(self.chars)
        for char, (x, y) in line:
            self._add(char, (x, y, x, y), (x, y), (0, 0))
            self.sizes.append(0.0)
        self.lines.append(range(start, len(self.chars)))
        self.directions.append((1.0, 0.0))


def _text_lines(textpage: fitz.TextPage) -> Iterator[fitz.mupdf.FzStextLine]:
    """The lines of a text page as MuPDF holds them, in the order PyMuPDF gives them."""
    for block in textpage.this:
        if block.m_internal.type == fitz.mupdf.FZ_STEXT_BLOCK_TEXT:
            yield from block


def _corners(quad: fitz.mupdf.fz_quad) -> Quad:
    return ((quad.ul.x, quad.ul.y), (quad.ur.x, quad.ur.y), (quad.ll.x, quad.ll.y), (quad.lr.x, quad.lr.y))


def _around(quads: list[Quad], along: Point) -> Quad:
    """The outline around ``quads``, letters of one line that runs in the direction ``along``."""
    length = math.hypot(*along)
    ax, ay = along[0] / length, along[1] / length
    (left, right), (top, bottom) = reach([point for quad in quads for point in quad], (ax, ay))
    ul, ur, ll, lr = ((u * ax - v * ay, u * ay + v * ax)
                      for u, v in ((left, top), (right, top), (left, bottom), (right, bottom)))
    return (ul, ur, ll, lr)


def reach(points: Iterable[Point], along: Point) -> tuple[tuple[float, float], tuple[float, float]]:
    """From where to where ``points`` go along a line in the direction ``along``, and across it."""
    ax, ay = along
    lengthwise, across = zip(*((x * ax + y * ay, y * ax - x * ay) for x, y in points), strict=True)
    return (min(lengthwise), max(lengthwise)), (min(across), max(across))


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box that holds all of ``boxes``."""
    left, top, right, bottom = zip(*boxes, strict=True)
    return (min(left), min(top), max(right), max(bottom))
