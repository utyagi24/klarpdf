"""A page's drawn letters, one by one: what each is, where it is, and how it is painted (M213).

The search reads a page through this. It holds every letter the page draws, or one part of it, whether a viewer
shows it or not, and in the order MuPDF reads them. The letters are the drawn ones. Where a tag gives other words for
them, those are left out (``TEXT_IGNORE_ACTUALTEXT``, #579), and :mod:`klarpdf.model.tag_words` reads them. Where text
lies over other text, or a line is drawn in pieces, the lines are the ones the reader sees
(:mod:`klarpdf.model.text_over_text`, :mod:`klarpdf.model.line_in_pieces`).

:class:`~klarpdf.model.page_text.PageText` answers another question: which text is under a box.
"""

from __future__ import annotations

import math
from collections import Counter
from functools import cached_property
from itertools import accumulate, pairwise
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.line_in_pieces import added_space, in_one_piece, may_be_in_pieces
from klarpdf.model.page_text import box_outline, read_page, with_downward_text_right
from klarpdf.model.signs import with_signs_as_shown
from klarpdf.model.text_over_text import LEVEL, as_seen, on_another_line

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator, Sequence

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point, Quad

_mupdf = fitz.mupdf
#: The drawn letters, as ``extract_text`` reads them, but never the words a tag gives instead.
_DRAWN = fitz.TEXTFLAGS_TEXT | fitz.TEXT_IGNORE_ACTUALTEXT
#: A point on a page, to a tenth of a point.
Spot = tuple[int, int]
#: A letter, the point it stands on, and how many of the same letter the page has read there before it.
LetterId = tuple[str, "Point", int]
#: Two readings of one page place a letter this close, in points. MuPDF rounds the numbers when it writes a page again.
#: The most that this moved a letter, on 1,065 files, is a tenth of this.
SAME_PLACE = 0.02


class PageLetters:
    """The letters of ``page``, or of one ``part`` of it (:mod:`klarpdf.model.page_parts`).

    ``everything`` reads the text outside the visible area and the text the page cuts off too, as
    :func:`~klarpdf.model.page_text.read_page` does.

    A letter is known by its number: its place in :attr:`chars`, :attr:`boxes` and the rest.
    """

    def __init__(self, page: fitz.Page, part: Part | None = None, *, everything: bool = True) -> None:
        self.page = page
        self.part = part
        #: What a letter reads as in a line of text, where a tag gives one letter for that one letter: some
        #: fonts call a dash or a bracket by another letter's name (:mod:`klarpdf.model.tag_words`).
        self.read_as: dict[int, str] = {}
        #: The letters of :attr:`chars` that a tag has corrected, as the page's fonts name them. With any of them,
        #: :meth:`text` is not the page's letters any more.
        self.mended: dict[int, str] = {}
        self._everything = everything
        self._textpage = self._run(_DRAWN)

    def _run(self, flags: int) -> fitz.TextPage:
        return (read_page(self.page, flags, everything=self._everything) if self.part is None
                else _read_part(self.part, flags, everything=self._everything))

    def text(self) -> str:
        """All the letters as one string. MuPDF writes it, in its own lines, so it is far quicker than :attr:`chars`. A
        word printed twice is in it twice. A page that may have a line in pieces is read letter by letter."""
        if may_be_in_pieces(self._textpage.extractWORDS()):
            return "\n".join("".join(self.chars[line.start:line.stop]) for line in self.lines)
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
        """Each letter's box, on the unturned page. One that is printed twice has a box around both prints."""
        return self._read.boxes

    @cached_property
    def inks(self) -> list[Box]:
        """The box of each letter's ink. An ordinary box runs from the font's highest point to its lowest, so it reaches
        above and below the ink.

        One more reading of the page. It gives the same letters in the same order, which is how each is paired with its
        ink. If the two ever disagree, each letter has its own box.
        """
        drawn = _Read(self._run(_DRAWN | fitz.TEXT_ACCURATE_BBOXES), as_drawn=True)
        if len(drawn.chars) != self._read.drawn:
            return self.boxes
        inks = [union(drawn.boxes[n] for n in self._read.prints(i)) for i in range(self._read.sized)]
        return inks + self.boxes[self._read.sized:]

    @cached_property
    def ink_lines(self) -> list[InkLine]:
        """The ink of the letters, line by line as MuPDF gives them. A space has none.

        MuPDF gives the same letters in the same order for any of these flags, so each is known by its number.
        """
        self._inked = self._run(_DRAWN | fitz.TEXT_ACCURATE_BBOXES)   # kept, because each line is read when needed
        letter_of = self._read.letters_by_print()
        found: list[InkLine] = []
        for line, drawn in zip(_text_lines(self._inked), self._read.drawn_on, strict=True):
            # A line put together from pieces can leave out a space that MuPDF adds.
            numbers = [letter_of.get(n) if letter_of else n for n in drawn]
            inked = [None if n is None or self.chars[n].isspace() else n for n in numbers]
            if any(n is not None for n in inked):
                found.append(InkLine(line, inked))
        return found + [InkLine.of_point(i, self.boxes[i]) for i in range(self._read.sized, len(self.boxes))]

    @property
    def origins(self) -> list[Point]:
        """Where each letter stands on its line."""
        return self._read.origins

    @cached_property
    def ids(self) -> list[LetterId]:
        """What each letter is known by in any reading of the page (M216.2). Its number changes when a reading leaves
        some text out. Two readings place a letter at the very same point."""
        before: Counter[tuple[str, Point]] = Counter()
        found = []
        for i, letter in enumerate(zip(self.chars, self.origins, strict=True)):
            here = (self.mended.get(i, letter[0]), letter[1])
            found.append((*here, before[here]))
            before[here] += 1
        return found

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
        if min(abs(along[0]), abs(along[1])) < LEVEL:
            box = union(self.boxes[i] for i in run)
            return [(box, box_outline(box))]
        outline = _around([self._quads[n] for i in run for n in self._read.prints(i)], along)
        box = union((x, y, x, y) for x, y in outline)
        return [(box, outline)]

    @cached_property
    def _quads(self) -> list[Quad]:
        """The outline of each letter, in MuPDF's order. Read only for a page with a match on a tilted line."""
        return [quad for number, line in enumerate(_text_lines(self._textpage))
                if number not in self._read.without_letters for quad in _outlines(line)]


