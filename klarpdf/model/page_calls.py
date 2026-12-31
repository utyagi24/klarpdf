"""What a page draws, call by call (M219.2).

MuPDF draws a page by one call after another: each draws some text, a shape or a picture. Sanitize asks of each whether
anybody sees it. So it has to know two things that a call does not say.

* **Which calls are in a layer that is off.** The page is recorded twice, as it is and with every layer on.
* **Which calls draw a pattern.** A shape can be filled with a pattern that draws letters, shapes and pictures of its
  own, as Chrome writes the border of a table. They go with that shape, or not at all. So the page is recorded once
  more, with a plain gradient in place of every pattern, and that says where each pattern starts and ends.
"""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.letters_shown import _PAINT_REST, _PAINT_TEXT
from klarpdf.model.page_items import catalog_of
from klarpdf.model.page_letters import letters_drawn
from klarpdf.model.page_parts import Part, _matrix
from klarpdf.model.pdf_objects import entries_of, get, is_there, name_in, object_of
from klarpdf.model.shared_drawings import place_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_letters import Spot
    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: What starts and ends a part of the page that only shows in some shape.
_OPEN, _CLOSE = "open", "close"
_PLAIN = ("<</Type/Pattern/PatternType 2/Shading<</ShadingType 2/ColorSpace/DeviceGray/Coords[0 0 1 0]"
          "/Extend[true true]/Function<</FunctionType 2/Domain[0 1]/C0[0]/C1[0]/N 1>>>>>>")


class Call(NamedTuple):
    """One call of the page's drawing."""

    number: int
    name: str
    #: Where it draws, as the file places it. For a shape or a picture. A gradient has the box of the shape it is in,
    #: and none when it is in letters or in a stencil.
    box: Box | None = None
    ctm: tuple[float, ...] = ()
    #: For text: where each letter stands on the unturned page, and its number in Unicode.
    letters: tuple[tuple[Spot, int], ...] = ()
    colour: tuple[float, ...] = ()
    #: For a picture: where MuPDF keeps it. Two pictures can be in the same place, and this tells them apart.
    picture: int = 0
    #: Whether it is in a soft mask, which says how solid something else is. MuPDF draws a mask again for each thing
    #: that uses it.
    in_mask: bool = False
    #: Whether it draws the edge of the shape that was filled just before it, in one instruction.
    is_edge: bool = False

    @property
    def is_picture(self) -> bool:
        return "image" in self.name

    def draws_as(self, other: Call | str) -> bool:
        """Does ``other`` draw the same in the same place?"""
        return isinstance(other, Call) and self._replace(number=0) == other._replace(number=0)


class Painted(NamedTuple):
    """A shape or a picture of the page."""

    call: Call
    #: The calls that draw it, by their numbers on the page as it is: one, or those of the pattern that fills it.
    #: ``None`` for one in a layer that is off.
    numbers: tuple[int | None, ...]
    has_pattern: bool = False


