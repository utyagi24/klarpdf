"""What a page draws and nobody sees: letters, shapes, pictures, marks and fields (M219.2).

``docs/redaction-scope.md`` says what is hidden, covered, cut off, or in a layer that is off. Nothing here goes by what
such things usually look like. The page is drawn with a thing and without it, and the two are compared.

* **A letter** is judged as the search judges it (:mod:`klarpdf.model.letters_shown`).
* **A shape** is unseen when a filled area or a picture is drawn over it later, and the page looks the same without it.
  A shape that only other lines hide stays. A technical drawing has thousands of those, and they hide nothing (M248).
  When that would take more than :data:`MOST_DRAWINGS` drawings of the page, no shape is judged, and
  :attr:`Seen.shapes_left_out` says so (M249).
* **A picture** is judged place by place. The page is drawn with a black and with a white surface instead of it. Where
  the two are the same, nothing of the picture shows.
* **A mark or a field** is unseen when the page looks the same without it.

The icon of a sticky note and a paperclip count for nothing here. They can lie over words that are meant to be read, and
Sanitize removes them (``covered-content``).
"""

from __future__ import annotations

import math
import pickle
import unicodedata
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property
from itertools import accumulate
from operator import add
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.content_filter import Cut
from klarpdf.model.covers import Covers
from klarpdf.model.crops import from_file
from klarpdf.model.hidden_text import CLIPPED, COVERED, OUTSIDE
from klarpdf.model.letters_shown import _PAGE_SIZE_PIXELS, Drawings, LettersShown, _too_large_by, _Without
from klarpdf.model.page_calls import PageCalls
from klarpdf.model.page_items import kind_of
from klarpdf.model.page_letters import SAME_PLACE, Spots, spot_of
from klarpdf.model.page_parts import PageParts, Part, parts_of
from klarpdf.model.page_text import box_outline
from klarpdf.model.picture_size import zoom_within
from klarpdf.model.redact_page import Under
from klarpdf.model.unnamed_letters import NamedLetters

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence, Set

    from klarpdf.model.letters_shown import _Drawing, _Pixels
    from klarpdf.model.page_calls import Painted
    from klarpdf.model.page_instructions import Drawing, Paint
    from klarpdf.model.page_letters import PageLetters
    from klarpdf.model.ready_page import ReadyPage
    from klarpdf.model.tuples import Box, Point, Quad

_mupdf = fitz.mupdf
ICONS = ("Text", "FileAttachment")
HIDDEN, COVERS, CUT_OFF, LAYERS, SCAN, INVISIBLE = (
    "hidden_text", "covered", "cut_off", "hidden_layers", "scan_text", "invisible_characters")


#: Shapes are looked up by where they are on the page, in bands of this many points.
_BAND = 20
#: Shapes that start in the same square of this many points are compared in one piece.
_TILE = 100
#: How many times a page is drawn to find its covered shapes, at most. The owner decided it on 2027-01-01. Drawings are
#: counted, and not seconds, so that a file gives the same result on every computer (M249).
MOST_DRAWINGS = 1000
#: How many squares a page has at most, when the shapes on each are counted.
_SQUARES = 1_000_000


class _TooManyDrawings(Exception):
    """It would take more than :data:`MOST_DRAWINGS`."""


class _Flat(_Without):
    """The page with some pictures as a flat colour."""

    def __init__(self, into: Any, numbers: Set[int], grey: float, less: frozenset[int]) -> None:
        super().__init__(into, text=True, until=None, less=less)
        self.numbers, self.grey = numbers, grey


def _flat(name: str) -> Any:
    ordinary = getattr(_Without, name)

    def call(self: _Flat, ctx: Any, *args: Any) -> None:
        if self.count + 1 not in self.numbers:
            ordinary(self, ctx, *args)
            return
        self.count += 1
        path = _mupdf.fz_new_path()
        _mupdf.fz_rectto(path, 0, 0, 1, 1)
        colour = _mupdf.new_floats(1)
        _mupdf.floats_setitem(colour, 0, self.grey)
        _mupdf.ll_fz_fill_path(self.into, path.m_internal, 0, args[1], _mupdf.fz_device_gray().m_internal, colour, 1.0,
                               args[-1])
    return call


for _name in ("fill_image", "fill_image_mask"):
    setattr(_Flat, _name, _flat(_name))


class _Drawn(NamedTuple):
    """A shape or a picture that is compared with the page without it."""

    #: Its place among the shapes, or among the pictures.
    at: int
    #: Where it is, on the page as displayed.
    box: Box
    #: The calls that draw it.
    numbers: frozenset[int]
    #: Every call that draws on some of its place, and its own.
    near: list[int]

    @property
    def later(self) -> set[int]:
        last = max(self.numbers)
        return {n for n in self.near if n > last}

    @property
    def earlier(self) -> set[int]:
        last = max(self.numbers)
        return {n for n in self.near if n <= last}


def _highest_pile(places: Iterable[Box], page: fitz.Rect) -> int:
    """How many of ``places`` lie over one and the same square of the page, where there are most. All of those touch
    each other. So :func:`_apart` needs at least as many groups, and each group takes a drawing (M249)."""
    side = max(1.0, math.sqrt(page.width * page.height / _SQUARES))
    across, down = math.ceil(page.width / side), math.ceil(page.height / side)
    # How much the count changes from a square to the one right of it, and that from a row to the next one.
    changes = [[0] * (across + 1) for _ in range(down + 1)]
    for x0, y0, x1, y1 in places:
        left, top = math.ceil(x0 / side), math.ceil(y0 / side)
        right, bottom = math.floor(x1 / side), math.floor(y1 / side)
        if left < right and top < bottom:
            changes[top][left] += 1
            changes[top][right] -= 1
            changes[bottom][left] -= 1
            changes[bottom][right] += 1
    highest, row = 0, [0] * (across + 1)
    for change in changes:
        row = list(map(add, row, change))
        highest = max(highest, *accumulate(row))
    return highest


