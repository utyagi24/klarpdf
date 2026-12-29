"""The app's side of redaction: marks made from selected text, and files with the marks applied (M216.3).

What a mark covers, how it is applied and how the new file is checked are the core's work
(:mod:`klarpdf.model.redaction_marks`, :mod:`klarpdf.model.redacted_copy`). ``docs/redaction-scope.md`` decides it.
"""

from __future__ import annotations

import os
import tempfile
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from klarpdf.model.find_text import ReadPage
from klarpdf.model.flattened_copy import FlattenedCopy
from klarpdf.model.page_edits import Redaction, Searched
from klarpdf.model.page_letters import union
from klarpdf.model.redacted_copy import RedactedCopy
from klarpdf.model.redaction_marks import Mark, Marking
from klarpdf.model.redaction_warnings import Flags, Warned, warnings
from klarpdf.model.virtual_document import VirtualDocument
from viewer.edited_page import edited_page

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator, Sequence

    from klarpdf.model.apply_marks import Applied
    from klarpdf.model.flattened_copy import Flattened
    from klarpdf.model.page_reading import PageWord
    from klarpdf.model.tuples import Box
    from viewer.pdf_view import PdfView
    from viewer.text_selection import TextSelection


@contextmanager
def busy() -> Iterator[None]:
    """Show that the app is busy. Thousands of marks take several seconds to apply and to check."""
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QGuiApplication.restoreOverrideCursor()


def marks_on_selection(view: PdfView, selection: TextSelection) -> dict[int, Redaction]:
    """A mark for the selected text on each of its pages. Selecting text makes the same mark as searching for it."""
    words: dict[int, list[PageWord]] = defaultdict(list)
    for page, _place, word in selection.selected_words():
        words[page].append(word)
    marks = {}
    for page, selected in words.items():
        read = ReadPage(edited_page(view, page, with_redactions=False), view._vdoc.ordered[page].crop_override)
        marks[page] = replace(as_edit(Marking(read).selected(selected)),
                              snippet=" ".join(word.text for word in selected))
    return marks


def as_edit(mark: Mark, search: Searched | None = None) -> Redaction:
    """``mark`` as an edit of its page, which the app keeps until the document is saved. ``search`` found it."""
    return Redaction(tuple(union((x, y, x, y) for x, y in outline) for outline in mark.outlines),
                     outlines=mark.outlines, own=mark.own, search=search, inside=mark.inside,
                     snippet=mark.found.snippet if mark.found else "", labels=mark.found.labels if mark.found else ())


# ---- applying the marks -------------------------------------------------------------------------------


class Done(NamedTuple):
    """What applying the marks did, for the message afterwards."""

    #: How many marks the reader made, and how many the file held before.
    marks: int
    in_file: int
    #: The drawn shapes that were left whole: the page, counted from 0, and the box on it.
    left_whole: tuple[tuple[int, Box], ...]
    #: The searches to make again in the new file.
    searches: tuple[Searched, ...]

    @property
    def any(self) -> bool:
        """Were there marks at all?"""
        return bool(self.marks or self.in_file)


def marks_in(vdoc: VirtualDocument) -> int:
    return sum(isinstance(edit, Redaction) for ref in vdoc.ordered for edit in ref.annotations)


def write_redacted(vdoc: VirtualDocument, path: str, view: PdfView, pages: Sequence[int],
                   agreed: Callable[[list[Warned]], bool]) -> Done | None:
    """Write ``vdoc`` to ``path`` with its marks applied, and check the file. ``vdoc`` has these ``pages`` of the
    document in ``view``. The reader is asked first: ``agreed`` gets all that they should know. ``None`` if they do not
    agree, and nothing is written."""
    with busy():
        copy = RedactedCopy(vdoc)
        said = warnings(copy.applied, _flags(view, pages), [page + 1 for page in pages])
    try:
        if not agreed(said):
            return None
        with busy():
            copy.write(path)
    finally:
        copy.close()
    return _done(vdoc, view, copy.applied)


def write_flattened(vdoc: VirtualDocument, path: str, view: PdfView, agreed: Callable[[list[Warned], bool], bool]
                    ) -> tuple[Flattened, Done] | None:
    """Write a flattened copy of ``vdoc``, the document in ``view``, to ``path``. Its marks are applied. The reader is
    asked first when it has marks or a signature: ``agreed`` gets all that they should know, and whether there are
    marks. ``None`` if they do not agree, and nothing is written."""
    with busy():
        copy = FlattenedCopy(vdoc)
        pages = range(vdoc.page_count)
        said = warnings(copy.applied, _flags(view, pages), [page + 1 for page in pages])
    try:
        if copy.asks_first and not agreed(said, bool(copy.marks)):
            return None
        with busy():
            return copy.write(path), _done(vdoc, view, copy.applied)
    finally:
        copy.close()


def _done(vdoc: VirtualDocument, view: PdfView, applied: Applied) -> Done:
    finds = view.to_redact
    return Done(marks_in(vdoc), applied.marks_in_file, applied.left_whole,
                finds.searches_of(vdoc) if finds is not None else ())


def _flags(view: PdfView, pages: Sequence[int]) -> Iterator[Flags]:
    """What is to be said about the marks on these ``pages``, one by one."""
    for number, page in enumerate(pages):
        ref = view._vdoc.ordered[page]
        edits = [edit for edit in ref.annotations if isinstance(edit, Redaction)]
        if not edits:
            continue
        read = ReadPage(edited_page(view, page, with_redactions=False), ref.crop_override)
        # A region that the reader drew has no outlines of its own.
        marks = [Mark(edit.shapes, own=edit.own, is_area=not edit.outlines) for edit in edits]
        for edit, mark in zip(edits, Marking(read).flagged(marks), strict=True):
            made_for = edit.search.words if edit.search is not None else ""
            yield Flags(number, edit.inside, mark.also_covers, made_for if mark.words_gone else None)


@contextmanager
def redacted_file(vdoc: VirtualDocument, folder: str, write: Callable[[str], Done | None],
                  ) -> Iterator[tuple[VirtualDocument, Done] | None]:
    """The document that an export reads, when ``vdoc`` has marks. Whatever the export then does, it never has what the
    marks cover: ``write`` has written that document to a file of its own, and checked it. It is in ``folder`` for as
    long as it is needed. ``None`` if the reader did not agree."""
    handle, path = tempfile.mkstemp(suffix=".pdf", dir=folder)
    os.close(handle)
    try:
        done = write(path)
        if done is None:
            yield None
            return
        clean = VirtualDocument.from_path(path, lambda _path, again: None if again else vdoc.password)
        try:
            yield clean, done
        finally:
            clean.close()
    finally:
        if os.path.exists(path):
            os.remove(path)