class PageCalls:
    """The calls of ``page``, which is drawn as ``to_file`` places it."""

    def __init__(self, page: fitz.Page, to_file: fitz.Matrix) -> None:
        self._page, self._to_file = page, to_file
        #: The pictures that MuPDF drew, so that it keeps each of them where it is.
        self._pictures: dict[int, Any] = {}
        events = self._recorded(Part("page", page))
        ordinary = [one for one in events if isinstance(one, Call)]
        if is_there(get(catalog_of(page.parent), "OCProperties")):
            events = self._recorded(Part("page", page, every_layer=True))
        #: Each call with every layer on, and its number on the page as it is. ``None`` for one in a layer that is off.
        self.every = self._paired([one for one in events if isinstance(one, Call)], ordinary)
        #: The shapes and the pictures, in the order they are drawn.
        self.painted: list[Painted] = []
        #: The places in :attr:`every` of the calls that draw patterns.
        self.in_patterns: set[int] = set()
        lists = [names for names in self._lists_of_names() if _mupdf.pdf_dict_len(get(names, "Pattern"))]
        if lists:
            with _plain(self._page.parent, lists):
                plain = self._recorded(Part("page", page, every_layer=True))
            self._find_patterns(events, plain)
        else:
            self.painted = [Painted(call, (n,)) for call, n in self.every if call.name not in _PAINT_TEXT]
        self._stored = dict(self._find_stored())
        self._pictures.clear()

    def xref_of(self, call: Call) -> int:
        """The number of the stored picture that ``call`` draws, or 0 for one that is written in the page itself."""
        return self._stored.get(call.picture, 0)

    def _find_stored(self) -> Iterator[tuple[int, int]]:
        pdf = _mupdf.pdf_document_from_fz_document(self._page.parent.this)
        # PyMuPDF's own list of a page's pictures leaves out those in a soft mask.
        listed = {int(_mupdf.pdf_to_num(what)): what for names in (self._lists_of_names() if self._pictures else ())
                  for _name, what in entries_of(get(names, "XObject")) if name_in(get(what, "Subtype")) == "Image"}
        for at, picture in self._pictures.items():
            for xref, stored in listed.items():
                size = tuple(_mupdf.pdf_to_int(get(stored, key)) for key in ("Width", "Height"))
                if size == (picture.w(), picture.h()) and at == _where(_mupdf.pdf_load_image(pdf, stored).m_internal):
                    yield at, xref
                    break

    def _recorded(self, part: Part) -> list[Call | str]:
        device = _Record(self._to_file, self._pictures)
        part.draw(device, self._to_file)
        _mupdf.fz_close_device(device)
        return device.events

    def _paired(self, every: list[Call], ordinary: list[Call]) -> list[tuple[Call, int | None]]:
        waiting = deque(ordinary)
        out: list[tuple[Call, int | None]] = []
        for call in every:
            if waiting and call.draws_as(waiting[0]):
                out.append((call, waiting.popleft().number))
            else:
                out.append((call, None))
        if waiting:
            raise ValueError(f"KlarPDF cannot tell what the layers of page {self._page.number + 1} hide")
        return out

    def _lists_of_names(self) -> Iterator[Any]:
        """Each list of names of the page, of the drawings on it, and of its soft masks."""
        own = object_of(self._page.parent, self._page.xref)
        waiting, seen = [_mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name("Resources"))], set()
        while waiting:
            names = waiting.pop()
            if not _mupdf.pdf_is_dict(names) or place_of(names) in seen:
                continue
            seen.add(place_of(names))
            yield names
            waiting += [get(what, "Resources") for _name, what in entries_of(get(names, "XObject"))]
            waiting += [get(what, "SMask", "G", "Resources") for _name, what in entries_of(get(names, "ExtGState"))]

    def _find_patterns(self, events: list[Call | str], plain: list[Call | str]) -> None:
        """Compare the page with the one that has plain patterns. The two differ only where a pattern is drawn, and it
        ends where the shape around it does."""
        at = 0
        for one in plain:
            if at < len(events) and (one == events[at] if isinstance(one, str) else one.draws_as(events[at])):
                if isinstance(one, Call) and one.name not in _PAINT_TEXT:
                    self.painted.append(Painted(one, (self.every[self._place_of(events, at)][1],)))
                at += 1
                continue
            if not isinstance(one, Call) or one.name != "fill_shade":
                raise ValueError(f"KlarPDF cannot tell what the patterns of page {self._page.number + 1} draw")
            start, depth = at, 0
            while at < len(events) and (depth or events[at] != _CLOSE):
                depth += (events[at] == _OPEN) - (events[at] == _CLOSE)
                at += 1
            places = [self._place_of(events, n) for n in range(start, at) if isinstance(events[n], Call)]
            self.in_patterns.update(places)
            if one.box:   # else it is in letters or in a stencil, which are asked for themselves
                self.painted.append(Painted(one, tuple(self.every[n][1] for n in places), has_pattern=True))

    @staticmethod
    def _place_of(events: list[Call | str], at: int) -> int:
        call = events[at]
        assert isinstance(call, Call)
        return call.number   # they are counted from 0, and every one is recorded


@contextmanager
def _plain(doc: fitz.Document, lists: list[Any]) -> Iterator[None]:
    """Have a plain gradient in place of every pattern in ``lists``."""
    plain = fitz.JM_pdf_obj_from_str(_mupdf.pdf_document_from_fz_document(doc.this), _PLAIN)
    before = [get(names, "Pattern") for names in lists]
    try:
        for names, patterns in zip(lists, before, strict=True):
            several = _mupdf.pdf_new_dict(_mupdf.pdf_document_from_fz_document(doc.this), 1)
            for name, _pattern in entries_of(patterns):
                _mupdf.pdf_dict_puts(several, name, plain)
            _mupdf.pdf_dict_puts(names, "Pattern", several)
        yield
    finally:
        for names, patterns in zip(lists, before, strict=True):
            _mupdf.pdf_dict_puts(names, "Pattern", patterns)


