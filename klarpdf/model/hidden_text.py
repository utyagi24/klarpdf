"""Text a page holds but does not show, and why (M200, #526).

PyMuPDF's text readings leave out two kinds of text. Both are still in the file. pypdf reads
them, Poppler's ``pdftotext`` reads them, and so does any program that indexes the file:

* **Text outside the visible area.** A page can show only part of itself (its ``/CropBox``). The
  rest still holds whatever was drawn there. TC-045 found ``search``, ``extract_text`` and
  ``redact_text`` blind to it, so a redaction ``search`` checked could look clean while the text
  was still in the file.
* **Text cut off on the page.** A page can draw text inside a clipping region that cuts it away. The
  Alphabet 10-K in the test corpus draws "Cash equivalents" in a column narrower than the words. The
  page shows "sh equivalents", PyMuPDF reads "sh equivalents", and Poppler reads "Cash".

Both come from one setting. Every default PyMuPDF reading sets ``TEXT_MEDIABOX_CLIP`` (MuPDF's
newer name for it is ``TEXT_CLIP``, the same bit), and clips to the visible area. With the bit off
and an infinite clip, a reading returns everything the page draws, at the same coordinates. Measured
on the pinned PyMuPDF 1.27.2.3, at all four rotations and on a visible area that does not start at
the page's corner (M200). The same coordinates are what lets a redaction box remove such text.

So this module reads a page twice: everything, and what a viewer shows. A match or a character in
the first reading and not in the second is hidden. That compares two readings of the page. It does
not guess from what pages usually look like.

**Which of the two causes** is decided by where the text's ink is: a character none of whose ink is
inside the visible area is outside it, and any other hidden character is cut off. That is MuPDF's
own rule: it keeps a character whose ink reaches inside, as ``TEXT_ACCURATE_BBOXES`` measures the
ink. The first version judged by the character's ordinary box, which reaches above and below its ink,
so text just below the visible area was called cut off (TC-049 N2). Measured on one letter moved across
the bottom edge in steps, MuPDF kept it exactly while the ink reached inside. At the right edge it left
out a letter whose ink, as measured, reached 0.1 points inside, so less than a point of disagreement
remains there.

A third kind of hidden text is drawn and not cut off, but nothing shows where it is: white on white,
transparent, or covered. :mod:`klarpdf.model.letters_shown` says, for each letter a search finds,
which of all these it is.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_text import boxes_touch, read_page, shown_area

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.tuples import Box

#: Why a match or a line of text cannot be seen. See the module's docstring.
HiddenReason = Literal["outside_visible_area", "clipped", "no_visible_ink"]
#: Why a match of a search cannot be seen: one of those, or something is drawn over it (M213).
MatchReason = HiddenReason | Literal["covered"]

#: The text lies outside the part of the page a viewer shows.
OUTSIDE: HiddenReason = "outside_visible_area"
#: The text is inside that part, but the page cuts it off.
CLIPPED: HiddenReason = "clipped"
#: The text is drawn, and something drawn after it hides it: a box, or a picture (M213).
COVERED: MatchReason = "covered"
#: The text is drawn, but nothing shows: white on white, dark on dark, transparent, or too small.
NO_INK: HiddenReason = "no_visible_ink"


class Hidden(NamedTuple):
    """Why a match cannot be seen, and whether part of it shows."""

    #: Why the reader cannot see it, or all of it.
    reason: MatchReason
    #: Part of the match shows and the rest does not: it crosses the edge of the part of the page a
    #: viewer shows, the page cuts part of it off (TC-048 N1), or part of it is drawn with no visible
    #: ink (#536).
    partly: bool


#: ``extract_text``'s reading, with each character's box drawn round its ink (TC-049 N2).
_INK_FLAGS = fitz.TEXTFLAGS_TEXT | fitz.TEXT_ACCURATE_BBOXES


def all_text(page: fitz.Page, *, drawn: bool = False) -> str:
    """Every character ``page`` draws, as ``page.get_text("text")`` reads the ones it shows.

    What a redaction's checks read (M200). They compare the text before and after, and text a
    viewer does not show must count: other programs read it.

    ``drawn`` reads the letters the page draws where a tag gives other words for them (M213, #579).
    """
    flags = fitz.TEXTFLAGS_TEXT | (fitz.TEXT_IGNORE_ACTUALTEXT if drawn else 0)
    return str(page.get_text("text", textpage=read_page(page, flags)))


def _key(box: Box) -> tuple[float, ...]:
    """A box as a set key. Both readings give a character the same box, to the last digit."""
    return tuple(round(v, 2) for v in box)


def _letters(text: str) -> int:
    return sum(not char.isspace() for char in text)


def _chars_by_line(
    page: fitz.Page, textpage: fitz.TextPage | None = None, flags: int = fitz.TEXTFLAGS_TEXT
) -> list[list[tuple[str, Box]]]:
    """Each line's characters, as ``(character, box)``, in reading order.

    From ``textpage`` when one is given, else from the ordinary reading of ``page`` with ``flags``.
    """
    if textpage is None:
        raw = page.get_text("rawdict", flags=flags)
    else:
        raw = page.get_text("rawdict", textpage=textpage)
    return [
        [(char["c"], tuple(char["bbox"])) for span in line["spans"] for char in span["chars"]]
        for block in raw["blocks"]
        if block.get("type") == 0
        for line in block["lines"]
    ]


class HiddenRun(NamedTuple):
    """A run of text on one line that the page holds and does not show."""

    #: The hidden characters.
    text: str
    #: Why they cannot be seen: :data:`OUTSIDE` or :data:`CLIPPED`.
    reason: HiddenReason
    #: The whole line as the file holds it, so ``Ca`` cut off from ``Cash`` reads as a word.
    line: str


def hidden_lines(page: fitz.Page, shown_text: str) -> list[HiddenRun]:
    """The text ``page`` holds and does not show, in reading order.

    ``shown_text`` is the page's ordinary ``get_text("text")``, which the caller has already read.
    One entry for each run of hidden characters on a line that share a reason. White-on-white text
    is in ``shown_text`` already, as it always was.

    A page that hides nothing costs one more reading and a count: the full reading has every
    character the ordinary one has, so the same number of letters means nothing is hidden. Only a
    page that hides something is read character by character, twice.
    """
    # Both readings give each character its ink box: the one MuPDF decides by (TC-049 N2).
    everything = read_page(page, _INK_FLAGS)
    if _letters(page.get_text("text", textpage=everything)) == _letters(shown_text):
        return []
    shown = Counter((char, _key(box)) for line in _chars_by_line(page, flags=_INK_FLAGS) for char, box in line)
    area = shown_area(page)
    found: list[HiddenRun] = []
    for line in _chars_by_line(page, everything):
        whole = "".join(char for char, _box in line).strip()
        run: list[str] = []
        reason: HiddenReason | None = None
        for char, box in line:
            key = (char, _key(box))
            this: HiddenReason | None = None
            if shown[key] > 0:  # the ordinary reading has it: shown
                shown[key] -= 1
            elif char.isspace():  # no ink: it goes with the run it is in
                this = reason
            else:
                this = CLIPPED if boxes_touch(box, area) else OUTSIDE
            if this != reason:
                _flush(run, reason, whole, found)
                run, reason = [], this
            run.append(char)
        _flush(run, reason, whole, found)
    return found


def _flush(run: list[str], reason: HiddenReason | None, line: str, found: list[HiddenRun]) -> None:
    """Add ``run`` to ``found`` when it is hidden text, not blank."""
    text = "".join(run).strip()
    if reason is not None and text:
        found.append(HiddenRun(text, reason, line))
