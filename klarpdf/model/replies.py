"""Replies stay with their mark when a save copies it, or draws it again (M239.3, #606).

A reply to a comment is a mark of its own, which names the mark that it answers (``/IRT``). Two marks that belong
together are joined in the same way, such as the two that Acrobat makes for "replace this text". PyMuPDF takes such a
mark away in two places:

* ``insert_pdf`` leaves it out. So the replies were lost when pages were moved.
* ``Page.delete_annot`` deletes it with the mark that it names. A save takes KlarPDF's own marks off the page and draws
  them again. So a reply to a highlight made in KlarPDF was lost at most saves, also when no page was moved.

So during a save, a reply names its mark under a key that PyMuPDF does not know (:func:`hold`). When the marks are
drawn, it gets its own key back, and names the mark that is there now (:meth:`Replies.give_back`).

A reply goes away with the mark that it answers, when the reader deletes that one (the owner, 2026-12-31). The document
adds a deletion for it at once (:meth:`VirtualDocument._replies_that_go`, from :func:`threads_on`), so the window shows
it too. A highlight that is joined into another one is not deleted, and a reply to it stays as a mark of its own.

Model-layer (uses PyMuPDF, no GUI) and headless-testable.
"""

from __future__ import annotations

from typing import Any

import pymupdf as fitz

from klarpdf.model.mark_ids import annot_name, page_mark_ids
from klarpdf.model.pdf_objects import get, is_there, object_of

_mupdf = fitz.mupdf

#: What a reply names its mark with during a save, in place of ``/IRT``. No saved file has it.
HELD = "KlarPDFAnswers"


def _marks(page: Any) -> dict[int, Any]:
    """Each mark in a page's list, by its number. ``page`` and the marks are as the file has them."""
    listed = get(page, "Annots")
    marks = [_mupdf.pdf_array_get(listed, n) for n in range(_mupdf.pdf_array_len(listed))]
    return {_mupdf.pdf_to_num(mark): mark for mark in marks if _mupdf.pdf_to_num(mark) and _mupdf.pdf_is_dict(mark)}


def threads_on(page: fitz.Page) -> dict[str, str]:
    """The ID of each reply on a page of a file, with the ID of the mark that it answers."""
    ids = page_mark_ids(page)
    marks = _marks(object_of(page.parent, page.xref))
    answers = {xref: _mupdf.pdf_to_num(get(mark, "IRT")) for xref, mark in marks.items() if xref in ids}
    return {ids[reply]: ids[answered] for reply, answered in answers.items() if answered in ids}


def hold(page: Any) -> None:
    """Let each reply on a page name its mark under :data:`HELD`. One that names something else, such as a mark on
    another page, is left as it is. ``page`` is the page as the file has it."""
    marks = _marks(page)
    for mark in marks.values():
        answered = get(mark, "IRT")
        if _mupdf.pdf_to_num(answered) in marks:
            _mupdf.pdf_dict_puts(mark, HELD, answered)
            _mupdf.pdf_dict_dels(mark, "IRT")


class Replies:
    """The replies on a page of the new file, while its marks are taken off and drawn again."""

    def __init__(self, page: fitz.Page) -> None:
        stored = object_of(page.parent, page.xref)
        hold(stored)
        marks = _marks(stored)
        #: Each reply, with the mark that it answers, by their numbers.
        self._answers = {reply: _mupdf.pdf_to_num(get(mark, HELD)) for reply, mark in marks.items()
                         if is_there(get(mark, HELD))}
        ids = page_mark_ids(page) if self._answers else {}
        #: The ID of each of those marks, by its number.
        self._ids = {mark: ids[mark] for mark in self._answers.values() if mark in ids}

    def give_back(self, page: fitz.Page, new_ids: dict[str, str]) -> None:
        """Let each reply name its mark again. A mark that was drawn again has another number and the same ID. On a copy
        of a page it has a new ID, and ``new_ids`` has each such ID by the one of before."""
        if not self._answers:
            return
        here = _marks(object_of(page.parent, page.xref))
        named = {annot_name(annot): annot.xref for annot in page.annots()}
        ids = {mark: new_ids.get(name, name) for mark, name in self._ids.items()}
        for reply, mark in self._answers.items():
            if reply not in here:
                continue
            answered = here.get(mark) or here.get(named.get(ids.get(mark, "-"), 0))
            if answered is not None:
                _mupdf.pdf_dict_puts(here[reply], "IRT", answered)
            _mupdf.pdf_dict_dels(here[reply], HELD)
