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
from collections import defaultdict
from functools import cached_property
from itertools import chain, groupby
from typing import TYPE_CHECKING, NamedTuple

from klarpdf.model.page_letters import SAME_PLACE, box_outline, reach, union
from klarpdf.model.spelling import is_word_char, written_out

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator, Sequence

    from klarpdf.model.find_text import Found, ReadPage
    from klarpdf.model.page_letters import LetterId, PageLetters
    from klarpdf.model.page_parts import Part
    from klarpdf.model.page_reading import PageWord
    from klarpdf.model.tuples import Box, Point, Quad

#: How far two shapes may overlap and still only touch, in points. The coordinates of a page have seven digits.
TOUCHING = 0.01


class Mark(NamedTuple):
    """One mark: a match, text the reader selected, or an area they chose."""

    #: The shape on each line, on the unturned page.
    outlines: tuple[Quad, ...]
    #: The match it is for.
    found: Found | None = None
    #: The letters it is for. An area has none.
    own: frozenset[LetterId] = frozenset()
    #: The other words that show under it and lose a letter no mark is for, a phrase for each line.
    also_covers: tuple[str, ...] = ()
    #: None of the letters it is for is on the page any more, such as those of a text box that was deleted.
    words_gone: bool = False
    #: The reader chose the area itself, and so sees what is in it.
    is_area: bool = False

    @property
    def inside(self) -> str | None:
        """The longer word its match is only a part of."""
        if self.found is None or self.found.whole:
            return None
        return bare_word(self.found.words)


def region(box: Box) -> Mark:
    """The mark for an area the reader chose, on the unturned page."""
    return Mark((box_outline(box),), is_area=True)


def bare_word(word: str) -> str:
    """``word`` without the comma or the bracket beside it."""
    inside = [i for i, ch in enumerate(word) if is_word_char(ch)]
    return word[inside[0]:inside[-1] + 1] if inside else word


class Inks:
    """The letters of a page, each by its ink."""

    def __init__(self, read: ReadPage) -> None:
        self._read = read
        self._parts = read.parts.parts

    def id_of(self, part: Part, letter: int) -> LetterId:
        """What the letter is known by."""
        return self._read.of(part).letters.ids[letter]

    def here(self, letters: Iterable[LetterId]) -> frozenset[LetterId]:
        """``letters`` of an earlier reading, by what they are known by in this one. After Remove Crop, MuPDF works out
        the places on the page anew, and the last digits of some differ (M228)."""
        wanted = frozenset(letters)
        return wanted.union(one for ch, at, n in wanted - self._ids for one in self._alike.get((ch, n), ())
                            if math.dist(one[1], at) < SAME_PLACE)

    def any_here(self, letters: Iterable[LetterId]) -> bool:
        """Is any of the ``letters`` of an earlier reading still on the page?"""
        return not self.here(letters).isdisjoint(self._ids)

    @cached_property
    def _ids(self) -> frozenset[LetterId]:
        return frozenset(one for part in self._parts for one in self._read.of(part).letters.ids)

    @cached_property
    def _alike(self) -> dict[tuple[str, int], list[LetterId]]:
        """The letters on the page, by which letter it is."""
        alike = defaultdict(list)
        for one in self._ids:
            alike[one[0], one[2]].append(one)
        return alike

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
        own = frozenset(letters.ids[i] for one in (found.letters, *found.prints) for i in one)
        outlines = [self._fitted(outline, letters, run, own)
                    for run, outline in zip(runs, found.outlines, strict=False)]
        # The rest are drawings that a tag's words stand for. The whole drawing goes.
        return Mark((*outlines, *found.outlines[len(runs):]), found, own)

    def selected(self, words: Sequence[PageWord]) -> Mark:
        """The mark for ``words``, which the reader selected in the page's own text (M216.2). It has one bar on each
        line, with no gap that would show where a word ends. A drawing that a tag's words stand for goes whole."""
        own = frozenset(letter for word in words for letter in word.letters)
        outlines = []
        for part in self._read.page_itself:
            letters = self._read.of(part).letters
            for run in letters.runs(i for i, one in enumerate(letters.ids) if one in own):
                outlines += [self._fitted(outline, letters, run, own) for _box, outline in letters.shapes(run)]
        drawings = {number: box for word in words for number, box in word.boxes if number < 0}
        return Mark((*outlines, *map(box_outline, drawings.values())), own=own)

    def _fitted(self, line: Quad, letters: PageLetters, run: Sequence[int], own: frozenset[LetterId]) -> Quad:
        """``line``, the outline of ``run``, some of ``letters`` on one line, with each side drawn in off the ink of the
        letters that are not the mark's ``own``."""
        along = _unit(letters.direction_of(run[0]))
        these = {letters.ids[i] for i in run}
        inks = [(self._inks.id_of(part, letter), ink) for part, letter, ink in self._inks.near(line)]
        mine = [ink for one, ink in inks if one in these]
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

    def flagged(self, marks: Sequence[Mark], others: Iterable[LetterId] = ()) -> list[Mark]:
        """``marks``, each with the other words it covers, and whether the words it is for are gone. ``others`` are the
        letters that other marks on the page are for. Ask again when a mark was removed: what it was for is then other
        text."""
        own = self._inks.here(chain(others, *(mark.own for mark in marks)))
        return [mark._replace(also_covers=() if mark.is_area else self._other_words(mark, own),
                              words_gone=bool(mark.own) and not self._inks.any_here(mark.own)) for mark in marks]

    def words_under(self, mark: Mark) -> str:
        """The words that show under ``mark``, such as an area or a mark of another program."""
        return " ".join(self._other_words(mark, frozenset()))

    def _other_words(self, mark: Mark, own: frozenset[LetterId]) -> tuple[str, ...]:
        """The words that show under ``mark`` and lose a letter there, line by line. Not its own word, nor one whose
        letters are all in ``own``, those that the marks are for."""
        phrases: dict[str, None] = {}
        mine = self._inks.here(mark.own)
        under = {(part, i) for outline in mark.outlines for part, i in self._inks.under(outline)
                 if self._inks.id_of(part, i) not in own}
        for part in self._read.parts.parts:
            read = self._read.of(part)
            letters = read.letters
            words = {_word(letters, i) for one, i in under if one is part and read.shown.reason(i) is None}
            in_words = {word: {self._inks.id_of(part, i) for i in range(*word)} for word in sorted(words)}
            others = [word for word, ids in in_words.items() if mine.isdisjoint(ids) and not ids <= own]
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


