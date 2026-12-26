"""The lines a file draws in pieces, and not from one end to the other (M224.4, #629).

A file can draw most of the letters of a line, and then go back and draw the ones between them. One real file does it
because its main font lacks some letters. MuPDF starts a new line at each jump. So it reads ``Your policy`` as ``Yo``,
``po cy``, ``ur`` and ``li``.

**The rule.** The pieces that a file draws one after another, at one height, are read as if it had drawn them in order.
Two of them are on one line when the gap between them is one that MuPDF takes within a line. The cells of a table drawn
from right to left are too far apart for that. A piece that covers a letter of the others is text over other text, and
stays as it is (:mod:`klarpdf.model.text_over_text`).

A line at an angle is left as MuPDF reads it. So is one with Hebrew or Arabic letters, which MuPDF puts in order itself.
"""

from __future__ import annotations

from itertools import pairwise
from typing import TYPE_CHECKING, NamedTuple
from unicodedata import bidirectional

from klarpdf.model.page_text import centre
from klarpdf.model.text_over_text import LEVEL, ON_LINE, ONE_PRINT, ROOM_FOR_A_SPACE, Letters

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator, Sequence

    from klarpdf.model.tuples import Point, Word

#: The kinds of letter that are written from right to left.
_FROM_THE_RIGHT = {"R", "AL"}


class _Piece(NamedTuple):
    """Letters that a file draws from one end to the other, on one of MuPDF's lines."""

    line: int
    letters: range
    #: Those that are not spaces.
    ink: list[int]
    direction: Point


class _Ink(NamedTuple):
    """A letter or a space, by where it is along its line."""

    start: float
    end: float
    letter: int

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


def added_space(before: int) -> int:
    """What stands for a space after the letter ``before``, in a line of :func:`in_one_piece`. The same call gives
    ``before`` back."""
    return -1 - before


def in_one_piece(letters: Letters, not_in_file: set[int]) -> list[tuple[int, list[int]]] | None:
    """The lines of a page, with the pieces of one line together. For each: which of MuPDF's lines gives its direction,
    and its letters, with an :func:`added_space` where a gap has room for one. ``None`` when no line is in pieces, as on
    nearly every page.

    ``not_in_file`` are the spaces that MuPDF added. In a line in pieces, most of them stand where another piece goes.
    """
    joined: dict[int, list[int]] = {}   # by the first letter of the first piece drawn
    gone: set[int] = set()   # the first letters of the other pieces
    pieces = list(_pieces(letters))
    for row in _rows(letters, pieces):
        for line in _lines_of(letters, row, not_in_file):
            first, *others = sorted(line.pieces)
            joined[first] = line.letters
            gone.update(others)
    if not joined:
        return None
    lines: list[tuple[int, list[int]]] = [(n, []) for n in range(len(letters.lines))]
    for piece in pieces:
        start = piece.letters.start
        if start not in gone:
            lines[piece.line][1].extend(joined.get(start, piece.letters))
    return [(n, line) for n, line in lines if line or not letters.lines[n]]


def may_be_in_pieces(words: Sequence[Word]) -> bool:
    """Can a page with these ``words``, as MuPDF gives them, have a line in pieces?

    It takes a tenth of the time of reading the letters. A piece that goes back starts left of where the word before it
    ends, at the same height. Where it goes back only a little, MuPDF keeps it on the line, as part of the next word,
    and that word then starts right at the end of the one before. And a word can be near the one before it, and still be
    on another of MuPDF's lines.

    In a line that runs up or down the page, words are one above the other, and as wide as their letters are high. So
    two such words that are equally wide may be in pieces, and so may any word that is much taller than wide.
    """
    for (x0, y0, x1, y1, _, *line, _), (to_x0, to_y0, to_x1, to_y1, _, *to_line, _) in pairwise(words):
        if y0 < (to_y0 + to_y1) / 2 < y1 or to_y0 < (y0 + y1) / 2 < to_y1:
            if to_x0 < x1 + (ROOM_FOR_A_SPACE if line == to_line else ON_LINE) * (to_y1 - to_y0):
                return True
        elif abs(x0 - to_x0) < LEVEL and abs(x1 - to_x1) < LEVEL:
            return True
    return any(len(text) > 2 and y1 - y0 > 1.5 * (x1 - x0) for x0, y0, x1, y1, text, *_ in words)


def _pieces(letters: Letters) -> Iterator[_Piece]:
    """MuPDF's lines, each cut where it goes back."""
    for n, line in enumerate(letters.lines):
        if not line:
            continue
        (dx, dy), chars, origins = letters.directions[n], letters.chars, letters.origins
        along = [x * dx + y * dy for x, y in origins[line.start:line.stop]]
        starts = [line.start]
        if along != sorted(along):
            starts += [line.start + k + 1 for k, (one, following) in enumerate(pairwise(along)) if following < one]
        for start, end in pairwise([*starts, line.stop]):
            yield _Piece(n, range(start, end), [i for i in range(start, end) if not chars[i].isspace()], (dx, dy))


