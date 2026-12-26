"""A page in the parts a search tells apart: the page itself, each mark on it, and each form field (M213.3).

A match in a text box, a stamp or a form field says so, and one in a comment does too (``docs/redaction-scope.md``,
rows ``comments``, ``text-boxes-and-stamps`` and ``field-filled``). MuPDF draws a page in this order: what is in
the page itself, its marks, its form fields. It can also draw each alone. So which of them a letter is in is read
from the file. It is not worked out from where the letter lies: a text box can lie over a line of the page.

**Marks not saved yet.** The app holds those apart from the file, and draws them itself. It gives
:class:`PageParts` the parts the window shows, so a search reads what the reader sees (``viewer/edited_page.py``).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.mark_ids import page_mark_ids
from klarpdf.model.pymupdf_constants import (
    PDF_ANNOT_CARET,
    PDF_ANNOT_CIRCLE,
    PDF_ANNOT_FILE_ATTACHMENT,
    PDF_ANNOT_FREE_TEXT,
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_INK,
    PDF_ANNOT_IS_HIDDEN,
    PDF_ANNOT_IS_NO_VIEW,
    PDF_ANNOT_LINE,
    PDF_ANNOT_POLY_LINE,
    PDF_ANNOT_POLYGON,
    PDF_ANNOT_REDACT,
    PDF_ANNOT_SOUND,
    PDF_ANNOT_SQUARE,
    PDF_ANNOT_SQUIGGLY,
    PDF_ANNOT_STAMP,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_TEXT,
    PDF_ANNOT_UNDERLINE,
)

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator, Sequence

    from klarpdf.model.tuples import Box, Point, Quad

_mupdf = fitz.mupdf

#: What a part is: the page itself, a text box, a stamp, any other mark, or a form field.
PartKind = Literal["page", "text box", "stamp", "mark", "field"]
_KINDS: dict[int, PartKind] = {PDF_ANNOT_FREE_TEXT: "text box", PDF_ANNOT_STAMP: "stamp"}
#: The marks whose text is a comment. A text box's is a plain copy of what it shows, which can differ (scope table,
#: ``text-boxes-and-stamps``). A file attached to the page, a video and a sound have a description, which Find
#: leaves alone.
_COMMENTED = frozenset({
    PDF_ANNOT_TEXT, PDF_ANNOT_LINE, PDF_ANNOT_SQUARE, PDF_ANNOT_CIRCLE, PDF_ANNOT_POLYGON, PDF_ANNOT_POLY_LINE,
    PDF_ANNOT_HIGHLIGHT, PDF_ANNOT_UNDERLINE, PDF_ANNOT_SQUIGGLY, PDF_ANNOT_STRIKE_OUT, PDF_ANNOT_STAMP,
    PDF_ANNOT_CARET, PDF_ANNOT_INK, PDF_ANNOT_REDACT,
})
#: The marks that have an author. Under the same key, a form field keeps its name, and a video its title
#: (ISO 32000-1, 12.5.6.2).
_AUTHORED = _COMMENTED | {PDF_ANNOT_FREE_TEXT, PDF_ANNOT_FILE_ATTACHMENT, PDF_ANNOT_SOUND}
_NOT_ON_SCREEN = PDF_ANNOT_IS_HIDDEN | PDF_ANNOT_IS_NO_VIEW


class Comment(NamedTuple):
    """The text of a mark, which the page does not show, and where the mark is."""

    text: str
    #: The words the mark is on, one shape for each, or the mark's own box: a sticky note's icon. On the unturned
    #: page.
    shapes: tuple[tuple[Box, Quad], ...]


@dataclass(frozen=True)
class Part:
    """One part of a page: what is in the page itself, or one mark or form field."""

    kind: PartKind
    page: fitz.Page
    #: MuPDF's own mark or field. ``None`` for the page itself.
    annot: Any = None
    #: How far it has moved from where the file has it, on the unturned page.
    moved: Point = (0.0, 0.0)
    #: Draw what is in a layer that is off too. For the page itself.
    every_layer: bool = False

    def draw(self, device: Any, turn: fitz.Matrix | None = None) -> None:
        """Draw this part into MuPDF's ``device``, on the unturned page. ``turn`` then turns it."""
        where = self._to_unturned if turn is None else self._to_unturned * turn
        if self.every_layer:   # drawn for no use, every layer counts as on (docs/why-the-rules.md)
            own = _mupdf.pdf_page_from_fz_page(self.page.this)
            _mupdf.pdf_run_page_contents_with_usage(own, device, _matrix(where), None, _mupdf.FzCookie())
        elif self.annot is None:
            _mupdf.fz_run_page_contents(self.page.this, device, _matrix(where), _mupdf.FzCookie())
        else:
            _mupdf.pdf_run_annot(self.annot, device, _matrix(where), _mupdf.FzCookie())

    @property
    def _to_unturned(self) -> fitz.Matrix:
        return self.page.derotation_matrix * fitz.Matrix(1, 0, 0, 1, *self.moved)

    @cached_property
    def object(self) -> Any:
        """The mark's or the field's dictionary in the file."""
        return _mupdf.pdf_annot_obj(self.annot)

    @property
    def xref(self) -> int:
        """The number of the mark in its file."""
        return int(_mupdf.pdf_to_num(self.object))

    def mark_id(self) -> str:
        """The mark's lasting ID (:mod:`klarpdf.model.mark_ids`)."""
        return page_mark_ids(self.page)[self.xref]

    @property
    def on_screen(self) -> bool:
        """Whether this mark shows on screen. One that is hidden, or whose layer is off, does not."""
        return not (_mupdf.pdf_annot_flags(self.annot) & _NOT_ON_SCREEN or self.in_a_layer_that_is_off())

    @property
    def holds_a_comment(self) -> bool:
        """Whether the text of this mark is a comment."""
        return self.kind != "field" and _mupdf.pdf_annot_type(self.annot) in _COMMENTED

    def text(self, key: str) -> str:
        """The text this mark keeps under ``key`` in the file, or nothing."""
        return str(_mupdf.pdf_to_text_string(_mupdf.pdf_dict_gets(self.object, key)))

    def author(self) -> str:
        """The name of the person who made this mark, or nothing."""
        return self.text("T") if _mupdf.pdf_annot_type(self.annot) in _AUTHORED else ""

    def comment(self) -> Comment | None:
        """The text of this mark, when it has one that a reader can open.

        A mark that does not show on screen, because it is hidden or its layer is off, gives none.
        """
        if self.annot is None or not self.holds_a_comment:
            return None
        text = self.text("Contents")
        if not text.strip() or not self.on_screen:
            return None
        # A line can end in \r or \r\n. A note opens with \n for each, so its places are counted that way.
        return Comment(text.replace("\r\n", "\n").replace("\r", "\n"), self.shapes())

    def in_a_layer_that_is_off(self) -> bool:
        """Whether this mark or field is in a layer that is off."""
        doc = _mupdf.pdf_document_from_fz_document(self.page.parent.this)
        layer = _mupdf.pdf_dict_gets(self.object, "OC")
        return bool(_mupdf.ll_pdf_is_ocg_hidden(doc.m_internal, None, "View", layer.m_internal))

    def shapes(self) -> tuple[tuple[Box, Quad], ...]:
        """The words this mark is on, one shape for each, or its own box."""
        count = _mupdf.pdf_annot_quad_point_count(self.annot) if _mupdf.pdf_annot_has_quad_points(self.annot) else 0
        if count:
            quads = [_mupdf.pdf_annot_quad_point(self.annot, n) for n in range(count)]
            corners = [(q.ul, q.ur, q.ll, q.lr) for q in quads]
        else:   # a redaction mark need not say which words it is on
            r = _mupdf.pdf_bound_annot(self.annot)
            corners = [(fitz.Point(r.x0, r.y0), fitz.Point(r.x1, r.y0), fitz.Point(r.x0, r.y1), fitz.Point(r.x1, r.y1))]
        back = self._to_unturned
        shapes: list[tuple[Box, Quad]] = []
        for four in corners:
            ul, ur, ll, lr = corners_in_order(*((p.x, p.y) for p in (fitz.Point(c.x, c.y) * back for c in four)))
            xs, ys = zip(ul, ur, ll, lr, strict=True)
            shapes.append(((min(xs), min(ys), max(xs), max(ys)), (ul, ur, ll, lr)))
        return tuple(shapes)


