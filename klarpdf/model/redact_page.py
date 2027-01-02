"""Applies marks to what a page draws: everything under a mark goes (M215.3).

``docs/redaction-scope.md`` says what happens to each thing under a mark, row by row, and its Redact column is built
here for the rows of the page's own content, its tags and its links. Comments and form fields under a mark are made part
of the page first (:mod:`klarpdf.model.apply_marks`).

**A page is passed through MuPDF's filter a few times** (:mod:`klarpdf.model.content_filter`). First it is got ready,
with nothing left out (:mod:`klarpdf.model.ready_page`). For a page with tags, one pass then leaves out all that a mark
touches, which shows the tags it belongs to, and is undone. The last pass leaves out what has to go. The black shapes
come after it.

**Copies.** A shared drawing or a picture that no mark touches is put back, so the page goes on using the one that other
pages use. Two pages with the same mark in the same header get one copy between them (:meth:`Applying.finish`).
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from functools import cached_property
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.content_filter import Cut
from klarpdf.model.crops import from_file
from klarpdf.model.mark_words import PutIn
from klarpdf.model.page_instructions import OURS, START, rewritten, stored_from
from klarpdf.model.page_letters import SAME_PLACE, box_outline, drawn_letters
from klarpdf.model.page_parts import Part, corners_in_order
from klarpdf.model.picture_blanks import blanked
from klarpdf.model.ready_page import ReadyPage
from klarpdf.model.redact_tags import settle_tags
from klarpdf.model.redaction_marks import Outlines, overlap
from klarpdf.model.shared_drawings import forget_undrawn, items_on_pages

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from klarpdf.model.mark_words import Look
    from klarpdf.model.page_instructions import Drawing, Paint, Picture
    from klarpdf.model.tuples import Box, Color, Point, Quad

_mupdf = fitz.mupdf
BLACK: Color = (0.0, 0.0, 0.0)
WHITE: Color = (1.0, 1.0, 1.0)
#: The kinds of annotation that go when a mark touches them: links, and those that hold a video, a sound or a 3D model.
GO_WHOLE = frozenset(("Link", "Movie", "Sound", "Screen", "RichMedia", "3D"))
#: The corners of a picture before anything moves it: a file places each one as a square of 1 by 1.
WHOLE_PICTURE: Quad = ((0.0, 1.0), (1.0, 1.0), (0.0, 0.0), (1.0, 0.0))


class Area(NamedTuple):
    """The shape of a mark on one line, on the unturned page, and how it is painted."""

    outline: Quad
    #: Its colour. One number for grey, three for red, green and blue, or four for the colours of a printer.
    fill: tuple[float, ...] = BLACK
    #: What is drawn on it: the words that another program's mark asks for.
    look: Look | None = None


class Settled(NamedTuple):
    """What the pages share and a redaction has changed."""

    #: The descriptions of pictures that "Picture, partly redacted" has taken the place of, each with its pages.
    descriptions: tuple[tuple[str, tuple[int, ...]], ...]
    #: For each stored picture that marks have cut, the pages where they did, and the other pages that still show it
    #: whole. Counted from 0.
    pictures: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...]


class Applying:
    """Applies marks to the pages of ``doc``, one page at a time. :meth:`finish` comes after the last one.

    It changes ``doc``. The old content is not on the page any more, but it can still be in the file until the file is
    written without the parts that nothing uses.
    """

    def __init__(self, doc: fitz.Document, pause: Callable[[], None] = lambda: None) -> None:
        """``pause`` is called before each pass over a page. One pass over a large page takes about a second."""
        self._doc, self._pause = doc, pause
        self._pdf = _mupdf.pdf_document_from_fz_document(doc.this)
        self._put_in = PutIn(self._pdf)
        #: The number of the first part that is added to the file from here on.
        self._first_new = int(doc.xref_length())
        #: The copy of a picture for each picture and what is blank in it.
        self._blanked: dict[tuple[int, bool, tuple[Quad, ...]], int] = {}
        #: The numbers of the pieces that a mark touches, by the page and the drawing they are in.
        self._touched: dict[tuple[int, int], set[int]] = defaultdict(set)
        #: The copy of a shared drawing that a page has instead of it.
        self._copy_of: dict[tuple[int, int], int] = {}
        #: The shared drawings that a page or a copy uses now: the name, and the drawing.
        self._uses: dict[int, list[tuple[str, int]]] = defaultdict(list)
        #: What a page may not use any more: the pictures and shared drawings that it has a copy of, and its patterns.
        self._replaced: set[int] = set()
        #: Whether words are gone that a page had in a list of names.
        self._words_gone = False
        #: The numbers of the comments, fields, links and videos that are gone.
        self.gone: set[int] = set()
        #: The pages on which a mark touches a picture, by the picture's number.
        self._cut_on: dict[int, set[int]] = defaultdict(set)

    def page(self, page: fitz.Page, areas: Sequence[Area]) -> list[Box]:
        """Apply ``areas`` to ``page``. Gives the box of each shape that crosses an area's edge and is left whole."""
        if not areas:
            return []
        self._drop_annotations(page, areas)
        _mupdf.pdf_dict_dels(self._object(page.xref), "Thumb")
        return self.cut(page, Under([area.outline for area in areas], page), areas)

    def cut(self, page: fitz.Page, under: Under, areas: Sequence[Area] = ()) -> list[Box]:
        """Take what is ``under`` the marks off ``page``, and paint ``areas``."""
        content = ReadyPage(page, under.outlines, self._pause)
        whole = content.prepare()
        copies = list(whole.every())
        uses = list(content.uses())
        if len(uses) != len(copies):
            raise RuntimeError(f"page {page.number + 1} draws {len(uses) - 1} shared drawings, and MuPDF copied "
                               f"{len(copies) - 1}")
        under.learn(content, whole)
        touched: list[set[int]] = [set() for _drawing in copies]
        if any(drawing.pieces for drawing in copies):
            less = content.try_out(Cut(whole, under.letter, under.touches, under.no_picture))
            for places, one, other in zip(touched, copies, less.every(), strict=True):
                left_in = {other.place(piece): piece.draws for piece in other.pieces}
                places.update(n for n, piece in enumerate(one.pieces) if piece.draws != left_in.get(n, 0))
        for use, drawing, places in zip(uses, copies, touched, strict=True):
            numbers = {drawing.pieces[n].number for n in places}
            self._words_gone = self._words_gone or any(drawing.words_in_list(drawing.pieces[n]) for n in places)
            self._touched[page.xref, use.xref].update(number for number in numbers if number is not None)
        pictures = _Pictures(self, whole, under, page.number)
        last = Cut(whole, under.letter, under.holds, pictures.cut)
        cut = content.passed(last)
        written = pictures.put_in(cut, last.removed)
        # From the last to the first, so that what is in a drawing is settled before the drawing.
        settled: dict[int, int] = {}
        for use, old, new, places in reversed(list(zip(uses, copies, cut.every(), touched, strict=True))):
            changes = written.get(id(new), [])
            changed = old.draws != new.draws or id(new) in written or bool(places or use.takes)
            for part, inner in zip((part for part in use.inner if not part.is_picture), new.inner, strict=True):
                number = settled[inner.drawing.xref]
                changed = changed or number != part.xref
                if part.is_mask:
                    changes.append(content.set_mask(new, part, inner, number))
                else:
                    _mupdf.pdf_dict_puts(new.names("XObject"), inner.name, self._object(number))
                    self._uses[new.xref].append((inner.name, number))
            if new is not cut:
                settled[new.xref] = new.xref if changed else use.xref
                if not changed:
                    continue
                self._copy_of[page.xref, use.xref] = new.xref
                self._replaced.add(use.xref)
            content.show(new)
            instructions = rewritten(new, [*changes, *new.uncounted(places), *new.unpainted()])
            if new is not cut:
                content.write(new, START + instructions, to_keep=True)
        left = self._left_whole(page, content, cut, instructions, under, areas)
        content.write(cut, instructions + painted(areas, under.to_file, cut.resources, self._put_in), to_keep=True)
        self._replaced |= content.patterns()
        return left

    def _object(self, xref: int) -> Any:
        return _mupdf.pdf_new_indirect(self._pdf, xref, 0)

    def _left_whole(self, page: fitz.Page, content: ReadyPage, cut: Drawing, instructions: bytes, under: Under,
                    areas: Sequence[Area]) -> list[Box]:
        """The boxes of the shapes that cross the edge of an area."""
        if not under.crossed:
            return []
        content.write(cut, instructions)
        # PyMuPDF draws the comments too, and MuPDF can still have those in memory that are off the page already.
        _mupdf.pdf_sync_open_pages(self._pdf)
        return [tuple(shape["rect"]) for shape in page.get_cdrawings()
                if any(_crosses(shape, area.outline) for area in areas)]

    def _drop_annotations(self, page: fitz.Page, areas: Sequence[Area]) -> None:
        """Take the links and the videos that a mark touches off the page."""
        for items, n in reversed(list(links_under(page, areas))):
            if number := int(_mupdf.pdf_to_num(_mupdf.pdf_array_get(items, n))):   # one in the page itself has none
                self.gone.add(number)
            _mupdf.pdf_array_delete(items, n)

    def blank(self, picture: int, areas: Sequence[Quad], *, outside: bool = False) -> int:
        """A copy of the stored picture ``picture`` that is blank in ``areas``, or ``outside`` of them. Asked again, it
        gives the same one."""
        key = picture, outside, tuple(map(_rounded, areas))
        if key not in self._blanked:
            self._blanked[key] = blanked(self._doc, picture, areas, outside=outside)
        return self._blanked[key]

    def use(self, drawing: Drawing, name: str, picture: int) -> None:
        """Have ``drawing`` draw ``picture`` where it says ``name``."""
        drawing.add_name("XObject", name, self._object(picture))

    def stored(self, drawing: Drawing, picture: Picture) -> int:
        """The number of ``picture`` in the file. One that is written in the instructions is stored first."""
        if picture.name is not None:
            return int(_mupdf.pdf_to_num(_mupdf.pdf_dict_gets(drawing.names("XObject"), picture.name)))
        return stored_from(self._doc, drawing, picture)

    def replaced(self, picture: int) -> None:
        """A page does not draw ``picture`` any more."""
        self._replaced.add(picture)

    def touched(self, picture: int, page: int) -> None:
        """A mark on page number ``page`` touches the stored ``picture``."""
        self._cut_on[picture].add(page)

    def finish(self) -> Settled:
        """Settle what the pages share: their copies, what they do not draw any more, and the tree of tags."""
        same: dict[int, int] = {}
        first: dict[tuple[str, bytes], int] = {}
        copies = sorted(set(self._copy_of.values()), reverse=True)   # what is in a drawing before the drawing
        for xref in [*copies, *(self._uses.keys() - set(copies))]:
            names = _mupdf.pdf_dict_getp(self._object(xref), "Resources/XObject")
            for name, number in self._uses[xref]:
                if number in same:
                    _mupdf.pdf_dict_puts(names, name, self._object(same[number]))
            if xref in copies:
                drawing = self._doc.xref_object(xref, compressed=True), self._doc.xref_stream_raw(xref)
                same[xref] = first.setdefault(drawing, xref)
        copies_now = {key: same[copy] for key, copy in self._copy_of.items()}
        self.gone -= items_on_pages(self._doc)   # two pages can have the same one
        descriptions = settle_tags(self._doc, self._touched, copies_now, self.gone)
        self._give_own_pieces()
        for xref in self.gone:
            self._doc.update_object(xref, "<<>>")   # when it is deleted, MuPDF writes an error to the console at a save
        _put_lists_in_place(self._doc)
        still: dict[int, set[int]] = {}
        if self._replaced or self._words_gone:
            still = forget_undrawn(self._doc, self._replaced)
        pictures = [(tuple(sorted(cut)), tuple(sorted(still.get(xref, set()) - cut)))
                    for xref, cut in self._cut_on.items()]
        return Settled(tuple(descriptions), tuple((cut, others) for cut, others in pictures if others))

    def _give_own_pieces(self) -> None:
        """Copy what is written in the new parts of the file and in its pages. In memory, a copy of a drawing shares its
        box, its list of fonts and more with the drawing. MuPDF gives the parts of a file new numbers when it saves it.
        In a shared piece it would do that twice, and the piece would then point to the wrong parts."""
        pages = (self._doc.page_xref(number) for number in range(self._doc.page_count))
        for xref in (*pages, *range(self._first_new, self._doc.xref_length())):
            _mupdf.pdf_update_object(self._pdf, xref, _mupdf.pdf_deep_copy_obj(_mupdf.pdf_load_object(self._pdf, xref)))