def _rows(letters: Letters, pieces: list[_Piece]) -> Iterator[list[_Piece]]:
    """The pieces drawn one after another at one height, where any of them starts back over the one before it, or right
    after it. A piece with only spaces is not one of them, but MuPDF can start a new line at it."""
    row: list[_Piece] = []
    end = 0.0   # where the last piece ends
    near = False
    for piece in pieces:
        if not piece.ink:
            continue
        if row and not _at_one_height(letters, row[-1], piece):
            if near:
                yield row
            row, near = [], False
        first, last = piece.ink[0], piece.ink[-1]
        near = near or (bool(row) and _place(letters, piece, first)[0] < end + ON_LINE * letters.sizes[first])
        end = _place(letters, piece, last)[1]
        row.append(piece)
    if near:
        yield row


def _at_one_height(letters: Letters, one: _Piece, other: _Piece) -> bool:
    """Do two pieces run in one direction, level or upright, with their largest letters at one height? In text written
    from top to bottom, that is the middle of the letters: a small one is in the middle of the line."""
    (dx, dy), (to_dx, to_dy) = one.direction, other.direction
    if abs(dx - to_dx) >= LEVEL or abs(dy - to_dy) >= LEVEL or min(abs(dx), abs(dy)) >= LEVEL:
        return False
    large, to_large = (max(piece.ink, key=letters.sizes.__getitem__) for piece in (one, other))
    (x, y), (to_x, to_y) = (
        centre(letters.boxes[letter]) if piece.line in letters.downward else letters.origins[letter]
        for piece, letter in ((one, large), (other, to_large)))
    return abs((to_y - y) * dx - (to_x - x) * dy) < ONE_PRINT * letters.sizes[to_large]


def _place(letters: Letters, piece: _Piece, letter: int) -> tuple[float, float]:
    """From where to where ``letter`` goes along the line of ``piece``."""
    (dx, dy), (x0, y0, x1, y1) = piece.direction, letters.boxes[letter]
    if abs(dx) > abs(dy):
        return (x0, x1) if dx > 0 else (-x1, -x0)
    return (y0, y1) if dy > 0 else (-y1, -y0)


class _Line(NamedTuple):
    """A line that was in pieces."""

    #: The first letter of each piece of it.
    pieces: set[int]
    letters: list[int]


def _lines_of(letters: Letters, row: list[_Piece], not_in_file: set[int]) -> list[_Line]:
    """The lines that the pieces of ``row`` make, when read in order."""
    if any(bidirectional(letters.chars[i]) in _FROM_THE_RIGHT for piece in row for i in piece.letters):
        return []
    inks: dict[int, list[_Ink]] = {}   # by the first letter of each piece
    spaces: dict[int, list[_Ink]] = {}
    placed: list[tuple[_Ink, int]] = []   # the ink so far in order, each with the piece it is of
    for piece in row:
        first = piece.letters.start
        inks[first] = [_Ink(*_place(letters, piece, i), i) for i in piece.ink]
        spaces[first] = [_Ink(*_place(letters, piece, i), i) for i in piece.letters
                         if letters.chars[i].isspace() and i not in not_in_file]
        if not _covers(inks[first], [ink for ink, _piece in placed]):
            placed = sorted([*placed, *((ink, first) for ink in inks[first])], key=lambda one: one[0].middle)
    together = {first: {first} for _ink, first in placed}   # for each piece, those on one line with it
    for (before, one), (after, other) in pairwise(placed):
        if together[one] is not together[other] and _gap(letters, before, after) < ON_LINE:
            together[one] |= together[other]
            for first in together[other]:
                together[first] = together[one]
    return [_Line(pieces, _with_spaces(letters, [ink for piece in pieces for ink in inks[piece]],
                                       [space for piece in pieces for space in spaces[piece]]))
            for first, pieces in together.items() if len(pieces) > 1 and first == min(pieces)]


def _covers(inks: list[_Ink], others: list[_Ink]) -> bool:
    """Does any of ``inks`` cover one of ``others``, so that the middle of one lies in the other? Two letters that only
    stand close, as ``T`` and a comma do, do not. ``others`` are in order."""
    lie_over = ((ink, other) for ink in inks for other in others if other.start < ink.end and ink.start < other.end)
    return any(ink.start < other.middle < ink.end or other.start < ink.middle < other.end for ink, other in lie_over)


def _gap(letters: Letters, before: _Ink, after: _Ink) -> float:
    """The gap between two letters, in font sizes. As MuPDF does, it asks this of the size of the second."""
    return (after.start - before.end) / (letters.sizes[after.letter] or 1)


def _with_spaces(letters: Letters, inks: list[_Ink], spaces: list[_Ink]) -> list[int]:
    """The letters of ``inks`` in order, with those of the file's ``spaces`` that no letter and no other space is on,
    and one more in each other gap that has room for one."""
    line: list[int] = []
    last: _Ink | None = None
    free = [space for space in spaces if not any(ink.start < space.middle < ink.end for ink in inks)]
    for one in sorted([*inks, *free], key=lambda one: one.middle):
        if letters.chars[one.letter].isspace():
            if last and one.middle < last.end:
                continue
        elif last and not letters.chars[last.letter].isspace() and _gap(letters, last, one) >= ROOM_FOR_A_SPACE:
            line.append(added_space(last.letter))
        line.append(one.letter)
        last = one
    return line