def _apart(several: Iterable[_Drawn], pause: Callable[[], None]) -> list[list[_Drawn]]:
    """``several`` in groups. The ones in a group do not touch, so one drawing without all of them says of each what a
    drawing without it alone would."""
    groups: list[list[_Drawn]] = []
    bands: dict[int, list[tuple[Box, int]]] = defaultdict(list)
    for one in several:
        pause()
        x0, y0, x1, y1 = one.box
        rows = range(int(y0 // _BAND), int(y1 // _BAND) + 1)
        taken = {group for row in rows for other, group in bands[row]
                 if other[0] < x1 and x0 < other[2] and other[1] < y1 and y0 < other[3]}
        group = next(n for n in range(len(groups) + 1) if n not in taken)
        if group == len(groups):
            groups.append([])
        groups[group].append(one)
        for row in rows:
            bands[row].append((one.box, group))
    return groups


def _by_what_comes_later(several: list[_Drawn],
                         pause: Callable[[], None]) -> Iterator[tuple[list[_Drawn], frozenset[int]]]:
    """``several``, which do not touch, in groups that can be seen as they were when they were drawn: each group, and
    the calls to leave out for that. A call that comes later than one can be what another is drawn on."""
    while several:
        group: list[_Drawn] = []
        rest: list[_Drawn] = []
        later: set[int] = set()
        earlier: set[int] = set()
        for one in several:
            pause()
            if one.later & earlier or one.earlier & later:
                rest.append(one)
            else:
                group.append(one)
                later |= one.later
                earlier |= one.earlier
        yield group, frozenset(later)
        several = rest


#: How many pixels around what shows of a picture stay as well, also outside the page. What shows is known to about a
#: pixel, and a viewer mixes each point of a picture with the ones beside it.
_MORE = 2
#: Where something shows: a width, a height, and 1 or 0 for each pixel.
_Map = tuple[int, int, bytes]
#: Where the corners of a picture are, as the file places it.
_Corners = tuple[tuple[float, float], ...]


class Piece(NamedTuple):
    kind: str
    text: str
    #: Where it is, on the unturned page.
    outlines: tuple[Quad, ...] = ()


class Shape(NamedTuple):
    """A shape that the page draws."""

    box: Box
    is_gradient: bool
    kind: str | None
    in_mask: bool = False


class Shot(NamedTuple):
    """A picture at one place."""

    #: The number of the stored picture. Below 0 for one that is written in the page itself, each with its own.
    xref: int
    corners: _Corners
    in_layer_off: bool
    #: For each cell of a grid on the picture: 0 it shows, 1 it is covered, 2 it is cut off.
    cells: bytes
    across: int
    down: int
    in_mask: bool = False

    @property
    def kind(self) -> str | None:
        """The kind that all of it goes with. ``None`` when some of it shows."""
        if self.in_layer_off:
            return LAYERS
        return None if 0 in self.cells else COVERS if 1 in self.cells else CUT_OFF


@dataclass(frozen=True)
class _InLayersOff(Part):
    """What is in the layers of a page that are off, and nothing else."""

    #: The calls of the page, with every layer on, that are not in one of those.
    showing: frozenset[int] = frozenset()

    def draw(self, device: Any, turn: fitz.Matrix | None = None) -> None:
        without = _Without(device.m_internal, text=True, until=None, less=self.showing)
        super().draw(without, turn)
        _mupdf.fz_close_device(without)


class Stayed(NamedTuple):
    """What of a page is in a new file, as the look at the old one saw it."""

    shapes: list[Shape]
    shots: list[Shot]
    #: The look at the old file did not judge the shapes of the page, so neither does the look at the new one.
    shapes_left_out: bool = False


class Seen(NamedTuple):
    """What the look at a page found."""

    pieces: list[Piece]
    #: Each letter by where it stands, and the kind it goes with. Several on one point are in the order they are drawn.
    letters: list[tuple[str, Point, str | None]]
    shapes: list[Shape]
    shots: list[Shot]
    #: The page has too many shapes on each other, so the covered ones are not known.
    shapes_left_out: bool = False

    def packed(self) -> bytes:
        """The same, as small as it gets quickly. A document can have thousands of pages, and all of them are kept."""
        letters = [(char, (at[0], at[1]), kind) for char, at, kind in self.letters]
        return zlib.compress(pickle.dumps(tuple(self._replace(letters=letters))), 1)

    @classmethod
    def of(cls, packed: bytes) -> Seen:
        return cls(*pickle.loads(zlib.decompress(packed)))


class PageUnseen:
    """What of ``page`` nobody sees."""

    #: The reasons of a letter that is not in the part of the page that shows.
    CUT = frozenset({OUTSIDE, CLIPPED})

    def __init__(self, page: fitz.Page, stayed: Stayed | None = None, pause: Callable[[], None] = lambda: None,
                 packed: bytes | None = None) -> None:
        """``stayed`` is for a page of a file that was just written. MuPDF writes the numbers of a page again, so what
        showed by next to nothing can show by nothing at all. Such a thing does not count as unseen. ``pause`` is called
        again and again, because one page can take minutes. ``packed`` is what an earlier look at the same page found.
        Then it does not look again."""
        pause()
        self.page = page
        self.pause = pause
        self.parts = list(parts_of(page))
        self.over = [part for part in self.parts[1:] if kind_of(part) not in ("Link", "Popup")]
        drawn = [part for part in self.parts if part.annot is None or part in self.over
                 and kind_of(part) not in ICONS]
        self.drawings = Drawings(PageParts(page, drawn), pause)
        self.drawn = drawn
        #: The marks and fields that were found to show nothing.
        self._unseen: list[Part] = []
        self._whys: dict[int, str | None] = {}
        self.to_file = from_file(page)
        self.to_file.invert()
        #: What the look found (:class:`Seen`).
        self.packed = packed or _Look(self, stayed).seen.packed()

    @property
    def seen(self) -> Seen:
        return Seen.of(self.packed)

    def forget_drawings(self) -> None:
        """Drop the drawings of the page. A document can have thousands of pages, and each of them stays."""
        self.drawings.forget()
        self.__dict__.pop("_bare", None)

    def staying(self, kinds: Collection[str]) -> Stayed:
        """What is left when ``kinds`` go."""
        seen = self.seen
        return Stayed([shape for shape in seen.shapes if shape.kind not in kinds],
                      [shot for shot in seen.shots if shot.kind not in kinds], seen.shapes_left_out)

    def outline(self, corners: Sequence[Point]) -> Quad:
        """Four ``corners``, as the file has them, on the unturned page."""
        ul, ur, ll, lr = ((at.x, at.y) for at in (fitz.Point(corner) * ~self.to_file for corner in corners))
        return ul, ur, ll, lr

    def outline_of(self, box: Box) -> Quad:
        """The outline of ``box``, which the file has, on the unturned page."""
        rect = fitz.Rect(box) * ~self.to_file
        return box_outline((rect.x0, rect.y0, rect.x1, rect.y1))

    # ---- marks and fields

    def why_unseen(self, part: Part) -> str | None:
        """The kind that ``part``, a mark or a field, goes with because the page looks the same without it. ``None``
        when it shows something.

        What was found to go is left out of the next comparison. Two black boxes can lie over the same word. The page
        looks the same without the one or the other, and shows the word without both.
        """
        if id(part) not in self._whys:   # a form can list a field twice
            self._whys[id(part)] = self._why_unseen(part)
        return self._whys[id(part)]

    def _why_unseen(self, part: Part) -> str | None:
        area = self._area_of(part)
        if area is None:
            return CUT_OFF
        here = [one for one in self.drawn if one not in self._unseen]
        others = [one for one in here if one is not part and one.annot is not None and self._overlap(one, part)]
        if not others:
            if self.drawings.of().differs(self._bare.of(), area):
                return None
        elif self._drawn_with(here).differs(self._drawn_with([one for one in here if one is not part]), area):
            return None
        self._unseen.append(part)
        until = here[:here.index(part)]   # what is drawn before it
        if len(until) + 1 < len(here) and self._drawn_with([*until, part]).differs(self._drawn_with(until), area):
            return COVERS
        return HIDDEN

    def is_lost_in_others(self, part: Part) -> bool:
        """Does ``part`` show nothing because of another mark or field in its place? MuPDF draws every field after the
        marks. So a black answer in a black box is drawn over the box, and nobody sees it there either."""
        if not any(self._overlap(one, part) for one in self.drawn if one is not part and one.annot is not None):
            return False
        area = self._area_of(part)
        return self.why_unseen(part) is not None and area is not None and bool(
            self._drawn_with([self.parts[0], part]).differs(self._bare.of(), area))

    def _drawn_with(self, parts: list[Part]) -> Any:
        return Drawings(PageParts(self.page, parts), self.pause).of()

    @cached_property
    def _bare(self) -> Drawings:
        """The page without its marks and fields."""
        return Drawings(PageParts(self.page, self.parts[:1]), self.pause)

    @staticmethod
    def _bounds(part: Part) -> fitz.Rect:
        box = _mupdf.pdf_bound_annot(part.annot)
        return fitz.Rect(box.x0 - 1, box.y0 - 1, box.x1 + 1, box.y1 + 1)

    def _overlap(self, one: Part, other: Part) -> bool:
        return bool(self._bounds(one).intersects(self._bounds(other)))

    def _area_of(self, part: Part) -> tuple[int, int, int, int] | None:
        """Where ``part`` is on the page as displayed, or ``None`` when that is outside of it."""
        box, edge = self._bounds(part), self.page.rect
        if box.x0 + 1 >= edge.x1 or box.y0 + 1 >= edge.y1 or box.x1 - 1 <= edge.x0 or box.y1 - 1 <= edge.y0:
            return None
        box &= edge
        return round(box.x0 * 4), round(box.y0 * 4), round(box.x1 * 4), round(box.y1 * 4)

    def text_of(self, part: Part) -> tuple[str, set[str | None]]:
        """What ``part`` draws, and why its letters do not show."""
        letters = NamedLetters(self.page, part)
        shown = LettersShown(letters, drawings=self.drawings)
        text = " ".join("".join(letters.chars[i] for i in line).strip() for line in letters.lines)
        return text, {shown.hidden([i]) for i, char in enumerate(letters.chars) if not char.isspace()}


class _Look:
    """The look at the letters, the shapes and the pictures of a page. It needs much memory, and goes when it ends."""

    def __init__(self, of: PageUnseen, stayed: Stayed | None) -> None:
        self.page, self.parts, self.drawn, self.drawings, self.to_file = (
            of.page, of.parts, of.drawn, of.drawings, of.to_file)
        self.outline, self.outline_of, self._pause = of.outline, of.outline_of, of.pause
        self._stayed = stayed
        #: How large the page is drawn to see where its pictures show.
        self._zoom = zoom_within(of.page.rect, 1, _PAGE_SIZE_PIXELS)
        self.pieces: list[Piece] = []
        self.letters: list[tuple[str, Point, str | None]] = []
        #: The covered shapes of the page are not looked for, because it has too many on each other.
        self._shapes_left_out = False
        self._calls = PageCalls(self.page, self.to_file)
        self._letters_look()
        self._shapes_look()
        self._pictures_look()
        self.seen = Seen(self.pieces, self.letters, self.shapes, self.shots, self._shapes_left_out)

    # ---- letters

    def _letters_look(self) -> None:
        part = self.parts[0]
        letters = NamedLetters(self.page, part)
        shown = LettersShown(letters, drawings=self.drawings)
        images = [fitz.Rect(one.call.box) * ~self.to_file for one in self._calls.painted
                  if one.call.is_picture and None not in one.numbers]
        in_patterns = self._letters_of_patterns(letters)
        kinds: list[str | None] = [None] * len(letters.chars)
        scan: list[Piece] = []
        for line in letters.lines:
            self._pause()
            ink = [i for i in line if not letters.chars[i].isspace()]
            shown.hidden(ink)   # all of a line at once: one by one takes many times as long
            none_shows = all(shown.hidden([i]) is not None for i in ink)
            something = any(letters.paints[i][1] == 0 and shown.hidden([i]) is None for i in ink)
            for i in ink:
                reason = shown.hidden([i]) if none_shows else shown.reason(i)
                if i in in_patterns:
                    continue
                if letters.paints[i][1] == 0 and reason not in (OUTSIDE, CLIPPED):
                    over = something or any(fitz.Rect(letters.boxes[i]).intersects(image) for image in images)
                    kinds[i] = SCAN if over else HIDDEN
                elif unicodedata.category(letters.chars[i]) == "Cf" and reason not in (OUTSIDE, CLIPPED):
                    kinds[i] = INVISIBLE if letters.chars[i] != "\u00ad" else None
                elif reason:
                    kinds[i] = {OUTSIDE: CUT_OFF, CLIPPED: CUT_OFF, COVERED: COVERS}.get(reason, HIDDEN)
            for i in line:
                if letters.chars[i].isspace():
                    before = next((kinds[j] for j in range(i - 1, line.start - 1, -1) if j in ink), "edge")
                    after = next((kinds[j] for j in range(i + 1, line.stop) if j in ink), "edge")
                    ends = {before, after} - {"edge"}
                    kinds[i] = ends.pop() if len(ends) == 1 else before if ends and None not in ends else None
            run: list[int] = []
            for i in [*line, None]:
                if i is not None and kinds[i] == INVISIBLE:
                    self.pieces.append(_piece(INVISIBLE, letters, line))
                    continue
                if run and (i is None or kinds[i] != kinds[run[0]]):
                    kind = kinds[run[0]]
                    if kind and (piece := _piece(kind, letters, run)).text:
                        (scan if kind == SCAN else self.pieces).append(piece)
                    run = []
                if i is not None:
                    run.append(i)
        if scan:
            self.pieces.append(Piece(SCAN, " ".join(piece.text for piece in scan),
                                     tuple(outline for piece in scan for outline in piece.outlines)))
        self.letters = [(char, at, kind) for char, at, kind in zip(letters.chars, letters.origins, kinds, strict=True)]
        if any(n is None and call.letters for call, n in self._calls.every):
            self._letters_of_layers()

    def _letters_of_patterns(self, letters: NamedLetters) -> set[int]:
        """The letters that only patterns draw. They go with the shape that the pattern fills, or stay."""
        inside = self._calls.in_patterns
        if not any(self._calls.every[n][0].letters for n in inside):
            return set()
        painted = Spots()
        for n, (call, _number) in enumerate(self._calls.every):
            for spot, _ucs in call.letters:
                painted.add(spot, n)
        spots = [painted.near(spot_of(at)) for at in letters.origins]
        return {i for i, calls in enumerate(spots) if calls and inside.issuperset(calls)}

    def _letters_of_layers(self) -> None:
        """Add the letters that are in a layer that is off. Another letter of the same kind can stand on the same point:
        a bill can have the same words in a layer for each language. So each letter is known by the call that draws
        it."""
        showing = frozenset(n for n, (_call, number) in enumerate(self._calls.every) if number is not None)
        off = NamedLetters(self.page, _InLayersOff("page", self.page, every_layer=True, showing=showing))
        for line in off.lines:
            if (piece := _piece(LAYERS, off, line)).text:
                self.pieces.append(piece)
        read: dict[bool, list[tuple[str, Point, str | None]]] = {
            True: self.letters, False: [(char, at, LAYERS) for char, at in zip(off.chars, off.origins, strict=True)]}
        spots = {True: Spots(), False: Spots()}
        for shows, several in read.items():
            for i, (_char, at, _kind) in enumerate(several):
                spots[shows].add(spot_of(at), i)
        self.letters = []
        for call, number in self._calls.every:
            for spot, ucs in call.letters:
                shows = number is not None
                here = [read[shows][i] for i in spots[shows].near(spot)]
                here = [one for one in here if one[0] == chr(ucs)] or here
                if here:   # two prints of one letter are read as one
                    x, y = spot[0] / 10, spot[1] / 10
                    self.letters.append(min(here, key=lambda one: math.dist(one[1], (x, y))))

    # ---- shapes

    def _place(self, box: Box, around: float) -> Box | None:
        """Where ``box`` is on the page as displayed, with ``around`` points more on each side. ``None`` when that is
        outside of it."""
        rect = fitz.Rect(box) * ~self.to_file * self.page.rotation_matrix
        rect = fitz.Rect(rect.x0 - around, rect.y0 - around, rect.x1 + around, rect.y1 + around) & self.page.rect
        return None if rect.is_empty else (rect.x0, rect.y0, rect.x1, rect.y1)

    def _whole_shapes(self) -> Iterator[list[Painted]]:
        """What draws each shape. One instruction can fill a shape and draw its edge."""
        group: list[Painted] = []
        for one in self._calls.painted:
            if group and not one.call.is_edge:
                yield group
                group = []
            if not one.call.is_picture:
                group.append(one)
        if group:
            yield group

    def _shapes_look(self) -> None:
        self.shapes: list[Shape] = []
        on_page: list[tuple[int, Box, frozenset[int]]] = []
        covers = Covers(PageParts(self.page, self.drawn))
        for group in self._whole_shapes():
            self._pause()
            box, calls = group[-1].call.box, [n for one in group for n in one.numbers]
            numbers = frozenset(n for n in calls if n is not None)
            if not calls or not box or box[0] > box[2] or box[1] > box[3]:
                continue   # it is empty, and draws nothing
            place, kind = self._place(box, 1), None
            if None in calls:
                kind = LAYERS
            elif place is None:
                kind = CUT_OFF
            elif covers.lies_over(self._place(box, 0) or place, max(numbers)):
                on_page.append((len(self.shapes), place, numbers))
            is_gradient = group[0].call.name == "fill_shade" and not group[0].has_pattern
            in_mask = group[0].call.in_mask
            if is_gradient and in_mask:
                # Gradients are told apart by their order, and a mask is drawn again for each thing that uses it.
                kind = None
            self.shapes.append(Shape(box, is_gradient, kind, in_mask))
        self._find_covered(on_page)
        for kind in (COVERS, CUT_OFF, LAYERS):
            if boxes := [shape.box for shape in self.shapes if shape.kind == kind]:
                self.pieces.append(Piece(kind, "Drawn shapes", tuple(self.outline_of(box) for box in boxes)))

    def _find_covered(self, on_page: list[tuple[int, Box, frozenset[int]]]) -> None:
        """Judge the shapes ``on_page`` that have a cover: each its place among the shapes, where it is, and its calls.
        None is judged when that takes too many drawings, so a page is looked at in full or left out (M249)."""
        if self._stayed is not None:
            self._shapes_left_out = self._stayed.shapes_left_out
        elif len(on_page) > MOST_DRAWINGS:
            places = (place for _at, place, _numbers in on_page)
            self._shapes_left_out = _highest_pile(places, self.page.rect) > MOST_DRAWINGS
        if self._shapes_left_out:
            return
        stayed = self._were_to_stay()
        under = [_Drawn(at, place, numbers, self.drawings.calls_near(place)) for at, place, numbers in on_page
                 if at not in stayed]
        #: How many drawings there can be when the last one is made. The look at the new file has no limit: the one at
        #: the old file was within it, and that one had more shapes.
        self._last_drawing = math.inf if self._stayed is not None else self.drawings.made + MOST_DRAWINGS
        try:
            covered = [one.at for one in self._covered(under)]
        except _TooManyDrawings:
            self._shapes_left_out = True
            return
        for at in covered:
            self.shapes[at] = self.shapes[at]._replace(kind=COVERS)

    def _were_to_stay(self) -> set[int]:
        """The places among the shapes of those that the look at the old file left there. They are not looked at again.

        Most pages have the same shapes in the same order. Else each shape that was to stay is given to the one that is
        nearest to it now, the nearest first. A shape that is left over was to go. It can stand on the same place as
        one that was to stay, and then nothing says which of the two it is. So all on its place are looked at (M248).
        """
        if self._stayed is None:
            return set()
        now, stayed = ([shape.box for shape in shapes] for shapes in (self.shapes, self._stayed.shapes))
        if len(now) == len(stayed) and all(map(_are_near, now, stayed)):
            return set(range(len(now)))
        spots = Spots()
        for n, box in enumerate(stayed):
            spots.add(spot_of(box[:2]), n)
        pairs: list[tuple[float, int, int]] = []
        for at, box in enumerate(now):
            self._pause()
            pairs += [(max(abs(a - b) for a, b in zip(box, stayed[n], strict=True)), at, n)
                      for n in spots.near(spot_of(box[:2])) if _are_near(box, stayed[n])]
        given: set[int] = set()
        found: set[int] = set()
        for _far, at, n in sorted(pairs):
            if at not in found and n not in given:
                found.add(at)
                given.add(n)
        for box in [box for at, box in enumerate(now) if at not in found]:
            self._pause()
            found -= {at for at in found if _are_near(now[at], box)}
        return found

    def _covered(self, under: list[_Drawn]) -> Iterator[_Drawn]:
        """Those of ``under`` that show nothing, and did when they were drawn. One that never showed is as white as the
        paper. What was found to go is left out of the next comparison, as for the marks (:meth:`why_unseen`).

        The page has to be exactly the same without them. A program can draw a change of colour as a hundred shapes, one
        on the other, and each differs from the last by next to nothing.
        """
        whole, gone = self.drawings.of(), frozenset[int]()
        while under:
            before_this, not_yet = gone, []
            hidden = [one for group in _apart(under, self._pause)
                      for one in _same(whole, self._less(gone, group), group, fine=False)]
            # Most can go together, which takes one comparison. Of two black boxes on one word, only one can. And a dot
            # that shows by very little keeps every large shape under it from passing. So the smallest are tried next.
            waiting = [hidden] if hidden else []
            while waiting:
                group = waiting.pop()
                same = _same(whole, self._less(gone, group), group)
                covered = {one.at for part in _apart(same, self._pause)
                           for one in self._did_show(part, gone)}
                yield from (one for one in same if one.at in covered)
                not_yet += [one for one in same if one.at not in covered]
                gone = gone.union(*(one.numbers for one in same if one.at in covered))
                hides = {one.at for one in same}
                left = sorted((one for one in group if one.at not in hides), key=lambda one: _size(_pixels(one.box)))
                smallest, *others = _apart(left, self._pause) or [[]]
                if others:
                    waiting += [[one for part in others for one in part], smallest]
                else:   # none of them touches another, so each shows by itself
                    not_yet += left
            # A grey shape on another one shows by itself only when that one is gone, so look at it once more.
            under = [one for one in not_yet if not (gone - before_this).isdisjoint(one.near)]

    def _less(self, gone: frozenset[int], several: list[_Drawn]) -> _Drawing:
        return self._without(gone.union(*(one.numbers for one in several)))

    def _without(self, calls: frozenset[int]) -> _Drawing:
        """The page without ``calls``. Raises :class:`_TooManyDrawings` after the last one that it may take."""
        if self.drawings.made >= self._last_drawing:
            raise _TooManyDrawings
        return self.drawings.less(calls)

    def _did_show(self, several: list[_Drawn], gone: frozenset[int]) -> Iterator[_Drawn]:
        """Those of ``several``, which do not touch, that showed when they were drawn."""
        for group, later in _by_what_comes_later(several, self._pause):
            then = self._without(gone | later)
            never = {one.at for one in _same(then, self._less(gone | later, group), group, fine=False)}
            yield from (one for one in group if one.at not in never)

    # ---- pictures

    def _pictures_look(self) -> None:
        self.shots: list[Shot] = []
        shown: list[_Drawn] = []
        placed: dict[int, fitz.Matrix] = {}
        before = list(self._stayed.shots) if self._stayed else []
        showed: dict[int, Shot] = {}
        for (call, numbers, has_pattern) in self._calls.painted:
            if not call.is_picture or has_pattern or not call.box:
                continue
            self._pause()
            n = numbers[0]
            ctm = fitz.Matrix(*call.ctm)
            corners = _corners_of(ctm)
            place, at = self._place(call.box, 3), len(self.shots)
            xref = self._calls.xref_of(call) or -1 - at - self.page.number * 100_000
            if n is None:
                self.shots.append(Shot(xref, corners, True, b"", 0, 0, call.in_mask))
                continue
            on_page = ctm * ~self.to_file * self.page.rotation_matrix * fitz.Matrix(self._zoom, self._zoom)
            placed[at] = on_page
            across = max(1, min(800, round(abs(fitz.Point(on_page.a, on_page.b)))))
            down = max(1, min(800, round(abs(fitz.Point(on_page.c, on_page.d)))))
            was = next((n for n, shot in enumerate(before) if shot.in_mask == call.in_mask and shot.cells
                        and _are_near_corners(shot.corners, corners)), None)
            if was is not None:
                showed[at] = before.pop(was)
                across, down = showed[at].across, showed[at].down
            self.shots.append(Shot(xref, corners, False, b"\2" * across * down, across, down, call.in_mask))
            if place:
                shown.append(_Drawn(at, place, frozenset({n}), self.drawings.calls_near(place)))
        for group in _apart(shown, self._pause):
            final = self._showing(group, frozenset())
            partly = [one for one in group if not self._all(final, fitz.Rect(0, 0, 1, 1) * placed[one.at])]
            for one in group:
                if one not in partly:
                    shot = self.shots[one.at]
                    self.shots[one.at] = shot._replace(cells=bytes(shot.across * shot.down))
            for several, later in _by_what_comes_later(partly, self._pause):
                maps = [_wider(map_) for map_ in (final, self._showing(several, later) if later else final)]
                for one in several:
                    self._pause()
                    shot = self.shots[one.at]
                    self.shots[one.at] = shot._replace(cells=_cells(shot, placed[one.at], *maps))
        for at, was_there in showed.items():
            both = zip(self.shots[at].cells, was_there.cells, strict=True)
            self.shots[at] = self.shots[at]._replace(cells=bytes(now if then else 0 for now, then in both))
        masks = [shot for shot in self.shots if shot.in_mask and not shot.in_layer_off]
        for at, shot in enumerate(self.shots):
            same = [one for one in masks if one.xref == shot.xref and _are_near_corners(one.corners, shot.corners)]
            if shot.in_mask and same:   # what shows for one of the things that use the mask has to stay
                self.shots[at] = same[0]._replace(cells=bytes(map(min, zip(*(one.cells for one in same), strict=True))))

    def _showing(self, several: list[_Drawn], less: frozenset[int]) -> _Map:
        """Where the pictures show, when the page is drawn without ``less``: 1 for each pixel of the page at 72 dpi, or
        at less for a very large one."""
        numbers = frozenset().union(*(one.numbers for one in several))
        drawn = []
        for grey in (0.0, 1.0):
            self._pause()
            listed = fitz.DisplayList(self.page.this.fz_bound_page())
            into = _mupdf.fz_new_list_device(listed.this)
            device = _Flat(into.m_internal, numbers, grey, less)
            PageParts(self.page, self.drawn).draw(device)
            _mupdf.fz_close_device(device)
            _mupdf.fz_close_device(into)
            pixmap = listed.get_pixmap(matrix=fitz.Matrix(self._zoom, self._zoom), colorspace=fitz.csGRAY, alpha=False)
            drawn.append(pixmap.samples)
        return pixmap.width, pixmap.height, bytes(a != b for a, b in zip(*drawn, strict=True))

    @staticmethod
    def _all(map_: _Map, box: fitz.Rect) -> bool:
        """Does a picture show in all of ``box``?"""
        width, height, shows = map_
        x0, x1, y0, y1 = int(box.x0 + 0.99), int(box.x1), int(box.y0 + 0.99), int(box.y1)
        return box.x0 >= -1 and box.y0 >= -1 and box.x1 <= width + 1 and box.y1 <= height + 1 and all(
            0 not in shows[y * width + x0:y * width + x1] for y in range(max(0, y0), min(height, y1)))



def _pixels(box: Box) -> tuple[int, int, int, int]:
    """``box`` in the pixels that :class:`Drawings` compares."""
    return round(box[0] * 4), round(box[1] * 4), round(box[2] * 4), round(box[3] * 4)


def _all_around(several: Iterable[_Pixels]) -> _Pixels:
    """The smallest box around ``several``, or an empty one for none."""
    sides = list(zip(*several, strict=True)) or [(0,)] * 4
    return min(sides[0]), min(sides[1]), max(sides[2]), max(sides[3])


def _piece(kind: str, letters: PageLetters, run: Sequence[int]) -> Piece:
    """The letters of ``run``, which are on one line."""
    return Piece(kind, "".join(letters.chars[i] for i in run).strip(),
                 tuple(outline for _box, outline in letters.shapes(list(run))))


def _size(area: _Pixels) -> int:
    return (area[2] - area[0]) * (area[3] - area[1])


def _same(drawing: _Drawing, other: _Drawing, several: list[_Drawn], *, fine: bool = True) -> list[_Drawn]:
    """Those of ``several`` in whose place the two drawings are exactly the same. When it need not be ``fine``, the page
    at its own size decides. The ones that lie near each other are compared in one piece, because a page can have
    thousands."""
    tiles: dict[tuple[int, int], list[tuple[int, _Pixels]]] = defaultdict(list)
    same: set[int] = set()
    for n, one in enumerate(several):
        pixels = _pixels(one.box)
        if len(several) == 1 and drawing.differs_across(other, pixels):
            continue   # a page can have a hundred large shapes on each other, and each is in a group of its own
        differ = drawing.differs_at_page_size(other, pixels, 1)
        if differ is False and not fine:
            same.add(n)
        elif not differ:
            tiles[int(one.box[0] // _TILE), int(one.box[1] // _TILE)].append((n, pixels))
    pieces = list(tiles.values())
    all_in_one = _all_around(pixels for piece in pieces for _n, pixels in piece)
    if _too_large_by(all_in_one) == 1 and _size(all_in_one) < sum(
            _size(_all_around(pixels for _n, pixels in piece)) for piece in pieces):
        pieces = [[one for piece in pieces for one in piece]]   # large ones reach far out of their squares
    for tile in pieces:
        if len(tile) > 1 and _too_large_by(_all_around(pixels for _n, pixels in tile)) == 1:
            same.update(drawing.same(other, tile, 1))
        else:
            same.update(n for n, pixels in tile if not drawing.differs(other, pixels, 1))
    return [one for n, one in enumerate(several) if n in same]


def _cells(shot: Shot, on_page: fitz.Matrix, final: _Map, first: _Map) -> bytes:
    """What shows in each cell of a picture. ``first`` says what showed when it was drawn, and ``final`` what shows
    now."""
    cells = bytearray(shot.across * shot.down)
    (width, height, shows), showed = final, first[2]
    for row in range(shot.down):
        x, y = on_page.c * (row + 0.5) / shot.down + on_page.e, on_page.d * (row + 0.5) / shot.down + on_page.f
        for column in range(shot.across):
            at = (column + 0.5) / shot.across
            px, py = math.floor(x + on_page.a * at), math.floor(y + on_page.b * at)
            if not (-_MORE <= px < width + _MORE and -_MORE <= py < height + _MORE):
                cells[row * shot.across + column] = 2
                continue
            here = min(max(py, 0), height - 1) * width + min(max(px, 0), width - 1)
            if not shows[here]:
                cells[row * shot.across + column] = 1 if showed[here] else 2
    return bytes(cells)


def _wider(map_: _Map) -> _Map:
    """The same places, and :data:`_MORE` pixels on each side of them."""
    width, height, shows = map_
    whole, rows = (1 << 8 * width) - 1, []
    for y in range(height):
        row = int.from_bytes(shows[y * width:(y + 1) * width], "big")
        for _pixel in range(_MORE):
            row |= row << 8 | row >> 8
        rows.append(row & whole)
    for _pixel in range(_MORE):
        rows = [above | row | below for above, row, below in zip([0, *rows], rows, [*rows[1:], 0], strict=False)]
    return width, height, b"".join(row.to_bytes(width, "big") for row in rows)


class UnderNothing(Under):
    """What of a page goes when some kinds go. No mark covers it: it goes because nobody sees it. ``pictures`` has the
    areas that stay of each stored picture that loses a part."""

    gives_what_stays = True

    def __init__(self, page: fitz.Page, look: PageUnseen, kinds: Collection[str],
                 pictures: Mapping[int, list[Quad]]) -> None:
        self._seen, self._kinds = look.seen, kinds
        self._asked: Counter[tuple[str, float, float]] = Counter()
        super().__init__((), page)
        self._stay = pictures
        #: The numbers of the shapes that go (:class:`~klarpdf.model.page_instructions.Paint`), and what of each picture
        #: stays, by its number. :meth:`learn` fills both.
        self._shapes: set[int] = set()
        self._shots: dict[int, list[Quad] | None] = {}
        self._any_drawing = (any(shape.kind in kinds for shape in self._seen.shapes)
                             or any(self._left_of(shot) != [] for shot in self._seen.shots))
        self.any = (any(kind in kinds for _c, _a, kind in self._seen.letters) or self._any_drawing
                    or HIDDEN in kinds and any(piece.kind == HIDDEN for piece in self._seen.pieces))

    def _left_of(self, shot: Shot) -> list[Quad] | None:
        """The areas of a picture that stay here. ``None`` for none of it, and an empty list for all."""
        if shot.kind:
            return None if shot.kind in self._kinds else []
        return self._stay.get(shot.xref, [])

    def learn(self, content: ReadyPage, whole: Drawing) -> None:
        """Find the shapes and the pictures that go among those of the page's instructions. MuPDF asks for each part of
        a shape that stands by itself, such as the dot of an i, so a first pass puts the parts together."""
        if not self._any_drawing:
            return
        shapes: dict[int, tuple[Box, bool]] = {}
        shots: dict[int, _Corners] = {}

        def note(box: Box, paint: Paint, _is_line: bool) -> bool:
            last = shapes[paint.shape][0] if paint.shape in shapes else box
            shapes[paint.shape] = (min(box[0], last[0]), min(box[1], last[1]), max(box[2], last[2]),
                                   max(box[3], last[3])), paint.gradient_in is not None
            return False

        def note_picture(number: int, placed: fitz.Matrix, picture: Any) -> Any:
            shots[number] = _corners_of(placed)
            return picture

        content.try_out(Cut(whole, lambda *_letter: False, note, note_picture))
        masks = list(content.masks_in(whole))
        shapes_in_masks = {number for mask in masks for number in mask.shapes}
        in_masks = {id(drawing) for mask in masks for drawing in mask.every()}
        pictures_in_masks = {n for n, (drawing, _picture) in enumerate(whole.pictures()) if id(drawing) in in_masks}
        # Both are in the order the page draws them.
        left = dict(enumerate(self._seen.shapes))
        for number, (box, is_gradient) in shapes.items():
            at = next((n for n, shape in left.items() if shape.in_mask == (number in shapes_in_masks) and (
                shape.is_gradient and is_gradient or _are_near(shape.box, box))), None)
            if at is not None and left.pop(at).kind in self._kinds:
                self._shapes.add(number)
        placed = dict(enumerate(self._seen.shots))
        for number, corners in shots.items():
            here = [n for n, shot in placed.items() if _are_near_corners(shot.corners, corners)]
            in_mask = number in pictures_in_masks
            at = next((n for n in here if placed[n].in_mask == in_mask), None)
            if at is None and in_mask and here:
                # A picture with a mask of its own is drawn without the one that the page sets for it. That one goes
                # where the picture goes, because it has the outlines of what the picture shows.
                self._shots[number] = self._left_of(placed[here[0]])
            else:
                self._shots[number] = [] if at is None else self._left_of(placed.pop(at))

    def _which_go(self) -> Any:
        for char, at, kind in self._seen.letters:
            yield char, at, kind in self._kinds

    def letter(self, chars: str, at: Any, box: Any) -> bool:
        if all(unicodedata.category(char) == "Cf" and char != "\u00ad" for char in chars):
            return INVISIBLE in self._kinds
        near = [(max(abs(place[0] - at[0]), abs(place[1] - at[1])), char in chars, goes) for x in (-1, 0, 1)
                for y in (-1, 0, 1)
                for place, char, goes in self._letters.get((round(at[0]) + x, round(at[1]) + y), ())]
        # The reading of the page can have another letter there: the tick of a form, for a "3".
        found = ([(far, goes) for far, is_it, goes in near if is_it and far < 0.5]
                 or [(far, goes) for far, _is_it, goes in near if far < SAME_PLACE])
        if not found:
            return HIDDEN in self._kinds and (box[2] - box[0] < 0.01 or box[3] - box[1] < 0.01)
        nearest = min(far for far, _goes in found)
        here = [goes for far, goes in found if far == nearest]   # in the order the page draws them
        spot = chars, round(at[0], 1), round(at[1], 1)
        self._asked[spot] += 1   # every pass asks for all of them
        return here[(self._asked[spot] - 1) % len(here)]

    def touches(self, _box: Box, paint: Paint, _is_line: bool) -> bool:
        return paint.shape in self._shapes

    def holds(self, _box: Box, paint: Paint, _is_line: bool) -> bool:
        return paint.shape in self._shapes

    def no_picture(self, number: int, _placed: fitz.Matrix, picture: Any) -> Any:
        return None if self._shots.get(number, []) is None else picture

    def on_picture(self, number: int, _placed: fitz.Matrix) -> list[Quad] | None:
        return self._shots.get(number, [])


def _corners_of(placed: fitz.Matrix) -> _Corners:
    corners = (fitz.Point(x, y) * placed for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)))
    return tuple((corner.x, corner.y) for corner in corners)


def _are_near(one: tuple[float, ...], other: tuple[float, ...]) -> bool:
    return all(abs(a - b) < 0.1 for a, b in zip(one, other, strict=True))


def _are_near_corners(one: _Corners, other: _Corners) -> bool:
    """A picture is drawn from the top or from the bottom, so its corners can come in another order."""
    return all(any(_are_near(corner, there) for there in other) for corner in one)


def what_stays(shots: list[Shot], kinds: Collection[str]) -> list[Quad] | None:
    """The areas of a stored picture that some place on some page needs, once ``kinds`` go. ``None`` for all of it."""
    seen = [shot for shot in shots if shot.kind not in (LAYERS, *kinds)]
    keeps = {0} | ({1} if COVERS not in kinds else set()) | ({2} if CUT_OFF not in kinds else set())
    if not seen or any(shot.kind or keeps.issuperset(shot.cells) for shot in seen):
        return None
    across, down = max(shot.across for shot in seen), max(shot.down for shot in seen)
    stay = bytearray(across * down)
    for shot in seen:
        for row in range(down):
            for column in range(across):
                if shot.cells[row * shot.down // down * shot.across + column * shot.across // across] in keeps:
                    stay[row * across + column] = 1
    rows: list[tuple[int, int, int, int]] = []   # left, right, top, bottom
    open_: dict[tuple[int, int], int] = {}
    for row in range(down + 1):
        runs = set()
        if row < down:
            column = 0
            while column < across:
                if not stay[row * across + column]:
                    column += 1
                    continue
                end = column
                while end < across and stay[row * across + end]:
                    end += 1
                runs.add((column, end))
                column = end
        for run in [run for run in open_ if run not in runs]:
            rows.append((*run, open_.pop(run), row))
        for run in runs:
            open_.setdefault(run, row)
    quads: list[Quad] = []
    for left, right, top, bottom in rows:
        x0, x1, y0, y1 = left / across, right / across, 1 - top / down, 1 - bottom / down
        quads.append(((x0, y0), (x1, y0), (x0, y1), (x1, y1)))
    return quads
