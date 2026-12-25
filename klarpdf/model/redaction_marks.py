"""The marks of a redaction: the shape of each, and the other text it lies over (M215.2).

A redaction removes everything under its marks, with no exceptions. So a mark has to be no larger than its match
needs, and the reader has to know what else is under it. ``docs/redaction-scope.md`` decides both ("What gets a mark,
and what is reported", "Checks").

**The shape.** A mark starts as the box of the font's line, tilted with the line. It is taller than the letters, so it
says nothing about which letters they were. Where the lines are close together, that box also reaches the letters of the
next line, and a redaction took those too (#605). So each side is drawn in until it touches no other letter's ink, but
never past the ink of the match itself. A letter that lies over the match, or under it, cannot be avoided.

**What is under a mark.** A letter is, when any of its ink is. That is a yes or a no, with no distance to choose.

**What a mark also covers.** The words are named that the reader sees, and that lose a letter no mark is for: ``SAMPLE``
in large letters across three lines takes some letters of each (#572, #574). A mark does not name its own word. It says
that its match is inside a longer word. A word that goes whole under other marks is not named either.
"""

from __future__ import annotations

import math
from itertools import groupby
from typing import TYPE_CHECKING, NamedTuple

from klarpdf.model.page_letters import box_outline, reach, union
from klarpdf.model.spelling import is_word_char, written_out

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator, Sequence

    from klarpdf.model.find_text import Found, ReadPage
    from klarpdf.model.page_letters import PageLetters
    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point, Quad

#: How far two shapes may overlap and still only touch, in points. The coordinates of a page have seven digits.
TOUCHING = 0.01

#: A letter of a page: the number of the text box, stamp or form field it is in, or 0 for the page itself, and its
#: number there, as :class:`~klarpdf.model.page_letters.PageLetters` counts them.
LetterId = tuple[int, int]


class Mark(NamedTuple):
    """One mark: a match, or an area the reader chose."""

    #: The shape on each line, on the unturned page.
    outlines: tuple[Quad, ...]
    #: The match it is for. ``None`` for an area.
    found: Found | None = None
    #: The letters of that match.
    own: frozenset[LetterId] = frozenset()
    #: The other words that show under it and lose a letter no mark is for, a phrase for each line.
    also_covers: tuple[str, ...] = ()

    @property
    def inside(self) -> str | None:
        """The longer word its match is only a part of."""
        if self.found is None or self.found.whole:
            return None
        return bare_word(self.found.words)


def region(box: Box) -> Mark:
    """The mark for an area the reader chose, on the unturned page."""
    return Mark((box_outline(box),))


def bare_word(word: str) -> str:
    """``word`` without the comma or the bracket beside it."""
    inside = [i for i, ch in enumerate(word) if is_word_char(ch)]
    return word[inside[0]:inside[-1] + 1] if inside else word


class Inks:
    """The letters of a page, each by its ink."""

    def __init__(self, read: ReadPage) -> None:
        self._read = read
        self._parts = read.parts.parts
        self._number = {id(part): part.xref if part.annot else 0 for part in self._parts}

    def id_of(self, part: Part, letter: int) -> LetterId:
        """What the letter is known by."""
        return self._number[id(part)], letter

    def near(self, outline: Quad) -> Iterator[tuple[Part, int, Quad]]:
        """Each print of a letter whose ink may be under ``outline``: its part, its number and its ink."""
        around = _box(outline)
        for part in self._parts:
            for line in self._read.of(part).letters.ink_lines:
                if _touch(line.box, around):
                    for letter, ink, box in line.letters:
                        if _touch(box, around):
                            yield part, letter, ink

    def under(self, outline: Quad) -> Iterator[tuple[Part, int]]:
        """The letters under ``outline``."""
        for part, letter, ink in self.near(outline):
            if overlap(ink, outline):
                yield part, letter


