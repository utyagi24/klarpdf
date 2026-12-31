"""Read the parts that a PDF is made of, with MuPDF's own functions.

A PDF is a list of numbered parts. Each is a dictionary, a list, a text, a name or a number, and most lead to others.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

_mupdf = fitz.mupdf


def get(what: Any, *keys: str) -> Any:
    """What ``what`` has under the first of ``keys``, what that has under the next, and so on."""
    for key in keys:
        what = _mupdf.pdf_dict_gets(what, key)
    return what


def text_in(what: Any) -> str:
    """The text in ``what``, or nothing when it is not a text."""
    return str(_mupdf.pdf_to_text_string(what)) if _mupdf.pdf_is_string(what) else ""


def name_in(what: Any) -> str:
    """The name in ``what``, such as ``Image``, or nothing when it is not a name."""
    return str(_mupdf.pdf_to_name(what))


def is_there(what: Any) -> bool:
    return not _mupdf.pdf_is_null(what)


def entries_of(holder: Any) -> list[tuple[str, Any]]:
    """Everything ``holder`` has, each with its name."""
    return [(name_in(_mupdf.pdf_dict_get_key(holder, n)), _mupdf.pdf_dict_get_val(holder, n))
            for n in range(_mupdf.pdf_dict_len(holder))]


def object_of(doc: fitz.Document, xref: int) -> Any:
    """The part of ``doc`` with the number ``xref``."""
    return _mupdf.pdf_new_indirect(_mupdf.pdf_document_from_fz_document(doc.this), xref, 0)


def every_object(doc: fitz.Document) -> Iterator[tuple[int, Any]]:
    """Each part of ``doc`` that has a number. A file can leave numbers out, as those that Brave writes do."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    for number in range(1, doc.xref_length()):
        if _mupdf.pdf_object_exists(pdf, number):
            yield number, _mupdf.pdf_load_object(pdf, number)
