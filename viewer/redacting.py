"""The app's side of redaction: marks made from selected text, and files with the marks applied (M216.3).

What a mark covers, how it is applied and how the new file is checked are the core's work
(:mod:`klarpdf.model.redaction_marks`, :mod:`klarpdf.model.redacted_copy`). ``docs/redaction-scope.md`` decides it.
"""

from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple, Self

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from klarpdf.model.find_text import ReadPage
from klarpdf.model.flattened_copy import FlattenedCopy
from klarpdf.model.page_edits import Redaction, Searched
from klarpdf.model.page_letters import union
from klarpdf.model.redacted_copy import RedactedCopy
from klarpdf.model.redaction_marks import Mark, Marking
from klarpdf.model.redaction_warnings import Flags, Warned, warnings
from viewer.edited_page import edited_page

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.apply_marks import Applied
    from klarpdf.model.flattened_copy import Flattened
    from klarpdf.model.page_reading import PageWord
    from klarpdf.model.tuples import Box
    from klarpdf.model.virtual_document import VirtualDocument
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


def marks_in(vdoc: VirtualDocument) -> int:
    return sum(isinstance(edit, Redaction) for ref in vdoc.ordered for edit in ref.annotations)


class _NotWritten:
    """A new file that is made but not written yet, so that the reader can be asked first. Use it in a ``with``
    statement, which closes it."""

    _copy: RedactedCopy | FlattenedCopy

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_error: object) -> None:
        self._copy.close()


class MarksToApply(_NotWritten):
    """``vdoc``, the document in ``view``, with its marks applied."""

    _copy: RedactedCopy

    def __init__(self, vdoc: VirtualDocument, view: PdfView) -> None:
        self._vdoc, self._view = vdoc, view
        with busy():
            self._copy = RedactedCopy(vdoc)
            #: All that the reader should know before.
            self.said: list[Warned] = warnings(self._copy.applied, _flags(view), range(1, vdoc.page_count + 1))

    def write(self, path: str) -> Done:
        """Write it to ``path``, and check the file."""
        with busy():
            self._copy.write(path)
        return _done(self._vdoc, self._view, self._copy.applied)


class ToFlatten(_NotWritten):
    """A flattened copy of ``vdoc``, which has no marks."""

    _copy: FlattenedCopy

    def __init__(self, vdoc: VirtualDocument) -> None:
        with busy():
            self._copy = FlattenedCopy(vdoc)
        #: All that the reader should know before. ``None`` when they need not be asked.
        self.said: list[Warned] | None = (
            warnings(self._copy.applied, (), range(1, vdoc.page_count + 1)) if self._copy.asks_first else None)

    def write(self, path: str) -> Flattened:
        """Write it to ``path``, and check the file."""
        with busy():
            return self._copy.write(path)


def _done(vdoc: VirtualDocument, view: PdfView, applied: Applied) -> Done:
    finds = view.to_redact
    return Done(marks_in(vdoc), applied.marks_in_file, applied.left_whole,
                finds.searches_of(vdoc) if finds is not None else ())


def _flags(view: PdfView) -> Iterator[Flags]:
    """What is to be said about the marks that the reader made, one by one."""
    for number, ref in enumerate(view._vdoc.ordered):
        edits = [edit for edit in ref.annotations if isinstance(edit, Redaction)]
        if not edits:
            continue
        read = ReadPage(edited_page(view, number, with_redactions=False), ref.crop_override)
        # A region that the reader drew has no outlines of its own.
        marks = [Mark(edit.shapes, own=edit.own, is_area=not edit.outlines) for edit in edits]
        for edit, mark in zip(edits, Marking(read).flagged(marks), strict=True):
            made_for = edit.search.words if edit.search is not None else ""
            yield Flags(number, edit.inside, mark.also_covers, made_for if mark.words_gone else None)
