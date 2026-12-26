"""The lines of a page where text lies over other text (M224).

MuPDF puts a letter on the line of the letter drawn before it, when it starts close to where that one ends. Two things a
page can do defeat that:

* **It prints a word twice, to look bold**, the second time a little to the right. MuPDF reads ``My PHONE`` and ``PHONE
  is lost``. The reader sees one word, and one line.
* **It prints a large word near the end of a small line**, such as ``DRAFT`` across a page. MuPDF measures how close the
  two are by the size of the new letter, and to a large one, a line far above it is close. It reads ``FridayDRAFT``
  (#622).

Each distance here is one that MuPDF uses itself.
"""

from __future__ import annotations

import math
from functools import partial
from itertools import pairwise
from typing import TYPE_CHECKING, NamedTuple, Protocol

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from klarpdf.model.tuples import Box, Point

#: The gap that has room for a space, in font sizes. MuPDF reads a wider gap between two letters of a line as a space.
ROOM_FOR_A_SPACE = 0.15
#: How far from where a line ends a letter can start and still be on it, in font sizes: off the line, or back over it.
#: MuPDF asks this of the new letter's size alone.
ON_LINE = 0.8
#: How far apart two prints of one letter can be, in font sizes. MuPDF leaves out a letter drawn this close to the same
#: letter, when it comes straight after it.
ONE_PRINT = 0.1
#: How a direction along the page's edges is told from one at an angle. It takes up rounding.
LEVEL = 1e-3


class Printed(Protocol):
    """The letters of a page: what each is, and how it is printed (:mod:`klarpdf.model.page_letters`)."""

    @property
    def chars(self) -> list[str]: ...
    @property
    def origins(self) -> list[Point]: ...
    @property
    def paints(self) -> list[tuple[int, int]]: ...
    @property
    def sizes(self) -> list[float]: ...


class Letters(Printed, Protocol):
    """The letters of a page, in MuPDF's lines."""

    @property
    def boxes(self) -> list[Box]: ...
    @property
    def lines(self) -> list[range]: ...
    @property
    def directions(self) -> list[Point]: ...
    @property
    def downward(self) -> set[int]: ...


class AsSeen(NamedTuple):
    """The letters of a page as the reader sees them."""

    #: The letters of each line, and which of MuPDF's lines gives its direction.
    lines: list[tuple[int, Sequence[int]]]
    #: Each letter that prints another one again, and that other one.
    again: dict[int, int]


def on_another_line(before: tuple[Box, Point, float], letter: tuple[Box, Point], along: Point) -> bool:
    """Is a letter larger than the one ``before`` it on a line of its own, though MuPDF puts it on the same one?

    It is when, by the size of the letter before, it starts far back over that line, or stands off it and does not touch
    that letter. A small raised number touches the word after it, as the ``4`` of a note does, and so does the ``$`` of
    a price. A line at an angle is left as MuPDF reads it. ``before`` is a box, where the letter stands, and its size.
    """
    box, (x, y), size = before
    after, (to_x, to_y) = letter
    dx, dy = along
    if min(abs(dx), abs(dy)) > LEVEL:
        return False
    off = abs((to_y - y) * dx - (to_x - x) * dy)
    if abs(dx) > abs(dy):
        gap = after[0] - box[2] if dx > 0 else box[0] - after[2]
    else:
        gap = after[1] - box[3] if dy > 0 else box[1] - after[3]
    return gap <= -ON_LINE * size or (off >= ON_LINE * size and abs(gap) >= ROOM_FOR_A_SPACE * size)


def runs_through(phrase: str, text: str) -> bool:
    """Does ``phrase`` run through ``text``, when any piece of it may be printed again right after itself?

    ``My PHONE is lost`` runs through ``My PHONE PHONE is lost``. A search asks this of page after page, to know whether
    to read the letters one by one, which takes far longer. Both have their spaces taken out.
    """
    n = text.find(phrase[:2]) if len(phrase) > 1 else -1
    done = 0   # how much of the phrase has been printed
    while 0 <= n < len(text):
        # The next letter goes on from there, or from anywhere before it, when a piece is printed again.
        done = phrase.rfind(text[n], 0, done + 1) + 1
        if done == len(phrase):
            return True
        n = n + 1 if done else text.find(phrase[:2], n)
    return False