def drawn_letters(part: Part, *, in_view: bool = False) -> Iterator[tuple[str, Point, Quad]]:
    """Each letter that ``part`` draws, in the file's own order: the letter, where it stands, and its ink's outline.
    One that is printed twice is here twice. Letters with no width are not here: MuPDF gives them no place. ``in_view``
    leaves out those that are cut off or outside the visible page."""
    textpage = _read_part(part, _DRAWN | fitz.TEXT_ACCURATE_BBOXES, everything=not in_view)
    for line in _text_lines(textpage):
        for letter, ink in zip(line, _outlines(line), strict=True):
            at = letter.m_internal.origin
            yield chr(letter.m_internal.c), (at.x, at.y), ink


def drawn_text(part: Part) -> str:
    """The text that ``part`` draws, in the file's own order. Quicker than :func:`drawn_letters`, and without places."""
    return str(_read_part(part, _DRAWN, everything=True).extractText())


class InkLine:
    """One of MuPDF's lines, and the outline of the ink of each letter on it. ``numbers`` has the number of each letter,
    and ``None`` for one that has no ink."""

    def __init__(self, line: Any, numbers: list[int | None]) -> None:
        self._line = line
        self._numbers = numbers
        around = line.m_internal.bbox
        #: The box around the ink.
        self.box: Box = (around.x0, around.y0, around.x1, around.y1)

    @classmethod
    def of_point(cls, letter: int, box: Box) -> InkLine:
        """The line of a letter with no width. Its ink is a point."""
        line = cls.__new__(cls)
        line.box = box
        line.letters = [(letter, box_outline(box), box)]
        return line

    @cached_property
    def letters(self) -> list[tuple[int, Quad, Box]]:
        """Each letter's number, the outline of its ink and the box around that. The outline tilts with a line drawn at
        an angle. A letter that is printed twice is here for each print."""
        return [(number, ink, union((x, y, x, y) for x, y in ink))
                for number, ink in zip(self._numbers, _outlines(self._line), strict=True) if number is not None]


