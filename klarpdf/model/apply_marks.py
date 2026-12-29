"""Applies all the marks of a document, and says what else that does to it (M215.4).

A mark can lie over more than the page's own content: a comment, a text box, a form field, the picture of a signature.
``docs/redaction-scope.md`` says what happens to each (rows ``comments`` to ``signatures``):

* A text box, a stamp, a drawn shape and a form field are flattened first (:mod:`klarpdf.model.flatten`), and then cut
  as page content is. A field goes on every page that has a copy of it.
* A sticky note, a highlight and the file attached to a page go as a whole, with their text. So does anything that does
  not show, because it is hidden or its layer is off. Nothing is drawn for these.
* The replies to an item go with it.
* Redaction marks that the file already holds are applied too, with the words that they ask for
  (:mod:`klarpdf.model.mark_words`).
* A signature is valid only while no byte of the file changes. So every signature goes, wherever the marks are.

**Saying it first.** The reader agrees to all this before it happens. So a caller applies the marks to a copy of the
document, shows what :func:`apply_marks` gives, and writes the copy when the reader agrees. Then what KlarPDF says and
what it does cannot differ.
"""

from __future__ import annotations

from itertools import repeat
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.crops import from_file
from klarpdf.model.flatten import draw_into, forget_fields, items_of, take_off
from klarpdf.model.mark_words import Looks, colour_of, own_drawing
from klarpdf.model.page_items import (
    break_seals,
    field_name,
    form_of,
    is_sealed,
    kind_of,
    list_of,
    number_items,
    of_kind,
    signers,
)
from klarpdf.model.page_parts import parts_of
from klarpdf.model.pymupdf_constants import (
    PDF_ANNOT_FILE_ATTACHMENT,
    PDF_ANNOT_HIGHLIGHT,
    PDF_ANNOT_REDACT,
    PDF_ANNOT_SQUIGGLY,
    PDF_ANNOT_STRIKE_OUT,
    PDF_ANNOT_TEXT,
    PDF_ANNOT_UNDERLINE,
)
from klarpdf.model.redact_page import BLACK, GO_WHOLE, WHITE, Applying, Area, moved
from klarpdf.model.redaction_marks import overlap
from klarpdf.model.shared_drawings import place_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Mapping, Sequence

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: The items that go and leave nothing on the page.
_NOT_DRAWN = frozenset((PDF_ANNOT_TEXT, PDF_ANNOT_FILE_ATTACHMENT, PDF_ANNOT_REDACT, PDF_ANNOT_HIGHLIGHT,
                        PDF_ANNOT_UNDERLINE, PDF_ANNOT_SQUIGGLY, PDF_ANNOT_STRIKE_OUT))


class Item(NamedTuple):
    """A comment, a text box, a form field or another item that a mark takes off its page."""

    #: The PDF's own name for what it is: ``Text`` for a sticky note, ``FreeText``, ``Stamp``, ``Widget`` for a field.
    kind: str
    #: Its text: the note, or the name of the field.
    text: str
    #: The pages it is on, counted from 0.
    pages: tuple[int, ...]


class Applied(NamedTuple):
    """What applying the marks does besides removing what is under them."""

    #: The items that are drawn into the page.
    flattened: tuple[Item, ...] = ()
    #: The items that go, and nothing is drawn for them.
    removed: tuple[Item, ...] = ()
    #: How many redaction marks the file held before.
    marks_in_file: int = 0
    #: Who signed the file, one for each signature. Empty text for one that gives no name.
    signed_by: tuple[str, ...] = ()
    #: The file had extensions for Adobe Reader. They are sealed like a signature, and go like one.
    reader_extensions: bool = False
    #: A field was flattened in a form that keeps a second copy of its answers, which stays (row ``xfa-data``).
    answers_kept: bool = False
    #: The descriptions of pictures that "Picture, partly redacted" takes the place of, each with its pages.
    descriptions: tuple[tuple[str, tuple[int, ...]], ...] = ()
    #: For each stored picture that a mark cuts, the pages where one does, and the others that still show all of it.
    pictures: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...] = ()
    #: The shapes that cross the edge of a mark and are left whole: the page, and the box on it.
    left_whole: tuple[tuple[int, Box], ...] = ()


def apply_marks(doc: fitz.Document, marks: Mapping[int, Sequence[Area]]) -> Applied:
    """Apply ``marks`` to ``doc``, and the redaction marks it holds. ``marks`` has the areas on each page, counted from
    0. No page of ``doc`` may be in use. What went can be in the file still, until it is written without the parts that
    nothing uses."""
    items = _Items(doc, marks)
    if not items.areas:
        return Applied()
    applying = Applying(doc)
    items.settle()
    applying.gone |= items.gone
    left = [(number, box) for number, areas in sorted(items.areas.items()) for box in applying.page(doc[number], areas)]
    settled = applying.finish()
    return Applied(tuple(items.flattened), tuple(items.removed), items.marks_in_file, items.signed_by,
                   items.reader_extensions, items.answers_kept, settled.descriptions, settled.pictures, tuple(left))


