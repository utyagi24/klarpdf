"""The right size for letters that a PDF draws itself, for PDFium to read (M234, #708).

In a Type 3 font, each letter is a small drawing in the file, and says how large it is. Some billing programs give
that size in dots, where the file counts in points. MuPDF measures what a letter draws. PDFium takes what it says, and
then its boxes are several times too large, and too high. For a letter that says no size, PDFium measures the drawing.
It cannot read every drawing, and gives a letter no height when it cannot.

So PDFium gets a copy of the file in which every such letter states the size that MuPDF measures. PDFium still reads the
text, and where each letter stands, by itself. Nobody else gets this copy.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: How a letter starts: how far it moves the next one, and then its size with ``d1``, or no size with ``d0``.
_STATED = re.compile(rb"(?<!\S)([-+.\d]+\s+[-+.\d]+)\s+(?:(?:[-+.\d]+\s+){4}d1|d0)(?!\S)")


def with_drawn_sizes(doc: fitz.Document, data: bytes, password: str | None) -> bytes:
    """``data``, the file that ``doc`` was opened from, with the right size for each letter that it draws itself. The
    same bytes when it draws none."""
    if not any(_own_fonts(doc)):
        return data
    copy = fitz.open(stream=data, filetype="pdf")
    try:
        copy.authenticate(password or "")
        for letter, box in _drawn(copy).items():
            size = b" ".join(b"%.6f" % edge for edge in box)
            said = copy.xref_stream(letter)
            copy.update_stream(letter, _STATED.sub(rb"\1 " + size + b" d1", said, count=1), compress=False)
        return bytes(copy.tobytes())
    finally:
        copy.close()


def _own_fonts(doc: fitz.Document) -> Iterator[int]:
    """The numbers of the fonts in ``doc`` whose letters are drawings in the file. Some files leave a number out."""
    file = _mupdf.pdf_document_from_fz_document(doc.this)
    for number in range(1, doc.xref_length()):
        if _mupdf.pdf_object_exists(file, number) and doc.xref_get_key(number, "Subtype")[1] == "/Type3":
            yield number


def _drawn(doc: fitz.Document) -> dict[int, Box]:
    """The box around what each letter draws, by the number of its drawing. One that draws nothing is not here.

    Each is drawn alone on a page that ``doc`` gets for this, after its own pages."""
    page = doc.new_page()
    own = _mupdf.pdf_page_from_fz_page(page.this).obj()
    file = _mupdf.pdf_get_bound_document(own)
    to_letter = ~page.transformation_matrix
    boxes: dict[int, Box] = {}
    for number in _own_fonts(doc):
        font = _mupdf.pdf_load_object(file, number)
        letters = _mupdf.pdf_dict_gets(font, "CharProcs")
        _mupdf.pdf_dict_puts(own, "Resources", _mupdf.pdf_dict_gets(font, "Resources"))
        for i in range(_mupdf.pdf_dict_len(letters)):
            letter = _mupdf.pdf_dict_get_val(letters, i)
            _mupdf.pdf_dict_puts(own, "Contents", letter)
            around = _mupdf.FzRect(_mupdf.FzRect.Fixed_EMPTY)
            device = _mupdf.fz_new_bbox_device(around)
            _mupdf.fz_run_page_contents(page.this, device, _mupdf.FzMatrix(), _mupdf.FzCookie())
            _mupdf.fz_close_device(device)
            if not _mupdf.fz_is_empty_rect(around):
                box = fitz.Rect(around) * to_letter
                boxes[_mupdf.pdf_to_num(letter)] = box.x0, box.y0, box.x1, box.y1
    return boxes
