"""Which of a page's letters a reader can see, and why the others cannot be seen (M95, M200, M201, M213).

White-on-white text is the classic redaction hazard: live to ``get_text``, copy-paste and every downstream
indexer, and absent from the page a person signs off on. A machine-generated bill found in TC-003 carried its
account number twice that way.

**Colour alone cannot answer this.** That same page has 21 pieces of white text, and 19 of them are ordinary
table headers on dark banners. So the answer comes from the page's drawing. A letter shows when the drawing,
where the letter is, holds more than one flat colour. Measured on that page: a spread of 1 for the two
invisible pieces, 163 to 215 for the 19 legible ones. The gap is not close, which is what makes the
threshold safe.

**A letter under something drawn later needs one more look** (M213). A photograph is not one flat colour, so
over a letter it reads as ink. And a black box as tall as the letters leaves a strip of white above them. So
the page is drawn once more without its text. Where the two drawings are the same, the letter makes no
difference to what the reader sees: it is covered.

Text that is not painted at all, as a scan's text layer is, is never called covered. Over a scan, the reader
sees the same words in the picture, and it has no label (scope table, ``ocr-text``).

**Text can cover text** (M213.3). A word can lie wholly under the large letters of a watermark. So a letter that
shows nothing is covered when something showed there before the last text was drawn over it.

**New text can be typed over what covers the old** (M224.2, #621): a new amount on a white box, over the old one. Then
the page without all its text always differs, because the new amount is gone too. So there, the page is drawn without
the one call that paints the letter in question.

**Most letters need no drawing.** Paint that stands out from white, on the bare page, shows. Drawing every
letter of every match made ``search`` two to two and a half times slower on large files (M201), and on a page
with a box under all its text, a drawing for each match made it 3.6 times slower (#558). So the page is drawn
once at its own size first, and only the letters that drawing cannot settle are drawn at 288 dpi (M205.2).
"""

from __future__ import annotations

import math
from functools import cached_property
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.hidden_text import CLIPPED, COVERED, NO_INK, OUTSIDE, MatchReason
from klarpdf.model.page_letters import PageLetters, Spots, letters_drawn, spot_of
from klarpdf.model.page_parts import PageParts
from klarpdf.model.page_text import boxes_touch, centre, shown_area

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Sequence

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point

_mupdf = fitz.mupdf
_CONTRAST = 12  # a spread below this in every colour, where a letter is drawn: nothing shows
#: How much larger than the page's own size the page is drawn to judge a letter: 288 dpi. At 72 dpi
#: the "e" of 5 pt text covered three pixels too alike to count as ink, on a page that shows it.
_ZOOM = 4
#: The most pixels the first drawing, of the whole page at its own size, may hold: 2048 by 2048,
#: 12.6 MB. Every page up to A1 fits. A larger page is judged at :data:`_ZOOM` alone: drawn whole at its
#: own size, a page 200 inches square took 1.2 GB (TC-055 P1).
_PAGE_SIZE_PIXELS = 2048 * 2048
#: A larger piece than this is drawn in strips (:meth:`_Drawing._draw`).
_STRIP_PIXELS = 1_000_000
#: The most pixels a piece of the page at :data:`_ZOOM` may hold, 60 MB. An A3 page fits. Words that reach over more are
#: judged letter by letter. A single letter that is larger still is drawn smaller: it has pixels enough (M232).
_PIECE_PIXELS = 20_000_000
#: The height of each band of the drawing log's index, in points.
_LOG_BAND = 48.0
#: The calls that paint, in PyMuPDF's drawing log and in :class:`_Without`. Both count them alike, so a
#: number in the log names the same call in the other.
_PAINT_TEXT = ("fill_text", "stroke_text", "ignore_text")
_PAINT_REST = ("fill_path", "stroke_path", "fill_image", "fill_image_mask", "fill_shade")

#: What a letter's place says: it shows, or why it does not, or that it has no pixel to judge.
_Verdict = MatchReason | bool | None
_Pixels = tuple[int, int, int, int]


