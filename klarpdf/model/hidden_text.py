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
ink (:meth:`~klarpdf.model.page_text.PageText.ink_of`). The first version judged by the
character's ordinary box, which reaches above and below its ink, so text just below the visible
area was called cut off (TC-049 N2).

A third kind of hidden text is drawn and not cut off, but nothing shows where it is: white on
white, transparent, or covered (M95, M201, :meth:`~klarpdf.model.page_text.PageText.unseen`).
:meth:`PageMatches.hidden` gives that reason too, so a caller has one place to ask why a match
cannot be seen. It also says whether part of a match shows.

A fourth kind is text the page does not draw (M209, #579): a tag's replacement text, such as the
bank's ``Number United States`` for the letters ``No. US``, and text set to draw nothing that
repeats drawn text, such as SpaceX's invisible copy of each line. Search reads the letters the page
shows (:mod:`klarpdf.model.shown_letters`), so the first is found in a second reading, with the
replacement text. A match found only there is hidden. The second is in the reading search makes,
and :meth:`~klarpdf.model.page_text.PageText.repeats` finds it.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_text import PageText, box_outline, boxes_touch
from klarpdf.model.shown_letters import read_page, read_replacement

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_text import Char
    from klarpdf.model.tuples import Box, Quad

#: Why a match or a line of text cannot be seen. See the module's docstring.
HiddenReason = Literal["outside_visible_area", "clipped", "no_visible_ink", "not_drawn"]

#: The text lies outside the part of the page a viewer shows.
OUTSIDE: HiddenReason = "outside_visible_area"
#: The text is inside that part, but the page cuts it off.
CLIPPED: HiddenReason = "clipped"
#: The text is drawn, but nothing shows: white on white, dark on dark, transparent, or covered.
NO_INK: HiddenReason = "no_visible_ink"
#: The page does not draw the text: a tag's replacement text, or an invisible copy of drawn text
#: (M209).
NOT_DRAWN: HiddenReason = "not_drawn"


class Match(NamedTuple):
    """One match of a search: its boxes, the term that found it, and the reading to ask about it."""

    boxes: tuple[Box, ...]
    term: str
    #: The reading the match was found in. Its letters, its words and its snippet come from it: the
    #: letters the page shows, or for a match only the replacement text holds, that text (M209).
    text: PageText

class Hidden(NamedTuple):
    """Why a match cannot be seen, and whether part of it shows."""

    #: Why the reader cannot see it, or all of it.
    reason: HiddenReason
    #: Part of the match shows and the rest does not: it crosses the edge of the part of the page a
    #: viewer shows, the page cuts part of it off (TC-048 N1), or part of it is drawn with no visible
    #: ink (#536).
    partly: bool


#: ``extract_text``'s reading, with each character's box drawn round its ink (TC-049 N2).
_INK_FLAGS = fitz.TEXTFLAGS_TEXT | fitz.TEXT_ACCURATE_BBOXES

#: ``page.search_for``'s own default, named so both readings of a search use it.
_SEARCH_FLAGS = (
    fitz.TEXT_DEHYPHENATE
    | fitz.TEXT_PRESERVE_WHITESPACE
    | fitz.TEXT_PRESERVE_LIGATURES
    | fitz.TEXT_MEDIABOX_CLIP
)


def all_text(page: fitz.Page) -> str:
    """Every character ``page`` draws, as ``page.get_text("text")`` reads the ones it shows.

    What a redaction's checks read (M200). They compare the text before and after, and text a
    viewer does not show must count: other programs read it.
    """
    return str(page.get_text("text", textpage=read_page(page, fitz.TEXTFLAGS_TEXT)))


def shown_area(page: fitz.Page) -> Box:
    """The part of ``page`` a viewer shows, in the coordinates ``search_for`` gives boxes in.

    Unrotated, and measured from the top-left of the part shown. It is the page's visible area
    (``/CropBox``). The same rect ``resolve_clip`` checks ``render_page``'s clip against
    (``model/export.py``).
    """
    rect = page.rect * page.derotation_matrix
    return (rect.x0, rect.y0, rect.x1, rect.y1)


def _key(box: Box) -> tuple[float, ...]:
    """A box as a set key. Both readings give a character the same box, to the last digit."""
    return tuple(round(v, 2) for v in box)


def _boxes(rects: list[fitz.Rect]) -> list[Box]:
    return [(r.x0, r.y0, r.x1, r.y1) for r in rects]


def _outline(quad: fitz.Quad) -> Quad:
    """``quad``'s corners as plain points, in MuPDF's order."""
    ul, ur, ll, lr = quad.ul, quad.ur, quad.ll, quad.lr   # each reading makes a new point
    return ((ul.x, ul.y), (ur.x, ur.y), (ll.x, ll.y), (lr.x, lr.y))


def _with_outlines(quads: list[fitz.Quad]) -> list[tuple[Box, Quad]]:
    """The boxes ``page.search_for`` gives for these matches, each with its outline (M208).

    A match on a line drawn at an angle has an upright box far larger than itself, which covers the
    lines it crosses (#573). Its outline is tilted with the line and covers only its letters.

    Without ``quads``, ``search_for`` joins two boxes on one line that overlap. This joins them the
    same way, so each box is the one it gives. A joined box's outline is the box itself.
    """
    rects = [quad.rect for quad in quads]
    outlines: list[Quad | None] = [_outline(quad) for quad in quads]
    i = 0
    while i < len(rects) - 1:
        first, second = rects[i], rects[i + 1]
        if first.y1 != second.y1 or (first & second).is_empty:
            i += 1
            continue
        rects[i] = first | second
        outlines[i] = None
        del rects[i + 1], outlines[i + 1]
    boxes = [(rect.x0, rect.y0, rect.x1, rect.y1) for rect in rects]
    return [(box, outline or box_outline(box)) for box, outline in zip(boxes, outlines, strict=True)]


def search_terms(query: str, whole_words: bool) -> list[str]:
    """The terms a search for ``query`` looks for, each found on its own by :class:`PageMatches`.

    With ``whole_words``, the query is one term, a phrase. Without it, each word is a term. A query
    with no word in it, empty or spaces alone, has no term either way (M203, #537).
    ``page.search_for("")`` returns ``None`` rather than an empty list, so an empty phrase made the
    search fail, and a phrase of spaces found the gaps between words.
    """
    words = query.split()
    if not words:
        return []
    return [query] if whole_words else words


class PageMatches:
    """Where each of ``terms`` occurs on ``page``, whether a viewer shows it or not.

    ``found`` holds ``(term, boxes)`` for each term, every box one place the term occurs, as
    ``page.search_for`` gives them. :meth:`grouped` makes them matches. :meth:`hidden` says whether
    a match can be seen.

    One reading serves every term. ``page.search_for`` reads the whole page again for each call,
    so a query of three words used to read each page three times.

    It reads the letters the page shows (:mod:`klarpdf.model.shown_letters`). On a page whose
    replacement text holds more than spaces, it reads that text too, and keeps each match found
    there and not among the letters the page shows (M209): the bank's ``United States``.
    """

    def __init__(self, page: fitz.Page, terms: list[str]) -> None:
        self._page = page
        self._terms = terms
        everything = read_page(page, _SEARCH_FLAGS)
        matches = [_with_outlines(page.search_for(term, textpage=everything, quads=True)) for term in terms]
        self.found: list[tuple[str, list[Box]]] = [
            (term, [box for box, _outline in found]) for term, found in zip(terms, matches, strict=True)
        ]
        self._outlines: list[list[Quad]] = [[outline for _box, outline in found] for found in matches]
        # The matches only the replacement text holds, term by term (M209).
        self._replaced: list[list[tuple[Box, Quad]]] = [[] for _term in terms]
        replacement = read_replacement(page, _SEARCH_FLAGS)
        if replacement is not None:
            for i, term in enumerate(terms):
                shown = {_key(box) for box in self.found[i][1]}
                self._replaced[i] = [
                    (box, outline)
                    for box, outline in _with_outlines(page.search_for(term, textpage=replacement, quads=True))
                    if _key(box) not in shown
                ]
        self._outline_of: dict[Box, Quad] = {
            box: outline for found in matches + self._replaced for box, outline in found
        }
        self._replacement_text: PageText | None = None
        self._shown: set[tuple[float, ...]] | None = None
        self._shown_chars: set[tuple[str, tuple[float, ...]]] | None = None

    def __bool__(self) -> bool:
        return any(boxes for _term, boxes in self.found) or any(self._replaced)

    def grouped(self, text: PageText) -> list[Match]:
        """Every match, one entry per occurrence, term by term.

        ``text`` is a :class:`PageText` of the same page, built with ``hidden=True``. It groups the
        boxes of a match that wraps a line break, and notes which letters each box holds
        (:meth:`~klarpdf.model.page_text.PageText.group_matches`). A match only the replacement text
        holds is grouped by a :class:`PageText` of that text, and carries it: read its letters, its
        words and its snippet from :attr:`Match.text`. A term with such matches comes back sorted
        by where each match starts on the page, from the top.
        """
        found: list[Match] = []
        for (term, term_boxes), outlines, replaced in zip(self.found, self._outlines, self._replaced, strict=True):
            mine = [Match(boxes, term, text) for boxes in text.group_matches(term_boxes, term, outlines)]
            if replaced:
                if self._replacement_text is None:
                    self._replacement_text = PageText(self._page, hidden=True, replacement=True, shown=text)
                mine += [Match(boxes, term, self._replacement_text) for boxes in self._replacement_text.group_matches(
                    [box for box, _outline in replaced], term, [outline for _box, outline in replaced])]
                mine.sort(key=lambda match: (round(match.boxes[0][1], 1), match.boxes[0][0]))
            found += mine
        return found

    def outlines(self, boxes: tuple[Box, ...]) -> tuple[Quad, ...]:
        """The outline of each of a match's ``boxes``: four corners that tilt with its line (M208.2).

        A match on a word drawn at an angle covers far less than its upright box. Its outline is
        what the app highlights and what the bridge's ``search`` gives.
        """
        return tuple(self._outline_of.get(box, box_outline(box)) for box in boxes)

    def _is_shown(self, box: Box) -> bool:
        """Does the ordinary reading, the one that leaves hidden text out, find this match too?

        Read on first use. Only a page with a match pays for the second reading.
        """
        if self._shown is None:
            shown = read_page(self._page, _SEARCH_FLAGS, everything=False)
            self._shown = {
                _key(box)
                for term in self._terms
                for box in _boxes(self._page.search_for(term, textpage=shown))
            }
        return _key(box) in self._shown

    def hidden(self, boxes: tuple[Box, ...], text: PageText, frame: Box | None = None) -> Hidden | None:
        """Why the match at ``boxes`` cannot be seen, and whether part of it shows; ``None`` when
        all of it can be seen.

        ``text`` is a :class:`PageText` of the same page, built with ``hidden=True``: the match's
        :attr:`Match.text`. ``frame`` is the part of the page the reader sees, when that is smaller
        than the page's visible area: the app's crop that is not saved yet (M48). A match is outside
        it when one of its characters has no ink inside it, the rule MuPDF applies to the visible
        area once the crop is saved.

        A match only the page's replacement text holds is not drawn, all of it: the page shows
        other letters there (M209). A match whose letters are set to draw nothing over drawn letters
        is not drawn either, and partly shown when some of its letters are not such a copy.
        """
        if text.replacement:
            return Hidden(NOT_DRAWN, partly=False)
        if not all(self._is_shown(box) for box in boxes):
            area = shown_area(self._page)
            reason = OUTSIDE if any(text.has_char_outside(box, area) for box in boxes) else CLIPPED
            return Hidden(reason, self._partly_shown(boxes, text, frame))
        if frame is not None and any(text.has_char_outside(box, frame) for box in boxes):
            return Hidden(OUTSIDE, self._partly_shown(boxes, text, frame))
        again: list[Char] = []
        other = False
        for box in boxes:
            box_again, box_other = text.repeats(box)
            again += box_again
            other = other or box_other
        if again:   # an invisible copy of drawn text (M209)
            return Hidden(NOT_DRAWN, partly=other)
        unseen: list[Char] = []
        shown = False
        for box in boxes:
            box_unseen, box_shown = text.unseen(box)
            unseen += box_unseen
            shown = shown or box_shown
        if not unseen:
            return None
        # A letter the ordinary reading keeps can lie almost wholly beyond the edge of the part
        # shown: at the top of page 86 of the SpaceX prospectus, an "h" has 0.0009 pt of ink inside
        # it. Where such a letter shows nothing, the edge is why.
        area = shown_area(self._page)
        outside = any(not _within(text.ink_of(char), area) for char in unseen)
        return Hidden(OUTSIDE if outside else NO_INK, partly=shown)

    def _partly_shown(self, boxes: tuple[Box, ...], text: PageText, frame: Box | None) -> bool:
        """Does any character of a hidden match show? (TC-048 N1)

        A character shows when the ordinary reading has it at the same place, and, with ``frame``,
        when some of its ink is inside the frame. The first version reported "Straddleword", which
        crosses the edge of the part shown, as wholly hidden while the page showed "Straddle".
        """
        if self._shown_chars is None:
            self._shown_chars = {
                (char, _key(box)) for line in _chars_by_line(self._page) for char, box in line
            }
        chars = [c for box in boxes for c in text.chars_under(box) if not c[4].isspace()]
        return any(
            (c[4], _key((c[0], c[1], c[2], c[3]))) in self._shown_chars
            and (frame is None or boxes_touch(text.ink_of(c), frame))
            for c in chars
        )


def _within(box: Box, area: Box) -> bool:
    """Is all of ``box`` inside ``area``?"""
    return area[0] <= box[0] and area[1] <= box[1] and box[2] <= area[2] and box[3] <= area[3]


def _letters(text: str) -> int:
    return sum(not ch.isspace() for ch in text)


def _chars_by_line(
    page: fitz.Page, textpage: fitz.TextPage | None = None, flags: int = fitz.TEXTFLAGS_TEXT
) -> list[list[tuple[str, Box]]]:
    """Each line's characters, as ``(character, box)``, in reading order.

    From ``textpage`` when one is given, else from the ordinary reading of ``page`` with ``flags``:
    the letters the page shows, as every reading compared with it reads them (M209).
    """
    if textpage is None:
        textpage = read_page(page, flags, everything=False)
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