class Outlines:
    """The outlines of the marks on a page, to ask which of them lie over a shape.

    A page can have hundreds of marks and thousands of letters. So the outlines are kept in strips, by how far down the
    page they are, and a shape is compared only with those whose upright box touches its own. That passes over no
    outline that :func:`overlap` finds: the box is made larger by as much as it lets two shapes be apart.
    """

    #: How high a strip is, in points, and how many there are. What lies further down is in the last one, and what lies
    #: above the page in the first. The answers do not depend on the numbers.
    _HEIGHT, _STRIPS = 16.0, 1000

    def __init__(self, outlines: Iterable[Quad]) -> None:
        self.all = tuple(outlines)
        self._boxes = [_box(outline) for outline in self.all]
        self._strips: dict[int, list[int]] = defaultdict(list)
        for n, box in enumerate(self._boxes):
            for strip in self._strips_of(box):
                self._strips[strip].append(n)

    def _strips_of(self, box: Box) -> range:
        first, last = (math.floor(min(max(y / self._HEIGHT, 0), self._STRIPS)) for y in (box[1], box[3]))
        return range(first, last + 1)

    def near(self, shape: Quad) -> Iterator[Quad]:
        """The outlines whose boxes touch the box of ``shape``, in their order."""
        x0, y0, x1, y1 = _box(shape)
        around = (x0 - TOUCHING, y0 - TOUCHING, x1 + TOUCHING, y1 + TOUCHING)
        which = {n for strip in self._strips_of(around) for n in self._strips.get(strip, ())}
        return (self.all[n] for n in sorted(which) if _touch(self._boxes[n], around))

    def over(self, shape: Quad) -> Iterator[Quad]:
        """The outlines that lie over ``shape``."""
        return (outline for outline in self.near(shape) if overlap(shape, outline))

    def any_over(self, shape: Quad) -> bool:
        """Does one of them lie over ``shape``?"""
        return next(self.over(shape), None) is not None

    def any_around(self, shape: Quad) -> bool:
        """Is all of ``shape`` inside one of them, or on its edge?"""
        return any(_inside(shape, outline) for outline in self.near(shape))


def _inside(shape: Quad, outline: Quad) -> bool:
    ul, ur, ll, _lr = outline
    for a, b in ((ul, ur), (ul, ll)):
        across, down = b[0] - a[0], b[1] - a[1]
        length = math.hypot(across, down)
        if not length:
            return False
        for x, y in shape:
            along = ((x - a[0]) * across + (y - a[1]) * down) / length
            if not -TOUCHING <= along <= length + TOUCHING:
                return False
    return True


def _span(outline: Quad, way: Point) -> tuple[float, float]:
    """From where to where ``outline`` goes, in the direction ``way``."""
    at = [x * way[0] + y * way[1] for x, y in outline]
    return min(at), max(at)
