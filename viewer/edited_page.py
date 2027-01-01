"""A page as the window shows it, with what the reader added or changed and has not saved yet (M213.3).

The window keeps edits apart from the file until a save, and draws them over the page itself. Find looks through
what the reader sees, so it needs the page with them in place: a text box typed a moment ago, a note, the answer
in a form field, a stamp (the owner, 2026-12-22). A filled box or a mark for redaction hides the words under it,
too. A mark for redaction that is made now is about what is on the page without such marks, so it needs the page
with none of them (M216.3).

Nothing is worked out twice. The page with its answers filled in is the one the view already draws. The reader's
marks are drawn on an empty page of the same size by the code a save uses, so Find gives the same matches after the
save.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.content_marks import apply_content_marks, is_content_mark
from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, ForeignRename
from klarpdf.model.form_fields import NewField, apply_new_fields
from klarpdf.model.mark_ids import page_mark_ids
from klarpdf.model.page_edits import Redaction, apply_annotations, apply_form_values
from klarpdf.model.page_parts import PageParts, Part, parts_of
from klarpdf.model.page_text import shown_area
from klarpdf.model.pymupdf_constants import PDF_ANNOT_REDACT

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_edits import PageEdit
    from klarpdf.model.tuples import Quad
    from viewer.pdf_view import PdfView


def edited_page(view: PdfView, index: int, *, with_redactions: bool = True) -> PageParts:
    """Page ``index`` of ``view``, as the reader sees it, or as it is under the marks for redaction. A crop not saved
    yet is not in it."""
    ref = view._vdoc.ordered[index]
    page = view._render_source_page(ref) or view._vdoc.page_of(ref)
    under = tuple(edit for edit in ref.annotations if is_content_mark(edit) and edit.under)
    over = tuple(edit for edit in ref.annotations if edit not in under
                 and not isinstance(edit, (ForeignDeletion, ForeignMove, ForeignRename, Redaction)))
    marks = [shape for edit in ref.annotations if isinstance(edit, Redaction) for shape in edit.shapes]
    if not ref.annotations:
        return PageParts(page)
    values = view._vdoc.form_values
    return PageParts(page, [*_drawn(under, page, values), *_in_the_file(page, ref.annotations),
                            *_drawn(over, page, values), *(_covering(marks, page) if with_redactions else [])])


def shapes_marked(view: PdfView, index: int) -> Iterator[Quad]:
    """What the marks for redaction on page ``index`` cover: those the reader made, and those the file holds."""
    for edit in view._vdoc.ordered[index].annotations:
        if isinstance(edit, Redaction):
            yield from edit.shapes
    for _id, shapes in marks_in_file(view, index):
        yield from shapes


def marks_in_file(view: PdfView, index: int) -> Iterator[tuple[str, tuple[Quad, ...]]]:
    """The marks for redaction that the file holds on page ``index``, less those the reader deleted: the lasting ID of
    each, and what it covers."""
    page, marks = _marks_in_file(view, index)
    ids = page_mark_ids(page) if marks else {}
    for part in marks:
        yield ids[part.xref], tuple(shape for _box, shape in part.shapes())


def marks_not_applied(view: PdfView) -> int:
    """How many marks for redaction the document has: those that the reader made, and those that the file holds."""
    return sum(sum(isinstance(edit, Redaction) for edit in ref.annotations) + len(_marks_in_file(view, index)[1])
               for index, ref in enumerate(view._vdoc.ordered))


def _marks_in_file(view: PdfView, index: int) -> tuple[fitz.Page, list[Part]]:
    ref = view._vdoc.ordered[index]
    page = view._vdoc.page_of(ref)
    return page, [part for part in _in_the_file(page, ref.annotations)
                  if part.annot is not None and fitz.mupdf.pdf_annot_type(part.annot) == PDF_ANNOT_REDACT]


def _in_the_file(page: fitz.Page, edits: tuple[PageEdit, ...]) -> Iterator[Part]:
    """The parts of ``page``, less another program's marks the reader deleted, and with those they moved in their new
    places."""
    deleted = {edit.mark_id for edit in edits if isinstance(edit, ForeignDeletion)}
    moved = {edit.mark_id: (edit.dx, edit.dy) for edit in edits if isinstance(edit, ForeignMove)}
    ids = page_mark_ids(page) if deleted or moved else {}
    for part in parts_of(page):
        mark_id = ids.get(part.xref) if part.annot is not None else None
        if mark_id not in deleted:
            yield replace(part, moved=moved[mark_id]) if mark_id in moved else part


def _drawn(edits: tuple[PageEdit, ...], page: fitz.Page, values: dict[str, object]) -> list[Part]:
    """``edits`` as a save would draw them, over nothing."""
    if not edits:
        return []
    sheet = _empty_like(page)
    apply_content_marks(sheet, edits)
    apply_annotations(sheet, edits)
    if apply_new_fields(sheet, edits):
        apply_form_values(sheet.parent, values)
    return list(parts_of(sheet))


def draw_new_field(field: NewField, answer: object) -> fitz.Document:
    """A document with one page, as large as ``field``, with the field as a save would draw it. Its box begins at the
    corner of the page. ``answer``: what the reader gave since the field was added, or ``None``."""
    doc = fitz.open()
    apply_new_fields(doc.new_page(width=field.rect[2], height=field.rect[3]), (field,))
    if answer is not None:
        apply_form_values(doc, {field.name: answer})
    return doc


def _covering(shapes: list[Quad], page: fitz.Page) -> list[Part]:
    """Filled ``shapes``, over nothing: the marks for redaction, which lie over everything else on the page."""
    if not shapes:
        return []
    sheet = _empty_like(page)
    drawing = sheet.new_shape()
    for shape in shapes:
        drawing.draw_quad(shape)
        drawing.finish(color=None, fill=(0.0, 0.0, 0.0))
    drawing.commit()
    return list(parts_of(sheet))


def _empty_like(page: fitz.Page) -> fitz.Page:
    """The only page of a new document, as large as what shows of ``page``."""
    left, top, right, bottom = shown_area(page)
    return fitz.open().new_page(width=right - left, height=bottom - top)