class Under:
    """What is under the ``outlines`` of some marks on ``page``. All of it is placed as the file places it."""

    #: :meth:`on_picture` gives the parts of a picture that go, or those that stay (M219.2).
    gives_what_stays = False

    def __init__(self, outlines: Iterable[Quad], page: fitz.Page) -> None:
        self._page = page
        #: How a place on the unturned page is turned into one in the file's own measure.
        self.to_file = from_file(page)
        self.to_file.invert()
        self.outlines = [moved(outline, self.to_file) for outline in outlines]
        self._marks = Outlines(self.outlines)
        #: Whether a shape that is not left out touches a mark.
        self.crossed = False
        self._letters: dict[tuple[int, int], list[tuple[Point, str, bool]]] = defaultdict(list)
        for char, origin, goes in self._which_go():
            at = _point(origin, self.to_file)
            self._letters[_cell(at)].append((at, char, goes))

    def learn(self, content: ReadyPage, whole: Drawing) -> None:
        """Look at the ``whole`` page, as it is written now, before the passes ask what goes."""

    def _which_go(self) -> Iterator[tuple[str, Point, bool]]:
        """Each letter on the page, where it stands, and whether it goes."""
        for char, origin, ink in drawn_letters(Part("page", self._page, every_layer=True)):
            yield char, origin, self._any(moved(ink, self.to_file))

    def _any(self, shape: Quad) -> bool:
        return self._marks.any_over(shape)

    def letter(self, chars: str, at: Point, box: Box) -> bool:
        """Is this letter under a mark? Its ink is what counts. For a letter in a tile of a pattern, which the page does
        not draw by itself, that is all of its box. A space has no ink, and there the middle of its box counts."""
        is_space = chars.isspace()
        if not is_space:
            across, down = _cell(at)
            here = [(far, char in chars, under) for x in (across - 1, across, across + 1)
                    for y in (down - 1, down, down + 1) for place, char, under in self._letters.get((x, y), ())
                    if (far := max(abs(place[0] - at[0]), abs(place[1] - at[1]))) < SAME_PLACE]
            if here := [one for one in here if one[1]] or here:   # another letter can stand on the same point
                # Text can lie twice on a page: as print, and as a hidden copy a little beside it. Two that stand on the
                # same point go together.
                nearest = min(far for far, _is_it, _under in here)
                return any(under for far, _is_it, under in here if far == nearest)
        middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        return self._any((middle,) * 4 if is_space else box_outline(box))

    def touches(self, box: Box, _paint: Paint, is_line: bool) -> bool:
        """Does a mark touch this shape?"""
        return self._any(box_outline(box)) and (not is_line or self._any(self._as_drawn(box)))

    def holds(self, box: Box, paint: Paint, is_line: bool) -> bool:
        """Does one mark cover all of this shape? For one that is still painted with letters or pictures, a touch is
        enough: they cannot be taken out one by one."""
        if paint.filled is not None or paint.drawn_with_things:
            return self.touches(box, paint, is_line)
        shape = box_outline(box)
        if not self._any(shape):
            return False
        if is_line:
            shape = self._as_drawn(box)
        if self._marks.any_around(shape):
            return True
        self.crossed = True
        return False

    def _as_drawn(self, box: Box) -> Quad:
        """The box of a line as it is drawn. MuPDF's ``box`` leaves room for the longest corner it could have."""
        for wide, drawn in self._lines:
            if all(abs(a - b) < SAME_PLACE for a, b in zip(box, wide, strict=True)):
                return box_outline(drawn)
        return box_outline(box)

    @cached_property
    def _lines(self) -> list[tuple[Box, Box]]:
        """MuPDF's box for each line that is near a mark, and the box of the line as it is drawn."""
        found = _Lines()
        Part("page", self._page, every_layer=True).draw(found, self.to_file)
        _mupdf.fz_close_device(found)
        return [(wide, drawn) for wide, drawn in found.boxes if self._any(box_outline(wide))]

    def no_picture(self, _number: int, placed: fitz.Matrix, picture: Any) -> Any:
        """``picture``, or nothing where a mark touches it."""
        return None if self._any(moved(WHOLE_PICTURE, placed)) else picture

    def on_picture(self, _number: int, placed: fitz.Matrix) -> list[Quad] | None:
        """The marks on a picture that is ``placed`` so, on the picture's own square. ``None`` when one of them covers
        all of it."""
        shape = moved(WHOLE_PICTURE, placed)
        if self._marks.any_around(shape):
            return None
        back = fitz.Matrix(placed)
        if back.invert():   # squeezed to a line, so nothing of it shows
            return []
        return [moved(outline, back) for outline in self._marks.over(shape)]


