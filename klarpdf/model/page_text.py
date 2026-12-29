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
vertical extent, so a lookup scans one line rather than one page. The char index is built lazily:
only :meth:`text_under` and :meth:`text_under_all` need it.

Lives in ``model/`` rather than beside either caller: it is pure PyMuPDF text geometry with no Qt
and no viewer or panel state, and its users (``organize.annotations_panel`` and the MCP bridge) are
downstream of the model. The alternative — a copy each — would leave two copies of a routine that has
already been subtly wrong once. The search does not use it: a match knows its own letters
(:mod:`klarpdf.model.find_text`, M213).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable
from typing import Any, NamedTuple, TypeVar

import pymupdf as fitz

from klarpdf.model.signs import with_signs_as_shown
from klarpdf.model.tuples import Box, Point, Quad, Word

_SNIPPET_WORDS = 4   # context words kept either side of a mark in a snippet

#: One character of ``get_text("rawdict")``: its box and the character.
Char = tuple[float, float, float, float, str]

_T = TypeVar("_T")
#: One line of an index: its top, its bottom, and its entries.
_Line = tuple[float, float, list[_T]]

# ---- reading everything (M200) ------------------------------------------------
#
# PyMuPDF's default readings leave out text a viewer does not show: outside the visible area, and
# cut off on the page. `klarpdf.model.hidden_text` says why that matters and how it was measured.

#: The bit that drops text outside the visible area and text cut off on the page. MuPDF's newer
#: name for it is ``TEXT_CLIP``: the same bit.
_DROPS_HIDDEN = fitz.TEXT_MEDIABOX_CLIP


def _everywhere() -> fitz.Rect:
    """A clip that leaves nothing out. A new one each time, because a ``Rect`` can be changed."""
    return fitz.INFINITE_RECT()


def read_page(page: fitz.Page, flags: int, *, everything: bool = True) -> fitz.TextPage:
    """One reading of ``page`` with ``flags``, and with ``everything``, nothing left out.

    With ``everything`` the reading holds the text outside the visible area and the text cut off on
    the page too, at the coordinates the ordinary reading gives. ``flags`` is the reading's usual
    set, such as ``fitz.TEXTFLAGS_TEXT``. Without ``everything`` it is the ordinary reading. Pass it
    to ``page.get_text`` or ``page.search_for`` as ``textpage``.
    """
    if everything:
        textpage = page.get_textpage(clip=_everywhere(), flags=flags & ~_DROPS_HIDDEN)
    else:
        textpage = page.get_textpage(flags=flags)
    unturned = fitz.JM_matrix_from_py(page.derotation_matrix)
    return with_downward_text_right(with_signs_as_shown(
        textpage, lambda device: fitz.mupdf.fz_run_page(page.this, device, unturned, fitz.mupdf.FzCookie())))


def with_downward_text_right(textpage: fitz.TextPage) -> fitz.TextPage:
    """``textpage``, with each letter of the text written from top to bottom where the page draws it (#642).

    In such text a letter's length is negative in the file, because the next one stands lower. MuPDF takes it for a
    positive one, and gives each letter the place of the one below it.
    """
    for block in textpage.this:
        lines = list(itertools.takewhile(lambda line: line.m_internal.wmode, block))   # a block has one kind of line
        letters = [list(line) for line in lines]   # Python 3.13 cannot loop over MuPDF's own list in brackets
        if lines:
            along = lines[0].m_internal.dir
            _put_right([letter.m_internal for here in letters for letter in here], along.x, along.y)
        for line, here in zip(lines, letters, strict=True):
            corners = [at for letter in here for at in _corners_of(letter.m_internal.quad)]
            box = line.m_internal.bbox
            box.x0, box.x1 = min(at.x for at in corners), max(at.x for at in corners)
            box.y0, box.y1 = min(at.y for at in corners), max(at.y for at in corners)
    return textpage


class _Placed(NamedTuple):
    """A letter of a line that goes down."""

    letter: Any
    #: How far down the line it stands.
    down: float
    #: Where its middle is across the line.
    across: float
    #: How its lower edge runs.
    edge: Point
    #: From where to where it goes down the line.
    span: list[float]


