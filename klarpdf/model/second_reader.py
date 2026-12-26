"""The same page, read by PDFium: the second check of Find and Redact (M214).

Every search has gaps. So Find and Redact asks a second program, made by other people, to read the pages for the same
words (``docs/redaction-scope.md``, "Checks"). PDFium is the PDF engine of Chrome. A word that only PDFium finds is on
the page and has no mark, and :mod:`klarpdf.model.reports` tells the user.

PDFium reads the file, and not the changes to it that are not saved yet. It reads what the page itself draws, also in a
layer that is off, but no comments and no form fields.

**One thread at a time.** PDFium keeps one state for the whole program, and the bridge runs each tool call in a thread
of its own. So every call to PDFium is made here, under one lock, and a page is closed before the lock is let go. No
object of PDFium's is handed out: Python would close it whenever it cleans up, in any thread.
"""

from __future__ import annotations

import threading
import weakref
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pymupdf as fitz
import pypdfium2 as pdfium  # type: ignore[import-untyped]  # it has no type information
import pypdfium2.raw as pdfium_c  # type: ignore[import-untyped]  # the same

from klarpdf.model.spelling import SOFT_HYPHEN

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: What PDFium gives for the hyphen of a word that is split over two lines.
_SPLIT_HERE = 2
#: One that the same thread can take twice: Python can clean up a reader while this thread is reading a page.
_ONE_AT_A_TIME = threading.RLock()


class SecondReader:
    """One file, open in PDFium."""

    def __init__(self, doc: fitz.Document, password: str | None = None) -> None:
        self._doc = doc
        self._file: pdfium.PdfDocument | None = None
        # A document is opened from its bytes, which PyMuPDF keeps. A blank page or a picture was never a file.
        data = doc.stream if isinstance(doc.stream, bytes) else doc.tobytes()
        with _ONE_AT_A_TIME:
            try:
                self._file = pdfium.PdfDocument(data, password)
            except pdfium.PdfiumError:
                return
        weakref.finalize(self, _close, self._file)

    def text(self, number: int) -> str | None:
        """What PDFium reads on page ``number`` of the file, counted from 0: one character for each that it numbers.
        ``None`` when it cannot read the page."""
        if self._file is None:
            return None
        try:
            with self._page(number) as page:
                codes = [pdfium_c.FPDFText_GetUnicode(page, i) for i in range(page.count_chars())]
        except pdfium.PdfiumError:
            return None
        return "".join(map(_character, codes))

    def boxes(self, number: int, letters: Iterable[int]) -> dict[int, Box]:
        """The box around the ink of each of ``letters`` of that text, on the unturned page."""
        with self._page(number) as page:
            boxes = {i: page.get_charbox(i) for i in letters}
        place = _from_file_to_page(self._doc[number])
        placed = {i: fitz.Rect(left, bottom, right, top) * place for i, (left, bottom, right, top) in boxes.items()}
        return {i: (box.x0, box.y0, box.x1, box.y1) for i, box in placed.items()}

    @contextmanager
    def _page(self, number: int) -> Iterator[pdfium.PdfTextPage]:
        """The text of a page, open while it is read."""
        assert self._file is not None
        with _ONE_AT_A_TIME:
            page = self._file[number]
            try:
                yield page.get_textpage()
            finally:
                page.close()   # and its text


def _character(code: int) -> str:
    if code == _SPLIT_HERE:
        return SOFT_HYPHEN
    # Not every number is a character: half of a pair on Windows, or a code the file gives no character for.
    return chr(code) if 0 < code < 0xD800 or 0xDFFF < code < 0x110000 else "\ufffd"


def _close(file: pdfium.PdfDocument) -> None:
    with _ONE_AT_A_TIME:
        file.close()


def _from_file_to_page(page: fitz.Page) -> fitz.Matrix:
    """From a place as the file writes it, which is what PDFium gives, to one on the unturned page."""
    turned = _mupdf.FzMatrix()
    _mupdf.pdf_page_transform(_mupdf.pdf_page_from_fz_page(page.this), _mupdf.FzRect(), turned)
    return fitz.Matrix(turned.a, turned.b, turned.c, turned.d, turned.e, turned.f) * page.derotation_matrix