class OutOfView(Under):
    """The letters on ``page`` that a viewer does not show, because something cuts them off. Nothing else goes."""

    def __init__(self, page: fitz.Page) -> None:
        super().__init__((), page)

    def _which_go(self) -> Iterator[tuple[str, Point, bool]]:
        part = Part("page", self._page)
        in_view = {(char, at) for char, at, _ink in drawn_letters(part, in_view=True)}
        for char, at, _ink in drawn_letters(part):
            self.any_letter = self.any_letter or (char, at) not in in_view
            yield char, at, (char, at) not in in_view

    #: Whether there is any.
    any_letter = False


class _Lines(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes two boxes for each line that a page draws: MuPDF's own, and the line as it runs with half its width on
    each side."""

    def __init__(self) -> None:
        super().__init__()
        self.boxes: list[tuple[Box, Box]] = []
        self.use_virtual_stroke_path()

    def stroke_path(self, _ctx: Any, path: Any, stroke: Any, ctm: Any, *_paint: Any) -> None:
        wide = _mupdf.ll_fz_bound_path(path, stroke, ctm)
        runs = _mupdf.ll_fz_bound_path(path, None, ctm)
        half = stroke.linewidth / 2 * abs(ctm.a * ctm.d - ctm.b * ctm.c) ** 0.5
        self.boxes.append(((wide.x0, wide.y0, wide.x1, wide.y1),
                           (runs.x0 - half, runs.y0 - half, runs.x1 + half, runs.y1 + half)))


class _Pictures:
    """The pictures on a page that a mark touches, and the copies to draw instead."""

    def __init__(self, applying: Applying, whole: Drawing, under: Under, page: int) -> None:
        self._applying = applying
        self._under = under
        self._page = page
        self._whole = list(whole.pictures())
        #: The copy for each picture that has one, by the number of the picture on the page.
        self._copies: dict[int, int] = {}

    def cut(self, number: int, placed: fitz.Matrix, picture: Any) -> Any:
        """What MuPDF is to draw for ``picture``: the same, or nothing. :meth:`put_in` puts the copy in later. MuPDF
        gives each picture a name of its own, so the same one can be on the page twice, with a mark on only one."""
        areas = self._under.on_picture(number, placed)
        if areas == []:
            return picture
        drawing, stored = self._whole[number]
        if stored.name is not None:
            self._applying.touched(self._applying.stored(drawing, stored), self._page)
        stays = self._under.gives_what_stays
        if areas is None or stored.of_things and not stays:
            # What shows in a stencil is in a pattern, and stays in the file whole.
            return None
        xref = self._applying.stored(drawing, stored)
        self._applying.replaced(xref)
        self._copies[number] = self._applying.blank(xref, areas, outside=stays)
        return picture

    def put_in(self, cut: Drawing, removed: set[int]) -> dict[int, list[tuple[int, int, bytes]]]:
        """Put the copies in place of the pictures that they were made from. ``removed`` are the numbers of the
        pictures that are gone. Gives the drawings that changed, and what to write differently in each."""
        written: dict[int, list[tuple[int, int, bytes]]] = {}
        for drawing, picture in (self._whole[number] for number in removed):
            if picture.name is not None:
                self._applying.replaced(self._applying.stored(drawing, picture))
        left = [n for n in range(len(self._whole)) if n not in removed]
        for number, (drawing, picture) in zip(left, cut.pictures(), strict=True):
            copy = self._copies.get(number)
            if copy is None:
                continue
            changes = written.setdefault(id(drawing), [])
            name = picture.name
            if name is None:
                name = f"{OURS}{number}"
                changes.append((picture.start, picture.end, f"/{name} Do".encode()))
            self._applying.use(drawing, name, copy)
        return written


# ---- shapes and places -----------------------------------------------------------------------------

_CELL = 1.0


def _cell(at: Point) -> tuple[int, int]:
    return round(at[0] / _CELL), round(at[1] / _CELL)


def _point(at: Point, move: fitz.Matrix) -> Point:
    return at[0] * move.a + at[1] * move.c + move.e, at[0] * move.b + at[1] * move.d + move.f


def moved(shape: Quad, move: fitz.Matrix) -> Quad:
    ul, ur, ll, lr = (_point(corner, move) for corner in shape)
    return ul, ur, ll, lr


def _rounded(shape: Quad) -> Quad:
    ul, ur, ll, lr = ((round(x, 6), round(y, 6)) for x, y in shape)
    return ul, ur, ll, lr


def _put_lists_in_place(doc: fitz.Document) -> None:
    """Each compressed part of a file says how it was compressed. When it does so with a list in a part of its own,
    MuPDF writes something else there at the save. Nothing points to the list then, and it is still in the file. So the
    list is written where it is used."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    keys = [_mupdf.pdf_new_name(key) for key in ("Filter", "DecodeParms")]
    for number in range(1, doc.xref_length()):
        if not _mupdf.pdf_obj_num_is_stream(pdf, number):
            continue
        part = _mupdf.pdf_load_object(pdf, number)
        for key in keys:
            says = _mupdf.pdf_dict_get(part, key)
            if _mupdf.pdf_is_indirect(says) and _mupdf.pdf_is_array(says):
                _mupdf.pdf_dict_put(part, key, _mupdf.pdf_copy_array(says))


def links_under(page: fitz.Page, areas: Sequence[Area]) -> Iterator[tuple[Any, int]]:
    """The links and the videos on ``page`` that a mark touches: the page's list, and the place in it."""
    annotations = _mupdf.pdf_dict_gets(_mupdf.pdf_page_from_fz_page(page.this).obj(), "Annots")
    to_page = from_file(page)
    marks = Outlines(area.outline for area in areas)
    for n in range(_mupdf.pdf_array_len(annotations)):
        one = _mupdf.pdf_array_get(annotations, n)
        if _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(one, "Subtype")) in GO_WHOLE and any(
                marks.any_over(moved(place, to_page)) for place in _places(one)):
            yield annotations, n


