"""Text a page holds but does not show, and why (M200, #526; M207, #564).

PyMuPDF's text readings leave out three kinds of text. All are still in the file. pypdf reads
them, Poppler's ``pdftotext`` reads the first two, and so does any program that indexes the file:

* **Text outside the visible area.** A page can show only part of itself (its ``/CropBox``). The
  rest still holds whatever was drawn there. TC-045 found ``search``, ``extract_text`` and
  ``redact_text`` blind to it, so a redaction ``search`` checked could look clean while the text
  was still in the file.
* **Text cut off on the page.** A page can draw text inside a clipping region that cuts it away. The
  Alphabet 10-K in the test corpus draws "Cash equivalents" in a column narrower than the words. The
  page shows "sh equivalents", PyMuPDF reads "sh equivalents", and Poppler reads "Cash".
* **Text in a layer that is switched off** (M207). A PDF can put part of a page in a layer, an
  optional content group, which a viewer can show or hide. A layer can be off when the file opens.
  TC-055 found a word in such a layer that ``search`` could not find, so ``redact_text`` refused
  to remove it, while pypdf read it. Poppler does not read it.

The first two come from one setting. Every default PyMuPDF reading sets ``TEXT_MEDIABOX_CLIP``
(MuPDF's newer name for it is ``TEXT_CLIP``, the same bit), and clips to the visible area. With the
bit off and an infinite clip, a reading returns everything the page draws, at the same coordinates.
Measured on the pinned PyMuPDF 1.27.2.3, at all four rotations and on a visible area that does not
start at the page's corner (M200). The same coordinates are what lets a redaction box remove such
text.

The third comes from what MuPDF runs a page for. Run for the screen, ``"View"``, it leaves out every
layer that is off. :func:`~klarpdf.model.page_text.read_page` runs the page's content for nothing,
and then every layer counts as on. A redaction box removes such text too: MuPDF's redaction does not
look at layers.

So this module reads a page as two texts:

* **The layers as they are set**, everything they draw
  (:func:`~klarpdf.model.page_text.read_shown_layers`). A match or a character in it and not in
  the ordinary reading is outside the visible area or cut off. That compares two readings of the
  page. It does not guess from what pages usually look like.
* **The layers that are off**, alone (:func:`~klarpdf.model.page_text.read_layers_off`). None of it
  shows. Read only in a file that has layers. It is read apart because MuPDF joins it into the
  lines of the text near it: read as one text with the rest, a word in a layer that is off made
  the shown word beside it part of a longer word, and searches missed shown text (TC-057 P1).

**Which cause** is decided in this order:

1. **Outside the visible area**: a character none of whose ink is inside it. That is MuPDF's own
   rule: it keeps a character whose ink reaches inside, as ``TEXT_ACCURATE_BBOXES`` measures the
   ink (:meth:`~klarpdf.model.page_text.PageText.ink_of`). The first version judged by the
   character's ordinary box, which reaches above and below its ink, so text just below the visible
   area was called cut off (TC-049 N2). Text in a layer that is off and outside the visible area
   does not show with its layer on either, so this reason comes first.
2. **In a layer that is off**: any other text of the second reading.
3. **Cut off**: any other hidden character of the first.

A fourth kind of hidden text is drawn and not cut off, but nothing shows where it is: white on
white, transparent, or covered (M95, M201, :meth:`~klarpdf.model.page_text.PageText.unseen`).
:meth:`PageMatches.hidden` gives that reason too, so a caller has one place to ask why a match
cannot be seen. It also says whether part of a match shows.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_text import PageText, boxes_touch, read_layers_off, read_page, read_shown_layers

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_text import Char
    from klarpdf.model.tuples import Box

#: Why a match or a line of text cannot be seen. See the module's docstring.
HiddenReason = Literal["outside_visible_area", "clipped", "no_visible_ink", "layer_off"]

#: The text lies outside the part of the page a viewer shows.
OUTSIDE: HiddenReason = "outside_visible_area"
#: The text is inside that part, but the page cuts it off.
CLIPPED: HiddenReason = "clipped"
#: The text is drawn, but nothing shows: white on white, dark on dark, transparent, or covered.
NO_INK: HiddenReason = "no_visible_ink"
#: The text is in a layer that is switched off (M207).
LAYER_OFF: HiddenReason = "layer_off"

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


class Occurrence(NamedTuple):
    """One place a term occurs on a page: one box, or one for each line it wraps."""

    boxes: tuple[Box, ...]
    term: str
    #: The text it was found in. Ask it whether the match is a whole word, its case and its snippet.
    text: PageText


class PageMatches:
    """Where each of ``terms`` occurs on ``page``, whether a viewer shows it or not.

    ``found`` holds ``(term, boxes)`` for each term, every box one place the term occurs in the
    layers as they are set, as ``page.search_for`` gives them. ``found_off`` holds the same for the
    text in a layer that is off, read apart (M207, TC-057 P1). :meth:`occurrences` groups both, and
    :meth:`hidden` says whether a match can be seen.

    One reading serves every term. ``page.search_for`` reads the whole page again for each call,
    so a query of three words used to read each page three times.

    ``texts`` are the page's two :class:`PageText`, for a caller that searches the page more than
    once. Made on first use when not given.
    """

    def __init__(self, page: fitz.Page, terms: list[str], texts: SearchTexts | None = None) -> None:
        self._page = page
        self._terms = terms
        self.texts = texts or SearchTexts(page)
        on = read_shown_layers(page, _SEARCH_FLAGS)
        self.found: list[tuple[str, list[Box]]] = [
            (term, _boxes(page.search_for(term, textpage=on))) for term in terms
        ]
        off = read_layers_off(page, _SEARCH_FLAGS, on)
        self.found_off: list[tuple[str, list[Box]]] = [] if off is None else [
            (term, _boxes(page.search_for(term, textpage=off))) for term in terms
        ]
        self._shown: set[tuple[float, ...]] | None = None
        self._shown_chars: set[tuple[str, tuple[float, ...]]] | None = None

    def __bool__(self) -> bool:
        return any(boxes for _term, boxes in self.found + self.found_off)

    def occurrences(self) -> list[Occurrence]:
        """Each place a term occurs, a match that wraps a line as one: the layers as they are set
        first, in reading order, then the text in a layer that is off."""
        found = [Occurrence(boxes, term, self.texts.on) for term, term_boxes in self.found
                 for boxes in self.texts.on.group_matches(term_boxes, term)]
        if any(boxes for _term, boxes in self.found_off):
            found += [Occurrence(boxes, term, self.texts.off) for term, term_boxes in self.found_off
                      for boxes in self.texts.off.group_matches(term_boxes, term)]
        return found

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

        ``text`` is the :class:`PageText` the match was found in (:attr:`Occurrence.text`).
        ``frame`` is the part of the page the reader sees, when that is smaller than the page's
        visible area: the app's crop that is not saved yet (M48). A match is outside it when one of
        its characters has no ink inside it, the rule MuPDF applies to the visible area once the
        crop is saved.
        """
        if text.reading == "layers_off":   # none of it shows (M207)
            area = shown_area(self._page)
            outside = any(text.has_char_outside(box, area) for box in boxes) or (
                frame is not None and any(text.has_char_outside(box, frame) for box in boxes))
            return Hidden(OUTSIDE if outside else LAYER_OFF, partly=False)
        if not all(self._is_shown(box) for box in boxes):
            area = shown_area(self._page)
            reason = OUTSIDE if any(text.has_char_outside(box, area) for box in boxes) else CLIPPED
            return Hidden(reason, self._partly_shown(boxes, text, frame))
        if frame is not None and any(text.has_char_outside(box, frame) for box in boxes):
            return Hidden(OUTSIDE, self._partly_shown(boxes, text, frame))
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


