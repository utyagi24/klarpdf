"""Per-page text geometry: "what words/characters are under this box?" answered cheaply.

:class:`PageText` indexes a page **once** and answers every box lookup from that index. It exists
because the obvious way to ask — ``page.get_textbox(rect)`` — is wrong twice over, and both faults
cost real time before they were found (M78.7 in search, M78.8 in the annotations list):

* **It is O(page), not O(box).** ``get_textbox`` is a wrapper for ``get_text("text", clip=rect)``,
  so it re-extracts the page's whole text on *every call* — ~31 ms measured on a dense page. Any
  loop over boxes therefore re-reads the same page once per box: a one-letter search query
  (~72 000 hits on a 320-page file) took ~37 minutes, and an annotations list rebuild took 15.7 s
  at 200 highlights.
* **It answers by clipping**, so it returns whatever else shares the rect's band rather than what
  the rect covers. On single-spaced text the line above bleeds in; on a two-column page the other
  column does — 567 of 700 single-word boxes on one real page read back as something other than
  the word. :meth:`text_under` takes each character whose **centre** falls inside the box instead,
  which is both faster and what the callers actually meant.

The index is per **line band**: a box can only touch a word (or char) whose line shares its
vertical extent, so a lookup scans one line rather than one page. The char index is built lazily —
only :meth:`text_under` needs it, and the word-based lookups are the common case.

Lives in ``model/`` rather than beside either caller: it is pure PyMuPDF text geometry with no Qt
and no viewer or panel state, and both users (``viewer.search``, ``organize.annotations_panel``)
are downstream of the model. The alternative — a copy each — would leave two copies of a routine
that has already been subtly wrong once.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import TypeVar

import pymupdf as fitz

from klarpdf.model.shown_letters import DRAWS, Placed, over_drawn, placed, read_page, read_replacement
from klarpdf.model.tuples import Box, Point, Quad, Word

_SNIPPET_WORDS = 4   # context words kept either side of a match in a snippet

#: One character of ``get_text("rawdict")``: its box and the character.
Char = tuple[float, float, float, float, str]
#: One span's paint, from ``get_text("dict")``: its box, its packed ``0xRRGGBB`` colour, its alpha.
Span = tuple[Box, int, int]

_T = TypeVar("_T")
#: One line of an index: its top, its bottom, and its entries.
_Line = tuple[float, float, list[_T]]

# ---- text that shows no ink (M95, M201) ------------------------------------------
#
# White-on-white text is the classic redaction hazard: live to `get_text`, copy-paste and every
# downstream indexer, and absent from the render a human signs off on. A machine-generated bill
# found in TC-003 carried its account number twice that way, in 10 pt Arial at the extreme margins.
#
# **Colour alone cannot answer this, and the measurement is what says so.** That same page has 21
# white spans; 19 of them are ordinary table headers — "Customer Name", "Bill Date" — painted on
# dark banners and perfectly legible. A "white means invisible" rule would have flagged all 21, and
# a flag that fires on every table header of every bill is one a reader learns to ignore, which is
# worse than no flag on the two that matter.
#
# So the answer comes from the page's drawing: where a letter is drawn, does the page show more than
# one flat colour? Measured on that page: a spread of 1 for the two invisible tags, 163-215 for all
# 19 legible headers. The gap is not close, which is what makes the threshold safe.
#
# M95 judged a match's box as a whole, and drew it only when its text was pale or see-through. Both
# missed text a reader cannot see (M201). Black text under a white box, a grey box or a picture is
# not pale, so it was never drawn (#533). And a match half black and half white drew as more than one
# colour, so it was called shown, or wholly hidden when its two halves had a box each (#536). So each
# letter of a match is judged by the drawing where it sits.
#
# Drawing every letter of every match made `search` two to two and a half times slower on large
# files. Most letters need no drawing: ink that stands out from white, on the bare page, shows. So a
# match is drawn only when its paint could vanish against what is under it: against the bare page
# when its paint is close to white, or against a picture or shape under or over it, whose colour
# only the drawing knows (`PageText._could_hide`).
#
# On a page with a box under all its text, that is every match, and one drawing for each made a
# search for "c" on a 128-page annual report 3.6 times slower than before M201 (#558). So the page is
# drawn once at its own size first, and only the letters that drawing cannot settle are drawn at
# 288 dpi (M205.2, `PageText._shown_at_page_size`).
_INVISIBLE_CONTRAST = 12  # a spread below this in every colour, where a letter is drawn: nothing shows
#: How much larger than the page's own size the page is drawn to judge a letter: 288 dpi. At 72 dpi
#: the "e" of 5 pt text covered three pixels too alike to count as ink, on a page that shows it.
_INK_ZOOM = 4
#: The most pixels the first drawing, of the whole page at its own size, may hold: 2048 by 2048,
#: 12.6 MB. Every page up to A1 fits. A larger page is judged at :data:`_INK_ZOOM` alone, as
#: before M205.2: drawn whole at its own size, a page 200 inches square took 1.2 GB (TC-055 P1).
_PAGE_SIZE_PIXELS = 2048 * 2048
#: The drawing log's names for text. Text drawn under or over text is not counted (M201).
_TEXT_KINDS = frozenset({"fill-text", "stroke-text", "ignore-text"})
#: The height of each band of the drawing log's index, in points.
_LOG_BAND = 48.0


# ---- reading the page (M200, M209) -------------------------------------------------
#
# Every reading comes from `read_page`, in `klarpdf.model.shown_letters`: the letters the page
# shows, and with `everything`, also the text a viewer does not show, outside the visible area and
# cut off on the page (M200). `klarpdf.model.hidden_text` says why that text matters.


def _bands(y0: float, y1: float, height: float) -> range:
    """The bands of :meth:`PageText._log_near`'s index that the heights ``y0`` to ``y1`` meet, on a
    page ``height`` tall. Only the page's own bands: the letters it judges are on the page, and a
    shape can have a box with no end."""
    top = math.floor(min(max(y0, 0.0), height) / _LOG_BAND)
    return range(top, max(top, math.floor(min(max(y1, 0.0), height) / _LOG_BAND)) + 1)


def _varies(samples: bytes, stride: int, x0: int, y0: int, x1: int, y1: int) -> bool:
    """Does any one colour vary by :data:`_INVISIBLE_CONTRAST` or more across the pixels ``x0`` to
    ``x1``, ``y0`` to ``y1`` of an RGB drawing with ``stride`` bytes a row? (M201)

    Each colour on its own, so red text on a grey of the same brightness still shows. The middle row
    first: it crosses most letters' ink, so a letter that shows is usually settled by one row.
    """
    low, high = [255, 255, 255], [0, 0, 0]
    rows = list(range(y0, y1))
    middle = len(rows) // 2
    for y in rows[middle:] + rows[:middle]:
        row = samples[y * stride + x0 * 3:y * stride + x1 * 3]
        for c in range(3):
            part = row[c::3]
            least, most = min(part), max(part)
            if least < low[c]:
                low[c] = least
            if most > high[c]:
                high[c] = most
            if high[c] - low[c] >= _INVISIBLE_CONTRAST:
                return True
    return False


def boxes_touch(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def shares_line(word: Box, box: Box) -> bool:
    """Do ``word`` and ``box`` sit on the same line of text, rather than merely overlapping? (M96)

    A word's box is not the ink — it spans the font's full ascender-to-descender height, so on a
    tightly-leaded page consecutive lines' boxes **overlap vertically**. :func:`boxes_touch` is a
    plain 2-D intersection and cannot tell that apart from a word the box genuinely covers, so a hit
    was "striking" words from the line above and below it.

    That is not cosmetic: :meth:`PageText.is_whole_word` reads the first and last struck word as the
    ones at the hit's edges, so a neighbour from the previous line — whose letters of course extend
    to the left of the hit — made the left edge look like the middle of a word and the match was
    dropped. On the SSA-3, ``search "Security"`` with ``whole_words`` on returned **1 of 5**: four
    were rejected against words on an adjacent line (TC-004).

    The test is by **centre**, in either direction: a word belongs to the box when its own vertical
    midline falls inside the box, or the box's midline falls inside the word. One direction alone is
    not enough — the first fails a hit box shorter than its word, the second fails a box spanning a
    line whose words are shorter than it — and requiring either keeps both cases while still putting
    a whole line's leading between a word and its neighbour's midline.
    """
    word_middle = (word[1] + word[3]) / 2
    box_middle = (box[1] + box[3]) / 2
    return box[1] <= word_middle <= box[3] or word[1] <= box_middle <= word[3]


def _box_key(char: Char) -> tuple[float, ...]:
    """A character's box as a dict key."""
    return (round(char[0], 2), round(char[1], 2), round(char[2], 2), round(char[3], 2))


