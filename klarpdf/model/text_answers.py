"""Filling in a text field (M227.3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.field_drawing import document_of, draw_answer, field_dictionary, named_dictionary
from klarpdf.model.pdf_keys import delete_key
from klarpdf.model.pymupdf_constants import PDF_TX_FIELD_IS_PASSWORD

if TYPE_CHECKING:  # named in annotations only
    from typing import Any

_mupdf = fitz.mupdf


def fill_text_field(widget: fitz.Widget, value: object) -> None:
    """Make ``value`` the answer of ``widget``, a text field, and draw it.

    A field for a password shows a star for each character, as Chrome does, and stores the password.
    """
    # MuPDF draws an empty line for each "\r\n", which is how Chrome ends a line.
    text = "" if value is None else str(value).replace("\r\n", "\n")
    secret = bool((widget.field_flags or 0) & PDF_TX_FIELD_IS_PASSWORD)
    if text:
        draw_answer(widget, "*" * len(text) if secret else text)
    if secret or not text:
        # PyMuPDF does not write an empty answer, so a field that had one kept it.
        _store(widget, text)
    if not text:
        # Removed, so the box is drawn empty. pypdf cannot fill a field that has null here (#512).
        delete_key(document_of(widget), widget.xref, "AP")


def _store(widget: fitz.Widget, text: str) -> None:
    own: Any = field_dictionary(widget)
    named: Any = named_dictionary(widget)
    _mupdf.pdf_dict_puts(named, "V", _mupdf.pdf_new_text_string(text))
    if _mupdf.pdf_to_num(own) != _mupdf.pdf_to_num(named):
        _mupdf.pdf_dict_dels(own, "V")
