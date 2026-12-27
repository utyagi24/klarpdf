"""A page's text in the order it is read, with replacement text in place of what the page draws (M213.5, #579, #611).

A tagged PDF can say that a piece of a page reads as something else: its replacement text (ActualText). It is the text
of whatever it is attached to (``docs/redaction-scope.md``, "Selecting and copying ActualText"). So a page that draws
``No. US`` can read ``Number United States``. A drawn capital can read ``O``, and a signature ``John Smith``. The app
selects and copies the words read here (:func:`page_words`), and the bridge's ``extract_text`` gives the same ones
(:func:`page_text`). The search lays out its text with :func:`in_lines` too, so it finds what copying gives.

**Where a drawing goes.** The file draws its text in the order it is read, and a drawing comes between two letters of
it. It is on the line of a letter beside it. It is one word with that letter, unless the file has a space between them.
That is the PDF standard's rule for a tagged file (ISO 32000-1, 14.8.2.5): the spaces between words are in the text, and
a reader "does not need to guess about word breaks based on information such as glyph positioning". So a drawn ``O``
and the letters ``nce`` after it are ``Once``, whatever the gap between them.
"""

from __future__ import annotations

from itertools import groupby
from typing import TYPE_CHECKING, NamedTuple

from klarpdf.model.page_letters import PageLetters, reach
from klarpdf.model.page_parts import Part
from klarpdf.model.page_text import box_outline, is_tilted
from klarpdf.model.spelling import written_out
from klarpdf.model.tag_words import actual_text, ends_word

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    import pymupdf as fitz

    from klarpdf.model.page_letters import LetterId
    from klarpdf.model.tag_words import InFile, TagWords
    from klarpdf.model.tuples import Box, Point, Quad

#: In a line of :func:`in_lines`: a space between a drawing and what is beside it.
SPACE = -1
#: How far apart two pieces of one line can be, in font sizes. MuPDF starts a new line for letters further apart than
#: this. A drawing follows the same rule, so it is read as a word in its place would be.
_APART = 0.8
#: The characters that end a word.
_WORD_ENDS = "".join(ch for ch in map(chr, range(256)) if ends_word(ch))


class PageWord(NamedTuple):
    """One word of a page, as it is selected and copied: what stands between two spaces.

    Replacement text is one piece, with the spaces inside it, because the file does not say which part of it belongs to
    which letter.
    """

    text: str
    #: The line it is on. Words on one line are copied with a space between them.
    line: int
    #: What it covers. There is a box for each line it is drawn on, with the number of that line. A drawing has a box of
    #: its own, with a number below 0: a capital can be two lines high, and a box around it and its line would cover the
    #: line below.
    boxes: tuple[tuple[int, Box], ...]
    #: Its letters, also those that replacement text stands for. A drawing has none.
    letters: tuple[LetterId, ...] = ()
    #: The shape in each of ``boxes``, for a word drawn at an angle: its box covers the text around it too. Else empty.
    outlines: tuple[Quad, ...] = ()


def tag_entry(n: int) -> int:
    """What stands for tag ``n`` in a line of :func:`in_lines`. The same call gives ``n`` back."""
    return -2 - n


def in_lines(letters: PageLetters, tags: Sequence[TagWords]) -> Sequence[Sequence[int]]:
    """The lines of the page, with each of ``tags`` in place of what it covers. No two of them may cover one letter.

    Each entry is a letter's number, :data:`SPACE`, or :func:`tag_entry` for a tag. Lines that one tag covers, or that a
    drawing joins, are one.
    """
    if not tags:
        return letters.lines
    tag_of: dict[int, int] = {}
    for n, tag in enumerate(tags):
        for i in tag.letters:
            tag_of.setdefault(i, tag_entry(n))
    lines = _with_tags(letters, tag_of)
    drawings = [_Drawing(tag_entry(n), tag.drawing, tag.in_file) for n, tag in enumerate(tags)
                if tag.drawing is not None and tag.in_file is not None]
    together: dict[tuple[int | None, int | None], list[_Drawing]] = {}
    for drawing in sorted(drawings, key=lambda drawing: drawing.at.number):
        together.setdefault((drawing.at.before, drawing.at.after), []).append(drawing)
    for (before, after), run in together.items():
        _Placing(letters, lines, tag_of).place(before, run, after)
    return lines


