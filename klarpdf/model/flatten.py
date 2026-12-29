"""Makes text boxes, form fields and other items part of the page (M215.4).

What an item shows is drawn into the page, and the item goes, with all that it stores. Two commands need this. A
redaction cuts what a page draws, and never edits a text box or a form field in place, so it does this first with those
under a mark (``docs/redaction-scope.md``, ``flatten-before-redaction``). Flatten does it with the whole file
(:mod:`klarpdf.model.flattened_copy`).

**What it shows.** An item has a picture of itself in the file, and a viewer draws that. The picture can hold letters
that run on past the edge of a field, where nobody sees them. Those are left out.

**Tags.** A tag that stood for the item stands for what is drawn in its place (row ``tags-to-nothing``).

**Layers.** What is drawn for an item in a layer is in that layer too (row ``layer-on``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.redact_page import Applying, OutOfView
from klarpdf.model.shared_drawings import place_of, used_by

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator, Sequence

    from klarpdf.model.page_parts import Part

_mupdf = fitz.mupdf


# ---- what an item shows ----------------------------------------------------------------------------


def draw_into(page: fitz.Page, parts: Sequence[Part]) -> list[Part]:
    """Draw what each of ``parts``, the items on ``page``, shows into the page. :func:`take_off` then takes them off.
    Gives those that something was drawn for."""
    doc = page.parent
    pdf = _mupdf.pdf_document_from_fz_document(doc.this)
    own = _mupdf.pdf_new_indirect(pdf, page.xref, 0)
    drawn = [(part, drawing) for part in parts if (drawing := _what_shows(page, own, part)) is not None]
    if not drawn:
        return []
    # Other pages can have the same lists of names, and do not draw this.
    resources = _copy(pdf, _mupdf.pdf_dict_get_inheritable(own, _mupdf.pdf_new_name("Resources")))
    drawings, layers = (_copy(pdf, _mupdf.pdf_dict_gets(resources, key)) for key in ("XObject", "Properties"))
    written = []
    for part, drawing in drawn:
        shown = f"q {_placed(part)} cm /{_add_name(drawings, drawing)} Do Q"
        if (piece := _tag_with_page(pdf, own, part.object)) is not None:
            shown = f"/Span <</MCID {piece}>> BDC {shown} EMC"
        layer = _mupdf.pdf_dict_gets(part.object, "OC")
        if _mupdf.pdf_is_dict(layer):
            number = layer if _mupdf.pdf_is_indirect(layer) else _mupdf.pdf_add_object(pdf, layer)
            shown = f"/OC /{_add_name(layers, number)} BDC {shown} EMC"
        written.append(shown)
    _mupdf.pdf_dict_puts(resources, "XObject", drawings)
    if _mupdf.pdf_dict_len(layers):
        _mupdf.pdf_dict_puts(resources, "Properties", layers)
    _mupdf.pdf_dict_puts(own, "Resources", resources)
    page.wrap_contents()   # what the page's own instructions set and leave open ends with them
    contents = _mupdf.pdf_dict_gets(own, "Contents")
    all_of_it = _mupdf.pdf_new_array(pdf, 2)   # another page can have the same list
    for one in items_of(contents) if _mupdf.pdf_is_array(contents) else [contents]:
        if not _mupdf.pdf_is_null(one):
            _mupdf.pdf_array_push(all_of_it, one)
    _mupdf.pdf_array_push(all_of_it, _instructions(doc, pdf, "\n".join(written)))
    _mupdf.pdf_dict_puts(own, "Contents", all_of_it)
    return [part for part, _drawing in drawn]


def _what_shows(page: fitz.Page, own: Any, part: Part) -> Any:
    """The drawing of what ``part`` shows, or ``None`` when it shows nothing."""
    drawing = _mupdf.pdf_annot_ap(part.annot)
    if _mupdf.pdf_is_null(drawing):   # a viewer makes one of its own, and so does MuPDF when it is asked to
        _mupdf.pdf_annot_request_synthesis(part.annot)
        _mupdf.pdf_update_annot(part.annot)
        drawing = _mupdf.pdf_annot_ap(part.annot)
    if not _mupdf.pdf_is_stream(drawing):
        return None
    _mupdf.pdf_dict_puts(drawing, "Subtype", _mupdf.pdf_new_name("Form"))   # some files leave this out
    # For a moment, the page draws this and nothing else.
    pdf = _mupdf.pdf_get_bound_document(own)
    before = {key: _mupdf.pdf_dict_gets(own, key) for key in ("Contents", "Resources")}
    names = _mupdf.pdf_new_dict(pdf, 1)
    _mupdf.pdf_dict_puts(names, "Shown", drawing)
    resources = _mupdf.pdf_new_dict(pdf, 1)
    _mupdf.pdf_dict_puts(resources, "XObject", names)
    _mupdf.pdf_dict_puts(own, "Resources", resources)
    _mupdf.pdf_dict_puts(own, "Contents", _instructions(page.parent, pdf, f"q {_placed(part)} cm /Shown Do Q"))
    unseen = OutOfView(page)
    if unseen.any_letter:
        Applying(page.parent).cut(page, unseen)
        drawing = next((use.object for use in used_by(own).inner), None)
    for key, value in before.items():
        _mupdf.pdf_dict_puts(own, key, value)
    return drawing


def _placed(part: Part) -> str:
    """How the drawing of ``part`` is moved and scaled on the page."""
    move = _mupdf.pdf_annot_transform(part.annot)
    return " ".join(f"{one:.6f}" for one in (move.a, move.b, move.c, move.d, move.e, move.f))


def _copy(pdf: Any, names: Any) -> Any:
    return _mupdf.pdf_copy_dict(names) if _mupdf.pdf_is_dict(names) else _mupdf.pdf_new_dict(pdf, 1)


def _add_name(names: Any, what: Any) -> str:
    """Add ``what`` to a page's list of ``names``, and give its new name."""
    number = _mupdf.pdf_dict_len(names)
    while not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(names, f"Flat{number}")):
        number += 1
    _mupdf.pdf_dict_puts(names, f"Flat{number}", what)
    return f"Flat{number}"