def _put_right(letters: Iterable[Any], dx: float, dy: float) -> None:
    """Move ``letters``, one below the other in the direction ``dx, dy``. Each is as long as the file says, and its
    middle is the middle of the font's height. That can differ a little from font to font, so where two reach into each
    other, both end halfway."""
    placed: list[_Placed] = []
    for letter in letters:
        quad = letter.quad   # MuPDF's outline is on its side, and the letter stands at the lower right corner of it
        x, y = quad.lr.x, quad.lr.y
        edge = quad.ul.x - quad.ll.x, quad.ul.y - quad.ll.y
        half = math.dist((quad.ll.x, quad.ll.y), (x, y)) / 2
        width = abs(edge[0] * dy - edge[1] * dx)
        if not width:   # a letter with no size
            continue
        font = fitz.mupdf.FzFont(fitz.mupdf.ll_fz_keep_font(letter.font))
        height = letter.size ** 2 / width
        down = x * dx + y * dy
        across = (x + edge[0] / 2) * dy - (y + edge[1] / 2) * dx
        middle = down - (font.fz_font_ascender() + font.fz_font_descender()) / 2 * height
        here = _Placed(letter, down, across, edge, [middle - half, middle + half])
        if placed and abs(across - placed[-1].across) < width / 2:   # in one column
            above = placed[-1].span
            if sum(above) / 2 < here.span[0] < above[1] < middle:
                above[1] = here.span[0] = (above[1] + here.span[0]) / 2
        placed.append(here)
    for letter, down, _across, edge, span in placed:
        quad = letter.quad
        x, y = letter.origin.x, letter.origin.y = quad.lr.x, quad.lr.y
        for low, high, at in ((quad.ll, quad.ul, span[0] - down), (quad.lr, quad.ur, span[1] - down)):
            low.x, low.y = x + at * dx, y + at * dy
            high.x, high.y = low.x + edge[0], low.y + edge[1]


def _corners_of(quad: Any) -> tuple[Any, Any, Any, Any]:
    return quad.ul, quad.ur, quad.ll, quad.lr


def shown_area(page: fitz.Page) -> Box:
    """The part of ``page`` a viewer shows, in the coordinates ``search_for`` gives boxes in.

    Unrotated, and measured from the top-left of the part shown. It is the page's visible area
    (``/CropBox``). The same rect ``resolve_clip`` checks ``render_page``'s clip against
    (``model/export.py``).
    """
    rect = page.rect * page.derotation_matrix
    return (rect.x0, rect.y0, rect.x1, rect.y1)


