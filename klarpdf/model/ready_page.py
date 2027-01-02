"""Gets a page ready for MuPDF's filter, so that the filter finds everything where it is on the page (M215.3).

The filter (:mod:`klarpdf.model.content_filter`) takes letters, shapes and pictures out of a page. By itself it goes
wrong in these places, and :meth:`ReadyPage.prepare` makes up for each:

* **A shared drawing** gets none of the settings that hold where the page draws it, such as the font and the space
  between letters. The letters would be looked for in the wrong place, or be lost. So the copy says them itself.
* **A graphics state** can set the width of lines or the font too. The filter leaves out what the instructions say after
  it, when that is what a page starts with. So the instructions say it all, and the graphics states say none of it.
* **A shape that is painted and clips too** is not asked for as other shapes are. So it is written as two.
* **A soft mask** is looked for in the corner of the page, and is changed for every page that uses it. So it is taken
  out, and its drawing is drawn at the start instead, at its real place. :meth:`ReadyPage.set_mask` puts it back.
* **A pattern, and a font whose letters are drawings,** are changed in the same way. The filter gets empty ones.
* **A shape filled with a pattern of pictures or letters** is one thing to the filter. Where a mark touches it, the
  tiles of the pattern are drawn one by one, so that the mark cuts only them.
* **The pieces** that a page is divided into: the filter leaves out some with nothing left in them, and those with
  replacement text of their own as soon as one letter goes. So the pieces are counted, and those words get other names.
* **Letters that are a clipping shape:** when they all go, so does what shows in them. The filter leaves that out and
  does not say so, and nothing after it could be told apart. So there are signs around them, and :class:`Cut` does it.
* **What is drawn in an empty clipping shape** is left out by the first pass, so the page has fewer drawings after it
  than in the file. Each drawing has its number written in it for a while.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.content_filter import Cut, FilteredPage
from klarpdf.model.page_instructions import OF_THINGS, OURS, START, joined, matrix_of, rewritten
from klarpdf.model.page_letters import box_outline
from klarpdf.model.redaction_marks import TOUCHING, overlap
from klarpdf.model.shared_drawings import Use, entries, paints_things, used_by

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator, Sequence

    from klarpdf.model.page_instructions import Drawing, Filled, Inner, Move, Paint
    from klarpdf.model.tuples import Box, Quad

_mupdf = fitz.mupdf
#: What a drawing says while the page gets ready: its number in the file. A copy of it says the same.
_NUMBER = OURS + "Number"
#: What a graphics state can say that the instructions say too, after a pass.
_SAID = ("LW", "LC", "LJ", "ML", "Font")


class ReadyPage(FilteredPage):
    """A page on its way through the filter. ``marks`` are the outlines of the marks on it, as the file places them."""

    def __init__(self, page: fitz.Page, marks: Sequence[Quad], pause: Callable[[], None]) -> None:
        super().__init__(page, pause)
        self._marks = marks
        self._in_file = Use(self.object)
        #: For each soft mask that is drawn as a shared drawing now, the name of the graphics state that is to set it.
        self._states: dict[Use, str] = {}
        #: The soft masks in the file, with what they draw.
        self._masks: list[tuple[Any, Any, bytes]] = []
        #: For each empty pattern and font, the one in the file that it stands for.
        self._stand_ins: dict[int, Any] = {}
        #: The empty font for each font in the file whose letters are drawings.
        self._empty_fonts: dict[int, Any] = {}

    def uses(self) -> list[Use]:
        """What each drawing is in the file, for each that :meth:`prepare` leaves. The first is the page."""
        return list(self._in_file.every())

    def masks_in(self, whole: Drawing) -> Iterator[Drawing]:
        """The drawings of the soft masks in ``whole``, which :meth:`prepare` gave."""
        for use, drawing in zip(self.uses(), whole.every(), strict=True):
            for part, inner in zip((one for one in use.inner if not one.is_picture), drawing.inner, strict=True):
                if part.is_mask:
                    yield inner.drawing

    def prepare(self) -> Drawing:
        """Pass the page through the filter once and leave out nothing, and see to what the filter does not do."""
        self._in_file = used_by(self.object)
        if any(not use.is_picture for use in self._in_file.inner):
            self._in_file = used_by(self.object, settings=True)
        done: set[Use] = set()
        waiting = [self._in_file]
        hidden: list[Use] = []
        while waiting:
            hidden += self._hide(waiting)
            whole = self._made_up(self._pass_by(), waiting, done)
            waiting = self._tiled(whole)   # what is in a tile gets ready in its turn
        for use in hidden:
            self._show(use.resources)
            _mupdf.pdf_dict_dels(use.object, _NUMBER)
        changed = [drawing for drawing in whole.every() if drawing.pieces or drawing.clip_texts]
        for drawing in changed:
            self.write(drawing, rewritten(drawing, [*drawing.counted(), *drawing.signed()]))
        return self.read() if changed else whole

    # ---- soft masks, and the settings of shared drawings

    def _made_up(self, whole: Drawing, waiting: list[Use], done: set[Use]) -> Drawing:
        """The page with the settings and the soft masks of the drawings ``waiting`` put right, and of all in them."""
        while waiting:   # a drawing comes before what is in it
            copies = dict(_matched(self._in_file, whole, done))
            changed = [self._make_up_for(use, copies[use]) for use in waiting]
            done.update(waiting)
            waiting = [inner for use in waiting for inner in use.inner]
            if any(changed):
                whole = self._pass_by()
        return whole

    def _pass_by(self) -> Drawing:
        """A pass that leaves out nothing. It leaves the soft masks in the file as they are too."""
        whole = self.passed()
        is_new = False
        for drawing in whole.every():
            for name, state in list(entries(drawing.names("ExtGState"))):
                if any(key in _SAID for key, _value in entries(state)):
                    less = _mupdf.pdf_copy_dict(state)
                    for key in _SAID:
                        _mupdf.pdf_dict_dels(less, key)
                    drawing.add_name("ExtGState", name, less)
            changes = list(drawing.in_two)
            for n, (span, font) in enumerate(drawing.state_fonts):
                drawing.add_name("Font", f"{OURS}state{n}", font)
                changes.append((*span, f"/{OURS}state{n}".encode()))
            if changes:
                self.write(drawing, rewritten(drawing, changes))
                is_new = True
        for mask, resources, instructions in self._masks:
            _mupdf.pdf_dict_puts(mask, "Resources", resources)
            self._doc.update_stream(int(_mupdf.pdf_to_num(mask)), instructions)
        return self.read() if is_new else whole

    def _make_up_for(self, use: Use, copy: Drawing) -> bool:
        """Put right the drawings and soft masks that ``use`` has in it. ``copy`` is what the page draws for it. Says
        whether there was anything to do."""
        masks = _still_there([one for one in use.inner if one.is_mask], [mask.drawing for mask in copy.masks])
        use.inner = [*masks, *(one for one in use.inner if not one.is_mask)]
        with_settings = False
        for one, inner in zip(use.inner[len(masks):], copy.inner, strict=True):
            if one.takes:
                resources, instructions = self._made_whole(one)
                _mupdf.pdf_dict_puts(inner.drawing.holder, "Resources", resources)
                self.write(inner.drawing, instructions)
                with_settings = True
        if masks:
            self._draw_masks(copy, masks)
        return with_settings or bool(masks)

    def _made_whole(self, use: Use) -> tuple[Any, bytes]:
        """The lists of names and the instructions of a drawing in the file, with the settings that it takes over."""
        resources = _mupdf.pdf_copy_dict(use.resources)
        said = []
        for operator, (value, *more) in use.takes.items():
            if operator == "Tf":
                fonts = _mupdf.pdf_dict_gets(resources, "Font")
                fonts = _mupdf.pdf_copy_dict(fonts) if _mupdf.pdf_is_dict(fonts) else _mupdf.pdf_new_dict(self._pdf, 1)
                _mupdf.pdf_dict_puts(fonts, OURS + "font", self._empty_font(value) or value)
                _mupdf.pdf_dict_puts(resources, "Font", fonts)
                said.append(f"/{OURS}font {more[0]:.6f} Tf")
            else:
                said.append(f"{value:.6f} {operator}" if isinstance(value, float) else f"{value} {operator}")
        return resources, " ".join(said).encode() + b"\n" + self._doc.xref_stream(use.xref)

    def _draw_masks(self, drawing: Drawing, masks: list[Use]) -> None:
        """Have ``drawing`` set none of its soft ``masks``, and draw their drawings at its start, each at its place."""
        states = drawing.names("ExtGState")
        changes = []
        starts = b""
        for use, at in zip(masks, drawing.masks, strict=True):
            resources, instructions = self._made_whole(use)
            name = self._name_for(drawing, self._new_drawing(instructions, use.object, resources))
            state = _mupdf.pdf_copy_dict(use.named)
            _mupdf.pdf_dict_dels(state, "SMask")
            self._states[use] = name
            _mupdf.pdf_dict_puts(states, name, state)
            starts += b"q %s cm /%s Do Q\n" % (_numbers(at.moved), name.encode())
            changes.append((*at.span, b"/" + name.encode()))
        self.write(drawing, rewritten(drawing, [(0, 0, starts), *changes]))

    def set_mask(self, drawing: Drawing, use: Use, drawn: Inner, number: int) -> tuple[int, int, bytes]:
        """Have ``drawing`` set the soft mask ``use`` again, with the drawing ``number``. Gives what to write instead of
        the instruction that has ``drawn`` it."""
        state = use.named
        if number != use.xref:
            mask = _mupdf.pdf_copy_dict(_mupdf.pdf_dict_gets(state, "SMask"))
            _mupdf.pdf_dict_puts(mask, "G", _mupdf.pdf_new_indirect(self._pdf, number, 0))
            state = _mupdf.pdf_copy_dict(state)
            _mupdf.pdf_dict_puts(state, "SMask", mask)
        _mupdf.pdf_dict_puts(drawing.names("ExtGState"), self._states[use], state)
        _mupdf.pdf_dict_dels(drawing.names("XObject"), drawn.name)
        return (*drawn.span, b"")

    def _new_drawing(self, instructions: bytes, like: Any = None, resources: Any = None) -> int:
        """A new drawing. The file says the same about it as about the drawing ``like``, but for its ``resources``."""
        xref = int(self._doc.get_new_xref())
        self._doc.update_object(xref, "<<>>")
        self._doc.update_stream(xref, instructions, compress=False)
        made = _mupdf.pdf_new_indirect(self._pdf, xref, 0)
        for name, value in entries(like) if like else ():
            if name not in ("Length", "Filter", "DecodeParms", "Resources"):
                _mupdf.pdf_dict_puts(made, name, value)
        if resources is not None:
            _mupdf.pdf_dict_puts(made, "Resources", resources)
        return xref

    def _name_for(self, drawing: Drawing, xref: int) -> str:
        """A name by which ``drawing`` can draw the drawing ``xref``."""
        drawing.add_name("XObject", f"{OURS}{xref}", _mupdf.pdf_new_indirect(self._pdf, xref, 0))
        return f"{OURS}{xref}"

    # ---- patterns, and fonts whose letters are drawings

    def _hide(self, uses: list[Use]) -> list[Use]:
        """Put empty patterns and fonts in the lists of names of ``uses``, and note their soft masks. Gives them, and
        all that is in them."""
        every = [one for use in uses for one in use.every()]
        for use in every:
            use.inner = [inner for inner in use.inner if not inner.is_picture]
        every = [use for use in every if not use.is_picture]
        self._masks += [(use.object, _mupdf.pdf_dict_gets(use.object, "Resources"), self._doc.xref_stream(use.xref))
                        for use in every if use.is_mask]
        for use in every:
            _mupdf.pdf_dict_puts(use.object, _NUMBER, _mupdf.pdf_new_int(use.xref))
        for use in every:
            for name, pattern in list(entries(_mupdf.pdf_dict_gets(use.resources, "Pattern"))):
                if _mupdf.pdf_is_stream(pattern) and int(_mupdf.pdf_to_num(pattern)) not in self._stand_ins:
                    empty = self._stand_in(pattern, self._new_drawing(b" ", pattern))
                    if paints_things(pattern):
                        _mupdf.pdf_dict_puts(empty, OF_THINGS, _mupdf.PDF_TRUE)
                    _mupdf.pdf_dict_puts(_mupdf.pdf_dict_gets(use.resources, "Pattern"), name, empty)
            for name, font in list(entries(_mupdf.pdf_dict_gets(use.resources, "Font"))):
                if empty := self._empty_font(font):
                    _mupdf.pdf_dict_puts(_mupdf.pdf_dict_gets(use.resources, "Font"), name, empty)
        return every

    def _empty_font(self, font: Any) -> Any:
        """The empty font to use for ``font`` during the passes, or ``None`` when its letters are not drawings."""
        letters, number = _mupdf.pdf_dict_gets(font, "CharProcs"), int(_mupdf.pdf_to_num(font))
        if not _mupdf.pdf_is_dict(letters) or number in self._stand_ins:
            return None
        if number not in self._empty_fonts:
            empty = self._stand_in(font, int(self._doc.get_new_xref()))
            _mupdf.pdf_update_object(self._pdf, _mupdf.pdf_to_num(empty), _mupdf.pdf_copy_dict(font))
            nothing = _mupdf.pdf_new_indirect(self._pdf, self._new_drawing(b"0 0 d0"), 0)
            drawings = _mupdf.pdf_new_dict(self._pdf, 1)
            for letter, _drawing in entries(letters):
                _mupdf.pdf_dict_puts(drawings, letter, nothing)
            _mupdf.pdf_dict_puts(empty, "CharProcs", drawings)
            if not number:   # one written in the list itself, which has no number to know it by
                return empty
            self._empty_fonts[number] = empty
        return self._empty_fonts[number]

    def _stand_in(self, original: Any, xref: int) -> Any:
        self._stand_ins[xref] = original
        return _mupdf.pdf_new_indirect(self._pdf, xref, 0)

    def _show(self, resources: Any) -> None:
        """Put the patterns and the fonts in the file into the lists of names ``resources`` again."""
        for key in ("Pattern", "Font"):
            names = _mupdf.pdf_dict_gets(resources, key)
            for name, what in list(entries(names)):
                if (xref := int(_mupdf.pdf_to_num(what))) in self._stand_ins:
                    _mupdf.pdf_dict_puts(names, name, self._stand_ins[xref])

    def patterns(self) -> set[int]:
        """The numbers of the patterns that the page, and what is on it, can use."""
        return {int(_mupdf.pdf_to_num(what)) for what in self._stand_ins.values() if _mupdf.pdf_is_stream(what)}

    def show(self, drawing: Drawing) -> None:
        """Have ``drawing`` use the patterns and the fonts in the file again."""
        self._show(drawing.resources)
        _mupdf.pdf_dict_dels(drawing.holder, _NUMBER)

    # ---- shapes filled with a pattern of pictures or letters

    def _tiled(self, whole: Drawing) -> list[Use]:
        """Draw the tiles that a mark touches one by one, in each shape that is filled with things. Gives the tiles."""
        if not any(paint.filled for paint in whole.paints):
            return []
        boxes: dict[tuple[int, int], tuple[Filled, Box]] = {}

        def note(box: Box, paint: Paint, _is_line: bool) -> bool:
            if paint.filled is not None:
                key = paint.filled.drawing.xref, paint.filled.span[0]
                _filled, (x0, y0, x1, y1) = boxes.get(key, (paint.filled, box))
                boxes[key] = paint.filled, (min(x0, box[0]), min(y0, box[1]), max(x1, box[2]), max(y1, box[3]))
            return False

        self.try_out(Cut(whole, lambda *_letter: False, note, lambda _number, _placed, picture: picture))
        copies = {drawing.xref: use for use, drawing in zip(self.uses(), whole.every(), strict=True)}
        changes: dict[int, tuple[Drawing, list[tuple[int, int, bytes]]]] = {}
        tiles: list[Use] = []
        for (xref, _at), (filled, box) in sorted(boxes.items(), reverse=True, key=lambda item: item[0]):
            if _mupdf.pdf_to_int(_mupdf.pdf_dict_gets(filled.pattern.object, "PaintType")) != 1:
                continue
            made = self._tiles(filled, box)
            if made is not None:
                instructions, new = made
                changes.setdefault(xref, (filled.drawing, []))[1].append((filled.span[0], filled.span[2], instructions))
                parent = copies[xref].inner
                after = filled.after
                parent[after:after] = new
                tiles += new
        for drawing, instead in changes.values():
            self.write(drawing, rewritten(drawing, instead))
        return tiles

    def _tiles(self, filled: Filled, box: Box) -> tuple[bytes, list[Use]] | None:
        """How to draw the shape ``filled``, which has this ``box``, and the tiles that are drawn one by one. ``None``
        when no mark touches it, or it cannot be done."""
        pattern = self._stand_ins[int(_mupdf.pdf_to_num(filled.pattern.object))]
        to_here = fitz.Matrix(filled.moved)
        tiling = _Tiling(pattern, filled.pattern.start)
        if not tiling.regular or to_here.invert():
            return None
        marks = [mark for mark in self._marks if overlap(mark, box_outline(box))]
        under = [(tile, mark) for tile in tiling.in_box(box) for mark in marks if overlap(mark, tiling.place(tile))]
        if not under:
            return None
        touched = list(dict.fromkeys(tile for tile, _mark in under))
        start, at, end = filled.span
        code = filled.drawing.instructions
        shape, how = code[start:at].rstrip(), code[at:end]
        rule = b"*" if how.endswith(b"*") else b""
        parts = [b"q"]
        # The rest of the shape keeps the pattern only if it shows what the marks cover in these tiles. If it does not,
        # that would be in the file still, and shown nowhere.
        taken = set(touched)
        rest = [tile for tile in tiling.in_box(box) if tile not in taken]
        if all(any(tiling.shows(other, tile, mark, box) for other in rest) for tile, mark in under):
            x0, y0, x1, y1 = box
            around = _path(box_outline((x0 - 1, y0 - 1, x1 + 1, y1 + 1)), to_here)
            parts += [b"q", *(around + _path(tiling.place(tile), to_here) + b"W* n" for tile in touched),
                      b"/Pattern cs /%s scn" % self._second_name(filled, pattern).encode(), shape, b"f" + rule, b"Q"]
        tile_xref = self._new_drawing(START + self._doc.xref_stream(int(_mupdf.pdf_to_num(pattern))))
        drawn = _mupdf.pdf_new_indirect(self._pdf, tile_xref, 0)
        _mupdf.pdf_dict_puts(drawn, "Subtype", _mupdf.pdf_new_name("Form"))
        for key in ("BBox", "Resources"):
            _mupdf.pdf_dict_puts(drawn, key, _mupdf.pdf_dict_gets(pattern, key))
        name = self._name_for(filled.drawing, tile_xref).encode()
        # A pattern starts with none of the settings around it, and a shared drawing with all of them.
        parts += [shape, b"W" + rule, b"n 0 g 0 G [] 0 d"]
        for tile in touched:
            parts.append(b"q %s cm /%s Do Q" % (_numbers(tuple(tiling.move(tile) * to_here)), name))
        parts.append(b"Q")
        if how[:1] in b"Bb":
            parts += [shape, b"S" if how[:1] == b"B" else b"s"]
        return b" ".join(parts), [used_by(drawn, settings=True) for _tile in touched]

    def _second_name(self, filled: Filled, pattern: Any) -> str:
        """A name for ``pattern`` that does not say it draws things, for a shape whose tiles are seen to."""
        empty = self._stand_in(pattern, self._new_drawing(b" ", pattern))
        name = f"{OURS}{int(_mupdf.pdf_to_num(empty))}"
        filled.drawing.add_name("Pattern", name, empty)
        return name


class _Tiling:
    """Where the tiles of a ``pattern`` are on the page. ``start`` is where the drawing that uses it starts."""

    def __init__(self, pattern: Any, start: Move) -> None:
        self._to_page = fitz.Matrix(joined(matrix_of(pattern), start))
        self._from_page = fitz.Matrix(self._to_page)
        box = _mupdf.pdf_dict_get_rect(pattern, _mupdf.pdf_new_name("BBox"))
        self._cell: Box = (box.x0, box.y0, box.x1, box.y1)
        self._across, self._down = (abs(_mupdf.pdf_to_real(_mupdf.pdf_dict_gets(pattern, key)))
                                    for key in ("XStep", "YStep"))
        #: Whether its tiles have places at all.
        self.regular = bool(self._across and self._down) and not self._from_page.invert()

    def in_box(self, box: Box) -> Iterator[tuple[int, int]]:
        """The tiles that can show in ``box``, by their column and row."""
        x0, y0, x1, y1 = fitz.Rect(box) * self._from_page
        left, bottom, right, top = self._cell
        for row in range(math.ceil((y0 - top) / self._down), math.floor((y1 - bottom) / self._down) + 1):
            for column in range(math.ceil((x0 - right) / self._across), math.floor((x1 - left) / self._across) + 1):
                if overlap(self.place((column, row)), box_outline(box)):
                    yield column, row

    def move(self, tile: tuple[int, int]) -> fitz.Matrix:
        """How ``tile`` is moved and scaled on the page."""
        return fitz.Matrix(1, 0, 0, 1, tile[0] * self._across, tile[1] * self._down) * self._to_page

    def place(self, tile: tuple[int, int]) -> Quad:
        """The outline of ``tile`` on the page."""
        move = self.move(tile)
        ul, ur, ll, lr = (fitz.Point(corner) * move for corner in box_outline(self._cell))
        return (ul.x, ul.y), (ur.x, ur.y), (ll.x, ll.y), (lr.x, lr.y)

    def shows(self, other: tuple[int, int], tile: tuple[int, int], mark: Quad, box: Box) -> bool:
        """Does the tile ``other`` show in ``box`` all that ``mark`` covers there in ``tile``?"""
        covered = _around(mark) & _around(self.place(tile)) & fitz.Rect(box)
        a, b = self.move(tile), self.move(other)
        x0, y0, x1, y1 = covered + (b.e - a.e, b.f - a.f, b.e - a.e, b.f - a.f)
        return bool(x0 >= box[0] - TOUCHING and y0 >= box[1] - TOUCHING and x1 <= box[2] + TOUCHING
                    and y1 <= box[3] + TOUCHING)


def _around(outline: Quad) -> fitz.Rect:
    """The box around ``outline``."""
    return fitz.Rect(min(x for x, _y in outline), min(y for _x, y in outline), max(x for x, _y in outline),
                     max(y for _x, y in outline))


def _path(outline: Quad, move: fitz.Matrix) -> bytes:
    """The instructions for ``outline``, after ``move``."""
    ul, ur, ll, lr = (fitz.Point(corner) * move for corner in outline)
    return b"%s m %s l %s l %s l h " % tuple(_numbers(tuple(corner)) for corner in (ul, ur, lr, ll))


def _numbers(values: Sequence[float]) -> bytes:
    return " ".join(f"{value:.6f}" for value in values).encode()


def _matched(use: Use, drawing: Drawing, done: set[Use]) -> Iterator[tuple[Use, Drawing]]:
    """What the page draws for ``use``, and for each drawing in it. The soft masks are drawn only in those ``done``. A
    drawing that the page does not draw any more is taken out of ``use``."""
    yield use, drawing
    waiting = [one for one in use.inner if one.is_mask and use not in done]
    inner = _still_there([one for one in use.inner if one not in waiting],
                         [drawn.drawing.holder for drawn in drawing.inner])
    use.inner = [*waiting, *inner]
    for one, drawn in zip(inner, drawing.inner, strict=True):
        yield from _matched(one, drawn.drawing, done)


def _still_there(uses: list[Use], drawn: list[Any]) -> list[Use]:
    """The one of ``uses`` that each of the drawings ``drawn`` was made from, in turn."""
    found, left = [], iter(uses)
    for drawing in drawn:
        number = _mupdf.pdf_to_int(_mupdf.pdf_dict_gets(drawing, _NUMBER))
        use = next((use for use in left if use.xref == number), None)
        if use is None:
            raise RuntimeError(f"MuPDF drew the drawing {number} where the file does not")
        found.append(use)
    return found