class LettersShown:
    """Which of ``letters`` the reader can see. Each is judged once, when it is first asked about.

    ``frame`` is the part of the page the reader sees, when that is smaller than the page's visible area:
    the app's crop that is not saved yet (M48). ``drawings`` are of all the page shows, so that the letters of
    one part of it are judged with what lies over them.
    """

    def __init__(self, letters: PageLetters, frame: Box | None = None, drawings: Drawings | None = None) -> None:
        self._letters = letters
        self._frame = frame
        self._drawings = drawings or Drawings(PageParts(letters.page))
        self._page = self._drawings.page
        #: ``True`` for a letter that shows, ``None`` for one with no pixel to judge, or the reason.
        self._verdicts: dict[int, _Verdict] = {}
        #: Letters where the page is the same without its text. Several are compared at once: on a scan with its text
        #: under the picture, a comparison for each letter took most of the time (M219.2).
        self._same_without_text: set[int] = set()

    def reason(self, letter: int) -> MatchReason | None:
        """Why the reader cannot see ``letter``, or ``None``."""
        verdict = self._judge([letter])[0]
        return verdict if isinstance(verdict, str) else None

    def in_view(self, letters: Sequence[int]) -> bool:
        """Does any of ``letters`` lie in the part of the page a viewer shows, and is not cut off? (scope table,
        "Partly cut-off text")"""
        return any(self._cut(i) is None for i in letters if not self._letters.chars[i].isspace())

    def hidden(self, letters: Sequence[int]) -> MatchReason | None:
        """Why a match of ``letters`` cannot be seen, or part of it. ``None`` when all of it can.

        Its spaces are left out, as they have no ink. A letter with no pixel to judge, narrower than a
        quarter of a point, says nothing, unless none of the match's letters has one: 0.1 point letters.
        """
        verdicts = set(self._judge([i for i in letters if not self._letters.chars[i].isspace()]))
        if verdicts <= {True}:
            return None
        for reason in (OUTSIDE, CLIPPED, COVERED, NO_INK):
            if reason in verdicts:
                return reason
        return None if True in verdicts else NO_INK

    def _judge(self, letters: list[int]) -> list[_Verdict]:
        new = [i for i in letters if i not in self._verdicts]
        drawn: list[int] = []
        for i in new:
            cut = self._cut(i)
            if cut is not None:
                self._verdicts[i] = cut
            elif not self._pixels(i):
                self._verdicts[i] = None
            elif self._could_hide(i):
                drawn.append(i)
            else:
                self._verdicts[i] = True
        if drawn:
            self._look(drawn)
        return [self._verdicts[i] for i in letters]

    # ---- the visible area -------------------------------------------------------

    def _cut(self, letter: int) -> MatchReason | None:
        """Is ``letter`` outside the visible area, or cut off by the page?

        MuPDF's own rule for the visible area: it keeps a letter whose ink reaches inside
        (:attr:`PageLetters.inks`). Measured on one letter moved across the edge in steps (TC-049 N2).
        """
        if self._kept is not None and _place(self._letters, letter) not in self._kept:
            return CLIPPED if boxes_touch(self._letters.inks[letter], self._area) else OUTSIDE
        if self._frame is not None and not boxes_touch(self._letters.inks[letter], self._frame):
            return OUTSIDE
        return None

    @cached_property
    def _kept(self) -> set[tuple[float, ...]] | None:
        """Where the letters are in the reading that leaves out what a viewer does not show, or ``None`` when
        that one leaves nothing out. Nearly every page: comparing the two texts settles it."""
        shown = PageLetters(self._letters.page, self._letters.part, everything=False)
        if len(shown.text()) == len(self._letters.text()):
            return None
        return {_place(shown, i) for i in range(len(shown.chars))}

    @cached_property
    def _area(self) -> Box:
        return shown_area(self._page)

    # ---- the drawing ------------------------------------------------------------

    def _could_hide(self, letter: int) -> bool:
        """Could the paint of ``letter`` vanish against what is under it, or be covered? (M201)

        What is under a letter is the page, white, or a picture or a shape drawn there. So a letter is drawn
        when its paint could not change white by :data:`_CONTRAST` in some colour: pale, see-through, or not
        painted at all. And it is drawn when a picture, a shape or more text lies under it or over it: only the
        drawing knows that colour. Anything else is paint that stands out from white, on the bare page, and shows.
        """
        if not self._stands_out(letter):
            return True
        place = self._turned(letter)   # the log is of the page as displayed
        return self._drawings.any_shape_near(place) or len(self._drawings.texts_at(centre(place))) > 1

    def _stands_out(self, letter: int) -> bool:
        """Does the letter's own paint stand out from a white page?"""
        color, alpha = self._letters.paints[letter]
        darkest = min(color >> 16 & 0xFF, color >> 8 & 0xFF, color & 0xFF)
        return alpha * (255 - darkest) >= _CONTRAST * 255

    def _look(self, letters: list[int]) -> None:
        """Judge ``letters`` on the page's drawing."""
        flat = set(self._drawings.of().flat([(i, self._pixels(i)) for i in letters]))
        if len(letters) > 1:
            under = [(i, self._pixels(i)) for i in letters if self._letters.paints[i][1] and self._something_later(i)]
            self._same_without_text.update(self._drawings.of().same(self._drawings.of(text=False), under))
        for i in letters:
            self._verdicts[i] = self._why_unseen(i) if i in flat else self._why_covered(i) or True

    def _why_unseen(self, letter: int) -> MatchReason:
        """Why nothing shows where ``letter`` is.

        A letter the ordinary reading keeps can lie almost wholly beyond the edge of the part shown: at the
        top of page 86 of the SpaceX prospectus, an "h" has 0.0009 pt of ink inside it. Where such a letter
        shows nothing, the edge is why.
        """
        ink, area = self._letters.inks[letter], self._area
        if not (area[0] <= ink[0] and area[1] <= ink[1] and ink[2] <= area[2] and ink[3] <= area[3]):
            return OUTSIDE
        return self._why_covered(letter) or (COVERED if self._under_text(letter) else NO_INK)

    def _under_text(self, letter: int) -> bool:
        """Did something show where ``letter`` is, before the last text was drawn there? Then that text covers it, as
        a watermark's large letters can (M213.3)."""
        texts = self._drawings.texts_at(centre(self._turned(letter)))
        place = [(letter, self._pixels(letter))]
        return self._letters.paints[letter][1] > 0 and any(
            not self._drawings.of(until=n).flat(place) for n in texts[:-1])

    def _why_covered(self, letter: int) -> MatchReason | None:
        """:data:`COVERED` when something drawn later hides ``letter``, :data:`NO_INK` when it would not show
        without that either, and ``None`` when nothing drawn later is over it, or it shows through."""
        if self._letters.paints[letter][1] == 0:
            return None   # not painted, so nothing is covered
        if not self._something_later(letter):
            return None
        middle = centre(self._turned(letter))
        shapes, at = self._drawings.shapes_at(middle), min(self._drawings.texts_at(middle), default=-1)
        pixels = self._pixels(letter)
        if letter not in self._same_without_text and self._drawings.of().differs(self._drawings.of(text=False), pixels):
            own = self._calls_under_new_text(letter, shapes)
            if not own or self._drawings.of().differs(self._drawings.less(own), pixels):
                return None
            at = max(own)
        if not any(n < at for n in shapes):
            return COVERED if self._stands_out(letter) else NO_INK
        then, bare = self._drawings.of(until=at), self._drawings.of(text=False, until=at)
        return COVERED if then.differs(bare, pixels) else NO_INK

    def _something_later(self, letter: int) -> bool:
        """Is a picture or a shape drawn over the middle of ``letter``, after the first text there?"""
        middle = centre(self._turned(letter))
        at = min(self._drawings.texts_at(middle), default=-1)
        return any(n > at for n in self._drawings.shapes_at(middle))

    def _calls_under_new_text(self, letter: int, shapes: list[int]) -> frozenset[int]:
        """The calls that paint ``letter``, when one of ``shapes`` is drawn over it later, and more text on that. Else
        none."""
        texts = self._drawings.texts_near(self._turned(letter))
        if not texts or not any(texts[0] < n < texts[-1] for n in shapes):
            return frozenset()
        own = self._calls_of(letter)
        return own if own and any(max(own) < n < texts[-1] for n in shapes) else frozenset()

    def _calls_of(self, letter: int) -> frozenset[int]:
        """The calls of the page's drawing that paint ``letter``.

        Two letters can stand on one point: the first ones of an old amount and a new one. They are read in the order
        they are drawn, so the first of them is the first call's.
        """
        spot = spot_of(self._letters.origins[letter])
        letters, calls = self._spots.near(spot), self._drawings.painted(self._letters.part).near(spot)
        if len(letters) != len(calls):
            return frozenset(calls)
        return frozenset({calls[letters.index(letter)]})

    @cached_property
    def _spots(self) -> Spots:
        """Where each letter stands."""
        spots = Spots()
        for i, origin in enumerate(self._letters.origins):
            spots.add(spot_of(origin), i)
        return spots

    @cached_property
    def _turn(self) -> tuple[float, float, float, float, float, float]:
        m = self._page.rotation_matrix
        return (m.a, m.b, m.c, m.d, m.e, m.f)

    def _turned(self, letter: int) -> Box:
        """The box of ``letter`` on the page as displayed. The page's drawing and its log are of that one, and
        a letter's box is measured on the unturned page.

        Plain numbers rather than ``fitz.Rect``: a search can ask this a million times, and building
        PyMuPDF's rects took a third of its time.
        """
        a, b, c, d, e, f = self._turn
        x0, y0, x1, y1 = self._letters.boxes[letter]
        # A quarter turn takes a box's corners to corners, so two opposite ones give the new box.
        px, py, qx, qy = a * x0 + c * y0 + e, b * x0 + d * y0 + f, a * x1 + c * y1 + e, b * x1 + d * y1 + f
        return (min(px, qx), min(py, qy), max(px, qx), max(py, qy))

    def _pixels(self, letter: int) -> _Pixels | None:
        """The pixels wholly inside the box of ``letter`` at :data:`_ZOOM`, so that a neighbour's ink at the
        edge does not count for it. ``None`` when there are none."""
        x0, y0, x1, y1 = self._turned(letter)
        pixels = (math.ceil(x0 * _ZOOM), math.ceil(y0 * _ZOOM), math.floor(x1 * _ZOOM), math.floor(y1 * _ZOOM))
        return pixels if pixels[0] < pixels[2] and pixels[1] < pixels[3] else None


