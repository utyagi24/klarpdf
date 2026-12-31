"""Reads a page's letters, and does not make up a name for one that the file does not name (M219.2).

A chart is often drawn with a font that does not say which letter each of its signs is. In an ordinary reading, such a
sign reads as its number in the font. That number says nothing: a digit with the number 30 reads as a character that
Python counts as a space, and one with the number 32 as an ordinary space. Here each of them is U+FFFD, the sign for an
unknown letter, as it is where letters are taken out of a page.

On a page with such signs, a sign that draws nothing is a space, and one that draws something is not. MuPDF calls the
number 32 of a font a space when the file does not name it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.page_letters import PageLetters, Spots, spot_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_letters import Spot
    from klarpdf.model.page_parts import Part

_mupdf = fitz.mupdf
UNNAMED = "\ufffd"
_OF_INTEREST = (UNNAMED, " ")
#: MuPDF gives a sign that draws nothing a box smaller than this, for a font size of 1. The points that a font can draw
#: between lie much further apart.
_NOTHING = 1e-6
#: The calls that draw text, and which argument of each places it on the page.
_CALLS = {"fill_text": 1, "clip_text": 1, "ignore_text": 1, "stroke_text": 2, "clip_stroke_text": 2}


class NamedLetters(PageLetters):
    """The letters of ``part`` of a page. One that the file does not name is :data:`UNNAMED`, or a space."""

    def __init__(self, page: fitz.Page, part: Part) -> None:
        super().__init__(page, part)
        if UNNAMED not in self.chars:
            return
        signs = _Unnamed()
        part.draw(signs)
        _mupdf.fz_close_device(signs)
        for i, char in enumerate(self.chars):
            # A space that MuPDF adds, where letters stand far apart, is no sign of the page.
            here = {signs.empty[n] for n in signs.at.near(spot_of(self.origins[i]))} if char in _OF_INTEREST else set()
            if here:
                self.chars[i] = " " if here == {True} else UNNAMED

    def _run(self, flags: int) -> fitz.TextPage:
        return super()._run(flags & ~fitz.TEXT_CID_FOR_UNKNOWN_UNICODE)


class _Unnamed(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """A device that notes where a page draws a sign without a name or a space, and whether that sign draws nothing."""

    def __init__(self) -> None:
        super().__init__()
        self.at = Spots()
        self.empty: list[bool] = []
        for name in _CALLS:
            getattr(self, "use_virtual_" + name)()

    def note(self, text: Any, ctm: Any) -> None:
        for spot, empty in _signs(text.head, _mupdf.FzMatrix(ctm)):
            self.at.add(spot, len(self.empty))
            self.empty.append(empty)


def _noter(name: str) -> Any:
    def call(self: _Unnamed, _ctx: Any, *args: Any) -> None:
        self.note(args[0], args[_CALLS[name]])
    return call


for _name in _CALLS:
    setattr(_Unnamed, _name, _noter(_name))


def _signs(span: Any, matrix: Any) -> Iterator[tuple[Spot, bool]]:
    """Each sign without a name, and each space, in one call of a page's drawing: where it stands, and whether it draws
    nothing."""
    while span:
        font = _mupdf.FzFont(_mupdf.ll_fz_keep_font(span.font))
        for n in range(span.len):
            item = _mupdf.FzTextSpan(span).items(n)
            if chr(item.ucs) in _OF_INTEREST:
                box = _mupdf.fz_bound_glyph(font, item.gid, _mupdf.FzMatrix()) if item.gid >= 0 else _mupdf.FzRect()
                at = _mupdf.fz_transform_point(_mupdf.FzPoint(item.x, item.y), matrix)
                yield spot_of((at.x, at.y)), max(box.x1 - box.x0, box.y1 - box.y0) < _NOTHING
        span = span.next
