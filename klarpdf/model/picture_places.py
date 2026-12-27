"""Says where each picture on a page is (M217.4).

A region removes a picture only when it covers all of it (docs/redaction-scope.md, ``images``). So the places here are
those that a redaction compares with a mark: the whole picture as the file places it, also where something cuts a part
of it off. A picture in a layer that is off is one of them, because a region takes that too.

Nothing is drawn, and no picture is opened. MuPDF reads the page's instructions, and tells where each picture comes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.crops import from_file
from klarpdf.model.page_instructions import NOT_MOVED, joined, matrix_of
from klarpdf.model.redact_page import WHOLE_PICTURE, moved
from klarpdf.model.shared_drawings import run

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_instructions import Move
    from klarpdf.model.tuples import Quad

_mupdf = fitz.mupdf


class PicturePlace(NamedTuple):
    """One place where a page draws a picture."""

    #: The number of the stored picture. 0 for one that is written in the page's own instructions.
    xref: int
    #: Its four corners, on the unturned page.
    outline: Quad


def picture_places(page: fitz.Page) -> list[PicturePlace]:
    """Every picture that ``page`` draws, in order. Those of its comments and form fields are not here."""
    to_page = from_file(page)
    holder = _mupdf.pdf_new_indirect(_mupdf.pdf_document_from_fz_document(page.parent.this), page.xref, 0)
    resources = _mupdf.pdf_dict_get_inheritable(holder, _mupdf.pdf_new_name("Resources"))
    return [PicturePlace(xref, moved(moved(WHOLE_PICTURE, fitz.Matrix(*move)), to_page))
            for xref, move in _drawn_in(holder, resources, NOT_MOVED, ())]


def _drawn_in(drawing: Any, resources: Any, start: Move, inside: tuple[int, ...]) -> Iterator[tuple[int, Move]]:
    """The number of each picture that ``drawing`` and the shared drawings in it draw, and how it is moved from the
    corner of the page. ``start`` is how the drawing itself is, and ``inside`` are the drawings around it."""
    reader = _Moves(start)
    run(reader, drawing, resources)
    for name, is_picture, move in reader.found:
        if name is None:
            yield 0, move
            continue
        what = _mupdf.pdf_dict_gets(_mupdf.pdf_dict_gets(resources, "XObject"), name)
        xref = int(_mupdf.pdf_to_num(what))
        if is_picture:
            yield xref, move
        elif xref not in inside:
            own = _mupdf.pdf_dict_gets(what, "Resources")
            yield from _drawn_in(what, resources if _mupdf.pdf_is_null(own) else own, joined(matrix_of(what), move),
                                 (*inside, xref))


class _Moves(_mupdf.PdfProcessor2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes each picture and each shared drawing that some instructions draw, and how it is moved there."""

    def __init__(self, start: Move) -> None:
        super().__init__()
        #: Its name, whether it is a picture, and how it is moved. A picture that is written there has no name.
        self.found: list[tuple[str | None, bool, Move]] = []
        self._now = start
        self._saved: list[Move] = []
        for name in ("q", "Q", "cm", "Do_form", "Do_image", "BI"):
            getattr(self, "use_virtual_op_" + name)()

    def op_q(self, _ctx: Any) -> None:
        self._saved.append(self._now)

    def op_Q(self, _ctx: Any) -> None:
        if self._saved:   # some files have a Q too many
            self._now = self._saved.pop()

    def op_cm(self, _ctx: Any, a: float, b: float, c: float, d: float, e: float, f: float) -> None:
        self._now = joined((a, b, c, d, e, f), self._now)

    def op_Do_form(self, _ctx: Any, name: str, _drawing: Any) -> None:
        self.found.append((name, False, self._now))

    def op_Do_image(self, _ctx: Any, name: str, _picture: Any) -> None:
        self.found.append((name, True, self._now))

    def op_BI(self, _ctx: Any, _picture: Any, _colours: str) -> None:
        self.found.append((None, True, self._now))