class _Record(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes each call of a page that is drawn as ``to_file`` places it. It counts them as
    :class:`~klarpdf.model.letters_shown.Drawings` does."""

    def __init__(self, to_file: fitz.Matrix, pictures: dict[int, Any]) -> None:
        super().__init__()
        self.back = ~to_file
        self.pictures = pictures
        self.count = -1
        self.events: list[Call | str] = []
        #: How many soft masks are being drawn, one in another.
        self.masks = 0
        #: The boxes of the shapes that what comes now shows in, the last one last. ``None`` for letters and stencils.
        self.shapes: list[Box | None] = []
        #: The outline of each of them, or ``None``, and the last outline that was filled.
        self.outlines: list[Any] = []
        self.filled: Any = None
        for name in (*_PAINT_TEXT, *_PAINT_REST, *_CLIPS, "begin_mask", "end_mask", "pop_clip"):
            getattr(self, "use_virtual_" + name)()

    def open(self, box: Box | None, outline: Any = None) -> None:
        self.shapes.append(box)
        self.outlines.append(outline)
        self.events.append(_OPEN)

    def begin_mask(self, _ctx: Any, *_about: Any) -> None:
        self.masks += 1

    def end_mask(self, _ctx: Any, _function: Any) -> None:
        self.masks -= 1
        self.open(self.shapes[-1] if self.shapes else None)

    def pop_clip(self, _ctx: Any) -> None:
        if self.shapes:
            self.shapes.pop()
            self.filled = self.outlines.pop()   # MuPDF fills a shape with a gradient by drawing that inside the shape
        self.events.append(_CLOSE)


_CLIPS = ("clip_path", "clip_stroke_path", "clip_text", "clip_stroke_text", "clip_image_mask")


def _four(box: Any) -> Box:
    return (box.x0, box.y0, box.x1, box.y1)


def _where(picture: Any) -> int:
    """Where in memory MuPDF keeps ``picture``."""
    return int(picture.this)


def _kept(outline: Any) -> Any:
    """``outline``, which MuPDF keeps where it is until this is dropped. So another one cannot come in its place."""
    return _mupdf.FzPath(_mupdf.ll_fz_keep_path(outline))


def _box_of(name: str, args: tuple[Any, ...]) -> Box:
    """Where a call draws a path. The matrix comes after the path, and after how it is filled or drawn as a line."""
    return _four(_mupdf.ll_fz_bound_path(args[0], args[1] if "stroke" in name else None, args[2]))


def _colour(name: str, args: tuple[Any, ...]) -> tuple[float, ...]:
    """The colour of a call that draws text, and how solid it is."""
    if name == "ignore_text":
        return ()
    space, colour, alpha = args[-4:-1]
    parts = _mupdf.ll_fz_colorspace_n(space) if space else 0
    if not hasattr(colour, "__len__"):   # PyMuPDF gives some as a pointer
        colour = [_mupdf.floats_getitem(colour, n) for n in range(parts)]
    return (*colour[:parts], alpha)


def _noter(name: str) -> Any:
    def call(self: _Record, _ctx: Any, *args: Any) -> None:
        self.count += 1
        m = args[2 if name in ("fill_path", "stroke_path", "stroke_text") else 1]
        if name in _PAINT_TEXT:
            turned = _matrix(fitz.Matrix(m.a, m.b, m.c, m.d, m.e, m.f) * self.back)
            self.events.append(Call(self.count, name, letters=tuple(letters_drawn(args[0], turned.internal())),
                                    colour=_colour(name, args), in_mask=self.masks > 0))
            return
        box: Box | None
        picture, is_edge = 0, False
        if name.endswith("_path"):
            box = _box_of(name, args)
            is_edge = name == "stroke_path" and self.filled is not None and (
                int(args[0]) == int(self.filled.m_internal))   # where in memory each of them is
            self.filled = _kept(args[0]) if name == "fill_path" else None
        elif name == "fill_shade":   # its own box can be endless
            box = self.shapes[-1] if self.shapes else _four(_mupdf.ll_fz_bound_shade(args[0], m))
        else:
            box = _four(_mupdf.ll_fz_transform_rect(_mupdf.ll_fz_make_rect(0, 0, 1, 1), m))
            picture = _where(args[0])
            if picture not in self.pictures:
                self.pictures[picture] = _mupdf.FzImage(_mupdf.ll_fz_keep_image(args[0]))
        self.events.append(Call(self.count, name, box, (m.a, m.b, m.c, m.d, m.e, m.f), picture=picture,
                                in_mask=self.masks > 0, is_edge=is_edge))
    return call


def _opener(name: str) -> Any:
    def call(self: _Record, _ctx: Any, *args: Any) -> None:
        if name.endswith("_path"):
            self.open(_box_of(name, args), _kept(args[0]) if name == "clip_path" else None)
        else:
            self.open(None)
    return call


for _name in (*_PAINT_TEXT, *_PAINT_REST):
    setattr(_Record, _name, _noter(_name))
for _name in _CLIPS:
    setattr(_Record, _name, _opener(_name))