class SearchTexts:
    """The two texts a search reads on one page, each made on first use (M207): the layers as they
    are set, and the text in a layer that is off. :class:`PageMatches` reads its matches in them."""

    def __init__(self, page: fitz.Page) -> None:
        self._page = page
        self._on: PageText | None = None
        self._off: PageText | None = None

    @property
    def on(self) -> PageText:
        """Everything the layers as they are set draw, also what a viewer does not show (M200)."""
        if self._on is None:
            self._on = PageText(self._page, reading="layers_on")
        return self._on

    @property
    def off(self) -> PageText:
        """The text in a layer that is switched off, alone."""
        if self._off is None:
            self._off = PageText(self._page, reading="layers_off")
        return self._off


def _within(box: Box, area: Box) -> bool:
    """Is all of ``box`` inside ``area``?"""
    return area[0] <= box[0] and area[1] <= box[1] and box[2] <= area[2] and box[3] <= area[3]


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
    #: Why they cannot be seen: :data:`OUTSIDE`, :data:`LAYER_OFF` or :data:`CLIPPED`.
    reason: HiddenReason
    #: The whole line as the file holds it, so ``Ca`` cut off from ``Cash`` reads as a word.
    line: str


def hidden_lines(page: fitz.Page, shown_text: str) -> list[HiddenRun]:
    """The text ``page`` holds and does not show: the layers as they are set in reading order, then
    the text in a layer that is off in reading order.

    ``shown_text`` is the page's ordinary ``get_text("text")``, which the caller has already read.
    One entry for each run of hidden characters on a line that share a reason. White-on-white text
    is in ``shown_text`` already, as it always was.

    A page that hides nothing costs one more reading and a count: the full reading has every
    character the ordinary one has, so the same number of letters means nothing is hidden. Only a
    page that hides something is read character by character. In a file that has layers, each page
    is read with every layer on too, and counted the same way (M207).
    """
    # Every reading gives each character its ink box: the one MuPDF decides by (TC-049 N2).
    area = shown_area(page)
    on = read_shown_layers(page, _INK_FLAGS)
    found: list[HiddenRun] = []
    if _letters(page.get_text("text", textpage=on)) != _letters(shown_text):
        shown = Counter((char, _key(box)) for line in _chars_by_line(page, flags=_INK_FLAGS) for char, box in line)
        for line in _chars_by_line(page, on):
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
    off = read_layers_off(page, _INK_FLAGS, on)
    if off is not None:
        for line in _chars_by_line(page, off):
            whole = "".join(char for char, _box in line).strip()
            run, reason = [], None
            for char, box in line:
                this = reason if char.isspace() else LAYER_OFF if boxes_touch(box, area) else OUTSIDE
                if this != reason:
                    _flush(run, reason, whole, found)
                    run, reason = [], this
                run.append(char)
            _flush(run, reason, whole, found)
    return found


def _letters(text: str) -> int:
    return sum(not ch.isspace() for ch in text)


def _flush(run: list[str], reason: HiddenReason | None, line: str, found: list[HiddenRun]) -> None:
    """Add ``run`` to ``found`` when it is hidden text, not blank."""
    text = "".join(run).strip()
    if reason is not None and text:
        found.append(HiddenRun(text, reason, line))