def _with_tags(letters: PageLetters, tag_of: dict[int, int]) -> list[list[int]]:
    """The lines, with each tag that covers letters where the first of them was."""
    told: set[int] = set()
    lines: list[list[int]] = []
    for line in letters.lines:
        entries: list[int] = []
        for i in line:
            entry = tag_of.get(i, i)
            if entry not in told:
                entries.append(entry)
                if entry < 0:
                    told.add(entry)
        first = next((tag_of.get(i) for i in line if not letters.chars[i].isspace()), None)
        if first is not None and lines and first in lines[-1] and first == _last(letters, lines[-1]):
            lines[-1] += entries   # the tag goes on over the end of the line
        elif entries or not line:
            lines.append(entries)
    return lines


def _last(letters: PageLetters, entries: Sequence[int]) -> int | None:
    """The last of ``entries`` that is not a space."""
    return next((entry for entry in reversed(entries) if not _is_space(letters, entry)), None)


def _is_space(letters: PageLetters, entry: int) -> bool:
    return entry == SPACE or (entry >= 0 and letters.chars[entry].isspace())


class _Drawing(NamedTuple):
    """A drawing with replacement text."""

    entry: int
    box: Box
    at: InFile

    @property
    def side(self) -> _Side:
        return _Side(box_outline(self.box), None, self.at.spaces[1])


class _Placing:
    """Puts drawings in their place in ``lines``. ``tag_of`` gives the tag that stands for a letter."""

    def __init__(self, letters: PageLetters, lines: list[list[int]], tag_of: dict[int, int]) -> None:
        self._letters = letters
        self._lines = lines
        self._tag_of = tag_of

    def place(self, before: int | None, drawings: list[_Drawing], after: int | None) -> None:
        """Put ``drawings``, which the page draws one after another, between two letters of it."""
        near = before if before is not None else after
        along = (1.0, 0.0) if near is None else self._letters.direction_of(near)
        groups: list[list[int]] = [[]]   # the drawings on one line, with the spaces between them
        for drawing, following in zip(drawings, [*drawings[1:], None], strict=True):
            groups[-1].append(drawing.entry)
            if following is not None:
                gap = _between(drawing.side, following.side, along)
                if gap is None:
                    groups.append([])
                else:
                    groups[-1] += gap
        first, last = drawings[0], drawings[-1]
        from_letter = None if before is None else _between(self._side(before, first.at.spaces[0]), first.side, along)
        to_letter = None if after is None else _between(last.side, self._side(after, last.at.spaces[2]), along)

        row = len(self._lines) if near is None else self._row_of(near)
        if after is not None and to_letter is not None and (from_letter is None or len(groups) > 1):
            self._before(after, groups.pop(), to_letter)
        if before is not None and from_letter is not None and groups:
            self._after(before, [*from_letter, *groups.pop(0)], after, to_letter)
        row += before is not None
        self._lines[row:row] = groups

    def _side(self, letter: int, spaces: int) -> _Side:
        return _Side(self._letters.shapes([letter])[0][1], self._letters.sizes[letter], spaces)

    def _row_of(self, letter: int) -> int:
        entry = self._tag_of.get(letter, letter)
        return next(row for row, line in enumerate(self._lines) if entry in line)

    def _before(self, letter: int, entries: list[int], gap: list[int]) -> None:
        """Put ``entries`` right before ``letter``."""
        line = self._lines[self._row_of(letter)]
        at = line.index(self._tag_of.get(letter, letter))
        start = at
        while start and _is_space(self._letters, line[start - 1]):
            start -= 1
        line[start:at] = [*([SPACE] if start else []), *entries, *gap]

    def _after(self, letter: int, entries: list[int], following: int | None, gap: list[int] | None) -> None:
        """Put ``entries`` right after ``letter``. When the letter ``following`` them is beside them too, with ``gap``
        between, all of it is one line."""
        row = self._row_of(letter)
        line = self._lines[row]
        at = line.index(self._tag_of.get(letter, letter)) + 1
        rest = self._from_first_word(line[at:])
        goes_on = None if following is None or gap is None else self._tag_of.get(following, following)
        if not rest and goes_on is not None and row + 1 < len(self._lines):
            next_line = self._from_first_word(self._lines[row + 1])
            if next_line[:1] == [goes_on]:
                rest = next_line
                del self._lines[row + 1]
        space = gap if gap is not None and rest[:1] == [goes_on] else [SPACE]
        line[at:] = [*entries, *(space if rest else []), *rest]

    def _from_first_word(self, entries: list[int]) -> list[int]:
        start = next((n for n, entry in enumerate(entries) if not _is_space(self._letters, entry)), len(entries))
        return entries[start:]


