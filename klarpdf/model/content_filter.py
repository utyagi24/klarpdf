"""Passes the instructions that draw a page through MuPDF's filter, and leaves out what it is told to (M215.3).

MuPDF can write a page's instructions again, and asks for each letter, shape and picture whether to leave it out. So a
letter goes, and not the word it is in, and nothing else on the page changes. It gives each shared drawing on the page a
copy of its own on the way, so other pages with the same drawing stay as they are.

There are things that the filter does not do, or does in the wrong place. :mod:`klarpdf.model.ready_page` makes up for
them, and comes first. One fault is put right here, after each pass: where a line has letters of two sizes, the filter
can write a gap in the wrong size, and the rest of the line moves (:meth:`FilteredPage.passed`).
"""

from __future__ import annotations

import ctypes
import math
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.page_instructions import SIGN, Drawing, rewritten

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable

    from klarpdf.model.page_instructions import Paint
    from klarpdf.model.tuples import Box, Point

_mupdf = fitz.mupdf


class Places(_mupdf.PdfSanitizeFilterOptions2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Leaves out nothing, and notes where the letters stand."""

    def __init__(self) -> None:
        super().__init__()
        #: Each letter that stays: how it is moved, scaled and turned.
        self.letters: list[Any] = []
        #: How many letters come before each shape.
        self.before: list[int] = []
        self.use_virtual_text_filter()
        self.use_virtual_culler()

    def text_filter(self, _ctx: Any, _chars: Any, _count: int, trm: Any, ctm: Any, *_how: Any) -> int:
        self.letters.append(_mupdf.ll_fz_concat(trm, ctm))
        return 0

    def culler(self, _ctx: Any, _box: Any, kind: int) -> int:
        if kind not in _NOT_SHAPES:
            self.before.append(len(self.letters))
        return 0


class Cut(_mupdf.PdfSanitizeFilterOptions2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """What a pass leaves out. MuPDF asks for each letter, shape and picture, in the order the page draws them."""

    def __init__(self, whole: Drawing, letter: Callable[[str, Point, Box], bool],
                 shape: Callable[[Box, Paint, bool], bool], picture: Callable[[int, fitz.Matrix, Any], Any]) -> None:
        """``whole`` is the page before the pass. ``letter`` gets its characters, where it stands, and its box.
        ``shape`` gets its box, what is known about it, and whether it is drawn as a line. ``picture`` gets its number,
        how it is placed, and the picture, and gives the one to draw, or ``None``. All of them are placed as the file
        places them."""
        super().__init__()
        self._letter, self._shape, self._picture = letter, shape, picture
        self._paints = whole.paints
        self._boxes: list[Box] = []
        self._pictures = 0
        #: The numbers of the pictures that it has left out.
        self.removed: set[int] = set()
        #: For the shape after each clipping text, the number of the first one that does not show in that text only.
        self._clip_texts = {text.ends: text.after for drawing in whole.every() for text in drawing.clip_texts}
        #: How many letters that clip have gone and stayed since the last shape, and up to which shape all goes.
        self._gone, self._stayed, self._all_until = 0, 0, -1
        #: Each letter that stays: how it is moved, scaled and turned.
        self.letters: list[Any] = []
        #: What went wrong. MuPDF cannot pass an error on.
        self.error: Exception | None = None
        self.use_virtual_text_filter()
        self.use_virtual_culler()
        self.use_virtual_image_filter()

    @property
    def _unseen(self) -> bool:
        """Is what MuPDF asks for drawn in letters that have all gone?"""
        return len(self._boxes) <= self._all_until

    def text_filter(self, _ctx: Any, chars: Any, count: int, trm: Any, ctm: Any, box: Any, mode: int,
                    *_how: Any) -> int:
        try:
            placed = _mupdf.ll_fz_concat(trm, ctm)
            around = _mupdf.ll_fz_transform_rect(box, placed)
            codes = (ctypes.c_int * count).from_address(int(chars))   # MuPDF's own list, which has no other reader
            text = "".join(chr(max(0, code)) for code in codes)
            place = around.x0, around.y0, around.x1, around.y1
            goes = self._unseen or self._letter(text, (placed.e, placed.f), place)
            if not goes:
                self.letters.append(placed)
            if mode >= 4 and not text.isspace():
                self._gone += goes
                self._stayed += not goes
            return int(goes)
        except Exception as error:  # noqa: BLE001 — raised again after the pass
            self.error = self.error or error
            return 0

    def culler(self, _ctx: Any, box: Any, kind: int) -> int:
        if kind in _NOT_SHAPES:
            return 0
        try:
            number = len(self._boxes)
            if number in self._clip_texts and self._gone and not self._stayed:
                self._all_until = max(self._all_until, self._clip_texts[number])
            self._gone = self._stayed = 0
            unseen = self._unseen or kind == _mupdf.FZ_CULL_PATH_DROP
            paint = self._paints[number]
            place: Box | None = (box.x0, box.y0, box.x1, box.y1)
            self._boxes.append((box.x0, box.y0, box.x1, box.y1))
            if unseen:
                return 1
            if paint.gradient_in is not None:
                place = self._seen_in(paint.gradient_in)
            elif kind not in _PAINTED:
                return 0
            return int(place is not None and self._shape(place, paint, kind in _LINES))
        except Exception as error:  # noqa: BLE001 — raised again after the pass
            self.error = self.error or error
            return 0

    def _seen_in(self, clips: tuple[range, ...]) -> Box | None:
        """Where a gradient can be seen: in all of ``clips``. ``None`` for one with none around it, a background."""
        seen: Box | None = None
        for numbers in clips:
            parts = [self._boxes[n] for n in numbers]
            if not parts:
                return None
            here = (min(x0 for x0, *_ in parts), min(one[1] for one in parts), max(one[2] for one in parts),
                    max(one[3] for one in parts))
            seen = here if seen is None else (max(seen[0], here[0]), max(seen[1], here[1]), min(seen[2], here[2]),
                                              min(seen[3], here[3]))
        return seen

    def image_filter(self, _ctx: Any, ctm: Any, _name: str, picture: Any, _clip: Any) -> Any:
        number, self._pictures = self._pictures, self._pictures + 1
        try:
            placed = fitz.Matrix(ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f)
            picture = None if self._unseen else self._picture(number, placed, picture)
        except Exception as error:  # noqa: BLE001 — raised again after the pass
            self.error = self.error or error
        if picture is None:
            self.removed.add(number)
            return None
        return _mupdf.ll_fz_keep_image(picture)   # MuPDF lets go of it

    def check(self) -> None:
        """Raise what went wrong in the pass."""
        if self.error:
            raise self.error
        if len(self._boxes) != len(self._paints):
            raise RuntimeError(f"MuPDF found {len(self._boxes)} shapes on a page with {len(self._paints)}")


_NOT_SHAPES = frozenset((_mupdf.FZ_CULL_GLYPH, _mupdf.FZ_CULL_IMAGE))
_LINES = frozenset((_mupdf.FZ_CULL_PATH_STROKE, _mupdf.FZ_CULL_PATH_FILL_STROKE))
_PAINTED = _LINES | {_mupdf.FZ_CULL_PATH_FILL}


class _Factory(_mupdf.PdfFilterFactory2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Makes MuPDF's filter, and gives it no tree of tags: MuPDF changes the words there by a rule of its own."""

    def __init__(self, cut: Any) -> None:
        super().__init__()
        self._cut = cut
        self.use_virtual_filter()

    def filter(self, _ctx: Any, doc: Any, chain: Any, _tags: int, transform: Any, options: Any) -> Any:
        return _mupdf.ll_pdf_new_sanitize_filter(doc, chain, -1, transform, options, self._cut.internal())


def _options(factory: _Factory) -> Any:
    options = _mupdf.PdfFilterOptions()
    options.recurse = options.instance_forms = options.ascii = 1
    # MuPDF gives these no value. With whatever was in memory, 19 of 48 runs dropped the result and said nothing.
    options.no_update = options.newlines = 0
    options.add_factory(factory.internal())
    return options


class _NoLetters(_mupdf.PdfSanitizeFilterOptions2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    def __init__(self) -> None:
        super().__init__()
        self.use_virtual_text_filter()

    def text_filter(self, *_letter: Any) -> int:
        return 1


def drop_letters(pdf: Any, item: Any) -> None:
    """Take all letters out of the picture that ``item``, a mark or a field, has of itself. The rest of it stays."""
    factory = _Factory(_NoLetters())
    _mupdf.pdf_filter_annot_contents(pdf, item, _options(factory))


def _gap_between(stands: Any, right: Any) -> float:
    """The number that moves a letter from where it ``stands`` to its ``right`` place. A line goes along the letters or
    down them, and so does what is wrong. It is 0 for letters with no size."""
    x, y = right.e - stands.e, right.f - stands.f
    sides = [side for side in ((stands.a, stands.b), (stands.c, stands.d)) if any(side)]
    if not sides:
        return 0.0
    dx, dy = max(sides, key=lambda side: abs(x * side[0] + y * side[1]) / math.hypot(*side))
    return float(-1000 * (x * dx + y * dy) / (dx ** 2 + dy ** 2))


class FilteredPage:
    """The instructions of ``page``, which can be passed through the filter again and again."""

    def __init__(self, page: fitz.Page, pause: Callable[[], None]) -> None:
        self._page, self._pause = page, pause
        self._doc = page.parent
        self._pdf = _mupdf.pdf_document_from_fz_document(page.parent.this)
        self._own = _mupdf.pdf_page_from_fz_page(page.this)
        self.object = _mupdf.pdf_new_indirect(self._pdf, page.xref, 0)
        if _mupdf.pdf_is_null(_mupdf.pdf_dict_get_inheritable(self.object, _mupdf.pdf_new_name("Resources"))):
            _mupdf.pdf_dict_puts_dict(self.object, "Resources", 1)   # some files leave it out when it is empty

    def passed(self, cut: Cut | None = None) -> Drawing:
        """Pass the page through the filter, and leave it as it comes out."""
        before = self._now()
        drawing = self._through(cut)
        if not drawing.gaps:
            return drawing
        if cut is not None:
            return self._put_right(drawing, cut.letters)
        after = self._now()
        self._be(before)
        places = Places()
        self._through(places)
        self._be(after)
        return self._put_right(drawing, places.letters)

    def _put_right(self, drawing: Drawing, letters: list[Any]) -> Drawing:
        """Correct the gaps in ``drawing``, so that its letters stand where these ``letters`` do. MuPDF counts a gap in
        the size of the letters before it. It writes the gap after the instruction that sets another size."""
        gaps: dict[Drawing, list[tuple[int, int, bytes]]] = {}
        for gap in drawing.gaps:
            gaps.setdefault(gap.drawing, []).append((gap.start, gap.start, SIGN))
        for one, signs in gaps.items():
            self.write(one, rewritten(one, signs))
        now = self._now()
        places = Places()
        self._through(places)
        self._be(now)
        if len(places.letters) != len(letters):
            raise RuntimeError(f"MuPDF found {len(places.letters)} letters on page {self._page.number + 1}, and "
                               f"{len(letters)} before")
        gaps = {one: [] for one in gaps}
        for n, gap in enumerate(drawing.gaps):
            next_one = places.before[gap.shapes + n]
            if next_one < len(letters):
                stands, right = places.letters[next_one], letters[next_one]
                number = _gap_between(stands, right)
                gaps[gap.drawing].append((gap.start, gap.start, b"[%.4f]TJ " % number))
        for one, numbers in gaps.items():
            self.write(one, rewritten(one, numbers))
        return self.read()

    def _now(self) -> dict[str, Any]:
        return {key: _mupdf.pdf_dict_gets(self.object, key) for key in ("Contents", "Resources")}

    def _be(self, before: dict[str, Any]) -> None:
        for key, value in before.items():
            _mupdf.pdf_dict_puts(self.object, key, value)

    def _through(self, cut: Cut | Places | None) -> Drawing:
        """The page after one pass."""
        self._pause()
        before = self._contents()
        factory = _Factory(cut or _mupdf.PdfSanitizeFilterOptions())
        _mupdf.pdf_filter_page_contents(self._pdf, self._own, _options(factory))
        if isinstance(cut, Cut):
            cut.check()
        if self._contents() == before:
            raise RuntimeError(f"MuPDF did not write page {self._page.number + 1} again")
        return self.read()

    def try_out(self, cut: Cut) -> Drawing:
        """What a pass that leaves out ``cut`` makes of the page. The page stays as it is."""
        before = self._now()
        drawing = self._through(cut)
        self._be(before)
        return drawing

    def read(self) -> Drawing:
        """The page's instructions, as the filter left them."""
        self._pause()
        return Drawing(self.object, _mupdf.pdf_dict_gets(self.object, "Resources"), self._page.read_contents())

    def write(self, drawing: Drawing, instructions: bytes, *, to_keep: bool = False) -> None:
        """Have ``drawing``, the page or something in it, draw these ``instructions``. They are made smaller only when
        they are ``to_keep``, because that takes longer than the pass."""
        xref = self._contents() if drawing.xref == self._page.xref else drawing.xref
        self._doc.update_stream(xref, instructions, compress=to_keep)

    def _contents(self) -> int:
        """The number of the page's instructions, which MuPDF has just written."""
        return int(_mupdf.pdf_to_num(_mupdf.pdf_dict_gets(self.object, "Contents")))