class Drawings:
    """The drawings of a page, all it shows and less some of it, and what it draws where. Each is made once, for
    all the letters judged with it. ``pause`` is called before each piece of work: one page can take minutes."""

    def __init__(self, parts: PageParts, pause: Callable[[], None] = lambda: None) -> None:
        self.page = parts.page
        self._pause = pause
        self._parts = parts
        self._rect = parts.page.rect
        self._made: dict[tuple[bool, int | None], _Drawing] = {}
        self._less: tuple[frozenset[int], _Drawing] | None = None
        #: How many drawings of the page were made.
        self.made = 0

    def of(self, *, text: bool = True, until: int | None = None) -> _Drawing:
        """The page's drawing. With ``text`` off, without its text. With ``until``, only what is drawn up to
        that call."""
        key = (text, until)
        if key not in self._made:
            self._made[key] = _Drawing(self._record(text=text, until=until), self._rect, self._pause)
        return self._made[key]

    def forget(self) -> None:
        """Drop the drawings, and the lists of what is where. They take megabytes for each page. The next one asked for
        is made again."""
        self._made.clear()
        self._less = None
        for name in ("_log", "_painted"):
            self.__dict__.pop(name, None)

    def less(self, calls: frozenset[int]) -> _Drawing:
        """The page's drawing without ``calls``. Only the last one asked for is kept: the letters of a match are mostly
        painted by one call, and a page can have a great many."""
        if self._less is None or self._less[0] != calls:
            self._less = (calls, _Drawing(self._record(less=calls), self._rect, self._pause))
        return self._less[1]

    def _record(self, *, text: bool = True, until: int | None = None,
                less: frozenset[int] = frozenset()) -> fitz.DisplayList:
        """The page's drawing as MuPDF records it, without its text, when ``text`` is off, without what is drawn after
        call ``until``, and without the calls in ``less``."""
        self._pause()
        self.made += 1
        drawing = fitz.DisplayList(self.page.this.fz_bound_page())
        into = _mupdf.fz_new_list_device(drawing.this)
        if text and until is None and not less:
            self._parts.draw(into)
        else:
            device = _Without(into.m_internal, text=text, until=until, less=less)
            self._parts.draw(device)
            _mupdf.fz_close_device(device)
        _mupdf.fz_close_device(into)
        return drawing

    def any_shape_near(self, box: Box) -> bool:
        """Does a picture or a shape touch ``box``, on the page as displayed?"""
        return any(_overlap(box, shape) for band in self._bands(box[1], box[3])
                   for _n, shape in self._log[0].get(band, ()))

    def texts_near(self, box: Box) -> list[int]:
        """The calls of the page's drawing that draw text on some of ``box``, in order."""
        return self._near(box, self._log[1])

    def calls_near(self, box: Box) -> list[int]:
        """The calls of the page's drawing that draw anything on some of ``box``, in order."""
        return sorted([*self._near(box, self._log[0]), *self._near(box, self._log[1])])

    def _near(self, box: Box, log: dict[int, list[tuple[int, Box]]]) -> list[int]:
        self._pause()   # a page can have thousands of calls in one band, and be asked for the place of each
        return sorted({n for band in self._bands(box[1], box[3]) for n, one in log.get(band, ()) if _overlap(box, one)})

    def painted(self, part: Part | None) -> Spots:
        """Which call paints the letters at each point of ``part``, or of all the page."""
        return self._painted[None if part is None else self._number_of(part)]

    def _number_of(self, part: Part) -> int:
        return next(n for n, drawn in enumerate(self._parts.parts) if drawn is part)

    @cached_property
    def _painted(self) -> dict[int | None, Spots]:
        """The parts are run one after another, in the order they are drawn, so the calls have the numbers they have in
        :attr:`_log`."""
        device = _Calls()
        for number, part in enumerate(self._parts.parts):
            device.begin_part(number)
            part.draw(device)
        _mupdf.fz_close_device(device)
        return device.painted

    def shapes_at(self, point: Point) -> list[int]:
        """The calls of the page's drawing that draw a picture or a shape at ``point``, in order."""
        return self._at(point, self._log[0])

    def texts_at(self, point: Point) -> list[int]:
        """The calls of the page's drawing that draw text at ``point``, in order."""
        return self._at(point, self._log[1])

    def _at(self, point: Point, log: dict[int, list[tuple[int, Box]]]) -> list[int]:
        x, y = point
        return [n for n, (a0, b0, a1, b1) in log.get(self._bands(y, y).start, ()) if a0 <= x <= a1 and b0 <= y <= b1]

    def _bands(self, y0: float, y1: float) -> range:
        """The bands of :attr:`_log`'s index that the heights ``y0`` to ``y1`` meet. Only the page's own
        bands: the letters judged are on the page, and a shape can have a box with no end."""
        height = self._rect.height
        top = math.floor(min(max(y0, 0.0), height) / _LOG_BAND)
        return range(top, max(top, math.floor(min(max(y1, 0.0), height) / _LOG_BAND)) + 1)

    @cached_property
    def _log(self) -> tuple[dict[int, list[tuple[int, Box]]], dict[int, list[tuple[int, Box]]]]:
        """What the page draws, by band: its pictures and shapes, and its text. Each with its number in the
        order the page draws, and its box (M201).

        From one run of the page through PyMuPDF's drawing log: the same one ``page.get_bboxlog()`` gives.
        That method turns the page to no rotation and back to read it, which changes the open document,
        and the app's find bar searches the open document. Run here, the log is of the page as displayed.
        """
        entries: list[tuple[str, Box]] = []
        device = fitz.JM_new_bbox_device(entries, False)
        self._parts.draw(device)
        _mupdf.fz_close_device(device)
        shapes: dict[int, list[tuple[int, Box]]] = {}
        texts: dict[int, list[tuple[int, Box]]] = {}
        for n, (kind, box) in enumerate(entries):
            for band in self._bands(box[1], box[3]):
                (texts if kind.endswith("text") else shapes).setdefault(band, []).append((n, box))
        return shapes, texts