def _centre_inside(char: Box | Char, box: Box) -> bool:
    """Does ``char``'s centre fall inside ``box``? The rule the whole module answers by.

    A character belongs to *one* box — the one containing its midpoint — which is what makes
    "the text under this rectangle" well defined when rectangles overlap, and what lets
    :meth:`PageText.text_under_all` deduplicate by character rather than by geometry.
    """
    return box[0] <= (char[0] + char[2]) / 2 <= box[2] and box[1] <= (char[1] + char[3]) / 2 <= box[3]


def _is_word_char(ch: str) -> bool:
    """Does ``ch`` carry word content, as opposed to being punctuation wrapped around it?"""
    return ch.isalnum() or ch == "_"


def _inside(outline: Quad, point: Point) -> bool:
    """Is ``point`` inside ``outline``, or on its edge? (M208)

    An outline has four straight sides, and a point is inside when it is on the same side of each.
    """
    ul, ur, ll, lr = outline
    corners = (ul, ur, lr, ll)   # in order around the edge
    sides = [(bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)
             for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1], strict=True)]
    return all(side >= 0 for side in sides) or all(side <= 0 for side in sides)


def box_outline(box: Box) -> Quad:
    """The outline of the upright rectangle ``box``: its four corners, in MuPDF's order (M208)."""
    return ((box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3]))


def is_tilted(outline: Quad, box: Box) -> bool:
    """Does ``outline`` cover less than its upright ``box``: is it drawn at an angle? (M208.2)

    Compared to two decimals, as the bridge gives a box. Text turned a quarter or upside down fills
    its box, with its corners in another order, so it is not tilted.
    """
    level = box_outline(box)
    if outline == level:
        return False   # nearly every match: no rounding needed
    return {(round(x, 2), round(y, 2)) for x, y in outline} != {(round(x, 2), round(y, 2)) for x, y in level}


def _tokens(chars: list[Char]) -> list[tuple[int, int]]:
    """Where each word of a line starts and ends in ``chars``, split as ``get_text("words")`` splits
    them (M208). So a match read along its line keeps the words, and the whole-word rule, that its
    box gave it.

    PyMuPDF's rule. A word ends at a space or a control character, a no-break space, or a mark that
    changes the direction of the text, and where right-to-left letters meet others. A zero-width
    joiner cannot start a word. A word none of whose letters takes room on the page is left out. A
    bank's fee schedule has such words: its tags give the letters "No. US" the replacement text
    "Number United States", PyMuPDF reads the replacement text instead, and "United States" gets no
    width. A snippet quoted it (TC-059). The replacement text itself is #579.
    """
    tokens: list[tuple[int, int]] = []
    start: int | None = None
    rtl = sized = False
    for i, char in enumerate(chars):
        code = ord(char[4])
        if start is None and code == 0x200D:
            continue
        breaks = code <= 32 or code == 160 or 0x202A <= code <= 0x202E
        if start is not None and (breaks or (0x590 <= code <= 0x900) != rtl):
            if sized:
                tokens.append((start, i))
            start = None
        if breaks:
            continue
        if start is None:
            start, sized = i, False
        rtl = 0x590 <= code <= 0x900
        sized = sized or (char[0] < char[2] and char[1] < char[3])
    if start is not None and sized:
        tokens.append((start, len(chars)))
    return tokens


def _overhang(chars: list[Char], tokens: list[tuple[int, int]], start: int, end: int) -> str:
    """The characters of the words a match from ``chars[start]`` to ``chars[end - 1]`` lies in that
    are not part of the match: the ``less`` of ``expressionless``, the ``.`` of ``expression.``
    ``tokens`` are the line's words, as :func:`_tokens` gives them."""
    inside = [(a, b) for a, b in tokens if a < end and start < b]
    if not inside:
        return ""
    return "".join(c[4] for c in chars[inside[0][0]:start] + chars[end:inside[-1][1]])


def _fills(chars: list[Char], box: Box) -> bool:
    """Do ``chars``, a line's characters inside ``box``, fill it exactly, to two decimals? (M209)

    Spaces count: a match that wraps a line break has a box that ends with the space after its last
    word, as ``search_for`` gives it.
    """
    filled = (min(c[0] for c in chars), min(c[1] for c in chars), max(c[2] for c in chars), max(c[3] for c in chars))
    return _box_key((*filled, "")) == _box_key((*box[:4], ""))


def _windowed(words: list[str], matched: list[int]) -> str:
    """``words`` around the ones at ``matched``, ±``_SNIPPET_WORDS``, with an ellipsis on each side
    that was cut."""
    lo = max(0, matched[0] - _SNIPPET_WORDS)
    hi = min(len(words), matched[-1] + 1 + _SNIPPET_WORDS)
    return ("… " if lo > 0 else "") + " ".join(words[lo:hi]) + (" …" if hi < len(words) else "")