def one_print(letters: Printed, one: int, other: int) -> bool:
    """Do two letters print one: the same letter, in one colour, in one place?"""
    return (letters.chars[one] == letters.chars[other] and letters.paints[one] == letters.paints[other]
            and math.dist(letters.origins[one], letters.origins[other]) < ONE_PRINT * letters.sizes[one])


def as_seen(letters: Letters) -> AsSeen | None:
    """The lines of a page as the reader sees them, with each piece that is printed twice in a row there once. ``None``
    when no piece is, as on nearly every page.

    Only a second print that comes straight after the first is left out. Then what is before the first and what is after
    the second are still read in one go. A page can print many sentences on one spot, such as hidden notes on a chart,
    and leaving out the words they share would tear the later ones apart.
    """
    lines: list[tuple[int, list[int]]] = []
    again: dict[int, int] = {}
    printed: list[int] = []   # the letters so far, without spaces and second prints
    for n in range(len(letters.lines)):
        line: list[int] = []
        lines.append((n, line))
        for stretch in _stretches(letters, n):
            second = _second_print(letters, stretch, printed) if _level(letters, n, stretch, printed) else {}
            if second:
                again.update(second)
                line = next(seen for _n, seen in reversed(lines) if printed[-1] in seen)
            rest = [i for i in stretch if not second or i > max(second)]
            line += rest
            printed += [i for i in rest if not letters.chars[i].isspace()]
    if not again:
        return None
    return AsSeen([(n, line) for n, line in lines if line or not letters.lines[n]], again)


def _stretches(letters: Letters, n: int) -> list[range]:
    """The letters of line ``n``, with a new stretch at each that stands before the one it follows. A narrow word
    printed twice goes on in its line: ``My isis lost``."""
    line, (dx, dy) = letters.lines[n], letters.directions[n]
    along = [x * dx + y * dy for x, y in letters.origins[line.start:line.stop]]
    if not line or along == sorted(along):
        return [line]
    sense = 1 if along[-1] >= along[0] else -1
    starts = [line.start + k + 1 for k, (one, following) in enumerate(pairwise(along)) if (following - one) * sense < 0]
    return [range(start, end) for start, end in pairwise([line.start, *starts, line.stop])]


def _level(letters: Letters, n: int, stretch: range, printed: list[int]) -> bool:
    """Is ``stretch``, of line ``n``, at the height of the last letter printed?"""
    if not stretch or not printed:
        return False
    (dx, dy), (x, y), (to_x, to_y) = letters.directions[n], letters.origins[printed[-1]], letters.origins[stretch[0]]
    return abs((to_y - y) * dx - (to_x - x) * dy) < ONE_PRINT * letters.sizes[stretch[0]]


def _second_print(letters: Letters, stretch: range, printed: list[int]) -> dict[int, int]:
    """The letters at the start of ``stretch`` that print the last ones of ``printed`` again, each with that one.

    Any other text over the first is not one: ``1,203`` typed over ``1,103`` has three of its letters.
    """
    for end in stretch:
        if not one_print(letters, end, printed[-1]):
            continue
        ink = [i for i in reversed(range(stretch.start, end + 1)) if not letters.chars[i].isspace()]
        firsts = printed[:-len(ink) - 1:-1]
        if len(firsts) == len(ink) and all(one_print(letters, i, first)
                                           for i, first in zip(ink, firsts, strict=True)):
            return dict(zip(ink, firsts, strict=True))
    return {}


class Prints:
    """The pieces of text found on a page, to tell when one prints an earlier one again."""

    def __init__(self, letters: Printed) -> None:
        self._letters = letters
        #: By their first letter and where it stands, in squares as wide as the letter is large.
        self._near: dict[tuple[str, int, int, int], list[tuple[list[int], int]]] = {}

    def add(self, piece: list[int], number: int) -> None:
        self._near.setdefault(self._square(piece[0]), []).append((piece, number))

    def first_of(self, piece: list[int]) -> int | None:
        """The number of the piece that ``piece`` prints again, or ``None``."""
        char, width, column, row = self._square(piece[0])
        near = (self._near.get((char, width, column + dx, row + dy), ()) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        same = partial(one_print, self._letters)
        return next((number for pieces in near for earlier, number in pieces
                     if len(earlier) == len(piece) and all(map(same, piece, earlier))), None)

    def _square(self, letter: int) -> tuple[str, int, int, int]:
        width = math.ceil(self._letters.sizes[letter]) or 1
        x, y = self._letters.origins[letter]
        return self._letters.chars[letter], width, math.floor(x / width), math.floor(y / width)