def _places(annotation: Any) -> Iterator[Quad]:
    """Where a link or a video is, in the file's own measure: on each line, when the file says so."""
    numbers = _mupdf.pdf_dict_gets(annotation, "QuadPoints")
    corners = [_mupdf.pdf_to_real(_mupdf.pdf_array_get(numbers, n)) for n in range(_mupdf.pdf_array_len(numbers))]
    for n in range(0, len(corners) - 7, 8):
        yield corners_in_order(*((corners[m], corners[m + 1]) for m in range(n, n + 8, 2)))
    if len(corners) < 8:
        rect = _mupdf.pdf_dict_get_rect(annotation, _mupdf.pdf_new_name("Rect"))
        yield box_outline((rect.x0, rect.y0, rect.x1, rect.y1))


def _crosses(shape: dict[str, Any], outline: Quad) -> bool:
    """Does a line of ``shape``, one of PyMuPDF's drawings, run under ``outline``? A background that lies behind all of
    it has none there."""
    half = (shape.get("width") or 0) / 2 if "s" in shape["type"] else 0.0
    x0, x1 = min(x for x, _y in outline) - half, max(x for x, _y in outline) + half
    y0, y1 = min(y for _x, y in outline) - half, max(y for _x, y in outline) + half
    left, top, right, bottom = shape["rect"]
    if left > x1 or right < x0 or top > y1 or bottom < y0:
        return False
    one_colour = shape["type"] == "fs" and shape["fill"] == shape["color"]
    # A map can have a million lines, so the ones that are nowhere near are passed over first.
    return any(overlap(_thick(a, b, thick), outline) for a, b, thick in _lines(shape, half, one_colour=one_colour)
               if not (a[0] > x1 < b[0] or a[0] < x0 > b[0] or a[1] > y1 < b[1] or a[1] < y0 > b[1]))


