"""The filled areas and the pictures of a page, which can hide a drawn shape (M248).

``docs/redaction-scope.md`` says that a drawn shape counts as covered only when a filled area or a picture is drawn over
it. A page is a list of calls, and what is drawn later lies on top. So a cover has a higher number than the shape, and
shows on some of its place. Whether it hides the shape is another question, which the drawing of the page answers
(:mod:`klarpdf.model.unseen`).

**Where a cover shows** is not always as large as itself. A picture can be cut off at its frame, and a gradient has no
end.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.letters_shown import _PAINT_REST, _PAINT_TEXT
from klarpdf.model.page_calls import _CLIPS, _box_of, _four

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_parts import PageParts
    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: Covers are looked up by how far down the page they are, in bands of this many points.
_BAND = 20
_EVERYWHERE: Box = (-1e9, -1e9, 1e9, 1e9)


class Covers:
    """The covers among ``parts``, on the page as displayed."""

    def __init__(self, parts: PageParts) -> None:
        device = _Areas()
        parts.draw(device)
        _mupdf.fz_close_device(device)
        height = parts.page.rect.height
        self._last_band = int(height // _BAND)
        #: By band, each with its number and where it shows, the last one first.
        self._bands: dict[int, list[tuple[int, Box]]] = defaultdict(list)
        for number, box in reversed(device.areas):
            for band in self._bands_of(box):
                self._bands[band].append((number, box))

    def lies_over(self, box: Box, number: int) -> bool:
        """Does one of them show on some of ``box``, and come after the call ``number``?"""
        x0, y0, x1, y1 = box
        for band in self._bands_of(box):
            for later, (a0, b0, a1, b1) in self._bands.get(band, ()):
                if later <= number:
                    break
                if a0 < x1 and x0 < a1 and b0 < y1 and y0 < b1:
                    return True
        return False

    def _bands_of(self, box: Box) -> range:
        """Only the page's own bands."""
        top, bottom = (int(min(max(y // _BAND, 0), self._last_band)) for y in (box[1], box[3]))
        return range(top, bottom + 1)


class _Areas(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes each call that fills an area or draws a picture, and where it shows. It counts the calls as
    :class:`~klarpdf.model.letters_shown.Drawings` does."""

    def __init__(self) -> None:
        super().__init__()
        self.count = -1
        self.areas: list[tuple[int, Box]] = []
        #: The part of the page that what comes now can show in, the last one last.
        self.inside: list[Box] = [_EVERYWHERE]
        for name in (*_PAINT_TEXT, *_PAINT_REST, *_CLIPS, "end_mask", "pop_clip"):
            getattr(self, "use_virtual_" + name)()

    def within(self, box: Box) -> Box:
        """What of ``box`` can show."""
        now = self.inside[-1]
        return max(box[0], now[0]), max(box[1], now[1]), min(box[2], now[2]), min(box[3], now[3])

    def end_mask(self, _ctx: Any, _function: Any) -> None:
        self.inside.append(self.inside[-1])

    def pop_clip(self, _ctx: Any) -> None:
        if len(self.inside) > 1:
            self.inside.pop()


def _where(name: str, args: tuple[Any, ...]) -> Box:
    """Where a call draws, before anything cuts it off."""
    if name.endswith("_path"):
        return _box_of(name, args)
    if name == "fill_shade":
        return _four(_mupdf.ll_fz_bound_shade(args[0], args[1]))
    return _four(_mupdf.ll_fz_transform_rect(_mupdf.ll_fz_make_rect(0, 0, 1, 1), args[1]))


def _painter(name: str) -> Any:
    def call(self: _Areas, _ctx: Any, *args: Any) -> None:
        self.count += 1
        if name.startswith("fill_") and name != "fill_text":
            box = self.within(_where(name, args))
            if box[0] < box[2] and box[1] < box[3]:
                self.areas.append((self.count, box))
    return call


def _opener(name: str) -> Any:
    def call(self: _Areas, _ctx: Any, *args: Any) -> None:
        # Letters cut off what is drawn in them, and how large they are makes no difference here.
        self.inside.append(self.inside[-1] if "text" in name else self.within(_where(name, args)))
    return call


for _name in (*_PAINT_TEXT, *_PAINT_REST):
    setattr(_Areas, _name, _painter(_name))
for _name in _CLIPS:
    setattr(_Areas, _name, _opener(_name))