def corners_in_order(start: Point, end: Point, third: Point, fourth: Point) -> Quad:
    """The four corners of a shape that text lies on. ``start`` and ``end`` are one side of it, the way the text runs.
    The PDF standard goes round the shape from there, from the bottom left. Acrobat writes the top side first, and then
    the bottom one, both from left to right. Other programs write both kinds."""
    x, y = end[0] - start[0], end[1] - start[1]
    left, right = sorted((third, fourth), key=lambda at: at[0] * x + at[1] * y)
    if x * (left[1] - start[1]) < y * (left[0] - start[0]):   # the other side is above this one
        return left, right, start, end
    return start, end, left, right


def _matrix(matrix: fitz.Matrix) -> Any:
    return _mupdf.FzMatrix(matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f)


def parts_of(page: fitz.Page) -> Iterator[Part]:
    """The parts of ``page``, in the order MuPDF draws them."""
    yield Part("page", page)
    own = _mupdf.pdf_page_from_fz_page(page.this)
    annot = _mupdf.pdf_first_annot(own)
    while annot.m_internal:
        yield Part(_KINDS.get(_mupdf.pdf_annot_type(annot), "mark"), page, annot)
        annot = _mupdf.pdf_next_annot(annot)
    widget = _mupdf.pdf_first_widget(own)
    while widget.m_internal:
        yield Part("field", page, widget)
        widget = _mupdf.pdf_next_widget(widget)


class PageParts:
    """What the reader sees on ``page``: its ``parts``, from the lowest to the topmost. Without them, the page as its
    file has it.

    ``searched`` is what a search looks through, when that is not all of them. Everything still counts as
    drawn, so that a box over a word covers it.
    """

    def __init__(self, page: fitz.Page, parts: Sequence[Part] | None = None,
                 searched: Sequence[PartKind] | None = None) -> None:
        self.page = page
        self._parts = parts
        self._searched = searched

    @cached_property
    def parts(self) -> tuple[Part, ...]:
        """The parts a search looks through."""
        return tuple(part for part in self.drawn if self._searched is None or part.kind in self._searched)

    @cached_property
    def drawn(self) -> tuple[Part, ...]:
        """All the parts, in the order :meth:`draw` draws them."""
        return tuple(parts_of(self.page) if self._parts is None else self._parts)

    def draw(self, device: Any) -> None:
        """Draw all of the page into MuPDF's ``device``, as displayed."""
        if self._parts is None:
            _mupdf.fz_run_page(self.page.this, device, _mupdf.FzMatrix(), _mupdf.FzCookie())
            return
        turn = self.page.rotation_matrix
        for part in self._parts:
            part.draw(device, turn)

    def comments(self) -> Iterator[tuple[Part, Comment]]:
        """The text of each mark that has one, in the order of the marks."""
        if self._searched is None:
            for part in self.parts:
                comment = part.comment()
                if comment is not None:
                    yield part, comment