def _thick(a: Point, b: Point, half: float) -> Quad:
    """The line from ``a`` to ``b``, ``half`` as wide on each side."""
    across, down = b[0] - a[0], b[1] - a[1]
    length = (across * across + down * down) ** 0.5
    x, y = (-down / length * half, across / length * half) if length else (half, half)
    return (a[0] - x, a[1] - y), (b[0] - x, b[1] - y), (a[0] + x, a[1] + y), (b[0] + x, b[1] + y)


def _lines(shape: dict[str, Any], half: float, *, one_colour: bool) -> Iterator[tuple[Point, Point, float]]:
    """The lines that ``shape`` is made of, and half the width of each. A curve is cut into short ones, and a filled
    shape is closed. The border of a box of ``one_colour`` cannot be seen, so its lines are those around the border."""
    closed = "f" in shape["type"] or shape.get("closePath")
    start: Point | None = None
    last: Point | None = None
    for kind, *points in shape["items"]:
        if kind == "re":
            x0, y0, x1, y1 = points[0]
            if one_colour:
                x0, y0, x1, y1 = x0 - half, y0 - half, x1 + half, y1 + half
            corners: list[Point] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            yield from ((a, b, 0.0 if one_colour else half) for a, b in _around(corners))
            continue
        if kind == "qu":
            ul, ur, ll, lr = points[0]
            yield from ((a, b, half) for a, b in _around([ul, ur, lr, ll]))
            continue
        path = _curve(points) if kind == "c" else points
        if path[0] != last:
            if closed and start is not None and last is not None:
                yield last, start, half
            start = path[0]
        yield from ((a, b, half) for a, b in itertools.pairwise(path))
        last = path[-1]
    if closed and start is not None and last is not None:
        yield last, start, half