def _overlap(one: Box, other: Box) -> bool:
    return one[0] < other[2] and other[0] < one[2] and one[1] < other[3] and other[1] < one[3]


def _place(letters: PageLetters, letter: int) -> tuple[float, ...]:
    """Where a letter is. Two readings of a page give it the same numbers."""
    return tuple(round(v, 2) for v in letters.boxes[letter])


class _Drawing:
    """A page's drawing, kept as MuPDF records it, so that a small piece of it can be drawn on its own."""

    def __init__(self, drawing: fitz.DisplayList, rect: fitz.Rect, pause: Callable[[], None]) -> None:
        self._drawing = drawing
        self._rect = rect
        self._pause = pause

    def flat(self, letters: list[tuple[int, _Pixels | None]]) -> list[int]:
        """Those of ``letters`` whose pixels hold one flat colour, or are all outside the page."""
        rest = [(i, pixels) for i, pixels in letters if pixels and not self._varies_at_page_size(pixels)]
        if not rest:
            return []
        area = (min(p[0] for _i, p in rest), min(p[1] for _i, p in rest),
                max(p[2] for _i, p in rest), max(p[3] for _i, p in rest))
        smaller = _too_large_by(area)
        if smaller > 1 and len(rest) > 1:
            return [i for one in rest for i in self.flat([one])]
        piece = self._piece(area, smaller)
        return [i for i, pixels in rest if not piece.varies(_inside(pixels, smaller))]

    def same(self, other: _Drawing, letters: Sequence[tuple[int, _Pixels | None]], least: int = _CONTRAST) -> list[int]:
        """Those of ``letters`` in whose pixels the two drawings are the same, as :meth:`differs` compares them. None
        when they reach over too much to be drawn in one piece: each is then compared by itself."""
        places = [(i, pixels) for i, pixels in letters if pixels]
        if not places:
            return []
        area = (min(p[0] for _i, p in places), min(p[1] for _i, p in places),
                max(p[2] for _i, p in places), max(p[3] for _i, p in places))
        if _too_large_by(area) > 1:
            return []
        one, two = self._piece(area, 1), other._piece(area, 1)
        return [i for i, pixels in places if not one.differs(two, _inside(pixels, 1), least)
                and not self.differs_at_page_size(other, pixels, least)]

    def differs(self, other: _Drawing, pixels: _Pixels | None, least: int = _CONTRAST) -> bool:
        """Do the two drawings differ, in some colour by ``least`` or more, in ``pixels``?"""
        assert pixels is not None
        if self.differs_at_page_size(other, pixels, least):
            return True
        smaller = _too_large_by(pixels)
        return self._piece(pixels, smaller).differs(other._piece(pixels, smaller), _inside(pixels, smaller), least)

    def differs_at_page_size(self, other: _Drawing, pixels: _Pixels, least: int) -> bool | None:
        """Does the page at its own size settle that they differ? As in :meth:`_varies_at_page_size`, it can only say
        that they do. ``None`` when the page is too large to say anything."""
        self._pause()
        if self._whole is None or other._whole is None:
            return None
        return self._whole.differs(other._whole, _inside(pixels, _ZOOM), least)

    def differs_across(self, other: _Drawing, pixels: _Pixels) -> bool:
        """Do they differ at all on two lines through the middle of ``pixels``, one across and one down? Drawing these
        takes much less time than the page. It can only say that they do."""
        x0, y0, x1, y1 = (side / _ZOOM for side in pixels)
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        return any(self._draw(_ZOOM, line).differs(other._draw(_ZOOM, line), pixels, 1)
                   for line in (fitz.Rect(x0, y, x1, y + 1), fitz.Rect(x, y0, x + 1, y1)))

    @cached_property
    def _whole(self) -> _Piece | None:
        """The whole page at its own size, or ``None`` when it is too large. It can only say that a letter shows
        (:meth:`_varies_at_page_size`)."""
        if self._rect.width * self._rect.height > _PAGE_SIZE_PIXELS:
            return None
        return self._draw(1, self._rect)

    def _varies_at_page_size(self, pixels: _Pixels) -> bool:
        """Does the page at its own size settle that a letter shows? (M205.2, #558)

        **It can only say that a letter shows.** A pixel there covers 16 pixels at :data:`_ZOOM`, and its
        colour is close to the average of theirs. So where two such pixels inside a letter differ by 12
        levels or more, those at 288 dpi differ by about as much or more. The reverse does not hold: small
        print can show as one flat grey. "About" is reasoning, so it was checked: on 1,441,539 matches in the
        test corpus, the answers were the same as with 288 dpi alone (M205.2).
        """
        return self._whole is not None and self._whole.varies(_inside(pixels, _ZOOM))

    def _piece(self, area: _Pixels, smaller: int) -> _Piece:
        x0, y0, x1, y1 = area   # a quarter of a whole number is exact, so these are the pixels asked for
        return self._draw(_ZOOM / smaller, fitz.Rect(x0 / _ZOOM, y0 / _ZOOM, x1 / _ZOOM, y1 / _ZOOM))

    def _draw(self, zoom: float, clip: fitz.Rect) -> _Piece:
        """What is in ``clip``. A large piece is drawn in strips, one below the other, because MuPDF draws each in one
        go. A page full of see-through changes of colour took 5 seconds (M249)."""
        clip &= self._rect
        x0, y0, x1, y1 = (clip * zoom).round()
        high = max(1, _STRIP_PIXELS // max(1, x1 - x0))
        # MuPDF takes each pixel that a strip touches, so each ends a quarter of a pixel before its edges.
        clips = [clip] if y1 - y0 <= high else [
            fitz.Rect(x0 + 0.25, top + 0.25, x1 - 0.25, min(top + high, y1) - 0.25) * (1 / zoom)
            for top in range(y0, y1, high)]
        strips = []
        for one in clips:
            self._pause()
            strips.append(self._drawing.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False, clip=one))
        first, last = strips[0], strips[-1]
        return _Piece(b"".join(strip.samples for strip in strips), first.stride,
                      (first.x, first.y, first.x + first.width, last.y + last.height))


