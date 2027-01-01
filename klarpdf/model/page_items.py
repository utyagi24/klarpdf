"""The items on the pages of a document: comments, text boxes, form fields and the others, and the form itself.

Two commands take items off the pages. Redact takes those under its marks (:mod:`klarpdf.model.apply_marks`), and
Flatten takes all of them (:mod:`klarpdf.model.flattened_copy`). What both need to know of an item is here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.flatten import fields_of, items_of
from klarpdf.model.page_parts import parts_of
from klarpdf.model.shared_drawings import place_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Iterator

    from klarpdf.model.page_parts import Part

_mupdf = fitz.mupdf
#: Where the file keeps what belongs to its signatures: what they allow, and the certificates to check them with.
_OF_SIGNATURES = ("Perms", "DSS")


# ---- on a page -------------------------------------------------------------------------------------


def list_of(doc: fitz.Document, number: int) -> Any:
    """The list of the items on page ``number``."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    return _mupdf.pdf_dict_gets(_mupdf.pdf_new_indirect(pdf, doc.page_xref(number), 0), "Annots")


def number_items(doc: fitz.Document, pages: Iterable[int] | None = None) -> None:
    """Give a number to each item that is written in its page itself: those of ``pages``, or of all of them.

    KlarPDF and PyMuPDF know an item by its number, and MuPDF works on a copy of one with none. So each file gets this
    when it is opened (:class:`~klarpdf.model.virtual_document.VirtualDocument`). A file with no such item stays as it
    is."""
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    for number in range(doc.page_count) if pages is None else pages:
        items = list_of(doc, number)
        for n in range(_mupdf.pdf_array_len(items)):
            item = _mupdf.pdf_array_get(items, n)
            if _mupdf.pdf_is_dict(item) and not _mupdf.pdf_is_indirect(item):
                _mupdf.pdf_array_put(items, n, _mupdf.pdf_add_object(pdf, item))
    _mupdf.pdf_sync_open_pages(pdf)   # a page that is open has the items as they were


def of_kind(doc: fitz.Document, number: int, kind: str) -> Iterator[Part]:
    """The items on page ``number`` that are of this ``kind``. A page with none is not opened."""
    if any(name_of_kind(item) == kind for item in items_of(list_of(doc, number))):
        yield from (part for part in parts_of(doc[number]) if part.annot is not None and kind_of(part) == kind)


def name_of_kind(item: Any) -> str:
    """The PDF's own name for what ``item`` is, such as ``Text`` for a sticky note."""
    return str(_mupdf.pdf_to_name(_mupdf.pdf_dict_gets(item, "Subtype")))


def kind_of(part: Part) -> str:
    return name_of_kind(part.object)


# ---- in the form -----------------------------------------------------------------------------------


def catalog_of(doc: fitz.Document) -> Any:
    """The file's main record, which leads to all the others."""
    return _mupdf.pdf_dict_gets(_mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(doc.this)), "Root")


def form_of(doc: fitz.Document) -> Any:
    return _mupdf.pdf_dict_gets(catalog_of(doc), "AcroForm")


def field_name(field: Any) -> str:
    """The full name of a field. The copies of one field have the same."""
    return _mupdf.pdf_load_field_name(field) or f"#{_mupdf.pdf_to_num(field)}"


def signers(doc: fitz.Document) -> dict[str, str]:
    """Who signed the file: the name of each field that holds a signature, and the name in it. That can be empty."""
    kind = _mupdf.pdf_new_name("FT")
    return {field_name(field): _mupdf.pdf_to_text_string(_mupdf.pdf_dict_gets(answer, "Name"))
            for field in fields_of(form_of(doc))
            if _mupdf.pdf_to_name(_mupdf.pdf_dict_get_inheritable(field, kind)) == "Sig"
            and _mupdf.pdf_is_dict(answer := _mupdf.pdf_dict_gets(field, "V"))}


def is_sealed(doc: fitz.Document) -> bool:
    """Has the file extensions for Adobe Reader? They are sealed like a signature."""
    permits = _mupdf.pdf_dict_gets(catalog_of(doc), "Perms")
    return any(_mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(permits, key)) for key in ("UR", "UR3"))


def break_seals(doc: fitz.Document) -> None:
    """Take out what the file keeps for its signatures and for the extensions of Adobe Reader."""
    catalog, form = catalog_of(doc), form_of(doc)
    for key in _OF_SIGNATURES:
        _mupdf.pdf_dict_dels(catalog, key)
    if _mupdf.pdf_is_dict(form):
        _mupdf.pdf_dict_dels(form, "SigFlags")


def runs_a_script(field: Any) -> bool:
    """Does ``field``, or a field that it is in, start a script?"""
    seen: set[int] = set()
    while _mupdf.pdf_is_dict(field) and place_of(field) not in seen:
        seen.add(place_of(field))
        events = _mupdf.pdf_dict_gets(field, "AA")
        actions = [_mupdf.pdf_dict_get_val(events, n) for n in range(_mupdf.pdf_dict_len(events))]
        if _is_script([_mupdf.pdf_dict_gets(field, "A"), *actions]):
            return True
        field = _mupdf.pdf_dict_gets(field, "Parent")
    return False


def _is_script(actions: list[Any]) -> bool:
    """Is one of ``actions`` a script, or one of those that follow?"""
    seen: set[int] = set()
    while actions:
        action = actions.pop()
        if _mupdf.pdf_is_array(action):
            actions += items_of(action)
        elif _mupdf.pdf_is_dict(action) and place_of(action) not in seen:
            seen.add(place_of(action))
            if _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(action, "S")) == "JavaScript":
                return True
            actions.append(_mupdf.pdf_dict_gets(action, "Next"))
    return False