def _instructions(doc: fitz.Document, pdf: Any, text: str) -> Any:
    """A new part of a page's instructions."""
    xref = int(doc.get_new_xref())
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, text.encode())
    return _mupdf.pdf_new_indirect(pdf, xref, 0)


def items_of(array: Any) -> Iterator[Any]:
    """What is in one of the file's lists."""
    yield from (_mupdf.pdf_array_get(array, n) for n in range(_mupdf.pdf_array_len(array)))


# ---- its tag ---------------------------------------------------------------------------------------


def _tag_with_page(pdf: Any, own: Any, item: Any) -> int | None:
    """Have the tag of ``item`` stand for a piece of the page ``own`` in its place. Gives the number of that piece, or
    ``None`` for an item with no tag."""
    tree = _mupdf.pdf_dict_getp(_mupdf.pdf_trailer(pdf), "Root/StructTreeRoot/ParentTree")
    tag = _under_number(tree, _mupdf.pdf_dict_gets(item, "StructParent"))
    if not _mupdf.pdf_is_dict(tag):
        return None
    pieces = _under_number(tree, _mupdf.pdf_dict_gets(own, "StructParents"))
    if not _mupdf.pdf_is_array(pieces):   # nothing in the page itself has a tag yet
        pieces = _mupdf.pdf_new_array(pdf, 1)
        _mupdf.pdf_dict_puts(own, "StructParents", _mupdf.pdf_new_int(_add_last(tree, pieces)))
    piece = int(_mupdf.pdf_array_len(pieces))
    _mupdf.pdf_array_push(pieces, tag)
    here = _mupdf.pdf_dict_gets(tag, "Pg")
    if _mupdf.pdf_is_null(here):
        _mupdf.pdf_dict_puts(tag, "Pg", own)
    if _mupdf.pdf_is_null(here) or _mupdf.pdf_to_num(here) == _mupdf.pdf_to_num(own):
        stands_for = _mupdf.pdf_new_int(piece)
    else:
        stands_for = _mupdf.pdf_new_dict(pdf, 3)
        for name, value in (("Type", _mupdf.pdf_new_name("MCR")), ("Pg", own), ("MCID", _mupdf.pdf_new_int(piece))):
            _mupdf.pdf_dict_puts(stands_for, name, value)
    parts = _mupdf.pdf_dict_gets(tag, "K")
    if not _mupdf.pdf_is_array(parts):
        _mupdf.pdf_dict_puts(tag, "K", stands_for)
    for n, part in enumerate(items_of(parts)):
        if place_of(_mupdf.pdf_dict_gets(part, "Obj")) == place_of(item):
            _mupdf.pdf_array_put(parts, n, stands_for)
    return piece


