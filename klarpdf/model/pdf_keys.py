"""Taking a key out of a PDF dictionary (M198, #512).

PyMuPDF has no call that removes a key. ``Document.xref_set_key(xref, key, "null")`` keeps the key
and gives it the value ``null``. The PDF standard says a key whose value is null counts as missing
(ISO 32000-1, 7.3.7), and PyMuPDF and Poppler read such a file as if the key were gone. pypdf
does not. It finds the key, takes the null for the dictionary it expected, and stops with a
``TypeError`` or an ``AttributeError``. Two places wrote ``null`` this way, and pypdf failed on the
result of both:

* every bookmark and internal link that names a position on its page carried ``/A null``. pypdf
  could not read the bookmarks of such a file at all.
* a form text field emptied by ``fill_form`` or the app carried ``/AP null``. pypdf could then not
  fill the form again.

A third came from PyMuPDF itself: ``Document.set_metadata`` writes every blank document detail as
``null``. A page move of a file with no details wrote all nine that way (#516), so
``klarpdf/model/metadata.py`` writes the details itself.

So :func:`delete_key` removes the key through MuPDF's own bindings, which PyMuPDF ships as
``pymupdf.mupdf``. ``tests/test_mcp_no_null_entries.py`` fails on any null entry in what a write
tool or the app's save writes, and ``tests/test_project_rules.py`` on a new
``xref_set_key(…, "null")`` in shipped code.

Model-layer (uses PyMuPDF, no GUI) and headless-testable.
"""

from __future__ import annotations

import pymupdf as fitz


def delete_key(doc: fitz.Document, xref: int, key: str) -> None:
    """Remove ``key`` from the dictionary at ``xref``. A key that is not there is no error.

    ``xref`` -1 is the trailer, as it is for ``Document.xref_get_key`` (M202).

    The change is made to the object the document holds, so every way of saving writes it: a full
    save, an incremental one and ``tobytes``.
    """
    mupdf = fitz.mupdf
    pdf = mupdf.pdf_document_from_fz_document(doc.this)
    target = mupdf.pdf_trailer(pdf) if xref == -1 else mupdf.pdf_load_object(pdf, xref)
    mupdf.pdf_dict_dels(target, key)