class _Piece:
    """The pixels of a piece of a drawing: three bytes each, a row every ``stride`` bytes."""

    def __init__(self, samples: bytes, stride: int, area: _Pixels) -> None:
        self._samples = samples
        self._stride = stride
        self._area = area

    def rows(self, pixels: _Pixels) -> list[bytes]:
        """The rows of ``pixels``, less any part outside the piece."""
        left, top, right, bottom = self._area
        x0, y0, x1, y1 = max(pixels[0], left), max(pixels[1], top), min(pixels[2], right), min(pixels[3], bottom)
        return [self._samples[(y - top) * self._stride + (x0 - left) * 3:(y - top) * self._stride + (x1 - left) * 3]
                for y in range(y0, y1)] if x0 < x1 else []

    def differs(self, other: _Piece, pixels: _Pixels, least: int) -> bool:
        """Does any colour of any of ``pixels`` differ from ``other``'s by ``least`` or more?"""
        # A row has few colours, and often thousands of pixels.
        return any(abs(a - b) >= least
                   for mine, others in zip(self.rows(pixels), other.rows(pixels), strict=True) if mine != others
                   for a, b in set(zip(mine, others, strict=True)))

    def varies(self, pixels: _Pixels) -> bool:
        """Does any one colour vary by :data:`_CONTRAST` or more across ``pixels``? (M201)

        Each colour on its own, so red text on a grey of the same brightness still shows. The middle row
        first: it crosses most letters' ink, so a letter that shows is usually settled by one row.
        """
        low, high = [255, 255, 255], [0, 0, 0]
        rows = self.rows(pixels)
        middle = len(rows) // 2
        for row in rows[middle:] + rows[:middle]:
            for c in range(3):
                part = row[c::3]
                least, most = min(part), max(part)
                low[c], high[c] = min(low[c], least), max(high[c], most)
                if high[c] - low[c] >= _CONTRAST:
                    return True
        return False


