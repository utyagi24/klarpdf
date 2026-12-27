"""How a search reads characters, and where a word ends (M213).

The search (:mod:`klarpdf.model.find_text`) and the marks of a redaction (:mod:`klarpdf.model.redaction_marks`) both
use these. Two rules for what a word is would be worse than one.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

#: Characters that take no room and do not show: the zero-width space, joiners, marks that change the direction
#: of the text, and the others Unicode calls ignorable. A search reads past them (scope table,
#: ``invisible-characters``). The soft hyphen is one too, and has its own rule below.
_NOT_SHOWN = frozenset(chr(code) for first, last in (
    (0x034F, 0x034F), (0x061C, 0x061C), (0x180B, 0x180E), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F),
    (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF)) for code in range(first, last + 1))
#: A hyphen that is there only because the line ended. Some files store every hyphen as one, so inside
#: a line it is matched both as a hyphen and as nothing.
SOFT_HYPHEN = "\u00ad"
#: The hyphen and the no-break hyphen look like the one on the keyboard.
_HYPHENS = frozenset("-\u2010\u2011")
#: One shape that joins several letters, and the letters.
_JOINED = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
           "\ufb05": "st", "\ufb06": "st"}
#: What the keyboard types for a character it does not have: a straight quote for curly quotes, low quotes and Hebrew
#: ones, as Chrome and Firefox read them (#601), and a hyphen for the dash of ``2024\u20132029`` and the minus sign. The
#: list stays this short on purpose (the owner, 2026-12-23).
_TYPED_AS = {**dict.fromkeys("\u2018\u2019\u201a\u201b\u05f3", "'"),
             **dict.fromkeys("\u201c\u201d\u201e\u201f\u05f4", '"'),
             **dict.fromkeys("\u2013\u2212", "-")}
#: In a page spelled out as one text: the end of a line that ends in a word's hyphen. Every other line ends in
#: a space.
SPLIT = "\n"
#: In the same text: a gap in a heading that spaces out its letters, as in ``A N N U A L``. It can be nothing, and it
#: can be a space, because some pages leave no wider gap between two words.
LETTER_GAP = "\x1f"
#: In the same text: the end of a large first letter whose word goes on in the next line, as in ``H`` and ``arkness``.
#: It is part of the word. It can be a space too, because copying gives one there.
RUNS_ON = "\x1e"
#: Three letters or more, each on its own. Two are ordinary words in some languages, such as ``y a`` in Spanish. Digits
#: on their own are often the cells of a table.
SPACED_OUT = re.compile(r"(?<!\S)[^\W\d_](?:\s+[^\W\d_](?![\w'\u2019])){2,}")


def letter_gaps(line: str) -> set[int]:
    """Where ``line`` has a :data:`LETTER_GAP`. A wider gap than one space is between two words."""
    return {run.start() + i for run in SPACED_OUT.finditer(line) for i, ch in enumerate(run.group())
            if ch.isspace() and not run.group()[i - 1].isspace() and not run.group()[i + 1].isspace()}


def is_accent(ch: str) -> bool:
    """Is ``ch`` an accent stored as a character of its own? Unicode gives the marks that sit above or below a letter
    the classes from 200. The marks that make another letter, such as the two dots of a Japanese ``\u304c``, have
    lower ones."""
    return unicodedata.combining(ch) >= 200


def spelled(ch: str) -> str:
    """``ch`` as a search reads it: as :func:`written_out`, with what the keyboard types for it, and with no accent."""
    if "!" <= ch <= "~":   # on the keyboard already, as most letters are
        return ch
    return _TYPED_AS.get(ch) or _without_accents(written_out(ch))


@lru_cache(maxsize=4096)
def _without_accents(text: str) -> str:
    """``text`` with ``e`` for ``\u00e9``: each letter that Unicode calls another letter with an accent, as that one."""
    apart = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(ch for ch in apart if not is_accent(ch)))


def written_out(ch: str) -> str:
    """``ch`` in a line of text: nothing for a character that takes no room and does not show, the
    letters of a joined shape, a plain hyphen, and a plain space for any other space."""
    if ch in _NOT_SHOWN:
        return ""
    if ch in _HYPHENS:
        return "-"
    if ch.isspace() or ch < " ":
        return " "
    return _JOINED.get(ch, ch)


def lower(text: str) -> str:
    """``text`` in small letters, one for one, so that places in it stay the same."""
    small = text.lower()
    if len(small) == len(text):
        return small
    return "".join(one if len(one := ch.lower()) == 1 else ch for ch in text)


class _Squeeze(dict[int, "str | int | None"]):
    """What :func:`squeezed` writes for each character. It looks a new one up once, and remembers it."""

    def __missing__(self, code: int) -> int | None:
        self[code] = kept = None if is_accent(chr(code)) else code
        return kept


_SQUEEZE = _Squeeze(str.maketrans({
    **dict.fromkeys([*_NOT_SHOWN, *_HYPHENS, SOFT_HYPHEN]), **_JOINED,
    **{ch: typed.strip("-") for ch, typed in _TYPED_AS.items()}}))


def squeezed(text: str) -> str:
    """``text`` without its spaces, hyphens and accents, in small letters. A page whose squeezed text does not hold
    the squeezed query has no match."""
    if not text.isascii():
        text = unicodedata.normalize("NFD", text)
    return "".join(lower(text).translate(_SQUEEZE).split())


def same_letter(drawn: str, meant: str) -> bool:
    """Is ``drawn`` what a reader sees as ``meant``? It has no text of its own, or Unicode calls it another form
    of the same letter."""
    return drawn == "\ufffd" or unicodedata.normalize("NFKC", drawn) == unicodedata.normalize("NFKC", meant)


def is_word_char(ch: str) -> bool:
    """Is ``ch`` part of a word? Letters, digits and the underscore are. Anything else ends one."""
    return ch.isalnum() or ch == "_"


def word_beside(text: str, edge: int, step: int, *, spaced_out: bool = False) -> int | None:
    """Where the word that the character at ``edge`` belongs to goes on, or ``None`` when it ends there.
    ``step`` is -1 to look before it, and 1 to look after it.

    What follows a mark stored on its own, or a soft hyphen, still belongs to the word: both are part of
    it. So is what follows a soft hyphen at the end of a line, or :data:`RUNS_ON`. In a word whose letters are
    ``spaced_out``, so is what follows a :data:`LETTER_GAP`.
    """
    if not is_word_char(text[edge]):
        return None
    i = edge + step
    while 0 <= i < len(text):
        ch = text[i]
        if is_word_char(ch):
            return i
        soft = (ch in (SOFT_HYPHEN, RUNS_ON) or (ch == SPLIT and text[i - 1] == SOFT_HYPHEN)
                or (spaced_out and ch == LETTER_GAP))
        if not soft and not unicodedata.category(ch).startswith("M"):
            return None
        i += step
    return None


def stands_alone(text: str, start: int, end: int, *, spaced_out: bool = False) -> bool:
    """Do the characters ``start`` to ``end`` neither start nor end inside a longer word?"""
    return (word_beside(text, start, -1, spaced_out=spaced_out) is None
            and word_beside(text, end - 1, 1, spaced_out=spaced_out) is None)