def _around(corners: list[Point]) -> Iterator[tuple[Point, Point]]:
    """The sides of a shape with these ``corners``."""
    return zip(corners, (*corners[1:], corners[0]), strict=True)


def _curve(points: Sequence[Point]) -> list[Point]:
    """A curve as sixteen lines."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
    path = []
    for n in range(17):
        t = n / 16
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        path.append((a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3))
    return path


# ---- instructions ----------------------------------------------------------------------------------

#: What sets a colour to fill with, by how many numbers the colour has.
_COLOURS = {1: "g", 3: "rg", 4: "k"}


def painted(areas: Sequence[Area], to_file: fitz.Matrix, resources: Any, put_in: PutIn) -> bytes:
    """The instructions that paint the marks. They are no part of what the page says, so no tag has them. The drawings
    that they use get a name in ``resources``."""
    if not areas:
        return b""
    parts = []
    for n, (outline, fill, look) in enumerate(areas):
        ul, ur, ll, lr = moved(outline, to_file)
        path = " ".join(f"{x:.4f} {y:.4f} {how}" for (x, y), how in zip((ul, ur, lr, ll), "mlll", strict=True)) + " h"
        parts.append(f"{' '.join(f'{one:.4f}' for one in fill)} {_COLOURS[len(fill)]} {path} f")
        if look is not None:
            put_in.name(resources, f"{OURS}Look{n}", look)
            placed = " ".join(f"{one:.6f}" for one in look.placed)
            parts.append(f"q {path} W n {placed} cm /{OURS}Look{n} Do Q")
    return f"\n/Artifact BMC q {' '.join(parts)} Q EMC".encode()