class _Side(NamedTuple):
    """A letter or a drawing that something can stand beside."""

    corners: tuple[Point, ...]
    #: The font size of a letter.
    size: float | None
    #: How many spaces the page had drawn by then.
    spaces: int

    def reach(self, along: Point) -> tuple[tuple[float, float], tuple[float, float]]:
        """From where to where it goes along a line in the direction ``along``, and across it."""
        return reach(self.corners, along)


def _between(one: _Side, other: _Side, along: Point) -> list[int] | None:
    """What is between two things drawn one after the other: nothing, or a space. ``None`` when they are not beside each
    other on one line, in the direction ``along``."""
    (_, end), (top, bottom) = one.reach(along)
    (start, _), (other_top, other_bottom) = other.reach(along)
    if not (other_top <= (top + bottom) / 2 <= other_bottom or top <= (other_top + other_bottom) / 2 <= bottom):
        return None
    size = one.size or other.size or min(bottom - top, other_bottom - other_top)
    if abs(start - end) >= _APART * size:
        return None
    return [SPACE] if one.spaces != other.spaces else []


def page_words(page: fitz.Page, part: Part | None = None) -> list[PageWord]:
    """The words a viewer shows in one ``part`` of ``page``, in reading order. Without ``part``, in the page itself.

    The words of a text box, a stamp or a form field are not among the page's own. A reader can edit them, and cannot
    select them with the page's text (scope table, ``text-boxes-and-stamps`` and ``field-filled``).
    """
    part = part or Part("page", page)
    letters, tags = actual_text(page, part) or (PageLetters(page, part, everything=False), ())
    words: list[PageWord] = []
    for number, line in enumerate(in_lines(letters, tags)):
        word: list[tuple[int, str]] = []   # each entry of the word, and what it says
        for entry in (*line, SPACE):
            said = _said(letters, tags, entry)
            inside = said.strip(_WORD_ENDS)
            if entry < 0 and said.isspace():   # a tag for a space alone, of any width
                inside, said = "", " "
            if word and said and ends_word(said[0]):
                words.append(_word(letters, tags, number, word))
                word = []
            if inside:
                word.append((entry, inside))
                if ends_word(said[-1]):
                    words.append(_word(letters, tags, number, word))
                    word = []
    return [word for word in words if _shows(word)]


def _shows(word: PageWord) -> bool:
    """Does ``word`` take any room? A character that does not show, or a letter of size 0, is not a word to select."""
    return (any(x0 < x1 and y0 < y1 for _bar, (x0, y0, x1, y1) in word.boxes)
            and any(ch <= "~" or written_out(ch) for ch in word.text))


def _word(letters: PageLetters, tags: Sequence[TagWords], line: int, word: list[tuple[int, str]]) -> PageWord:
    entries = [entry for entry, _said in word]
    covered = [i for entry in entries for i in ([entry] if entry >= 0 else tags[tag_entry(entry)].letters)]
    drawings = [(entry, box) for entry in entries if entry < 0 and (box := tags[tag_entry(entry)].drawing)]
    shapes = _shapes(letters, covered)
    outlines = [*(outline for _number, _box, outline in shapes), *(box_outline(box) for _entry, box in drawings)]
    tilted = any(is_tilted(outline, box) for _number, box, outline in shapes)
    return PageWord("".join(said for _entry, said in word), line,
                    (*((number, box) for number, box, _outline in shapes), *drawings),
                    tuple(letters.ids[i] for i in covered), tuple(outlines) if tilted else ())


def page_text(page: fitz.Page, part: Part | None = None) -> str:
    """The text of :func:`page_words`, as copying gives it."""
    return as_text((0, word) for word in page_words(page, part))


def as_text(words: Iterable[tuple[int, PageWord]]) -> str:
    """``words``, each with the number of its page, as copying gives them: a line of text for each line."""
    lines = groupby(words, key=lambda word: (word[0], word[1].line))
    return "\n".join(" ".join(word.text for _page, word in line) for _number, line in lines)


def _said(letters: PageLetters, tags: Sequence[TagWords], entry: int) -> str:
    if entry == SPACE:
        return " "
    return letters.chars[entry] if entry >= 0 else tags[tag_entry(entry)].words


def _shapes(letters: PageLetters, covered: list[int]) -> list[tuple[int, Box, Quad]]:
    """Where ``covered``, the letters of a word, are: for each line, its number, a box and the shape in it."""
    # A character that does not show has the box of what is beside it, which can be the space before the word.
    chars = letters.chars
    covered = [i for i in covered if chars[i] <= "~" or written_out(chars[i])] or covered
    return [(letters.number_of_line(run[0]), box, outline)
            for run in letters.runs(covered) for box, outline in letters.shapes(run)]