def _outlines(line: Any) -> list[Quad]:
    """The outline of each letter on one of MuPDF's lines."""
    quads: list[Quad] = []
    for letter in line:
        quad = _corners(letter.m_internal.quad)
        quads.append(quads[-1] if quads and quad[0] == quad[1] else quad)   # as in _Read._add
    return quads


def _read_part(part: Part, flags: int, *, everything: bool) -> fitz.TextPage:
    """One reading of ``part``, as :func:`~klarpdf.model.page_text.read_page` reads a page."""
    area = fitz.INFINITE_RECT() if everything else fitz.Rect(part.shown)
    textpage = _mupdf.FzStextPage(_mupdf.FzRect(area.x0, area.y0, area.x1, area.y1))
    options = _mupdf.FzStextOptions(flags & ~fitz.TEXT_MEDIABOX_CLIP if everything else flags)
    device = _mupdf.fz_new_stext_device(textpage, options)
    part.draw(device)
    _mupdf.fz_close_device(device)
    return with_downward_text_right(with_signs_as_shown(fitz.TextPage(textpage), part.draw))


class _Read:
    """What a text page holds, as lists with one entry for each letter. With ``as_drawn``, in MuPDF's own order and
    lines, and without letters of no size."""

    def __init__(self, textpage: fitz.TextPage, *, as_drawn: bool = False) -> None:
        self.chars: list[str] = []
        self.boxes: list[Box] = []
        self.origins: list[Point] = []
        self.paints: list[tuple[int, int]] = []
        self.sizes: list[float] = []
        self.lines: list[range] = []
        self.line_of: list[int] = []
        self.directions: list[Point] = []
        #: Those of MuPDF's lines that are written from top to bottom.
        self.downward: set[int] = set()
        #: The number of each letter in MuPDF's order, and those of its later prints. ``None`` when they are the same.
        self._in_order: list[list[int]] | None = None
        #: MuPDF's lines that PyMuPDF gives no letter of.
        self.without_letters: set[int] = set()
        #: For each of MuPDF's lines, the numbers of its letters in MuPDF's order.
        self.drawn_on: list[range] = []
        added: set[int] = set()   # the spaces that MuPDF adds
        number = 0
        for block in textpage.extractRAWDICT()["blocks"]:
            for line in block.get("lines", []):
                start = first = len(self.chars)
                lines = len(self.lines)
                for span in line["spans"]:
                    if len(self.chars) > start and self._starts_a_line(start, span, line["dir"]):
                        self._end_line(start, line["dir"])
                        start = len(self.chars)
                    paint = (span["color"], span["alpha"])
                    for char in span["chars"]:
                        if char["synthetic"]:
                            added.add(len(self.chars))
                        self._add(char["c"], tuple(char["bbox"]), tuple(char["origin"]), paint,
                                  joined=len(self.chars) > start)
                    self.sizes += [span["size"]] * len(span["chars"])
                if len(self.chars) == start:
                    self.without_letters.add(number)
                self._end_line(start, line["dir"])
                if line["wmode"]:
                    self.downward.update(range(lines, len(self.lines)))
                self.drawn_on.append(range(first, len(self.chars)))
                number += 1
        #: How many letters MuPDF gives with a size.
        self.drawn = len(self.chars)
        if as_drawn:
            return
        whole = in_one_piece(self, added)
        if whole:
            self._set_in_order(whole, {})
        seen = as_seen(self)
        if seen:
            self._set_in_order(seen.lines, seen.again)
        #: How many letters have a size, each of them once.
        self.sized = len(self.chars)
        if self.without_letters:
            self._add_unsized(textpage)
        for n, letters in enumerate(self.lines):
            self.line_of += [n] * len(letters)

    def _starts_a_line(self, start: int, span: dict[str, Any], along: Point) -> bool:
        """Are the letters of ``span``, which MuPDF puts on the line that began with ``start``, on a line of their own?
        A space before them says nothing about where the line is, and nor does one that MuPDF adds, because of a gap.
        A space in the file does: ``4 Grants``, after a small raised number, is one line."""
        before = next((i for i in reversed(range(start, len(self.chars))) if not self.chars[i].isspace()), None)
        first = next((char for char in span["chars"] if not char["synthetic"]), None)
        if before is None or first is None or span["size"] <= self.sizes[before]:
            return False
        return on_another_line((self.boxes[before], self.origins[before], self.sizes[before]),
                               (first["bbox"], first["origin"]), along)

    def _end_line(self, start: int, direction: Sequence[float]) -> None:
        """End a line that starts with the letter ``start``."""
        self.lines.append(range(start, len(self.chars)))
        self.directions.append((direction[0], direction[1]))

    def _set_in_order(self, lines: Sequence[tuple[int, Sequence[int]]], again: dict[int, int]) -> None:
        """Put the letters in the ``lines`` the reader sees, each of them once. For each line: which of the lines so far
        gives its direction, and its letters. ``again`` has each letter that prints another one again, and that one."""
        firsts = [i for _line, letters in lines for i in letters]
        prints = {i: [i if i >= 0 else added_space(i)] for i in firsts}   # an added space is where the letter before is
        for later, first in again.items():
            prints[first].append(later)
        order = list(prints.values())
        self.boxes = [union(self.boxes[n] for n in numbers) for numbers in order]
        kept = [numbers[0] for numbers in order]
        self.chars = [self.chars[i] if i >= 0 else " " for i in firsts]
        self.origins = [self.origins[i] for i in kept]
        self.paints, self.sizes = [self.paints[i] for i in kept], [self.sizes[i] for i in kept]
        self.directions = [self.directions[n] for n, _letters in lines]
        self._in_order = [[drawn for n in numbers for drawn in self.prints(n)] for numbers in order]
        ends = list(accumulate((len(letters) for _n, letters in lines), initial=0))
        self.lines = [range(start, end) for start, end in pairwise(ends)]

    def prints(self, letter: int) -> list[int]:
        """The numbers, in MuPDF's order, of each print of ``letter``."""
        return [letter] if self._in_order is None else self._in_order[letter]

    def letters_by_print(self) -> dict[int, int] | None:
        """The letter that each number in MuPDF's order is a print of. ``None`` when the two are the same."""
        if self._in_order is None:
            return None
        return {n: letter for letter, numbers in enumerate(self._in_order) for n in numbers}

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

    def _add_unsized(self, textpage: fitz.TextPage) -> None:
        """Add the letters of size 0, and those squeezed to no width, at the end.

        PyMuPDF gives such a letter a line of its own, and leaves the letter out of it. Its place is the
        point it stands on. Letters at one height are one line again. So are letters straight above each
        other, unless two of them stand on one point: those have no room between them, so the next line starts.
        """
        line: list[tuple[str, Point]] = []
        stacked = False
        for number, letters in enumerate(_text_lines(textpage)):
            for letter in letters if number in self.without_letters else ():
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