class Marking:
    """The marks on one page: what makes them, and what each covers. ``read`` is the page as the reader sees it."""

    def __init__(self, read: ReadPage) -> None:
        self._read = read
        self._inks = Inks(read)

    def mark(self, part: Part, found: Found) -> Mark:
        """The mark for ``found``, a match in ``part``."""
        letters = self._read.of(part).letters
        runs = letters.runs(found.letters)
        for again in map(letters.runs, found.prints):
            if len(again) == len(runs):
                runs = [run + more for run, more in zip(runs, again, strict=True)]
        own = frozenset(self._inks.id_of(part, i) for one in (found.letters, *found.prints) for i in one)
        outlines = [self._fitted(outline, letters.direction_of(run[0]), {self._inks.id_of(part, i) for i in run}, own)
                    for run, outline in zip(runs, found.outlines, strict=False)]
        # The rest are drawings that a tag's words stand for. The whole drawing goes.
        return Mark((*outlines, *found.outlines[len(runs):]), found, own)

    def _fitted(self, line: Quad, direction: Point, run: set[LetterId], own: frozenset[LetterId]) -> Quad:
        """``line``, the outline of the letters ``run`` on a line that runs in ``direction``, with each side drawn in
        off the ink of the letters that are not the match's ``own``."""
        along = _unit(direction)
        inks = [(self._inks.id_of(part, letter), ink) for part, letter, ink in self._inks.near(line)]
        mine = [ink for one, ink in inks if one in run]
        (left, right), (top, bottom) = reach([point for ink in mine or [line] for point in ink], along)
        (x0, x1), (y0, y1) = reach([*line, *(point for ink in mine for point in ink)], along)
        core = _outline(left, right, top, bottom, along)
        for one, ink in inks:
            if one in own or overlap(ink, core) or not overlap(ink, _outline(x0, x1, y0, y1, along)):
                continue
            (a, b), (c, d) = reach(ink, along)
            if d <= top + TOUCHING:
                y0 = max(y0, d)
            elif c >= bottom - TOUCHING:
                y1 = min(y1, c)
            elif b <= left + TOUCHING:
                x0 = max(x0, b)
            elif a >= right - TOUCHING:
                x1 = min(x1, a)
        return _outline(min(x0, left), max(x1, right), min(y0, top), max(y1, bottom), along)

    def flagged(self, marks: Sequence[Mark]) -> list[Mark]:
        """``marks``, all those on the page, each with the other words it covers. Ask again when one was removed: what
        it was for is then other text."""
        own = frozenset(letter for mark in marks for letter in mark.own)
        return [mark._replace(also_covers=() if mark.found is None else self._other_words(mark, own)) for mark in marks]

    def _other_words(self, mark: Mark, own: frozenset[LetterId]) -> tuple[str, ...]:
        """The words that show under ``mark`` and lose a letter there, line by line. Not its own word, nor one whose
        letters are all in ``own``, those of the marks' matches."""
        phrases: dict[str, None] = {}
        under = {(part, i) for outline in mark.outlines for part, i in self._inks.under(outline)
                 if self._inks.id_of(part, i) not in own}
        for part in self._read.parts.parts:
            read = self._read.of(part)
            letters = read.letters
            words = {_word(letters, i) for one, i in under if one is part and read.shown.reason(i) is None}
            in_words = {word: {self._inks.id_of(part, i) for i in range(*word)} for word in sorted(words)}
            others = [word for word, ids in in_words.items() if mark.own.isdisjoint(ids) and not ids <= own]
            for _line, on_line in groupby(others, key=lambda word: letters.number_of_line(word[0])):
                phrases[" ".join(_written(letters, *word) for word in on_line)] = None
        return tuple(phrases)


def _word(letters: PageLetters, letter: int) -> tuple[int, int]:
    """Where the word of ``letter`` starts and ends on its line, without the comma or the bracket beside it."""
    line = letters.line_of(letter)
    start = end = letter
    while start > line.start and not letters.chars[start - 1].isspace():
        start -= 1
    while end < line.stop and not letters.chars[end].isspace():
        end += 1
    inside = [i for i in range(start, end) if is_word_char(letters.chars[i])]
    return (inside[0], inside[-1] + 1) if inside else (start, end)


def _written(letters: PageLetters, start: int, end: int) -> str:
    return "".join(written_out(letters.read_as.get(i, letters.chars[i])) for i in range(start, end))


# ---- shapes ----------------------------------------------------------------------------------------


def _unit(along: Point) -> Point:
    length = math.hypot(*along)
    return along[0] / length, along[1] / length


def _outline(left: float, right: float, top: float, bottom: float, along: Point) -> Quad:
    """The outline from ``left`` to ``right`` along a line in the direction ``along``, and from ``top`` to ``bottom``
    across it."""
    ax, ay = along
    ul, ur, ll, lr = ((u * ax - v * ay, u * ay + v * ax)
                      for u, v in ((left, top), (right, top), (left, bottom), (right, bottom)))
    return (ul, ur, ll, lr)


def _box(outline: Quad) -> Box:
    return union((x, y, x, y) for x, y in outline)


def _touch(one: Box, other: Box) -> bool:
    """Do two boxes touch? One can have no size."""
    return one[0] <= other[2] and other[0] <= one[2] and one[1] <= other[3] and other[1] <= one[3]


def overlap(one: Quad, other: Quad) -> bool:
    """Do two outlines lie over each other? Two that only share an edge do not. One with no size, a letter squeezed to a
    point or a line, does when it lies in the other or on its edge.

    Two shapes with straight sides are apart when a line along one of the sides has them on either side of it.
    """
    for shape in (one, other):
        ul, ur, ll, _lr = shape
        for a, b in ((ul, ur), (ul, ll)):   # the other two sides run the same way
            along = (b[0] - a[0], b[1] - a[1])
            length = math.hypot(*along)
            across = (along[1] / length, -along[0] / length) if length else None
            for way in (across,) if across else ((1.0, 0.0), (0.0, 1.0)):
                low, high = _span(one, way)
                start, end = _span(other, way)
                room = TOUCHING if high - low > TOUCHING and end - start > TOUCHING else -TOUCHING
                if high <= start + room or end <= low + room:
                    return False
    return True


def _span(outline: Quad, way: Point) -> tuple[float, float]:
    """From where to where ``outline`` goes, in the direction ``way``."""
    at = [x * way[0] + y * way[1] for x, y in outline]
    return min(at), max(at)
