"""A page as the window shows it, with what the reader added or changed and has not saved yet (M213.3).

The window keeps edits apart from the file until a save, and draws them over the page itself. Find looks through
what the reader sees, so it needs the page with them in place: a text box typed a moment ago, a note, the answer
in a form field, a stamp (the owner, 2026-12-22). A filled box or a mark for redaction hides the words under it,
too.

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
from klarpdf.model.form_fields import apply_new_fields
from klarpdf.model.mark_ids import page_mark_ids
from klarpdf.model.page_edits import Redaction, Shape, apply_annotations, apply_form_values
from klarpdf.model.page_parts import PageParts, Part, parts_of
from klarpdf.model.page_text import shown_area

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_edits import PageEdit
    from viewer.pdf_view import PdfView


def edited_page(view: PdfView, index: int) -> PageParts:
    """Page ``index`` of ``view``, as the reader sees it. A crop not saved yet is not in it."""
    ref = view._vdoc.ordered[index]
    page = view._render_source_page(ref) or view._vdoc.sources[ref.source_id][ref.source_page_index]
    under = tuple(edit for edit in ref.annotations if is_content_mark(edit) and edit.under)
    over = tuple(edit for edit in ref.annotations
                 if edit not in under and not isinstance(edit, (ForeignDeletion, ForeignMove, ForeignRename)))
    if not ref.annotations:
        return PageParts(page)
    values = view._vdoc.form_values
    return PageParts(page, [*_drawn(under, page, values), *_in_the_file(page, ref.annotations),
                            *_drawn(over, page, values)])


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
    """``edits`` as a save would draw them, over nothing. A mark for redaction is a filled box, as the window shows
    it, below the other marks."""
    if not edits:
        return []
    left, top, right, bottom = shown_area(page)
    empty = fitz.open()
    sheet = empty.new_page(width=right - left, height=bottom - top)
    apply_content_marks(sheet, edits)
    apply_annotations(sheet, tuple(Shape("rect", box, color=None, fill_color=edit.fill)
                                   for edit in edits if isinstance(edit, Redaction) for box in edit.rects))
    apply_annotations(sheet, edits)
    if apply_new_fields(sheet, edits):
        apply_form_values(empty, values)
    return list(parts_of(sheet))
