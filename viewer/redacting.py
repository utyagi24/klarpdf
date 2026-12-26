"""The app's side of redaction: marks made from selected text, and files with the marks applied (M216.3).

What a mark covers, how it is applied and how the new file is checked are the core's work
(:mod:`klarpdf.model.redaction_marks`, :mod:`klarpdf.model.redacted_copy`). ``docs/redaction-scope.md`` decides it.
"""

from __future__ import annotations

import os
import tempfile
from collections import defaultdict
from contextlib import contextmanager
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from klarpdf.model.find_text import ReadPage
from klarpdf.model.page_edits import Redaction
from klarpdf.model.page_letters import union
from klarpdf.model.redacted_copy import RedactedCopy
from klarpdf.model.redaction_marks import Marking
from klarpdf.model.virtual_document import VirtualDocument
from viewer.edited_page import edited_page

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.page_reading import PageWord
    from klarpdf.model.redaction_marks import Mark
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
        marks[page] = as_edit(Marking(read).selected(selected))
    return marks


def as_edit(mark: Mark) -> Redaction:
    """``mark`` as an edit of its page, which the app keeps until the document is saved."""
    return Redaction(tuple(union((x, y, x, y) for x, y in outline) for outline in mark.outlines),
                     outlines=mark.outlines, own=mark.own)


def write_redacted(vdoc: VirtualDocument, path: str) -> None:
    """Write ``vdoc`` to ``path`` with its marks applied, and check the file."""
    copy = RedactedCopy(vdoc)
    try:
        copy.write(path)
    finally:
        copy.close()


@contextmanager
def redacted_first(vdoc: VirtualDocument, folder: str) -> Iterator[VirtualDocument]:
    """``vdoc`` with its marks applied, to export. Whatever the export then does, it never has what the marks cover: the
    file it reads was written and checked before. That file is in ``folder`` for as long as it is needed. A document
    with no marks is given as it is."""
    if not vdoc.has_redactions():
        yield vdoc
        return
    handle, path = tempfile.mkstemp(suffix=".pdf", dir=folder)
    os.close(handle)
    try:
        write_redacted(vdoc, path)
        clean = VirtualDocument.from_path(path, lambda _path, again: None if again else vdoc.password)
        try:
            yield clean
        finally:
            clean.close()
    finally:
        if os.path.exists(path):
            os.remove(path)