def centre(box: Box) -> Point:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def boxes_touch(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def shares_line(word: Box, box: Box) -> bool:
    """Do ``word`` and ``box`` sit on the same line of text, rather than merely overlapping? (M96)

    A word's box is not the ink — it spans the font's full ascender-to-descender height, so on a
    tightly-leaded page consecutive lines' boxes **overlap vertically**. :func:`boxes_touch` is a
    plain 2-D intersection and cannot tell that apart from a word the box genuinely covers, so a hit
    was "striking" words from the line above and below it.

    On the SSA-3, ``search "Security"`` with ``whole_words`` on returned **1 of 5**: four were rejected
    against words on an adjacent line (TC-004). The search does not read a page this way any more (M213).

    The test is by **centre**, in either direction: a word belongs to the box when its own vertical
    midline falls inside the box, or the box's midline falls inside the word. One direction alone is
    not enough — the first fails a hit box shorter than its word, the second fails a box spanning a
    line whose words are shorter than it — and requiring either keeps both cases while still putting
    a whole line's leading between a word and its neighbour's midline.
    """
    word_middle = (word[1] + word[3]) / 2
    box_middle = (box[1] + box[3]) / 2
    return box[1] <= word_middle <= box[3] or word[1] <= box_middle <= word[3]


def _centre_inside(char: Box | Char, box: Box) -> bool:
    """Does ``char``'s centre fall inside ``box``? The rule the whole module answers by.

    A character belongs to *one* box — the one containing its midpoint — which is what makes
    "the text under this rectangle" well defined when rectangles overlap, and what lets
    :meth:`PageText.text_under_all` deduplicate by character rather than by geometry.
    """
    return box[0] <= (char[0] + char[2]) / 2 <= box[2] and box[1] <= (char[1] + char[3]) / 2 <= box[3]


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


def _windowed(words: list[str], matched: list[int]) -> str:
    """``words`` around the ones at ``matched``, ±``_SNIPPET_WORDS``, with an ellipsis on each side
    that was cut."""
    lo = max(0, matched[0] - _SNIPPET_WORDS)
    hi = min(len(words), matched[-1] + 1 + _SNIPPET_WORDS)
    return ("… " if lo > 0 else "") + " ".join(words[lo:hi]) + (" …" if hi < len(words) else "")


class PageText:
    """A page's words (and, on demand, its characters) indexed by line for box lookups.

    ``hidden`` reads all the text the page holds, also the text a viewer does not show: outside the
    visible area, or cut off on the page (M200, :mod:`klarpdf.model.hidden_text`). A redaction reads
    it. Other callers read what the page shows, the text under a mark for example.

    ``drawn`` reads the letters the page draws where a tag gives other words for them (M213, #579). A
    redaction removes the letters, so its check counts those.
    """

    def __init__(self, page: fitz.Page, *, hidden: bool = False, drawn: bool = False) -> None:
        self._page = page
        self._hidden = hidden
        self._flags = fitz.TEXTFLAGS_TEXT | (fitz.TEXT_IGNORE_ACTUALTEXT if drawn else 0)
        self._textpage: fitz.TextPage | None = None
        self.words: list[Word] = page.get_text("words", textpage=self._read(page))
        self._by_key: dict[tuple[int, int], list[tuple[int, Word]]] = {}
        for i, w in enumerate(self.words):
            self._by_key.setdefault((w[5], w[6]), []).append((i, w))
        self._lines = [(min(w[1] for _, w in ws), max(w[3] for _, w in ws), ws)
                       for ws in self._by_key.values()]
        self._chars: list[_Line[Char]] | None = None
        self._under: dict[tuple[float, ...], list[list[Char]]] = {}

    def _read(self, page: fitz.Page) -> fitz.TextPage:
        """One reading of ``page``, which serves its words and its characters (M200). Their usual
        settings, ``TEXTFLAGS_WORDS`` and ``TEXTFLAGS_TEXT``, are the same number, 195, in the
        pinned PyMuPDF, so one reading gives each what its own did.
        """
        if self._textpage is None:
            self._textpage = read_page(page, self._flags, everything=self._hidden)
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

    def snippet(self, box: Box) -> str:
        """Context snippet for ``box``: the words of its line, windowed to ±``_SNIPPET_WORDS``
        around the covered span, with ellipses marking a trimmed side.
        """
        struck = self.struck(box)
        if not struck:
            return ""
        first = struck[0][1]
        line = [w for _i, w in self._by_key[(first[5], first[6])]]
        matched = [i for i, w in enumerate(line) if boxes_touch(w[:4], box)]
        return _windowed([w[4] for w in line], matched)

    def snippet_for(self, boxes: Iterable[Box]) -> str:
        """Context snippet for a mark on several lines: the snippet of each, joined."""
        parts = [part for part in (self.snippet(box) for box in boxes) if part]
        return " ".join(parts)

    def _char_lines(self) -> list[_Line[Char]]:
        """Per-line char index ``(y0, y1, [(x0, y0, x1, y1, char), …])``, built on first use."""
        if self._chars is None:
            self._chars = []
            raw = self._page.get_text("rawdict", textpage=self._read(self._page))
            for block in raw.get("blocks", []):
                for line in block.get("lines", []):
                    chars = [(*ch["bbox"], ch["c"])
                             for span in line.get("spans", []) for ch in span.get("chars", [])]
                    if chars:
                        self._chars.append((min(c[1] for c in chars), max(c[3] for c in chars), chars))
        return self._chars

    def _lines_under(self, box: Box) -> list[list[Char]]:
        """The characters under ``box``, **grouped by the text line they sit on**, in reading order.

        The grouping is the whole point: a box tall enough to cover two lines covers the end of one
        and the start of the next, and those are not adjacent text. Flattening them first is what
        made :meth:`text_under` report ``'TYAGI1703'`` for a mailing block (M97 / TC-005).

        Kept for each box. The test is :func:`_centre_inside`, written out, because it runs for every
        character of every line a box meets.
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