class PageText:
    """A page's words (and, on demand, its characters) indexed by line for box lookups.

    Build from a ``page`` for the full service, or from a bare ``words`` list
    (``get_text("words")``) when only the word-based lookups are wanted and there is no page to
    hand — :meth:`text_under` is then empty, since characters can only come from a page.

    ``hidden`` reads all the text the page holds, also the text a viewer does not show: outside the
    visible area, or cut off on the page (M200, :mod:`klarpdf.model.hidden_text`). Search and
    redaction read it. Other callers read what the page shows, the text under a mark for example.

    ``replacement`` reads the page with its replacement text instead of the letters it shows
    (M209, :mod:`klarpdf.model.shown_letters`). Search reads a match only that text holds with it,
    such as the bank's ``United States``. ``shown`` is a :class:`PageText` of the letters the same
    page shows: such a match is quoted from its line as the page shows it.
    """

    def __init__(
        self,
        page: fitz.Page | None = None,
        words: list[Word] | None = None,
        *,
        hidden: bool = False,
        replacement: bool = False,
        shown: PageText | None = None,
    ) -> None:
        self._page = page
        self._hidden = hidden
        #: Read with the page's replacement text, not the letters it shows (M209).
        self.replacement = replacement
        self._shown = shown
        self._textpage: fitz.TextPage | None = None
        if words is None:
            if page is None:
                raise ValueError("PageText needs a page or a list of words")
            words = page.get_text("words", textpage=self._read(page))
        self.words: list[Word] = words
        self._by_key: dict[tuple[int, int], list[tuple[int, Word]]] = {}
        for i, w in enumerate(self.words):
            self._by_key.setdefault((w[5], w[6]), []).append((i, w))
        self._lines = [(min(w[1] for _, w in ws), max(w[3] for _, w in ws), ws)
                       for ws in self._by_key.values()]
        self._chars: list[_Line[Char]] | None = None
        # Each letter set to draw nothing, by the id of its entry in the character index, and the
        # line it is on (M209). Whether it repeats drawn text is worked out a line at a time, for
        # the lines a match asks about: `_repeats`.
        self._undrawn: dict[int, int] = {}
        self._repeating: dict[int, dict[int, bool]] = {}
        # Each line's drawn letters, by the line's index, for `_repeats`.
        self._drawn_of: dict[int, list[Placed]] = {}
        self._spans: list[_Line[Span]] | None = None
        self._log: dict[int, list[Box]] | None = None
        self._turn: tuple[float, float, float, float, float, float] | None = None
        self._under: dict[tuple[float, ...], list[list[Char]]] = {}
        # Each search match's own letters, by its box: the line they are on in `_char_lines`, and
        # where they start and end in it. Noted by `group_matches` (M208).
        self._runs: dict[tuple[float, ...], tuple[int, int, int]] = {}
        # Each line's words, where they start and end and what they say, read once (TC-059 N1).
        self._line_words: dict[int, tuple[list[tuple[int, int]], list[str]]] = {}
        self._drawing: fitz.DisplayList | None = None
        # The page drawn once at its own size: its pixels, the bytes in a row, and the drawing's
        # left, top, right and bottom. Empty when it cannot be drawn (M205.2).
        self._page_size: tuple[bytes, int, int, int, int, int] | None = None
        self._inks: dict[tuple[str, tuple[float, ...]], Box] | None = None

    def _read(self, page: fitz.Page) -> fitz.TextPage:
        """One reading of ``page``, which serves its words, its spans and its characters (M200).

        Each used to read the page on its own, and a search reads three of them. Their usual
        settings, ``TEXTFLAGS_WORDS`` and ``TEXTFLAGS_TEXT``, are the same number, 195, in the
        pinned PyMuPDF, so one reading gives each what its own did.
        """
        if self._textpage is None:
            replaced = (read_replacement(page, fitz.TEXTFLAGS_TEXT, everything=self._hidden)
                        if self.replacement else None)
            if replaced is None:
                replaced = read_page(page, fitz.TEXTFLAGS_TEXT, everything=self._hidden)
            self._textpage = replaced
        return self._textpage

    @staticmethod
    def _band(lines: list[_Line[_T]], box: Box) -> list[_Line[_T]]:
        """The lines whose vertical band meets ``box``. A word can only touch the box if its own
        band does, and a line's band covers every word on it — so this narrows without dropping."""
        return [entry for entry in lines if entry[0] < box[3] and box[1] < entry[1]]

    def struck(self, box: Box) -> list[tuple[int, Word]]:
        """The page words ``box`` covers, as ``(index, word)`` in document order.

        Overlap alone is not the test — see :func:`shares_line`. A word from the neighbouring line
        can intersect the box on a tightly-leaded page, and counting it here is what made
        whole-word search drop four of five matches on a dense form (M96 / TC-004).
        """
        found = [(i, w) for _ly0, _ly1, ws in self._band(self._lines, box)
                 for i, w in ws if boxes_touch(w[:4], box) and shares_line(w[:4], box)]
        found.sort(key=lambda t: t[0])
        return found

    def words_under(self, box: Box) -> list[tuple[int, Word]]:
        """The page words whose **own centre** falls inside ``box``, as ``(index, word)`` in
        document order — the words the box *contains*, as against the ones it merely touches.

        A different question from :meth:`struck`, and the one an *authored* rectangle asks (M138).
        A search hit's box is drawn tightly around part of a word, so ``struck`` has to count a
        word the box only clips; a link's ``/Rect`` is drawn by the document's own author around
        the run of words it labels, so a word hanging into it from outside is not part of the
        anchor. Measured over 710 link rectangles in three real documents, ``struck`` picked up a
        neighbouring word on 3 of them — a link covering ``www.nseindia.com),`` read back as
        ``and www.nseindia.com),`` — and centre containment picked up none.

        The same rule :func:`_centre_inside` applies to characters, one level up: a word belongs to
        exactly one box, so overlapping rectangles cannot both claim it.
        """
        found = [(i, w) for _ly0, _ly1, ws in self._band(self._lines, box)
                 for i, w in ws if _centre_inside(w[:4], box)]
        found.sort(key=lambda t: t[0])
        return found

    def word_text_under(self, box: Box) -> str:
        """The whole words inside ``box``, space-joined in reading order — its **anchor text**.

        The word-level counterpart of :meth:`text_under`, and what a caller wants from a rectangle
        that was authored around text rather than measured from it. Two other routes were tried on
        the same 710 link rectangles and both are wrong here:

        * ``page.get_textbox(rect)`` differs from this on **96** of them — it clips, so it
          truncates the anchor and steals the neighbouring line, exactly the fault this module was
          built for (see the module docstring).
        * :meth:`text_under` differs on 3: character centres admit a stray character of a word the
          box half-covers, and glue the blank lines above and below onto the result. A link's
          anchor is a run of *words*, so words are the right unit.

        Empty when the rectangle covers no text at all — a link on a photograph, which is ordinary
        in a magazine and is a fact about the document, not a failure to read it.
        """
        return " ".join(w[4] for _i, w in self.words_under(box))

    def is_whole_word(self, box: Box, tol: float = 0.5) -> bool:
        """Is ``box`` a whole word rather than part of a longer one?

        Geometry first: when the words the box touches stop at its edges, nothing can contradict it
        and no character index is needed. That fast path is the common case and is what keeps a
        whole-word search over a long document cheap.

        When a word *does* run past an edge, the overhang decides — because geometry alone gets
        that case wrong. MuPDF splits ``get_text("words")`` on **whitespace**, so ``expression.``
        is a single word whose box includes the period; a hit covering just the letters ends
        ~2.4 pt short of it, and the purely-geometric test this replaces read that period as more
        word and rejected the match. Every whole-word hit at the end of a sentence was silently
        dropped — in the find bar since M64, and in the MCP bridge's ``search`` / ``redact_text``,
        where M44's verification pass caught it leaving a redacted phrase legible (TC-001).

        So the characters the word puts *outside* the box are consulted instead: the box is a whole
        word when none of them is a letter, digit or underscore. Read the other way round, a whole
        word is the struck token stripped of the punctuation around it — ``expression.`` matches,
        and ``expressionless`` does not.

        Deliberately **not** a regex ``\\b``, which tests only the single adjacent character and
        would therefore find ``ALPHA`` inside ``ALPHA-zero-A0``. This app has treated a hyphenated
        compound as one word since M64 and its find bar is tested on exactly that string; widening
        the boundary must not widen the match.

        A search match whose letters :meth:`group_matches` noted is read along its own line instead
        (M208): the characters of its words that are not part of it. The same rule, and it needs no
        other word's box. A word drawn at an angle has an upright box that reaches into
        the lines it crosses, so a match on one of them seemed to run on into that word (#573).
        """
        run = self._runs.get(tuple(box[:4]))
        if run is not None:
            index, start, end = run
            chars = self._char_lines()[index][2]
            tokens, _words = self._words_of(index)
            return not any(_is_word_char(ch) for ch in _overhang(chars, tokens, start, end))
        struck = self.struck(box)
        if not struck:
            return True                  # nothing to contradict it (e.g. a box with no word boxes)
        return (self._edge_is_boundary(struck[0][1], box[0], right=False, tol=tol)
                and self._edge_is_boundary(struck[-1][1], box[2], right=True, tol=tol))

    def _edge_is_boundary(self, word: Word, edge: float, *, right: bool, tol: float) -> bool:
        """Does ``word`` stop at ``edge``, or is everything it puts past ``edge`` non-word text?

        Only ``word``'s **own** characters are considered, and that scoping is what makes the test
        reliable without a gap heuristic: MuPDF has already decided where the whitespace breaks
        are, so a character on the far side of a space can never be mistaken for part of this word.
        A PDF that positions its words without emitting space glyphs — common — would otherwise
        offer the ``n`` of ``given`` as the neighbour of ``regular`` and reject a good match.

        Falls back to the geometric answer when there is no character index to consult, which is the
        case for a words-only :class:`PageText` (see :func:`viewer.search.is_whole_word`).
        """
        if (word[2] <= edge + tol) if right else (word[0] >= edge - tol):
            return True                  # the word ends at the box; geometry already settles it
        chars = self._chars_under(word[:4])
        if not chars:
            return False                 # no char index: geometry is all we have, and it says no
        centres = [((c[0] + c[2]) / 2, c[4]) for c in chars]
        overhang = [ch for cx, ch in centres if (cx > edge if right else cx < edge)]
        return not any(_is_word_char(ch) for ch in overhang)

    def unseen(self, box: Box) -> tuple[list[Char], bool]:
        """The characters under ``box`` the page does not show, and whether any other character under
        it shows (M201).

        The question a redaction caller cannot otherwise ask. White-on-white text reads back from
        ``get_text`` and from any indexer, and shows up in neither ``render_page`` nor the eye of
        the person approving the redaction — so it is exactly where sensitive values hide, and
        TC-003 found an account number sitting there twice.

        **Drawn, not inferred**, for the reason recorded at :data:`_INVISIBLE_CONTRAST`. A character
        shows when the page's drawing, where the character is, holds more than one flat colour.
        Text in the colour of the ground, text with no paint at all, and text under an opaque box or
        picture drawn over it all draw as one flat colour (#533). Each character is judged alone, so
        a match that is part black and part white is partly shown (#536).

        What it does **not** catch is text under a cover that is itself more than one colour, such
        as a photograph: the cover shows where the letter is. So an empty list means "not hidden in
        the way this can see", which is why it reads as a flag and never as a guarantee. Only a
        match whose paint could vanish against what is under it is drawn (:meth:`_could_hide`).

        Spaces are left out: they have no ink. A words-only :class:`PageText` has no page to draw,
        and claims nothing.
        """
        if self._page is None or not self._could_hide(box):
            return [], True
        letters = [char for char in self._chars_under(box) if not char[4].isspace()]
        verdicts = self._letters_shown(letters)
        unseen = [char for char, shows in zip(letters, verdicts, strict=True) if shows is False]
        return unseen, True in verdicts

    def _could_hide(self, box: Box) -> bool:
        """Could the paint of a character under ``box`` vanish against what is under it? (M201)

        What is under a letter is the page, white, or a picture or a shape drawn there. So a letter
        is drawn when its paint could not change white by :data:`_INVISIBLE_CONTRAST` in some
        colour: pale, see-through, or not painted at all. And it is drawn when a picture or a shape
        lies under it or over it: only the drawing knows that colour. White text on the page and
        dark text on a dark box are found the same way (the owner, 2026-12-06). Anything else is
        paint that stands out from white, on the bare page, and shows.

        Every PDF draws on a white page, so the first rule follows from the drawing's own: it needs
        no other number.
        """
        floor = _INVISIBLE_CONTRAST * 255
        if any(alpha * (255 - min(color >> 16 & 0xFF, color >> 8 & 0xFF, color & 0xFF)) < floor
               for _bbox, color, alpha in self._spans_under(box)):
            return True
        x0, y0, x1, y1 = self._turned(box)   # the log is of the page as displayed
        return any(a0 < x1 and x0 < a1 and b0 < y1 and y0 < b1 for a0, b0, a1, b1 in self._log_near(y0, y1))

    def _log_near(self, y0: float, y1: float) -> list[Box]:
        """The boxes of the pictures and shapes the page draws, in the bands that the heights ``y0``
        to ``y1`` meet (M201). Text is left out.

        Read on first use, from one run of the page through PyMuPDF's drawing log: the same one
        ``page.get_bboxlog()`` gives. That method turns the page to no rotation and back to read it,
        which changes the open document, and the app's find bar searches the open document. Run
        here, the log is of the page as displayed, which is where :meth:`_could_hide` looks.
        """
        assert self._page is not None
        height = self._page.rect.height
        if self._log is None:
            self._log = {}
            entries: list[tuple[str, tuple[float, float, float, float]]] = []
            device = fitz.JM_new_bbox_device(entries, False)
            fitz.mupdf.fz_run_page(self._page.this, device, fitz.mupdf.FzMatrix(), fitz.mupdf.FzCookie())
            fitz.mupdf.fz_close_device(device)
            for kind, (a0, b0, a1, b1) in entries:
                if kind not in _TEXT_KINDS:
                    for band in _bands(b0, b1, height):
                        self._log.setdefault(band, []).append((a0, b0, a1, b1))
        bands = _bands(y0, y1, height)
        if len(bands) == 1:
            return self._log.get(bands[0], [])
        return [drawn for band in bands for drawn in self._log.get(band, [])]

    def _turned(self, box: Box | Char, zoom: float = 1.0) -> Box:
        """``box``, measured on the unturned page, as a box of the page as displayed, ``zoom`` times
        its size (M201). The page's drawing and its log are of the page as displayed.

        Plain numbers rather than ``fitz.Rect``: a search can ask this a million times, and building
        PyMuPDF's rects took a third of its time.
        """
        assert self._page is not None
        if self._turn is None:
            m = self._page.rotation_matrix
            self._turn = (m.a, m.b, m.c, m.d, m.e, m.f)
        a, b, c, d, e, f = self._turn
        x0, y0, x1, y1 = box[:4]
        # A quarter turn takes a box's corners to corners, so two opposite ones give the new box.
        px, py, qx, qy = a * x0 + c * y0 + e, b * x0 + d * y0 + f, a * x1 + c * y1 + e, b * x1 + d * y1 + f
        return (min(px, qx) * zoom, min(py, qy) * zoom, max(px, qx) * zoom, max(py, qy) * zoom)

    def _letters_shown(self, letters: list[Char]) -> list[bool | None]:
        """Whether the page's drawing holds more than one flat colour where each of ``letters`` is:
        ``True`` it shows, ``False`` it does not, ``None`` it has no pixels to judge (M201).

        Two drawings, the cheap one first (M205.2, #558). The page drawn at its own size settles
        every letter whose pixels there already vary (:meth:`_shown_at_page_size`). Only the
        letters it cannot settle are drawn at :data:`_INK_ZOOM` (:meth:`_shown_at_ink_zoom`).
        """
        settled = self._shown_at_page_size(letters)
        rest = [char for char, shows in zip(letters, settled, strict=True) if not shows]
        if not rest:
            return [True] * len(letters)
        judged = iter(self._shown_at_ink_zoom(rest))
        return [True if shows else next(judged) for shows in settled]

    def _shown_at_page_size(self, letters: list[Char]) -> list[bool]:
        """Which of ``letters`` the page, drawn once at its own size, shows: ``True`` for a letter
        whose pixels there vary in some colour by :data:`_INVISIBLE_CONTRAST` or more (M205.2).

        **It can only say that a letter shows.** A pixel at the page's own size covers 16 pixels
        at :data:`_INK_ZOOM`, and its colour is close to the average of theirs. So where two such
        pixels inside a letter differ by 12 levels or more, the pixels inside it at 288 dpi differ
        by about as much or more. The reverse does not hold: small print can show as one flat grey
        at the page's own size (:data:`_INK_ZOOM`). So ``False`` means "not settled here", and the
        letter is drawn at 288 dpi as before. "About" is reasoning, so it was checked: on every
        match of "the", "and" and "c" in the test corpus, 1,441,539 of them, the answers were the
        same as with 288 dpi alone (M205.2).

        Why: on a page with a box under all its text, every match is drawn (:meth:`_could_hide`),
        and one drawing for each took most of the time. A search for "c" on a 128-page annual
        report made 15,474 of them: 4.5 s, against 0.4 s to draw each of its pages once at its own
        size. The drawing is the page as displayed, so a letter's box is turned first.

        A page larger than :data:`_PAGE_SIZE_PIXELS` settles nothing here, so its letters are
        drawn at 288 dpi as before. The cost of the drawing grows with the page's area, not with its
        matches: a page 200 inches square took 1.2 GB and 1.0 s for two matches (TC-055 P1).
        """
        assert self._page is not None
        if self._page_size is None:
            rect = self._page.rect   # the page as displayed: one pixel a point at its own size
            if rect.width * rect.height > _PAGE_SIZE_PIXELS:
                self._page_size = (b"", 0, 0, 0, 0, 0)   # too large to draw whole: settles nothing
        if self._page_size is None:
            try:
                if self._drawing is None:
                    self._drawing = self._page.get_displaylist()
                pixmap = self._drawing.get_pixmap(colorspace=fitz.csRGB, alpha=False)
                self._page_size = (pixmap.samples, pixmap.stride, pixmap.x, pixmap.y,
                                   pixmap.x + pixmap.width, pixmap.y + pixmap.height)
            except Exception:  # noqa: BLE001 — a page that cannot be drawn settles nothing here
                self._page_size = (b"", 0, 0, 0, 0, 0)
        samples, stride, left, top, right, bottom = self._page_size
        shown = []
        for char in letters:
            x0, y0, x1, y1 = self._turned(char)
            # The pixels wholly inside the letter's box, less any part outside the page.
            a0, b0 = max(math.ceil(x0), left), max(math.ceil(y0), top)
            a1, b1 = min(math.floor(x1), right), min(math.floor(y1), bottom)
            shown.append(a0 < a1 and b0 < b1
                         and _varies(samples, stride, a0 - left, b0 - top, a1 - left, b1 - top))
        return shown

    def _shown_at_ink_zoom(self, letters: list[Char]) -> list[bool | None]:
        """Whether the page's drawing at :data:`_INK_ZOOM` holds more than one flat colour where each
        of ``letters`` is.

        One drawing serves them all: the page at :data:`_INK_ZOOM`, over the smallest box that
        holds them. Each letter is judged on the pixels wholly inside its own box, so a neighbour's
        ink at the edge does not count for it, and only on the part inside the page. A letter with
        no such pixels is ``None``: neither shown nor hidden. On a page of the test corpus, an "f"
        with a box of no width made a match nothing showed of look partly shown.
        """
        assert self._page is not None
        # The text's boxes are measured on the unturned page, and the drawing is of the page as
        # displayed. Before M201 the box went in unturned, so on a turned page the check looked
        # at another part of the page.
        areas = []
        for char in letters:
            x0, y0, x1, y1 = self._turned(char, _INK_ZOOM)
            areas.append((math.ceil(x0), math.ceil(y0), math.floor(x1), math.floor(y1)))
        drawn = [area for area in areas if area[0] < area[2] and area[1] < area[3]]
        if not drawn:
            return [None] * len(letters)
        try:
            if self._drawing is None:
                self._drawing = self._page.get_displaylist()
            # The clip is in the page's units. A quarter of a whole number is exact, so the drawing
            # covers exactly the pixels asked for, less any part outside the page.
            pixmap = self._drawing.get_pixmap(
                matrix=fitz.Matrix(_INK_ZOOM, _INK_ZOOM), colorspace=fitz.csRGB, alpha=False,
                clip=fitz.Rect(min(a[0] for a in drawn) / _INK_ZOOM, min(a[1] for a in drawn) / _INK_ZOOM,
                               max(a[2] for a in drawn) / _INK_ZOOM, max(a[3] for a in drawn) / _INK_ZOOM),
            )
        except Exception:  # noqa: BLE001 — a box that cannot be drawn is no claim that nothing shows
            return [None] * len(letters)
        samples, stride = pixmap.samples, pixmap.stride
        left, top, right, bottom = pixmap.x, pixmap.y, pixmap.x + pixmap.width, pixmap.y + pixmap.height
        shown: list[bool | None] = []
        for a0, b0, a1, b1 in areas:
            x0, y0, x1, y1 = max(a0, left), max(b0, top), min(a1, right), min(b1, bottom)
            shown.append(None if x0 >= x1 or y0 >= y1
                         else _varies(samples, stride, x0 - left, y0 - top, x1 - left, y1 - top))
        return shown

    def _spans_under(self, box: Box) -> list[Span]:
        """``(bbox, colour, alpha)`` for the spans ``box`` touches. Lazy, and a cheaper extraction
        than the character index: only the span's paint is wanted, not its glyphs."""
        if self._spans is None:
            self._spans = []
            if self._page is not None:
                raw = self._page.get_text("dict", textpage=self._read(self._page))
                for block in raw.get("blocks", []):
                    for line in block.get("lines", []):
                        entries = [(span["bbox"], span.get("color", 0), span.get("alpha", 255))
                                   for span in line.get("spans", [])]
                        if entries:
                            self._spans.append((min(e[0][1] for e in entries),
                                                max(e[0][3] for e in entries), entries))
        return [entry for _ly0, _ly1, entries in self._band(self._spans, box)
                for entry in entries if boxes_touch(entry[0], box)]

    def matches_case(self, box: Box, term: str) -> bool:
        """Does the text under ``box`` match ``term`` case-sensitively?

        MuPDF's ``search_for`` is always case-insensitive, so this is how a case-sensitive search
        gets filtered. The test is **containment, not equality**, because a phrase that wraps a
        line break comes back as one hit box per line fragment: the box under ``regular`` is a
        genuine part of a case-sensitive match for ``regular expression``, and comparing it against
        the whole term dropped the occurrence outright — which in ``redact_text`` meant leaving it
        in the file. For a hit that does not wrap, the fragment *is* the whole term and
        containment is equality, so nothing is loosened for the ordinary case.

        A box with no width holds every letter at its point, so there the test runs the other way:
        the letters there contain the term (M209). A tag's replacement text can give a run of
        letters no width: the bank's "United States" all sit at one point (#579).
        """
        under = self.text_under(box).strip()
        if box[0] == box[2]:
            return term in under
        return bool(under) and under in term

    def snippet(self, box: Box) -> str:
        """Context snippet for ``box``: the words of its line, windowed to ±``_SNIPPET_WORDS``
        around the covered span, with ellipses marking a trimmed side.

        A search match whose letters :meth:`group_matches` noted is quoted from its own line (M208).
        The match for a word drawn at an angle quoted a line its box crossed (#573).
        """
        run = self._runs.get(tuple(box[:4]))
        if run is not None:
            return self._snippet_of_run(*run)
        struck = self.struck(box)
        if not struck:
            return ""
        first = struck[0][1]
        line = [w for _i, w in self._by_key[(first[5], first[6])]]
        matched = [i for i, w in enumerate(line) if boxes_touch(w[:4], box)]
        return _windowed([w[4] for w in line], matched)

    def _snippet_of_run(self, index: int, start: int, end: int) -> str:
        """The words of line ``index`` around its letters ``start`` to ``end``, windowed."""
        tokens, words = self._words_of(index)
        matched = [i for i, (a, b) in enumerate(tokens) if a < end and start < b]
        return _windowed(words, matched) if matched else ""

    def match_words(self, box: Box) -> list[str]:
        """The words of the page that the match at ``box`` lies in, as the page spells them.

        ``Female`` for a match of ``male`` inside it. Read along the match's own line when
        :meth:`group_matches` noted its letters (M208), else from the words :meth:`struck` gives.
        """
        run = self._runs.get(tuple(box[:4]))
        if run is None:
            return [w[4] for _i, w in self.struck(box)]
        index, start, end = run
        tokens, words = self._words_of(index)
        return [word for (a, b), word in zip(tokens, words, strict=True) if a < end and start < b]

    def _words_of(self, index: int) -> tuple[list[tuple[int, int]], list[str]]:
        """The words of line ``index`` of :meth:`_char_lines`: where each starts and ends, as
        :func:`_tokens` gives them, and what each says. Read once a line: a search for "c" has many
        matches on a line, and reading the line again for each made it a fifth slower (TC-059 N1).
        """
        found = self._line_words.get(index)
        if found is None:
            chars = self._char_lines()[index][2]
            tokens = _tokens(chars)
            found = self._line_words[index] = (tokens, ["".join(c[4] for c in chars[a:b]) for a, b in tokens])
        return found

    def group_matches(
        self, boxes: list[Box], term: str, outlines: list[Quad] | None = None
    ) -> list[tuple[Box, ...]]:
        """Fold one term's hit boxes, in reading order, into one entry per **occurrence**.

        MuPDF returns a match that wraps a line break as one rect per line, so a phrase occurring
        five times can come back as seven boxes. Every box is real and redaction has to clear all
        of them — dropping the second is what left a legible ``expression.`` under a black box in
        TC-001 — but *counting* a fragment as a match is a different claim, and a wrong one: the
        find bar would say "4 of 7" and step through one occurrence twice.

        Occurrences are recovered by reading the page rather than by guessing from geometry: the
        text under each box is accumulated until it spells the term, which is exactly the condition
        that closes an occurrence. A run that stops building toward the term is emitted box by box
        instead — **a box is never dropped**, because the caller may be about to redact it, and an
        ungrouped box costs a miscount while a missing one costs a leak.

        It also notes which letters each box holds (M208), and the lookups that take a box read
        those letters from then on: :meth:`text_under`, :meth:`is_whole_word`, :meth:`snippet`,
        :meth:`matches_case`, :meth:`unseen` and the rest. ``outlines`` gives each box's outline,
        as :class:`~klarpdf.model.hidden_text.PageMatches` keeps it. Without one, a box is its own
        outline. See :meth:`_note_run` for why the box alone is not enough.
        """
        wanted = " ".join(term.split()).casefold()
        groups: list[tuple[Box, ...]] = []
        pending: list[Box] = []
        acc = ""
        for i, box in enumerate(boxes):
            self._note_run(box, outlines[i] if outlines is not None else box_outline(box), wanted)
            piece = self.text_under(box).strip()
            acc = f"{acc} {piece}".strip() if pending else piece
            pending.append(box)
            if acc.casefold() == wanted:
                groups.append(tuple(pending))
                pending, acc = [], ""
            elif not wanted.startswith(acc.casefold()):
                groups.extend((box,) for box in pending)   # not one occurrence after all
                pending, acc = [], ""
        groups.extend((box,) for box in pending)           # never leave a box behind
        return groups

    def _note_run(self, box: Box, outline: Quad, wanted: str) -> None:
        """Note which letters the match at ``box`` holds, when the page says so plainly (M208).

        ``box`` is the match's upright box. ``outline`` is its outline, and ``wanted`` the term it
        matched, spaces made single and case folded.

        The box alone does not say. On a line drawn at an angle, the upright box is far larger than
        the match. The box of ``SAMPLE`` drawn at 30 degrees across two lines of text covers the end
        of both (#573). The letters whose centres it holds then come from three lines, and the
        lookups read them as the match's. Whole-word search dropped the two lines, because
        ``SAMPLE`` seemed to run on from them, and the match for ``SAMPLE`` quoted one of them. The
        box of ``SAMP`` holds the ``L`` after it too.

        So two things the page gives decide it. The outline holds the match's letters and none of
        the letters next to them on its line. It can still hold letters of another line, when the
        match is drawn over that line. Of the lines with letters inside the outline, the match's own
        is the one whose letters spell the term, or a part of it when the match wraps a line break.
        When exactly one line does, its letters are noted. Otherwise nothing is noted, and the
        lookups read every letter in the box, as before M208.
        """
        x0, y0, x1, y1 = box
        level = outline == box_outline(box)   # then the box's own test is the outline's
        whole: list[tuple[int, int, int]] = []
        parts: list[tuple[int, int, int]] = []
        # The characters inside the box on each line with letters there, spaces too (M209).
        every: dict[int, list[Char]] = {}
        for index, (top, bottom, chars) in enumerate(self._char_lines()):
            if not (top < y1 and y0 < bottom):
                continue
            within = [i for i, c in enumerate(chars)
                      if x0 <= (c[0] + c[2]) / 2 <= x1 and y0 <= (c[1] + c[3]) / 2 <= y1
                      and (level or _inside(outline, ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)))]
            inside = [i for i in within if not chars[i][4].isspace()]
            if not inside:
                continue
            every[index] = [chars[i] for i in within]
            start, end = inside[0], inside[-1] + 1
            spelled = " ".join("".join(c[4] for c in chars[start:end]).split()).casefold()
            if spelled == wanted:
                whole.append((index, start, end))
            elif spelled and spelled in wanted:
                parts.append((index, start, end))
        found = whole or parts
        if len(found) > 1:
            # Two lines spell it at the same place: SpaceX's prospectus holds an invisible copy of
            # each line, about a point from it (M209). The match's own line is the one whose letters
            # fill its box: ``search_for`` gives a match the box of its letters.
            found = [run for run in found if _fills(every[run[0]], box)]
        if len(found) != 1:
            return
        index, start, end = found[0]
        key = tuple(box[:4])
        self._runs[key] = found[0]
        self._under[key] = [self._char_lines()[index][2][start:end]]

    def snippet_for(self, boxes: Iterable[Box]) -> str:
        """Context snippet for a whole match: the per-line snippets joined when it wraps, so a
        reader sees the phrase rather than the half of it that fitted on the first line.

        A match only the page's replacement text holds is quoted from its line as the page shows it
        (M209). The bank's ``United States`` quotes ``Patent No. US 8,301,530B2.``: its replacement
        text spells words the reader cannot see, and one of them has no width, so its own line gave
        nothing (#579).
        """
        if self.replacement and self._shown is not None:
            return self._shown.shown_snippet_for(boxes)
        boxes = list(boxes)
        runs = [self._runs.get(tuple(box[:4])) for box in boxes]
        parts = []
        i = 0
        while i < len(boxes):
            run = runs[i]
            if run is None:
                parts.append(self.snippet(boxes[i]))
                i += 1
                continue
            # Pieces of one match on one line are quoted once (M209): "of" and "the" can come back
            # as two boxes on a line, and each quoted the line.
            index, start, end = run
            i += 1
            while i < len(boxes) and (later := runs[i]) is not None and later[0] == index:
                start, end = min(start, later[1]), max(end, later[2])
                i += 1
            parts.append(self._snippet_of_run(index, start, end))
        return " ".join(part for part in parts if part)

    def shown_snippet_for(self, boxes: Iterable[Box]) -> str:
        """The words of the lines that ``boxes`` lie on, windowed around the words they meet, as
        :meth:`snippet_for` windows them (M209).

        For a box another reading of the page gives: its words need not be this reading's. A word
        meets a box that overlaps it or touches its edge, on the line whose band holds the box's
        middle height. A box with no width, such as the bank's ``United States``, touches the word it
        follows.
        """
        parts = []
        for box in boxes:
            middle = (box[1] + box[3]) / 2
            for top, bottom, words in self._lines:
                if not top <= middle <= bottom:
                    continue
                matched = [i for i, (_n, w) in enumerate(words)
                           if w[0] <= box[2] and box[0] <= w[2] and w[1] <= box[3] and box[1] <= w[3]]
                if matched:
                    parts.append(_windowed([w[4] for _n, w in words], matched))
                    break
        return " ".join(parts)

    def _char_lines(self) -> list[_Line[Char]]:
        """Per-line char index ``(y0, y1, [(x0, y0, x1, y1, char), …])``, built on first use."""
        if self._chars is None:
            self._chars = []
            if self._page is not None:
                raw = self._page.get_text("rawdict", textpage=self._read(self._page))
                for block in raw.get("blocks", []):
                    for line in block.get("lines", []):
                        spans = line.get("spans", [])
                        chars = [(*ch["bbox"], ch["c"]) for span in spans for ch in span.get("chars", [])]
                        if chars:
                            if not all(span.get("char_flags", DRAWS) & DRAWS for span in spans):
                                runs = [(len(span.get("chars", [])), bool(span.get("char_flags", DRAWS) & DRAWS))
                                        for span in spans]
                                self._note_undrawn(len(self._chars), runs, chars)
                            self._chars.append((min(c[1] for c in chars),
                                                max(c[3] for c in chars), chars))
        return self._chars

    def _note_undrawn(self, index: int, runs: list[tuple[int, bool]], chars: list[Char]) -> None:
        """Note the letters of line ``index`` set to draw nothing. ``chars`` are its letters, and
        ``runs`` its spans: how many letters each holds, and whether the page draws them."""
        start = 0
        for count, drawn in runs:
            if not drawn:
                for char in chars[start:start + count]:
                    if not char[4].isspace():
                        self._undrawn[id(char)] = index
            start += count

    def _repeats(self, char: Char) -> bool:
        """Is ``char``, an entry of the character index, set to draw nothing, and does it repeat a
        drawn letter: the same letter, whose box holds its centre?

        Worked out for its whole line the first time a letter of the line is asked about, against
        the drawn letters of the lines near it (:func:`~klarpdf.model.shown_letters.over_drawn`). A
        search asks about the lines its matches are on, not every line of the page: on SpaceX's
        prospectus, working out every line of each page with a match made a search for "revenue"
        half as slow again.
        """
        index = self._undrawn.get(id(char))
        if index is None:
            return False
        found = self._repeating.get(index)
        if found is None:
            lines = self._char_lines()
            line = [c for c in lines[index][2] if id(c) in self._undrawn]
            top, bottom = min(c[1] for c in line), max(c[3] for c in line)
            near = sorted((letter for other, (y0, y1, _chars) in enumerate(lines) if y0 < bottom and top < y1
                           for letter in self._drawn_letters(other)), key=lambda letter: letter[0])
            flags = over_drawn([(*c[:4], c[4].casefold(), False) for c in line], near)
            found = self._repeating[index] = {id(c): flag for c, flag in zip(line, flags, strict=True)}
        return found[id(char)]

    def _drawn_letters(self, index: int) -> list[Placed]:
        """The letters of line ``index`` the page draws, less spaces. Read once a line."""
        found = self._drawn_of.get(index)
        if found is None:
            letters = placed([(c, id(c) not in self._undrawn) for c in self._char_lines()[index][2]
                              if not c[4].isspace()])
            found = self._drawn_of[index] = [letter for letter in letters if letter[5]]
        return found

    def repeats(self, box: Box) -> tuple[list[Char], bool]:
        """The letters under ``box`` set to draw nothing that repeat a drawn letter, and whether any
        other letter is under it (M209).

        Such a letter lies on a drawn letter that is the same letter, each holding the other's
        centre, as SpaceX's invisible copy of each line does. A scan's recognised text does not,
        near a stamp or a footer or not, nor does invisible text that says something else
        (:func:`~klarpdf.model.shown_letters.repeated`).
        Spaces are left out: they have no ink. On a page with no letter set to draw nothing, nearly
        every page, it answers ``([], True)`` without looking.
        """
        self._char_lines()
        if not self._undrawn:
            return [], True   # nearly every page: no letter is set to draw nothing
        letters = [char for char in self._chars_under(box) if not char[4].isspace()]
        again = [char for char in letters if self._repeats(char)]
        return again, len(again) < len(letters)

    def _lines_under(self, box: Box) -> list[list[Char]]:
        """The characters under ``box``, **grouped by the text line they sit on**, in reading order.

        The grouping is the whole point: a box tall enough to cover two lines covers the end of one
        and the start of the next, and those are not adjacent text. Flattening them first is what
        made :meth:`text_under` report ``'TYAGI1703'`` for a mailing block (M97 / TC-005).

        Kept for each box (M201). A search asks it twice for every match: to group the match, and
        to judge whether its letters show. The test is :func:`_centre_inside`, written out, because
        it runs for every character of every line a box meets.
        """
        key = tuple(box[:4])
        found = self._under.get(key)
        if found is None:
            x0, y0, x1, y1 = key
            found = []
            for _ly0, _ly1, chars in self._band(self._char_lines(), box):
                inside = [c for c in chars if x0 <= (c[0] + c[2]) / 2 <= x1 and y0 <= (c[1] + c[3]) / 2 <= y1]
                if inside:
                    found.append(inside)
            self._under[key] = found
        return found

    def _chars_under(self, box: Box) -> list[Char]:
        """The character entries whose centres fall inside ``box``, in reading order. Empty for a
        words-only :class:`PageText`, which has no page to take characters from."""
        return [c for line in self._lines_under(box) for c in line]

    def chars_under(self, box: Box) -> list[Char]:
        """The characters whose centres fall inside ``box``, as ``(x0, y0, x1, y1, char)``, in
        reading order (M200)."""
        return self._chars_under(box)

    def has_char_outside(self, box: Box, area: Box) -> bool:
        """Has ``box`` a character none of whose ink is inside ``area``? (M200)

        The characters are those whose centres fall inside ``box``, as everywhere in this module,
        less spaces, which have no ink. Ink is MuPDF's own rule for the visible area: it keeps a
        character whose ink reaches inside (:meth:`ink_of`). A box with no characters under it is
        judged by itself.
        """
        chars = [c for c in self._chars_under(box) if not c[4].isspace()]
        if not chars:
            return not boxes_touch(box, area)
        return any(not boxes_touch(self.ink_of(c), area) for c in chars)

    def ink_of(self, char: Char) -> Box:
        """The box of ``char``'s ink, as ``TEXT_ACCURATE_BBOXES`` measures it (TC-049 N2).

        A character's ordinary box runs from the font's highest point to its lowest, so it reaches
        above and below the ink. MuPDF decides by the ink whether a character is inside the visible
        area. Measured on one letter moved across the bottom edge in steps: it kept the letter
        exactly while the ink reached inside, and left it out once the ink was wholly below, though
        its box still reached 8 points inside. At the right edge it left out a letter whose ink, as
        measured, reached 0.1 points inside, so less than a point of disagreement remains there.

        One more reading of the page, on first use. It gives the same characters in the same order
        as the ordinary one, which is how each is paired with its ink. If the two ever disagree,
        each character is judged by its own box.
        """
        if self._inks is None:
            self._inks = {}
            if self._page is not None:
                textpage = read_page(
                    self._page, fitz.TEXTFLAGS_TEXT | fitz.TEXT_ACCURATE_BBOXES, everything=self._hidden
                )
                raw = self._page.get_text("rawdict", textpage=textpage)
                inks = [(ch["c"], tuple(ch["bbox"])) for block in raw.get("blocks", [])
                        for line in block.get("lines", []) for span in line.get("spans", [])
                        for ch in span.get("chars", [])]
                chars = [c for _y0, _y1, line_chars in self._char_lines() for c in line_chars]
                if len(inks) == len(chars) and all(ink[0] == c[4] for ink, c in zip(inks, chars, strict=True)):
                    self._inks = {(c[4], _box_key(c)): ink for (_ch, ink), c in zip(inks, chars, strict=True)}
        return self._inks.get((char[4], _box_key(char)), (char[0], char[1], char[2], char[3]))

    def text_under(self, box: Box) -> str:
        """The text actually under ``box`` — every character whose centre falls inside it, in
        reading order. See the module docstring for why this is not ``page.get_textbox(box)``.

        **Lines are separated, not concatenated.** A box covering two lines ends one and begins the
        next, and joining them edge to edge invents a word that is in no document: the mailing block

            UMESH TYAGI
            1703 PORCELLANO WAY

        read back as ``'UMESH TYAGI1703 PORCELLANO WAY'``, whose tokens include ``TYAGI1703``.
        Nothing downstream could find that string, because it does not exist — which is how a
        correct region redaction came to fail its own verification and delete its output (M97 /
        TC-005). Callers that split on whitespace get the two words they should always have had;
        callers comparing against a single line are unaffected, because a single line gains no
        separator.
        """
        return "\n".join("".join(c[4] for c in line) for line in self._lines_under(box))

    def text_under_all(self, boxes: list[Box]) -> str:
        """The text under **any** of ``boxes``, each character counted **once**, lines separated.

        Not the same as joining :meth:`text_under` over the boxes, and the difference is the whole
        reason this exists (M100). Two boxes covering the same characters — a phrase query and a
        sub-phrase query that both matched the same run of text — each report those characters, so
        a caller counting occurrences over the concatenation counts them twice. Verification then
        claims to have covered a token more often than the page ever contained it, and the budget
        ``before - covered`` goes negative: an impossible expectation that no output can satisfy,
        which is M97's ``_shortfall`` path firing on a redaction that was actually correct.

        Deduplication is at the **character**, not the rectangle. Overlapping rects are not the
        question — a character belongs to whichever box contains its *centre*, so two rects can
        intersect in a band holding no centres and share nothing at all, while one rect wholly
        inside another shares everything. Merging the rectangles instead would answer the wrong
        question and, across two lines, would widen the redaction to cover what sits between them.

        **Separated into contiguous runs, not just into lines** — M97's rule generalised. That
        milestone found that joining two *lines* edge to edge invents a token in no document
        (``UMESH TYAGI`` + ``1703 PORCELLANO WAY`` → ``TYAGI1703``); a box set does the same thing
        *within* a line, because two boxes on one line have uncovered text between them.
        Concatenating a line's covered characters turned redactions of ``Smith`` and ``Jones`` into
        the token ``SmithJones``, which the source contains zero times — so the budget went negative
        and a correct redaction deleted its own output: the identical failure by the identical
        mechanism, one axis over. A run therefore ends wherever an uncovered character interrupts
        it, and each run is emitted separately.
        """
        if not boxes:
            return ""
        runs: list[str] = []
        for ly0, ly1, chars in self._char_lines():
            # The same narrowing :meth:`_band` does, read the other way round: only boxes whose
            # vertical extent meets this line can hold any of its characters. Without it every
            # character is tested against every box, which measured 4.5x slower than the per-box
            # scan this replaced (90 boxes on a 540-word page: 16.0 ms against 3.5 ms).
            near = [box for box in boxes if box[1] < ly1 and ly0 < box[3]]
            if not near:
                continue
            run: list[str] = []
            for char in chars:
                if any(_centre_inside(char, box) for box in near):
                    run.append(char[4])
                elif run:
                    runs.append("".join(run))
                    run = []
            if run:
                runs.append("".join(run))
        return "\n".join(runs)
