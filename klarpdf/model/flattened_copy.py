"""A flattened copy of a document: what a page shows of its fields and other items becomes part of the page (M218.2).

``docs/redaction-scope.md`` decides what becomes of each kind of item, in its Flatten column. In short:

* What shows on the screen is drawn into the page (:mod:`klarpdf.model.flatten`), and the item goes.
* A sticky note goes, with its icon, and so does the note on any other item.
* An item that does not show goes. Nothing is drawn for it.
* What is in a layer that is off stays as it was.
* A file attached to a place on a page is attached to the whole document from then on.
* The signatures go, and so does the second copy of a form's answers. Every link stays.

**Redaction marks are applied first**, and that file is checked, as in every redaction
(:class:`~klarpdf.model.redacted_copy.RedactedCopy`). A caller shows the reader what is in
:attr:`FlattenedCopy.applied`, and writes the copy when they agree.

**A clean file.** It is always written whole. What nothing points to any more is left out of it, and that is checked in
the file as it was written. It keeps the lock that the document has.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.apply_marks import Applied
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.find_text import touches
from klarpdf.model.flatten import draw_into, fields_of, forget_fields, items_of, take_off
from klarpdf.model.page_items import (
    break_seals,
    catalog_of,
    field_name,
    form_of,
    is_sealed,
    kind_of,
    list_of,
    name_of_kind,
    number_items,
    runs_a_script,
    signers,
)
from klarpdf.model.page_parts import parts_of
from klarpdf.model.redact_page import Applying
from klarpdf.model.redacted_copy import RedactedCopy
from klarpdf.model.redaction_checks import faults_in_file
from klarpdf.model.shared_drawings import place_of
from klarpdf.model.virtual_document import VirtualDocument

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator, Sequence

    from klarpdf.model.apply_marks import Item
    from klarpdf.model.page_parts import Part
    from klarpdf.model.redaction_checks import Fault
    from klarpdf.model.tuples import Box

_mupdf = fitz.mupdf
#: What the reader calls each kind of item.
FlatKind = Literal["form field", "text box", "highlight", "underline", "strikeout", "stamp", "drawn shape", "paperclip",
                   "video", "sound", "3D model", "note", "other annotation"]
_KINDS: dict[str, FlatKind] = {
    "Widget": "form field", "FreeText": "text box", "Highlight": "highlight", "Underline": "underline",
    "Squiggly": "underline", "StrikeOut": "strikeout", "Stamp": "stamp", "Line": "drawn shape", "Square": "drawn shape",
    "Circle": "drawn shape", "Polygon": "drawn shape", "PolyLine": "drawn shape", "Ink": "drawn shape",
    "Caret": "drawn shape", "FileAttachment": "paperclip", "Screen": "video", "Movie": "video", "RichMedia": "video",
    "Sound": "sound", "3D": "3D model", "Text": "note",
}
#: The kinds that a redaction mark removes whole, although a page can show them.
_GO_UNDER_A_MARK = ("highlight", "underline", "strikeout", "paperclip", "note")


class Thing(NamedTuple):
    """Something that Flatten changed or left."""

    kind: FlatKind
    #: The name of a field or of a file, or the text of another item.
    text: str
    #: Its pages, counted from 0. A field can be on several, or on none.
    pages: tuple[int, ...]


class Flattened(NamedTuple):
    """What Flatten changed."""

    #: What is part of the pages now.
    shown: tuple[Thing, ...] = ()
    #: What was removed because no page showed it.
    unseen: tuple[Thing, ...] = ()
    #: What was left as it was, because its layer is off.
    in_layers_off: tuple[Thing, ...] = ()
    #: The notes that were removed: sticky notes, and those on other items.
    notes: tuple[Thing, ...] = ()
    #: The files that are attached to the whole document now, and were attached to a page.
    files: tuple[Thing, ...] = ()
    #: The fields that ran a script.
    scripts: tuple[Thing, ...] = ()
    #: The form kept a second copy of its answers.
    second_copy: bool = False
    #: Who had signed the file, one for each signature. Empty text for one that gives no name.
    signed_by: tuple[str, ...] = ()
    #: The file had extensions for Adobe Reader.
    reader_extensions: bool = False
    #: How many redaction marks were applied, and the shapes that cross the edge of one and are left whole.
    marks: int = 0
    left_whole: tuple[tuple[int, Box], ...] = ()

    @property
    def nothing(self) -> bool:
        """Whether nothing in the file had to be flattened."""
        return self._replace(in_layers_off=()) == Flattened()


class NotClean(Exception):
    """A check found something in the new file, and the file is gone. As text, it is what each check found."""

    def __init__(self, faults: Sequence[Fault]) -> None:
        super().__init__(" ".join(fault.sentence for fault in faults))


class FlattenedCopy:
    """A flattened copy of ``vdoc``, as it is now. All its redaction marks are applied, also those that the file
    holds."""

    def __init__(self, vdoc: VirtualDocument) -> None:
        self._vdoc = vdoc
        self._redacted = RedactedCopy(vdoc)
        #: How many redaction marks are applied.
        self.marks = self._redacted.own_marks + self._redacted.applied.marks_in_file
        #: What the reader has to agree to first: what applying the marks does, and that the signatures go. The second
        #: copy of a form's answers is not in it, because Flatten removes that.
        self.applied = self._redacted.applied._replace(answers_kept=False) if self.marks else Applied(
            signed_by=tuple(signers(self._redacted.doc).values()), reader_extensions=is_sealed(self._redacted.doc))

    @property
    def asks_first(self) -> bool:
        """Whether the reader has to agree before the copy is written."""
        return bool(self.marks or self.applied.signed_by or self.applied.reader_extensions)

    def write(self, path: str) -> Flattened:
        """Write the copy to ``path``. Raises :class:`NotClean`, or
        :class:`~klarpdf.model.redacted_copy.NotRedacted`, when a check finds something, and no file is left there
        then."""
        try:
            if not self.marks:
                return _write(self._vdoc, self._redacted.doc, path)
            self._redacted.write(path)
            clean = VirtualDocument.from_path(path, lambda _path, again: None if again else self._vdoc.password)
            try:
                doc = PyMuPDFEngine().render_output(clean)
            finally:
                clean.close()
            try:
                return _with_marks(_write(clean, doc, path), self.applied, self.marks)
            finally:
                doc.close()
        except BaseException:
            Path(path).unlink(missing_ok=True)
            raise

    def close(self) -> None:
        self._redacted.close()


def _write(vdoc: VirtualDocument, doc: fitz.Document, path: str) -> Flattened:
    """Flatten ``doc``, which holds what a save of ``vdoc`` would write, and write it to ``path``."""
    done = flatten_all(doc)
    doc.save(path, **PyMuPDFEngine().save_keywords(vdoc))
    if faults := faults_in_file(Path(path).read_bytes(), vdoc.password):
        raise NotClean(faults)
    return done


# ---- the document ----------------------------------------------------------------------------------


def flatten_all(doc: fitz.Document) -> Flattened:
    """Flatten all of ``doc``. It has no redaction marks. No page of it may be in use."""
    number_items(doc)
    applying = Applying(doc)
    form = form_of(doc)
    found = _Found(doc, form)
    for number in range(doc.page_count):
        applying.gone |= found.on_page(number)
    done = found.all()._replace(
        second_copy=not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(form, "XFA")), signed_by=tuple(signers(doc).values()),
        reader_extensions=is_sealed(doc))
    if _mupdf.pdf_is_dict(form):
        forget_fields(form, lambda field: not found.stays(field))
        _mupdf.pdf_dict_dels(form, "XFA")
        if not _mupdf.pdf_array_len(_mupdf.pdf_dict_gets(form, "Fields")):
            _mupdf.pdf_dict_dels(catalog_of(doc), "AcroForm")
    break_seals(doc)
    applying.finish()
    return done


class _Found:
    """The items of ``doc``, as Flatten takes them off its pages."""

    def __init__(self, doc: fitz.Document, form: Any) -> None:
        self._doc = doc
        #: The names of all the fields in the form.
        self._names = {field_name(field) for field in fields_of(form)}
        self._stay: set[int] = set()
        self._things: dict[str, list[Thing]] = defaultdict(list)
        #: For each field: its pages, and whether it shows on one.
        self._fields: dict[str, tuple[list[int], list[bool]]] = defaultdict(lambda: ([], []))
        self._scripts: set[str] = set()
        self._files = _Files(doc)

    def on_page(self, number: int) -> set[int]:
        """Draw what the items on page ``number`` show into it, and take them off. Gives their numbers."""
        items = list_of(self._doc, number)
        if all(name_of_kind(item) == "Link" for item in items_of(items)):
            return set()
        page = self._doc[number]
        going = []
        for part in parts_of(page):
            if part.annot is None or kind_of(part) in ("Link", "Popup"):
                continue
            if part.in_a_layer_that_is_off():
                self._stay.add(place_of(part.object))
                self._things["in_layers_off"].append(self._thing(part))
            else:
                going.append(part)
        drawn = {place_of(part.object) for part in draw_into(page, [part for part in going if _shows(part)])}
        for part in going:
            self._note(part, shows=place_of(part.object) in drawn)
        gone = {place_of(item) for item in items_of(items) if self._goes(item)}
        numbers = {int(_mupdf.pdf_to_num(item)) for item in items_of(items)
                   if _mupdf.pdf_is_dict(item) and place_of(item) in gone}   # an entry can point to nothing
        for item in items_of(items):   # a reply that stays, to a comment that goes
            comment = _mupdf.pdf_dict_gets(item, "IRT")
            if _mupdf.pdf_is_dict(comment) and place_of(comment) in gone:
                _mupdf.pdf_dict_dels(item, "IRT")
        take_off(items, gone)
        return numbers

    def _goes(self, item: Any) -> bool:
        if name_of_kind(item) == "Popup":
            item = _mupdf.pdf_dict_gets(item, "Parent")
        return name_of_kind(item) != "Link" and place_of(item) not in self._stay

    def _note(self, part: Part, *, shows: bool) -> None:
        """Note what became of ``part``."""
        thing = self._thing(part)
        if thing.kind == "form field":
            pages, shown = self._fields[thing.text]
            pages += thing.pages
            shown.append(shows)
            if runs_a_script(part.object):
                self._scripts.add(thing.text)
        elif thing.kind != "note":
            self._things["shown" if shows else "unseen"].append(thing)
        if thing.kind == "paperclip" and (name := self._files.move(_mupdf.pdf_dict_gets(part.object, "FS"))):
            self._things["files"].append(thing._replace(text=name))
        if _has_a_note(thing):
            self._things["notes"].append(thing)

    def stays(self, field: Any) -> bool:
        """Does ``field`` have a box in a layer that is off?"""
        return place_of(field) in self._stay or any(map(self.stays, items_of(_mupdf.pdf_dict_gets(field, "Kids"))))

    def _thing(self, part: Part) -> Thing:
        text = self._name(part.object) if part.kind == "field" else part.text("Contents")
        return Thing(_KINDS.get(kind_of(part), "other annotation"), text, (part.page.number or 0,))

    def _name(self, field: Any) -> str:
        """The name of ``field`` as the reader knows it. A field with a box on two pages becomes two fields when a page
        has moved (#689). PyMuPDF then adds the number of its object to the name of the second: ``applicant [60]``."""
        name, one = field_name(field), field
        while _mupdf.pdf_is_dict(one):
            first = name.removesuffix(f" [{_mupdf.pdf_to_num(one)}]")
            if first != name and first in self._names:
                return first
            one = _mupdf.pdf_dict_gets(one, "Parent")
        return name

    def all(self) -> Flattened:
        """Everything that was found."""
        in_layers_off = {thing.text for thing in self._things["in_layers_off"] if thing.kind == "form field"}
        for field in fields_of(form_of(self._doc)):
            if (name := self._name(field)) not in in_layers_off:
                self._fields.setdefault(name, ([], []))   # one that no page has
        for name, (pages, shown) in self._fields.items():
            thing = Thing("form field", name, tuple(dict.fromkeys(pages)))
            self._things["shown" if any(shown) else "unseen"].append(thing)
            if name in self._scripts:
                self._things["scripts"].append(thing)
        self._files.finish()
        found = {key: tuple(things) for key, things in self._things.items()}
        return Flattened(shown=found.get("shown", ()), unseen=found.get("unseen", ()), notes=found.get("notes", ()),
                         in_layers_off=found.get("in_layers_off", ()), files=found.get("files", ()),
                         scripts=found.get("scripts", ()))


def _has_a_note(thing: Thing) -> bool:
    """Has it a text of its own that no page shows? A text box keeps a copy of what it shows, and a file, a video and a
    sound have a description."""
    return thing.kind == "note" or bool(thing.text.strip()) and thing.kind not in (
        "form field", "text box", "paperclip", "video", "sound", "3D model")


def _shows(part: Part) -> bool:
    """Is ``part`` something that a page shows, and is it to be drawn? A sticky note's icon is not."""
    shapes = part.shapes()
    return (part.on_screen and kind_of(part) != "Text" and touches(shapes, part.shown)
            and all(x0 < x1 and y0 < y1 for (x0, y0, x1, y1), _outline in shapes))


def _with_marks(done: Flattened, applied: Applied, marks: int) -> Flattened:
    """``done``, with what applying the marks did before."""
    shown: list[Thing] = []
    unseen: list[Thing] = []
    notes: list[Thing] = []
    for items, into in ((applied.flattened, shown), (applied.removed, unseen)):
        for item in items:
            thing = _of(item)
            if into is shown or thing.kind not in _GO_UNDER_A_MARK:
                into.append(thing)
            if _has_a_note(thing):
                notes.append(thing)
    return done._replace(shown=(*shown, *done.shown), unseen=(*unseen, *done.unseen), notes=(*notes, *done.notes),
                         signed_by=applied.signed_by, reader_extensions=applied.reader_extensions, marks=marks,
                         left_whole=applied.left_whole)


def _of(item: Item) -> Thing:
    return Thing(_KINDS.get(item.kind, "other annotation"), item.text, item.pages)


# ---- the attached files ----------------------------------------------------------------------------


class _Files:
    """The files that are attached to all of ``doc``. The document keeps them in a list with a name for each, in the
    order of the names. The list can be in several parts."""

    def __init__(self, doc: fitz.Document) -> None:
        self._doc = doc
        self._pdf = _mupdf.pdf_document_from_fz_document(doc.this)
        self._names = _mupdf.pdf_dict_getp(catalog_of(doc), "Names/EmbeddedFiles")
        self._held = dict(_pairs(self._names, set()))
        self._moved = False

    def move(self, about: Any) -> str:
        """Attach the file that ``about`` describes to the whole document. Gives its name, or nothing when there is no
        file in it. Two files with the same name both stay."""
        if not _mupdf.pdf_dict_len(_mupdf.pdf_dict_gets(about, "EF")):
            return ""
        texts = (_mupdf.pdf_to_text_string(_mupdf.pdf_dict_gets(about, key)) for key in ("UF", "F"))
        name = next(filter(None, texts), "file")
        if place_of(about) not in map(place_of, self._held.values()):
            key, count = name, 1
            while key in self._held:
                count += 1
                key = f"{name} ({count})"
            self._held[key] = about if _mupdf.pdf_is_indirect(about) else _mupdf.pdf_add_object(self._pdf, about)
            self._moved = True
        return name

    def finish(self) -> None:
        """Write the list, when a file has moved."""
        if not self._moved:
            return
        pairs = _mupdf.pdf_new_array(self._pdf, 2 * len(self._held))
        for key in sorted(self._held, key=_as_stored):
            _mupdf.pdf_array_push(pairs, _mupdf.pdf_new_text_string(key))
            _mupdf.pdf_array_push(pairs, self._held[key])
        files = _mupdf.pdf_new_dict(self._pdf, 1)
        _mupdf.pdf_dict_puts(files, "Names", pairs)
        catalog = catalog_of(self._doc)
        names = _mupdf.pdf_dict_gets(catalog, "Names")
        if not _mupdf.pdf_is_dict(names):
            names = _mupdf.pdf_new_dict(self._pdf, 1)
            _mupdf.pdf_dict_puts(catalog, "Names", names)
        _mupdf.pdf_dict_puts(names, "EmbeddedFiles", files)


def _pairs(names: Any, seen: set[int]) -> Iterator[tuple[str, Any]]:
    """Each name in a list of the file, and what it stands for."""
    if place_of(names) in seen:
        return
    seen.add(place_of(names))
    for part in items_of(_mupdf.pdf_dict_gets(names, "Kids")):
        yield from _pairs(part, seen)
    pairs = [*items_of(_mupdf.pdf_dict_gets(names, "Names"))]
    for key, value in zip(pairs[::2], pairs[1::2], strict=False):
        yield _mupdf.pdf_to_text_string(key), value


def _as_stored(name: str) -> bytes:
    """``name`` as the file stores it. Its lists are in the order of that."""
    return name.encode() if name.isascii() else b"\xfe\xff" + name.encode("utf-16-be")