def _under_number(tree: Any, number: Any) -> Any:
    """What ``tree`` has under ``number``, or nothing when there is no number."""
    return _mupdf.pdf_lookup_number(tree, _mupdf.pdf_to_int(number)) if _mupdf.pdf_is_int(number) else number


def _add_last(tree: Any, value: Any) -> int:
    """Add ``value`` to a list that the file finds things in by number, after all that are there. Gives its number."""
    parts = _mupdf.pdf_dict_gets(tree, "Kids")
    if _mupdf.pdf_array_len(parts):
        number = _add_last(_mupdf.pdf_array_get(parts, _mupdf.pdf_array_len(parts) - 1), value)
    else:
        pairs = _mupdf.pdf_dict_gets(tree, "Nums")
        number = _mupdf.pdf_to_int(_mupdf.pdf_array_get(pairs, _mupdf.pdf_array_len(pairs) - 2)) + 1
        _mupdf.pdf_array_push(pairs, _mupdf.pdf_new_int(number))
        _mupdf.pdf_array_push(pairs, value)
    limits = _mupdf.pdf_dict_gets(tree, "Limits")
    if _mupdf.pdf_is_array(limits):
        _mupdf.pdf_array_put(limits, 1, _mupdf.pdf_new_int(number))
    return number


# ---- taking it off ---------------------------------------------------------------------------------


def take_off(items: Any, places: set[int]) -> None:
    """Take the ones at ``places`` (:func:`~klarpdf.model.shared_drawings.place_of`) out of ``items``, a page's list."""
    _drop(items, lambda item: place_of(item) in places)


def fields_of(holder: Any, key: str = "Fields") -> Iterator[Any]:
    """The form fields in ``holder``, the form itself or a field. A field that others are in is not one of them."""
    for field in items_of(_mupdf.pdf_dict_gets(holder, key)):
        kids = list(items_of(_mupdf.pdf_dict_gets(field, "Kids")))
        if any(not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(kid, "T")) for kid in kids):
            yield from fields_of(field, "Kids")
        else:
            yield field


def forget_fields(form: Any, goes: Callable[[Any], bool]) -> None:
    """Take each field that ``goes`` out of the ``form``."""
    gone: set[int] = set()

    def drop(field: Any) -> bool:
        kids = _mupdf.pdf_dict_gets(field, "Kids")
        if not goes(field):
            if not _mupdf.pdf_array_len(kids):
                return False
            _drop(kids, drop)
            if _mupdf.pdf_array_len(kids):
                return False
        gone.add(place_of(field))
        return True

    _drop(_mupdf.pdf_dict_gets(form, "Fields"), drop)
    _drop(_mupdf.pdf_dict_gets(form, "CO"), lambda field: place_of(field) in gone)


def _drop(array: Any, goes: Callable[[Any], bool]) -> None:
    for n in reversed(range(_mupdf.pdf_array_len(array))):
        if goes(_mupdf.pdf_array_get(array, n)):
            _mupdf.pdf_array_delete(array, n)
