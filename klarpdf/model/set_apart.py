"""Letters of one word that a page sets apart: a large first letter, and a heading with its letters spaced out (M214.2).

MuPDF reads ``Harkness`` with an ``H`` three lines tall as two lines, ``H`` and ``arkness was carrying``. It reads
``PAYMENTS`` with its letters spaced out as ``P AY M E N T S``. The search (:mod:`klarpdf.model.find_text`) asks here
which of those letters are one word.

**What the file holds decides, where it says something.** In the PDF standard, the spaces between words are in the text
(ISO 32000-1, 14.8.2.5). So a large ``A`` with a space after it is a word of its own, as in ``A slice of``, and the
``K`` of ``Kollam`` has none. The other questions compare two things on the page. None of them asks how large a letter
is.
"""

from __future__ import annotations

import re
from itertools import pairwise
from statistics import median
from typing import TYPE_CHECKING

from klarpdf.model.page_letters import reach
from klarpdf.model.spelling import LETTER_GAP, SPACED_OUT, is_accent, is_word_char, letter_gaps

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_letters import PageLetters

#: The gap that has room for a space, in font sizes. MuPDF reads a wider gap between two letters of a line as a space.
_SPACE = 0.15
#: Two letters that each stand alone, with at most one word between them. Every spaced-out heading has them, and few
#: other lines do.
_TWO_ALONE = re.compile(r"(?<!\S)[^\W\d_](?:\s+\S+)?\s+[^\W\d_](?!\S)")
#: In the text of a line: a gap where the page has no space.
_NO_LETTER = -1
#: What stands between two of a line's spaces, in that text.
_PIECE = re.compile(rf"(?:\S|{LETTER_GAP})+")
#: A gap this narrow, in font sizes, is only the rounding of two letters' places.
_ROUNDING = 0.01


def runs_on(letters: PageLetters) -> set[int]:
    """The lines, by number, that hold a large first letter alone, and whose word goes on in the next line.

    The next line starts right where the letter ends, beside it, with no room for a space. A letter drawn far from its
    word, or with a space after it, is not one of these.
    """
    found: set[int] = set()
    for n, (line, following) in enumerate(pairwise(letters.lines)):
        first = _only_letter(letters, line)
        if (first is not None and following and not letters.chars[following[0]].isspace()
                and letters.direction_of(first) == letters.direction_of(following[0])
                and _touch(letters, first, following[0])):
            found.add(n)
    return found


def _only_letter(letters: PageLetters, line: range) -> int | None:
    """The letter ``line`` ends with, when it holds no other. A quotation mark can stand before it."""
    only: int | None = None
    for i in line:
        ch = letters.chars[i]
        if is_word_char(ch):
            if only is not None:
                return None
            only = i
        elif only is not None and not is_accent(ch):
            return None
    return only if only is not None and letters.chars[only].isalpha() else None


def _touch(letters: PageLetters, large: int, small: int) -> bool:
    """Does ``small`` start where ``large`` ends, and is its middle beside it?"""
    along = letters.direction_of(large)
    (_, end), (top, bottom) = reach(letters.shapes([large])[0][1], along)
    (start, _), (small_top, small_bottom) = reach(letters.shapes([small])[0][1], along)
    return (top <= (small_top + small_bottom) / 2 <= bottom
            and -_SPACE * letters.sizes[large] < start - end < _SPACE * letters.sizes[small])


def gaps_in_words(letters: PageLetters) -> set[int]:
    """The spaces of a page that only space out the letters of a heading, as in ``P A Y M E N T S``."""
    gaps: set[int] = set()
    for line in letters.lines:
        text = "".join(letters.chars[line.start:line.stop])
        if _TWO_ALONE.search(text):
            gaps |= _in_heading(letters, line)
    return gaps


def _in_heading(letters: PageLetters, line: range) -> set[int]:
    """The gaps inside the words of ``line``, when its letters are spaced out.

    Two letters can stand closer together than the others, as ``A`` and ``Y`` do in any text, so MuPDF puts no space
    between them. They are spaced out too, when there is a gap between them at all and most letters around them stand
    alone. In ordinary text, letters touch.

    A space between two words is spaced out like a letter: it has the gap on both sides of it. So it is more than twice
    as wide as the gap between two letters.
    """
    chars = letters.chars
    text: list[str] = []
    source: list[int] = []
    for i in line:
        if (i > line.start and chars[i - 1].isalpha() and chars[i].isalpha()
                and _gap(letters, i - 1, i) > _ROUNDING * letters.sizes[i]):
            text.append(LETTER_GAP)
            source.append(_NO_LETTER)
        text.append(chars[i])
        source.append(i)
    gaps = {line.start + i for i in letter_gaps("".join(chars[line.start:line.stop]))}
    for run in SPACED_OUT.finditer("".join(text)):
        pieces = _PIECE.findall(run.group())
        if sum(len(piece) == 1 for piece in pieces) > len(pieces) / 2:
            gaps |= {source[run.start() + i] for i in letter_gaps(run.group())} - {_NO_LETTER}
    width = {i: _gap(letters, i - 1, i + 1) for i in line[1:-1]
             if chars[i].isspace() and not chars[i - 1].isspace() and not chars[i + 1].isspace()}
    usual = median(width.values()) if width else 0.0
    return {i for i in gaps if width[i] <= 2 * usual}


def _gap(letters: PageLetters, before: int, after: int) -> float:
    """The gap between two letters of one line, in points."""
    along = letters.direction_of(before)
    (_, end), _across = reach(letters.shapes([before])[0][1], along)
    (start, _), _across = reach(letters.shapes([after])[0][1], along)
    return start - end
