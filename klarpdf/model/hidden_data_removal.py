"""Take the kinds of hidden data that the reader ticked out of a file (M219.2).

:class:`klarpdf.model.hidden_data.HiddenData` has looked through the file. :func:`remove` takes out what it recorded,
for some kinds. The pages look as they did (``sanitize-keeps-the-look``), and what stays still works. A link by the name
of a place goes to that place itself before the names go. A total still adds up when the field checks stay.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model import redact_tags
from klarpdf.model.content_filter import drop_letters
from klarpdf.model.field_texts import _inherited
from klarpdf.model.flatten import forget_fields, items_of, take_off
from klarpdf.model.hidden_data import (
    BOOKMARKS,
    CHECKS,
    COMMENTS,
    FIELD_SCRIPTS,
    FILE_LINKS,
    FILES,
    FORM_DATA,
    LEFTOVERS,
    MEDIA_MARKS,
    OLD_FORM,
    PROPERTIES,
    SCRIPTS,
    is_a_password,
    kind_of_action,
)
from klarpdf.model.page_items import catalog_of, field_name, form_of, kind_of, list_of, name_of_kind
from klarpdf.model.pdf_objects import entries_of, every_object, get, is_there, name_in, object_of, text_in
from klarpdf.model.redact_page import Applying
from klarpdf.model.shared_drawings import place_of
from klarpdf.model.spelling import squeezed
from klarpdf.model.tag_tree import TagTree
from klarpdf.model.unseen import HIDDEN, ICONS, LAYERS, UnderNothing

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Collection

    from klarpdf.model.hidden_data import HiddenData
    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Quad

_mupdf = fitz.mupdf
#: What a mark keeps besides its text: its author, its dates, the window of its note, and what it answers.
_ABOUT_A_MARK = ("T", "M", "CreationDate", "Popup", "IRT", "RT", "Subj")
#: The pieces of a JPEG file that hold words: Exif and XMP, those of the press agencies, and a comment.
_WORDS_IN_JPEG = (0xE1, 0xED, 0xFE)
#: Where a picture, or a drawing that stands for another file, names that file.
_KEPT_OUTSIDE = ("F", "FFilter", "FDecodeParms", "OPI", "Ref")


def remove(data: HiddenData, doc: fitz.Document, kinds: Collection[str], gone: Collection[int],
           step: Callable[[float], None]) -> None:
    """Take ``kinds`` out of ``doc``, which ``data`` has looked through. ``gone`` are the numbers of the fields that are
    off the pages already. ``step`` is called again and again, with the part of the pages that is done, from 0 to 1."""
    _Removal(data, doc, kinds).run(gone, step)


def _names_one(rule: Any, layers: set[int]) -> bool:
    """Is ``rule``, which says when something shows, one of ``layers``, or does it name one of them?"""
    if _mupdf.pdf_to_num(rule) in layers:
        return True
    if _mupdf.pdf_is_array(rule):
        return any(_names_one(one, layers) for one in items_of(rule))
    return name_in(get(rule, "Type")) == "OCMD" and (
        _names_one(get(rule, "OCGs"), layers) or _names_one(get(rule, "VE"), layers))


def _drop(holder: Any, *keys: str) -> None:
    for key in keys if _mupdf.pdf_is_dict(holder) else ():
        _mupdf.pdf_dict_dels(holder, key)


class _Removal:
    def __init__(self, data: HiddenData, doc: fitz.Document, kinds: Collection[str]) -> None:
        self._data, self._doc, self._kinds = data, doc, kinds
        self._pdf = _mupdf.pdf_document_from_fz_document(doc.this)
        self._catalog = catalog_of(doc)

    def run(self, gone: Collection[int], step: Callable[[float], None]) -> None:
        if BOOKMARKS in self._kinds:
            self._settle_places()
        done = 0.0
        applying = Applying(self._doc, lambda: step(done))
        applying.gone |= set(gone)
        areas: dict[int, list[Quad]] = {}
        for xref in self._data.shots:
            step(done)
            if (stays := self._data.what_stays(xref, self._kinds)) is not None:
                areas[xref] = stays
        for number, page in enumerate(self._data.pages):
            done = number / len(self._data.pages)
            step(done)
            under = UnderNothing(self._doc[number], page, self._kinds, areas)
            if under.any:
                applying.cut(self._doc[number], under)
        applying.gone |= self._take_items_off()
        if COMMENTS in self._kinds:
            self._clear_marks()
        self._clean_actions()
        self._clean_form()
        self._clean_file()
        applying.finish()
        if LAYERS in self._kinds:
            self._remove_layers()

    # ---- the pages

    def _settle_places(self) -> None:
        """A link by the name of a place goes to that place itself from here on."""
        for number in range(self._doc.page_count):
            for item in items_of(list_of(self._doc, number)):
                for holder, key in ((item, "Dest"), (get(item, "A"), "D")):
                    named = get(holder, key)
                    if _mupdf.pdf_is_string(named) or _mupdf.pdf_is_name(named):
                        place = _mupdf.pdf_lookup_dest(self._pdf, named)
                        place = get(place, "D") if _mupdf.pdf_is_dict(place) else place
                        if _mupdf.pdf_is_array(place):
                            _mupdf.pdf_dict_puts(holder, key, _mupdf.pdf_copy_array(place))

    def _take_items_off(self) -> set[int]:
        """Take the marks and the videos that go off their pages, with the windows of their notes. Gives their
        numbers."""
        links = {number for kind in self._kinds for number in self._data.items.get(kind, ())
                 if name_of_kind(object_of(self._doc, number)) == "Link"}
        numbers = {number for kind in self._kinds for number in self._data.items.get(kind, ())} - links
        for number in range(self._doc.page_count):
            items = list_of(self._doc, number)
            going = set()
            for item in items_of(items):
                if name_of_kind(item) == "Link" and int(_mupdf.pdf_to_num(item)) in links:
                    if not self._purge(item, "A") and not is_there(get(item, "Dest")):
                        numbers.add(int(_mupdf.pdf_to_num(item)))
                is_window = name_of_kind(item) == "Popup"
                if _mupdf.pdf_to_num(item) in numbers or is_window and (
                        COMMENTS in self._kinds or _mupdf.pdf_to_num(get(item, "Parent")) in numbers):
                    going.add(place_of(item))
                elif _mupdf.pdf_to_num(get(item, "IRT")) in numbers:
                    _drop(item, "IRT")
            take_off(items, going)
        return numbers

    def _clear_marks(self) -> None:
        """Take the notes, the authors and the dates off the marks that stay."""
        for number, page in enumerate(self._data.pages):
            left = {int(_mupdf.pdf_to_num(item)) for item in items_of(list_of(self._doc, number))}
            for part in page.over:
                if part.xref not in left or part.kind == "field":
                    continue
                _drop(part.object, *_ABOUT_A_MARK)
                if part.in_a_layer_that_is_off() or kind_of(part) in (*MEDIA_MARKS, *ICONS):
                    continue   # its text belongs to the kind that it is in
                if kind_of(part) != "FreeText":
                    _drop(part.object, "Contents", "RC")
                    continue
                drawn = page.text_of(part)[0]
                if squeezed(drawn) != squeezed(part.text("Contents")):
                    _drop(part.object, "RC")
                    _mupdf.pdf_dict_puts(part.object, "Contents", _mupdf.pdf_new_text_string(drawn))

    # ---- what runs something

    def _purge(self, holder: Any, key: str) -> bool:
        """Take the actions of the kinds that go out of what ``holder`` does at ``key``. Says whether any is left."""
        action = get(holder, key)
        if _mupdf.pdf_is_array(action):   # several that follow
            for n in reversed(range(_mupdf.pdf_array_len(action))):
                if kind_of_action(_mupdf.pdf_array_get(action, n)) in self._kinds:
                    _mupdf.pdf_array_delete(action, n)
            if not _mupdf.pdf_array_len(action):
                _drop(holder, key)
            return bool(_mupdf.pdf_array_len(action))
        seen: set[int] = set()
        while _mupdf.pdf_is_dict(action) and place_of(action) not in seen:
            seen.add(place_of(action))
            if kind_of_action(action) not in self._kinds:
                self._purge(action, "Next")
                return True
            action = get(action, "Next")
            if not _mupdf.pdf_is_dict(action):
                _drop(holder, key)
                return False
            _mupdf.pdf_dict_puts(holder, key, action)
        return False

    def _clean_actions(self) -> None:
        self._purge(self._catalog, "OpenAction")
        self._purge_bookmarks(get(self._catalog, "Outlines", "First"))
        if SCRIPTS in self._kinds:
            _drop(self._catalog, "AA")
            for number in range(self._doc.page_count):
                _drop(object_of(self._doc, self._doc.page_xref(number)), "AA")
            for one in self._data.pressed:
                self._purge(one, "A")
                self._drop_events(one, [key for key, _action in entries_of(get(one, "AA")) if key not in CHECKS])
        scripts = entries_of(_mupdf.pdf_load_name_tree(self._pdf, _mupdf.pdf_new_name("JavaScript")))
        left = [(name, action) for name, action in scripts if
                (FIELD_SCRIPTS if name in self._data.kept_scripts else SCRIPTS) not in self._kinds]
        if len(left) < len(scripts):
            self._write_scripts(left)

    @staticmethod
    def _drop_events(holder: Any, keys: Collection[str]) -> None:
        """Take out what ``holder`` does at these events."""
        events = get(holder, "AA")
        _drop(events, *keys)
        if not _mupdf.pdf_dict_len(events):
            _drop(holder, "AA")

    def _purge_bookmarks(self, first: Any) -> None:
        waiting, seen = [first], set()
        while waiting:
            one = waiting.pop()
            if _mupdf.pdf_is_dict(one) and place_of(one) not in seen:
                seen.add(place_of(one))
                self._purge(one, "A")
                waiting += [get(one, "Next"), get(one, "First")]

    def _write_scripts(self, scripts: list[tuple[str, Any]]) -> None:
        """Have ``scripts``, and no others, as the scripts of the whole file."""
        names = get(self._catalog, "Names")
        _drop(names, "JavaScript")
        if not scripts:
            return
        pairs = _mupdf.pdf_new_array(self._pdf, 2 * len(scripts))
        for name, action in scripts:
            _mupdf.pdf_array_push(pairs, _mupdf.pdf_new_text_string(name))
            _mupdf.pdf_array_push(pairs, action)
        tree = _mupdf.pdf_new_dict(self._pdf, 1)
        _mupdf.pdf_dict_puts(tree, "Names", pairs)
        _mupdf.pdf_dict_puts(names, "JavaScript", tree)

    # ---- the form

    def _clean_form(self) -> None:
        form = form_of(self._doc)
        names = {name for kind, name in self._data.fields if kind in self._kinds}
        if names:
            forget_fields(form, lambda field: field_name(field) in names)
        if FIELD_SCRIPTS in self._kinds:
            for field in self._data.checked:
                self._drop_events(field, CHECKS)
            _drop(form, "CO")   # the order in which the fields are calculated
        if HIDDEN in self._kinds:
            for field, boxes in self._data.unseen_answers:
                self._forget_answer(field, boxes)
        if FORM_DATA in self._kinds:
            for field in self._data.form_data:
                self._keep_what_shows(field)
        if OLD_FORM in self._kinds:
            _drop(form, "XFA")

    def _forget_answer(self, field: Any, boxes: list[Part]) -> None:
        """Leave ``field`` empty. Its ``boxes`` keep their frame and their colour."""
        for box in boxes:
            pictures = get(box.object, "AP")
            _drop(pictures, "D", "R")   # how it looks while it is pressed, or under the mouse
            if xref := int(_mupdf.pdf_to_num(get(pictures, "N"))):
                own = self._doc.get_new_xref()   # another field with the same answer can have the same picture
                self._doc.update_object(own, self._doc.xref_object(xref))
                self._doc.update_stream(own, self._doc.xref_stream(xref))
                _mupdf.pdf_dict_puts(pictures, "N", _mupdf.pdf_new_indirect(self._pdf, own, 0))
                drop_letters(self._pdf, box.annot)
        for one in (*(box.object for box in boxes), field):
            holder = one
            while _mupdf.pdf_is_dict(holder):   # a field can have its answer from the one it is in
                _drop(holder, "V", "RV", "I")
                holder = get(holder, "Parent")

    @staticmethod
    def _keep_what_shows(field: Any) -> None:
        """Have ``field`` hold the words that it shows, and nothing else."""
        chosen, choices = _inherited(field, "V"), _inherited(field, "Opt")
        labels = {}
        for n, one in enumerate(items_of(choices)):
            if _mupdf.pdf_is_array(one):
                label = _mupdf.pdf_array_get(one, 1)
                labels[text_in(_mupdf.pdf_array_get(one, 0))] = label
                _mupdf.pdf_array_put(choices, n, label)
        if _mupdf.pdf_is_array(chosen):   # a list with several rows chosen
            for n, one in enumerate(items_of(chosen)):
                if text_in(one) in labels:
                    _mupdf.pdf_array_put(chosen, n, labels[text_in(one)])
        elif text_in(chosen) in labels:
            _mupdf.pdf_dict_puts(field, "V", labels[text_in(chosen)])
        while _mupdf.pdf_is_dict(field):   # a field can have them from the one it is in
            _drop(field, "DV", *(("V", "RV") if is_a_password(field) else ()))
            field = get(field, "Parent")

    # ---- the file

    def _clean_file(self) -> None:
        names = get(self._catalog, "Names")
        if PROPERTIES in self._kinds:
            _drop(self._catalog, "Info")   # PyMuPDF writes one there too
            _drop(_mupdf.pdf_trailer(self._pdf), "Info")
        if BOOKMARKS in self._kinds:
            _drop(self._catalog, "Outlines", "Dests", "PageLabels")
            _drop(names, "Dests")
        if FILES in self._kinds:
            _drop(self._catalog, "Collection")
            _drop(names, "EmbeddedFiles")
        if LEFTOVERS in self._kinds:
            _drop(self._catalog, "SpiderInfo")   # where pages that were taken from the web came from
            _drop(names, "IDS", "URLS")
            self._remove_tags()
        for xref, one in [*every_object(self._doc)]:
            if not _mupdf.pdf_is_dict(one):
                continue
            if PROPERTIES in self._kinds:
                _drop(one, "Metadata")
            if FILES in self._kinds:
                _drop(one, "AF")
            if FILE_LINKS in self._kinds and name_in(get(one, "Subtype")) in ("Image", "Form"):
                _drop(one, *_KEPT_OUTSIDE)
            if LEFTOVERS in self._kinds:
                _drop(one, "PieceInfo", "Thumb", "Alternates")
                if name_in(get(one, "Type")) == "Page":
                    _drop(one, "LastModified")
            if PROPERTIES in self._kinds and name_in(get(one, "Subtype")) == "Image":
                self._strip_details(xref)   # last, because it makes a new object of the picture

    def _strip_details(self, xref: int) -> None:
        """Take the words out of the head of a photograph. Its picture is not changed."""
        if "DCTDecode" not in self._doc.xref_get_key(xref, "Filter")[1]:
            return
        raw, head, at = self._doc.extract_image(xref)["image"], bytearray(b"\xff\xd8"), 2
        if not raw.startswith(head):
            return
        while at + 4 <= len(raw) and raw[at] == 0xFF and raw[at + 1] != 0xDA:   # DA: the picture itself starts
            size = int.from_bytes(raw[at + 2:at + 4], "big") + 2
            if raw[at + 1] not in _WORDS_IN_JPEG:
                head += raw[at:at + size]
            at += size
        if len(head) < at:
            self._doc.update_stream(xref, bytes(head) + raw[at:], new=False, compress=False)
            self._doc.xref_set_key(xref, "Filter", "/DCTDecode")   # it can have been packed once more
            how = get(object_of(self._doc, xref), "DecodeParms")
            if _mupdf.pdf_is_array(how):   # one for each time it was packed, and this one is the last
                _mupdf.pdf_dict_puts(object_of(self._doc, xref), "DecodeParms",
                                     _mupdf.pdf_array_get(how, _mupdf.pdf_array_len(how) - 1))

    def _remove_tags(self) -> None:
        """Take out the tags that stand for nothing on a page."""
        tree = TagTree(self._doc)
        removed: set[int] = set()
        for tag in [tag for tag in tree.tags if tag.lost]:
            if tag.inside is not None:
                removed |= redact_tags.numbers_in(tree, tag)
                redact_tags.take_out(tag.inside.object, tag.object)
        redact_tags.forget_tags(self._doc, tree, removed)

    def _remove_layers(self) -> None:
        """Take the layers that are off out of the list of layers, and out of what uses them."""
        held = get(self._catalog, "OCProperties")
        off = {int(_mupdf.pdf_to_num(layer)) for layer in items_of(get(held, "OCGs"))
               if _mupdf.ll_pdf_is_ocg_hidden(self._pdf.m_internal, None, "View", layer.m_internal)}
        if not off:
            return

        def clean(several: Any) -> None:
            for n in reversed(range(_mupdf.pdf_array_len(several))):
                one = _mupdf.pdf_array_get(several, n)
                if _mupdf.pdf_to_num(one) in off:
                    _mupdf.pdf_array_delete(several, n)
                elif _mupdf.pdf_is_array(one):
                    clean(one)

        clean(get(held, "OCGs"))
        for config in [get(held, "D"), *items_of(get(held, "Configs"))]:
            for key in ("ON", "OFF", "Order", "RBGroups", "Locked"):
                clean(get(config, key))
            for event in items_of(get(config, "AS")):
                clean(get(event, "OCGs"))
        # What was in them is gone. A rule can show something when a layer is off, and such a thing stays. It shows
        # without the rule, which would hide it once the layer is gone.
        for _xref, one in every_object(self._doc):
            for holder in (get(one, "Resources", "Properties"), get(one, "Properties")):
                for name, value in entries_of(holder):
                    if _names_one(value, off):
                        _drop(holder, name)
            if _names_one(get(one, "OC"), off):
                _drop(one, "OC")