def _inside(pixels: _Pixels, smaller: int) -> _Pixels:
    """The pixels of a drawing ``smaller`` times smaller than :data:`_ZOOM` that lie wholly inside ``pixels``."""
    x0, y0, x1, y1 = pixels
    return (-(-x0 // smaller), -(-y0 // smaller), x1 // smaller, y1 // smaller)


def _too_large_by(area: _Pixels) -> int:
    """How many times smaller ``area`` is drawn, so that it has at most :data:`_PIECE_PIXELS`. 1 for most."""
    return math.ceil(math.sqrt((area[2] - area[0]) * (area[3] - area[1]) / _PIECE_PIXELS)) or 1


class _Without(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """A device that hands on what a page draws, less its text, some calls, or what comes after one call."""

    def __init__(self, into: Any, *, text: bool, until: int | None, less: frozenset[int]) -> None:
        super().__init__()
        self.into, self.text, self.until, self.less, self.count = into, text, until, less, -1
        for name in (*_PAINT_TEXT, *_PAINT_REST, *_HANDED_ON, "end_mask", "begin_tile"):
            getattr(self, "use_virtual_" + name)()

    def end_mask(self, _ctx: Any, function: Any) -> None:
        _mupdf.ll_fz_end_mask_tr(self.into, function)

    def begin_tile(self, _ctx: Any, *args: Any) -> int:
        return int(_mupdf.ll_fz_begin_tile_tid(self.into, *args))


#: The calls that paint nothing: every one is handed on, so that what they open and close stays paired.
_HANDED_ON = ("clip_path", "clip_stroke_path", "clip_text", "clip_stroke_text", "clip_image_mask", "pop_clip",
              "begin_mask", "begin_group", "end_group", "end_tile", "render_flags", "set_default_colorspaces",
              "begin_layer", "end_layer")


def _painter(name: str) -> Any:
    paint, is_text = getattr(_mupdf, "ll_fz_" + name), name in _PAINT_TEXT

    def call(self: _Without, _ctx: Any, *args: Any) -> None:
        self.count += 1
        if (is_text and not self.text) or (self.until is not None and self.count > self.until) or (
                self.count in self.less):
            return
        if name == "fill_text":   # PyMuPDF wants this one's colour as numbers
            text, ctm, colorspace, color, alpha, params = args
            parts = _mupdf.ll_fz_colorspace_n(colorspace) if colorspace else 0
            args = (text, ctm, colorspace, tuple(_mupdf.floats_getitem(color, n) for n in range(parts)), alpha, params)
        paint(self.into, *args)

    return call


def _handed_on(name: str) -> Any:
    hand_on = getattr(_mupdf, "ll_fz_" + name)

    def call(self: _Without, _ctx: Any, *args: Any) -> None:
        hand_on(self.into, *args)

    return call


class _Calls(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """A device that notes which call paints the letters at each point. It counts the calls as :class:`_Without`
    does."""

    def __init__(self) -> None:
        super().__init__()
        self.count = -1
        self.painted: dict[int | None, Spots] = {None: Spots()}
        for name in (*_PAINT_TEXT, *_PAINT_REST):
            getattr(self, "use_virtual_" + name)()

    def begin_part(self, number: int) -> None:
        self._part = self.painted[number] = Spots()


def _counter(name: str) -> Any:
    def call(self: _Calls, _ctx: Any, *args: Any) -> None:
        self.count += 1
        if name in _PAINT_TEXT:   # the matrix comes after the text, and after how a line is drawn
            for spot, _letter in letters_drawn(args[0], args[2 if name == "stroke_text" else 1]):
                self._part.add(spot, self.count)
                self.painted[None].add(spot, self.count)

    return call


for _name in (*_PAINT_TEXT, *_PAINT_REST):
    setattr(_Without, _name, _painter(_name))
    setattr(_Calls, _name, _counter(_name))
for _name in _HANDED_ON:
    setattr(_Without, _name, _handed_on(_name))