def all_marks(doc: fitz.Document, marks: Mapping[int, Sequence[Area]]) -> tuple[dict[int, list[Area]], int]:
    """``marks`` and the redaction marks that ``doc`` holds, by page, and how many it holds."""
    areas = {number: list(here) for number, here in marks.items() if here}
    in_file = 0
    looks = Looks()
    for number in range(doc.page_count):
        for part in of_kind(doc, number, "Redact"):
            in_file += 1
            to_file = from_file(part.page)
            to_file.invert()
            shapes = [shape for _box, shape in part.shapes()]
            asked = looks.on(part.object, [moved(shape, to_file) for shape in shapes])
            fill = _fill_of(part)
            areas.setdefault(number, []).extend(Area(*one) for one in zip(shapes, repeat(fill), asked))
    looks.finish()
    return areas, in_file


class _Items:
    """The items of ``doc`` that the ``marks`` take off its pages."""

    def __init__(self, doc: fitz.Document, marks: Mapping[int, Sequence[Area]]) -> None:
        self._doc = doc
        self._form = form_of(doc)
        self.areas, self.marks_in_file = all_marks(doc, marks)
        #: The fields that go, each with the pages it is on and whether it shows on one.
        self._fields: dict[str, tuple[list[int], list[bool]]] = {}
        self.flattened: list[Item] = []
        self.removed: list[Item] = []
        self.signed_by: tuple[str, ...] = ()
        self.reader_extensions = False
        self.answers_kept = False
        #: The numbers of the items that went.
        self.gone: set[int] = set()

    def settle(self) -> None:
        """Draw into the pages what is to stay of the items, and take the items out of the file."""
        number_items(self._doc)
        for number in self.areas:
            for part in of_kind(self._doc, number, "Widget"):
                if self._touched(number, part):
                    self._fields[field_name(part.object)] = [], []
        self.answers_kept = bool(self._fields) and not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(self._form, "XFA"))
        signatures = signers(self._doc)
        self.signed_by = tuple(signatures.values())
        self._fields |= {name: ([], []) for name in signatures}
        for number in range(self._doc.page_count):
            if number in self.areas or self._fields:
                self._settle_page(number)
        for name, (pages, shown) in self._fields.items():
            if name not in signatures:
                item = Item("Widget", name, tuple(dict.fromkeys(pages)))
                (self.flattened if any(shown) else self.removed).append(item)
        forget_fields(self._form, lambda field: field_name(field) in self._fields)
        self.reader_extensions = is_sealed(self._doc)
        break_seals(self._doc)

    def _settle_page(self, number: int) -> None:
        page = self._doc[number]
        parts = [part for part in parts_of(page) if part.annot is not None and kind_of(part) not in GO_WHOLE]
        going = [part for part in parts if self._goes(number, part)]
        if not going:
            return
        drawn = []
        for part in going:
            shows = part.on_screen and _mupdf.pdf_annot_type(part.annot) not in _NOT_DRAWN
            if shows:
                drawn.append(part)
            if part.kind == "field":
                pages, shown = self._fields[field_name(part.object)]
                pages.append(number)
                shown.append(shows)
            elif kind_of(part) != "Redact":
                (self.flattened if shows else self.removed).append(item_of(part))
        draw_into(page, drawn)
        places = {place_of(part.object) for part in going}
        items = list_of(self._doc, number)
        everything = [*items_of(items)]
        while more := [one for one in everything if place_of(one) not in places and _goes_with(one, places)]:
            places.update(map(place_of, more))
            replies = {place_of(one) for one in more}
            self.removed += [item_of(part) for part in parts if place_of(part.object) in replies]
        self.gone.update(int(_mupdf.pdf_to_num(one)) for one in everything if place_of(one) in places)
        take_off(items, places)

    def _goes(self, number: int, part: Part) -> bool:
        if part.kind == "field":
            return field_name(part.object) in self._fields
        return kind_of(part) == "Redact" or self._touched(number, part)

    def _touched(self, number: int, part: Part) -> bool:
        """Does a mark touch the item, or one of the words it is on?"""
        return any(overlap(shape, area.outline) for _box, shape in part.shapes() for area in self.areas.get(number, ()))


def item_of(part: Part) -> Item:
    """How :class:`Applied` names ``part``, unless it is a form field."""
    return Item(kind_of(part), part.text("Contents"), (part.page.number or 0,))


def _goes_with(item: Any, places: set[int]) -> bool:
    """Is ``item`` a reply to one of the items at ``places``, or the window that one opens in? One that is only grouped
    with it is an item of its own (ISO 32000-1, table 170)."""
    if place_of(_mupdf.pdf_dict_gets(item, "Parent")) in places:
        return bool(_mupdf.pdf_to_name(_mupdf.pdf_dict_gets(item, "Subtype")) == "Popup")
    return (place_of(_mupdf.pdf_dict_gets(item, "IRT")) in places
            and _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(item, "RT")) != "Group")


def _fill_of(mark: Part) -> tuple[float, ...]:
    """The colour of the bar for a redaction mark in the file. A mark that asks for none gets KlarPDF's own, so that a
    reader sees where something is gone. A drawing of its own takes the place of the colour, and lies on white."""
    return WHITE if own_drawing(mark.object) is not None else colour_of(mark.object) or BLACK