class Spots:
    """Numbers by the point each stands on, to a tenth of a point: two readings of a page can differ in the last
    digits."""

    def __init__(self) -> None:
        self._at: dict[Spot, list[int]] = {}

    def add(self, spot: Spot, number: int) -> None:
        self._at.setdefault(spot, []).append(number)

    def near(self, spot: Spot) -> list[int]:
        """The numbers at ``spot``, from the lowest up."""
        x, y = spot
        return sorted(n for dx in (-1, 0, 1) for dy in (-1, 0, 1) for n in self._at.get((x + dx, y + dy), ()))


def spot_of(point: Point) -> Spot:
    return (round(point[0] * 10), round(point[1] * 10))


def letters_drawn(text: Any, ctm: Any) -> Iterator[tuple[Spot, int]]:
    """Where each letter of one call of a page's drawing stands, and its number in Unicode."""
    span = text.head
    matrix = _mupdf.FzMatrix(ctm)
    while span:
        for n in range(span.len):
            item = _mupdf.FzTextSpan(span).items(n)
            at = _mupdf.fz_transform_point(_mupdf.FzPoint(item.x, item.y), matrix)
            yield spot_of((at.x, at.y)), item.ucs
        span = span.next


def reach(points: Iterable[Point], along: Point) -> tuple[tuple[float, float], tuple[float, float]]:
    """From where to where ``points`` go along a line in the direction ``along``, and across it."""
    ax, ay = along
    lengthwise, across = zip(*((x * ax + y * ay, y * ax - x * ay) for x, y in points), strict=True)
    return (min(lengthwise), max(lengthwise)), (min(across), max(across))


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box that holds all of ``boxes``."""
    left, top, right, bottom = zip(*boxes, strict=True)
    return (min(left), min(top), max(right), max(bottom))
