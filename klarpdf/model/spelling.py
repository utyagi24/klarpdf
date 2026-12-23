"""How a search reads characters, and where a word ends (M213).

The search (:mod:`klarpdf.model.find_text`) and the check ``redact_text`` makes of its own result both use
these. Two rules for what a word is would be worse than one.
"""

from __future__ import annotations

import unicodedata

#: Characters that take no room and do not show: the zero-width space, joiners, marks that change the direction
#: of the text, and the others Unicode calls ignorable. A search reads past them (scope table, row 4). The soft
#: hyphen is one too, and has its own rule below.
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
#: Curly quotes, low quotes and Hebrew ones, and the straight one the keyboard has for each. Chrome and Firefox
#: read these the same way (#601).
_QUOTES = {**dict.fromkeys("\u2018\u2019\u201a\u201b\u05f3", "'"),
           **dict.fromkeys("\u201c\u201d\u201e\u201f\u05f4", '"')}
#: In a page spelled out as one text: the end of a line that ends in a word's hyphen. Every other line ends in
#: a space.
SPLIT = "\n"


def spelled(ch: str) -> str:
    """``ch`` as a search reads it: as :func:`written_out`, with a straight quote for a curly one."""
    return _QUOTES.get(ch) or written_out(ch)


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


_SQUEEZE = str.maketrans({**dict.fromkeys([*_NOT_SHOWN, *_HYPHENS, SOFT_HYPHEN]), **_JOINED, **_QUOTES})


def squeezed(text: str) -> str:
    """``text`` without its spaces and hyphens, in small letters. A page whose squeezed text does not hold
    the squeezed query has no match."""
    return "".join(lower(text).translate(_SQUEEZE).split())


def same_letter(drawn: str, meant: str) -> bool:
    """Is ``drawn`` what a reader sees as ``meant``? It has no text of its own, or Unicode calls it another form
    of the same letter."""
    return drawn == "\ufffd" or unicodedata.normalize("NFKC", drawn) == unicodedata.normalize("NFKC", meant)


def is_word_char(ch: str) -> bool:
    """Is ``ch`` part of a word? Letters, digits and the underscore are. Anything else ends one."""
    return ch.isalnum() or ch == "_"


def word_beside(text: str, edge: int, step: int) -> int | None:
    """Where the word that the character at ``edge`` belongs to goes on, or ``None`` when it ends there.
    ``step`` is -1 to look before it, and 1 to look after it.

    What follows an accent stored on its own, or a soft hyphen, still belongs to the word: both are part of
    it. So is what follows a soft hyphen at the end of a line.
    """
    if not is_word_char(text[edge]):
        return None
    i = edge + step
    while 0 <= i < len(text):
        ch = text[i]
        if is_word_char(ch):
            return i
        soft = ch == SOFT_HYPHEN or (ch == SPLIT and text[i - 1] == SOFT_HYPHEN)
        if not soft and not unicodedata.category(ch).startswith("M"):
            return None
        i += step
    return None


def stands_alone(text: str, start: int, end: int) -> bool:
    """Do the characters ``start`` to ``end`` neither start nor end inside a longer word?"""
    return word_beside(text, start, -1) is None and word_beside(text, end - 1, 1) is None
