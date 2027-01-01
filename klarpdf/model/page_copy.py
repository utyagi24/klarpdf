"""Copy pages into a new file, with what belongs to them and nothing of the other pages (M239.1).

A save that moves, copies, deletes or adds a page builds a new file, and ``insert_pdf`` copies the pages into it. It
follows every reference that it meets. So a page that was deleted came along, with all its text, where a kept page led
to it:

* A form field in a group, such as ``form.page1.name``. The group lists the fields of all pages, and each names its
  page.
* A form field with boxes on several pages. It lists all its boxes.
* A button or a mark that jumps to the page.

**Stand-ins.** MuPDF keeps a list of what it has copied: each part of the source, with its number in the new file.
Before the first page is copied, each page, each form field and each mark of a page that stays behind gets an empty part
in the new file, and that number goes into the list. So a copy can lead to the empty part, and never to the page itself.
This does not depend on knowing each way in which one page can lead to another. Afterwards, the copied pages and fields
take the place of their stand-ins. So whatever led to a page leads to it in the new file too, and to the first copy when
there are several.

**Form fields.** ``insert_pdf`` can copy them, and gets groups wrong: copies of a page shared their answers, and fields
got other names. So they are copied here. The groups are built again with the fields of the copied pages only. A field
keeps its name, and a field on several pages stays one field (#689). When a page is copied a second time, its fields
become fields of their own. Their names start with the first ones, such as ``status [43]``.

**Jumps.** A button or a mark whose jump goes to a page that is not in the new file stays, and its jump is removed (the
owner, 2026-12-31). Links are not copied here: :mod:`klarpdf.model.links_remap` writes them again.

**Colours.** ``insert_pdf`` leaves out how a page mixes see-through colours (``/Group``), and such a page then looks
different. So that is copied here too.

**Pictures.** Some programs give all pages one list of pictures. A page takes along only the ones that it draws.

**Replies.** ``insert_pdf`` leaves out each reply to a comment (#606). :mod:`klarpdf.model.replies` says how they stay.

**Layers.** Text in a layer that is off does not show. The list that says which layers are on and off belongs to the
file, so ``insert_pdf`` leaves it out, and a layer in no list shows (#673). So the new file gets a list of its own.

Model-layer (uses PyMuPDF, no GUI) and headless-testable.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

from klarpdf.model.pdf_objects import entries_of, get, is_there, name_in, text_in
from klarpdf.model.replies import hold

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.virtual_document import PageRef

_mupdf = fitz.mupdf

#: How deep a group of fields, or a row of actions, is followed. A damaged file can lead back to itself.
_DEEPEST = 50

#: A name in the instructions that draw a page, such as ``/Im3``. In it, ``#20`` stands for a space.
_NAME = re.compile(rb"/([^\s/<>\[\](){}%]+)")
_CODE = re.compile(rb"#([0-9A-Fa-f]{2})")


def copy_pages(
    out: fitz.Document, ordered: list[PageRef], source_copy: Callable[[str], fitz.Document]
) -> dict[str, str]:
    """Add the pages of ``ordered`` to ``out``, which has none yet, with their marks and form fields.

    ``source_copy`` gives a copy of a source that may be changed. The copy must stay open until ``out`` is done with.

    The reply names each form field that had to get a new name, with the name it had.
    """
    kept: dict[str, set[int]] = {}
    for ref in ordered:
        kept.setdefault(ref.source_id, set()).add(ref.source_page_index)
    sources = {source_id: _Source(out, source_copy(source_id), pages) for source_id, pages in kept.items()}
    for source_id, start, end in contiguous_runs(ordered):
        source = sources[source_id]
        out.insert_pdf(source.doc, from_page=start, to_page=end, links=True, annots=True, widgets=False, final=False)
    _take_their_places(out, ordered, sources)
    form = _Form(out, sources.values())
    copies: dict[tuple[str, int], int] = {}
    for position, ref in enumerate(ordered):
        key = (ref.source_id, ref.source_page_index)
        source = sources[ref.source_id]
        mixing = get(source.pages[ref.source_page_index], "Group")
        if is_there(mixing):
            page = _mupdf.pdf_lookup_page_obj(_pdf(out), position)
            _mupdf.pdf_dict_puts(page, "Group", source.copy(mixing))
        form.add_page(position, source, ref.source_page_index, copies.get(key, 0))
        copies[key] = copies.get(key, 0) + 1
    form.finish(sources.values())
    layers = _Layers(out)
    for source in sources.values():
        layers.add_those_of(source)
        source.done()
    layers.finish()
    _mupdf.pdf_sync_open_pages(_pdf(out))
    return form.renamed


def contiguous_runs(ordered: Iterable[PageRef]) -> list[tuple[str, int, int]]:
    """Collapse ``ordered`` into ``(source_id, from_page, to_page)`` runs of consecutive pages.

    A run extends while the next ref is the same source and exactly one page later, so each run
    becomes a single ``insert_pdf`` range copy.
    """
    runs: list[tuple[str, int, int]] = []
    for ref in ordered:
        if runs and ref.source_id == runs[-1][0] and ref.source_page_index == runs[-1][2] + 1:
            runs[-1] = (runs[-1][0], runs[-1][1], ref.source_page_index)
        else:
            runs.append((ref.source_id, ref.source_page_index, ref.source_page_index))
    return runs


def _pdf(doc: fitz.Document) -> Any:
    return _mupdf.pdf_document_from_fz_document(doc.this)


def _items(array: Any) -> list[Any]:
    return [_mupdf.pdf_array_get(array, n) for n in range(_mupdf.pdf_array_len(array))]


def _is_box(annot: Any) -> bool:
    """Whether an entry of a page's ``/Annots`` is a box of a form field."""
    return name_in(get(annot, "Subtype")) == "Widget"


class _Source:
    """One file that pages are copied from: a copy of it, which this changes, and what MuPDF has copied of it."""

    def __init__(self, out: fitz.Document, doc: fitz.Document, kept: set[int]) -> None:
        self.doc = doc
        self._pdf, self._out = _pdf(doc), out
        self.pages = [_mupdf.pdf_lookup_page_obj(self._pdf, n) for n in range(doc.page_count)]
        self._kept_pages = {_mupdf.pdf_to_num(self.pages[n]) for n in kept}
        self.form = get(_mupdf.pdf_trailer(self._pdf), "Root", "AcroForm")
        self.layers = get(_mupdf.pdf_trailer(self._pdf), "Root", "OCProperties")
        #: Whether every page is copied.
        self.whole = len(kept) == len(self.pages)
        #: The names of the fields and groups on the pages that are copied.
        self.names: set[str] = set()
        for index in kept:
            hold(self.pages[index])
            for annot in self.annots(index):
                _mupdf.pdf_dict_dels(annot, "IRT")   # its mark is not on the page, so it stays as a mark of its own
                self._cut_dead_jumps(annot)
                if _is_box(annot):
                    self.names |= set(names_along(path_to(annot)))
            if not self.whole:
                self._leave_what_others_draw(index)
        self._map = fitz.Graftmap(out)
        out.Graftmaps[doc._graft_id] = self._map
        #: The number of each stand-in in the new file, by the number of what it stands for.
        self.stand_ins: dict[int, int] = {}
        self._put_stand_ins(kept)

    def annots(self, index: int) -> list[Any]:
        return [annot for annot in _items(get(self.pages[index], "Annots")) if _mupdf.pdf_is_dict(annot)]

    def copy(self, what: Any) -> Any:
        """``what`` for the new file, with everything it leads to."""
        return _mupdf.pdf_graft_mapped_object(self._map.this, what)

    def done(self) -> None:
        self._out.Graftmaps[self.doc._graft_id] = None

    # ---- stand-ins -----------------------------------------------------------------------------

    def _put_stand_ins(self, kept: set[int]) -> None:
        """Give the new file an empty part for each page and field, and for each mark of a page that stays behind."""
        root = get(_mupdf.pdf_trailer(self._pdf), "Root")   # a signature can name the whole document
        wanted = [root, *self.pages, *self._fields()]
        marks = {_mupdf.pdf_to_num(annot) for index in kept for annot in self.annots(index) if not _is_box(annot)}
        for index in range(len(self.pages)):
            wanted += [annot for annot in self.annots(index) if _mupdf.pdf_to_num(annot) not in marks]
        for part in wanted:
            number = _mupdf.pdf_to_num(part)
            if not number or number in self.stand_ins:
                continue
            whole = _mupdf.pdf_load_object(self._pdf, number)
            _mupdf.pdf_update_object(self._pdf, number, _mupdf.pdf_new_dict(self._pdf, 1))
            try:
                empty = self.copy(_mupdf.pdf_new_indirect(self._pdf, number, 0))
            finally:
                _mupdf.pdf_update_object(self._pdf, number, whole)
            self.stand_ins[number] = _mupdf.pdf_to_num(empty)

    def _fields(self) -> Iterator[Any]:
        """Every field and group of the form, and the groups that only a box knows."""
        seen: set[int] = set()
        waiting = _items(get(self.form, "Fields"))
        for index in range(len(self.pages)):
            waiting += [node for annot in self.annots(index) if _is_box(annot) for node in path_to(annot)]
        while waiting:
            node = waiting.pop()
            number = _mupdf.pdf_to_num(node)
            if number in seen:
                continue
            seen.add(number)
            yield node
            waiting += _items(get(node, "Kids"))

    # ---- pictures and layers -------------------------------------------------------------------

    def _leave_what_others_draw(self, index: int) -> None:
        """Give the page a list with only the pictures, drawings, patterns and layers that it names. The others can
        belong to a page that stays behind."""
        page = self.pages[index]
        listed = _mupdf.pdf_dict_get_inheritable(page, _mupdf.pdf_new_name("Resources"))
        if any(name_in(get(font, "Subtype")) == "Type3" and not is_there(get(font, "Resources"))
               for _, font in entries_of(get(listed, "Font"))):
            return   # its letters can draw with the page's list
        kinds = {kind: get(listed, kind) for kind in ("XObject", "Pattern", "Properties")
                 if _mupdf.pdf_dict_len(get(listed, kind))}
        if not kinds:
            return
        named = self._names_drawn(page, kinds.get("XObject"))
        own = _mupdf.pdf_copy_dict(listed)
        for kind, all_of_them in kinds.items():
            drawn = _mupdf.pdf_new_dict(self._pdf, 4)
            for name in named:
                if is_there(get(all_of_them, name)):
                    _mupdf.pdf_dict_puts(drawn, name, get(all_of_them, name))
            _mupdf.pdf_dict_puts(own, kind, drawn)
        _mupdf.pdf_dict_puts(page, "Resources", own)

    def _names_drawn(self, page: Any, drawings: Any) -> set[str]:
        """Each name in the page's instructions. A drawing with no list of its own uses the page's, so its names
        count."""
        content = get(page, "Contents")
        waiting = _items(content) if _mupdf.pdf_is_array(content) else [content]
        for annot in _items(get(page, "Annots")):
            for _, look in entries_of(get(annot, "AP")):
                looks = [look] if _mupdf.pdf_is_stream(look) else [one for _, one in entries_of(look)]
                waiting += [one for one in looks if not is_there(get(one, "Resources"))]
        names: set[str] = set()
        read: set[int] = set()
        while waiting:
            part = waiting.pop()
            number = _mupdf.pdf_to_num(part)
            if number in read or not _mupdf.pdf_is_stream(part):
                continue
            read.add(number)
            for raw in _NAME.findall(self.doc.xref_stream(number) or b""):
                name = _CODE.sub(lambda code: bytes([int(code[1], 16)]), raw).decode("utf-8", "replace")
                if name in names:
                    continue
                names.add(name)
                drawing = get(drawings, name) if drawings is not None else None
                if drawing is not None and _mupdf.pdf_is_stream(drawing) and not is_there(get(drawing, "Resources")):
                    waiting.append(drawing)
        return names

    # ---- jumps ---------------------------------------------------------------------------------

    def _cut_dead_jumps(self, annot: Any) -> None:
        """Take out each jump to a page that is not copied, from what a button or a mark does."""
        self._cut_in(annot, "A")
        events = get(annot, "AA")   # what it does when the pointer enters it, leaves it, and so on
        for event, _ in entries_of(events):
            self._cut_in(events, event)

    def _cut_in(self, holder: Any, key: str) -> None:
        if not is_there(get(holder, key)):
            return
        alive = self._alive(get(holder, key))
        if alive:
            _mupdf.pdf_dict_puts(holder, key, self._in_a_row(alive))
        else:
            _mupdf.pdf_dict_dels(holder, key)

    def _alive(self, action: Any, depth: int = 0) -> list[Any]:
        """``action`` without its dead jumps: itself, or what came after it."""
        after = get(action, "Next")
        row = _items(after) if _mupdf.pdf_is_array(after) else [after] if _mupdf.pdf_is_dict(after) else []
        rest = [one for part in row for one in self._alive(part, depth + 1)] if depth < _DEEPEST else []
        if name_in(get(action, "S")) == "GoTo" and not self._lands(action):
            return rest
        if rest:
            _mupdf.pdf_dict_puts(action, "Next", rest[0] if len(rest) == 1 else self._list(rest))
        else:
            _mupdf.pdf_dict_dels(action, "Next")
        return [action]

    def _in_a_row(self, actions: list[Any]) -> Any:
        """One action that does all of ``actions``."""
        first, others = actions[0], actions[1:]
        if others:
            after = get(first, "Next")
            own = _items(after) if _mupdf.pdf_is_array(after) else [after] if is_there(after) else []
            _mupdf.pdf_dict_puts(first, "Next", self._list(own + others))
        return first

    def _list(self, things: list[Any]) -> Any:
        array = _mupdf.pdf_new_array(self._pdf, len(things))
        for thing in things:
            _mupdf.pdf_array_push(array, thing)
        return array

    def _lands(self, jump: Any) -> bool:
        """Whether a jump goes to a page that is copied. A jump to a named place gets the place itself, because the list
        of names is not copied."""
        _mupdf.pdf_dict_dels(jump, "SD")   # the same place in the tags, which are not copied either
        place = get(jump, "D")
        if _mupdf.pdf_is_string(place) or _mupdf.pdf_is_name(place):
            place = _mupdf.pdf_lookup_dest(self._pdf, place)
            if _mupdf.pdf_is_dict(place):
                place = get(place, "D")
            if not _mupdf.pdf_is_array(place):
                return False
            place = _mupdf.pdf_copy_array(place)
            _mupdf.pdf_dict_puts(jump, "D", place)
        page = _mupdf.pdf_array_get(place, 0)
        if _mupdf.pdf_is_int(page) and 0 <= _mupdf.pdf_to_int(page) < len(self.pages):   # some programs count the page
            page = self.pages[_mupdf.pdf_to_int(page)]
            _mupdf.pdf_array_put(place, 0, page)
        return _mupdf.pdf_to_num(page) in self._kept_pages


def path_to(box: Any) -> list[Any]:
    """The groups and the field that a box belongs to, from the outermost to the box itself."""
    path, numbers = [box], {_mupdf.pdf_to_num(box)}
    while _mupdf.pdf_is_dict(get(path[0], "Parent")) and len(path) < _DEEPEST:
        parent = get(path[0], "Parent")
        if _mupdf.pdf_to_num(parent) in numbers:
            break
        numbers.add(_mupdf.pdf_to_num(parent))
        path.insert(0, parent)
    return path


def names_along(path: list[Any]) -> list[str]:
    """The full name of each part of ``path``, such as ``form``, ``form.page1`` and ``form.page1.name``."""
    names, name = [], ""
    for node in path:
        name = ".".join(filter(None, (name, text_in(get(node, "T")))))
        names.append(name)
    return names


def _take_their_places(out: fitz.Document, ordered: list[PageRef], sources: dict[str, _Source]) -> None:
    """Put the first copy of each page where its stand-in is, so that what leads to the one leads to the other."""
    pdf = _pdf(out)
    moved: dict[int, int] = {}
    done: set[tuple[str, int]] = set()
    for position, ref in enumerate(ordered):
        key = (ref.source_id, ref.source_page_index)
        source = sources[ref.source_id]
        if key not in done:
            done.add(key)
            moved[out.page_xref(position)] = source.stand_ins[_mupdf.pdf_to_num(source.pages[ref.source_page_index])]
    waiting = [get(_mupdf.pdf_trailer(pdf), "Root", "Pages")]
    while waiting:
        kids = get(waiting.pop(), "Kids")
        for n, kid in enumerate(_items(kids)):
            number = _mupdf.pdf_to_num(kid)
            if number in moved:
                _mupdf.pdf_update_object(pdf, moved[number], _mupdf.pdf_load_object(pdf, number))
                _mupdf.pdf_array_put(kids, n, _mupdf.pdf_new_indirect(pdf, moved[number], 0))
                # Not deleted: a save would then look for it, and print a message. Nothing uses it, so a save drops it.
                _mupdf.pdf_update_object(pdf, number, _mupdf.pdf_new_dict(pdf, 1))
            elif is_there(get(kid, "Kids")):
                waiting.append(kid)
    out._reset_page_refs()


class _Form:
    """The form of the new file, built from the fields of the copied pages."""

    def __init__(self, out: fitz.Document, sources: Iterable[_Source]) -> None:
        self._pdf = _pdf(out)
        self._tops: list[Any] = []
        #: Each field and group that is in the new file: by its source, its number there, and which copy it is.
        self._made: dict[tuple[int, int, int], Any] = {}
        self._used_stand_ins: set[int] = set()
        #: The source that each outermost name is from. Two files can use one name for two fields.
        self._owner: dict[str, int] = {}
        #: What was added to a name, so that two boxes of one field, or two fields of one name, get the same.
        self._added: dict[tuple[int, str, int], str] = {}
        self._taken = {name for source in sources for name in source.names}
        self.renamed: dict[str, str] = {}

    def add_page(self, position: int, source: _Source, index: int, copy: int) -> None:
        """Put the form fields of a source's page on the page at ``position``. ``copy`` is 0 for the first time that the
        page is there, 1 for the second, and so on."""
        boxes = [annot for annot in source.annots(index) if _is_box(annot)]
        if not boxes:
            return
        page = _mupdf.pdf_lookup_page_obj(self._pdf, position)
        listed = get(page, "Annots")
        if not _mupdf.pdf_is_array(listed):
            listed = _mupdf.pdf_new_array(self._pdf, len(boxes))
            _mupdf.pdf_dict_puts(page, "Annots", listed)
            listed = get(page, "Annots")
        for box in boxes:
            path = path_to(box)
            named = [n for n, node in enumerate(path) if text_in(get(node, "T"))]
            field = named[-1] if named else len(path) - 1
            holder = None
            for n, (node, name) in enumerate(zip(path, names_along(path), strict=True)):
                # The groups are the same for all copies of a page. The field and its boxes are not.
                holder = self._add(source, node, copy if n >= field else 0, holder, name,
                                   is_field=n == field, is_box=n == len(path) - 1)
            _mupdf.pdf_dict_puts(holder, "P", _mupdf.pdf_new_indirect(self._pdf, _mupdf.pdf_to_num(page), 0))
            _mupdf.pdf_array_push(listed, holder)

    def _add(self, source: _Source, node: Any, copy: int, holder: Any | None, name: str, *, is_field: bool,
             is_box: bool) -> Any:
        """A field, a group or a box in the new file, under ``holder``. One that is there already is used again, except
        a box: each page has its own."""
        number = _mupdf.pdf_to_num(node)
        key = (id(source), number, copy)
        if key in self._made and not is_box:
            return self._made[key]
        plain = _mupdf.pdf_copy_dict(node)
        for part in ("Parent", "Kids", "P"):
            _mupdf.pdf_dict_dels(plain, part)
        made = self._new_part(source.stand_ins.get(number, 0), source.copy(plain))
        self._made.setdefault(key, made)
        if holder is None:
            self._tops.append(made)
        else:
            _mupdf.pdf_dict_puts(made, "Parent", holder)
            kids = get(holder, "Kids")
            if not _mupdf.pdf_is_array(kids):
                _mupdf.pdf_dict_puts(holder, "Kids", _mupdf.pdf_new_array(self._pdf, 4))
                kids = get(holder, "Kids")
            _mupdf.pdf_array_push(kids, made)
        own = text_in(get(node, "T"))
        if own and (holder is None or (is_field and copy)):
            self._name(source, made, own, name, copy if is_field else 0, outermost=holder is None)
        return made

    def _new_part(self, stand_in: int, what: Any) -> Any:
        """Put ``what`` in the new file, in the place of its stand-in when that is still empty."""
        if stand_in and stand_in not in self._used_stand_ins:
            self._used_stand_ins.add(stand_in)
            _mupdf.pdf_update_object(self._pdf, stand_in, what)
            return _mupdf.pdf_new_indirect(self._pdf, stand_in, 0)
        return _mupdf.pdf_add_object(self._pdf, what)

    def _name(self, source: _Source, made: Any, own: str, name: str, copy: int, *, outermost: bool) -> None:
        """Give a field the name it had. A copy gets a name of its own, and so does the field of a second file when the
        first file has one of that name."""
        clash = outermost and self._owner.get(own, id(source)) != id(source)
        if not copy and not clash:
            if outermost:
                self._owner[own] = id(source)
            return
        key = (id(source), name, copy)
        if key not in self._added:
            number = _mupdf.pdf_to_num(made)
            while f"{name} [{number}]" in self._taken:
                number += 1
            self._added[key] = f" [{number}]"
            self._taken.add(f"{name} [{number}]")
        new = own + self._added[key]
        _mupdf.pdf_dict_puts(made, "T", _mupdf.pdf_new_text_string(new))
        if outermost:
            self._owner[new] = id(source)
        if copy:
            self.renamed[name + self._added[key]] = name

    def finish(self, sources: Iterable[_Source]) -> None:
        """Write the form itself: its settings, its fields, and the order in which they are worked out."""
        if not self._tops:
            return
        sources = list(sources)
        form = self._settings(sources)
        fields = _mupdf.pdf_new_array(self._pdf, len(self._tops))
        for top in self._tops:
            _mupdf.pdf_array_push(fields, top)
        _mupdf.pdf_dict_puts(form, "Fields", fields)
        copies: dict[tuple[int, int], list[Any]] = {}
        for (of, number, _), made in self._made.items():
            copies.setdefault((of, number), []).append(made)
        order = [made for source in sources for node in _items(get(source.form, "CO"))
                 for made in copies.get((id(source), _mupdf.pdf_to_num(node)), ())]
        if order:
            listed = _mupdf.pdf_new_array(self._pdf, len(order))
            for made in order:
                _mupdf.pdf_array_push(listed, made)
            _mupdf.pdf_dict_puts(form, "CO", listed)
        root = get(_mupdf.pdf_trailer(self._pdf), "Root")
        _mupdf.pdf_dict_puts(root, "AcroForm", _mupdf.pdf_add_object(self._pdf, form))

    def _settings(self, sources: list[_Source]) -> Any:
        """What the first form says about all its fields, such as their fonts. The second copy of the answers that some
        forms have (XFA) is left out: it holds the answers of every page, and describes the pages as they were."""
        used = {of for of, _, _ in self._made}
        source = next(one for one in sources if id(one) in used)
        if not _mupdf.pdf_is_dict(source.form):
            return _mupdf.pdf_new_dict(self._pdf, 4)
        plain = _mupdf.pdf_copy_dict(source.form)
        for part in ("Fields", "CO", "XFA"):
            _mupdf.pdf_dict_dels(plain, part)
        return source.copy(plain)


class _Layers:
    """The list of layers of the new file: which there are, which are on and off, and how a viewer lists them.

    Each layer stays on or off as its own file has it. A file can start from "all off" and name those that are on, which
    would hide the layers of another file. So the new file names each layer as on or off.
    """

    def __init__(self, out: fitz.Document) -> None:
        self._pdf = _pdf(out)
        self._listed: dict[str, list[Any]] = {
            key: [] for key in ("OCGs", "ON", "OFF", "AS", "Order", "RBGroups", "Locked")}
        #: What the layers are for. A viewer leaves out a layer that is for something else than the file says.
        self._intents: dict[str, None] = {}

    def add_those_of(self, source: _Source) -> None:
        """Add the layers that the copied pages of ``source`` use. When all its pages are copied, add all its layers."""
        here: dict[int, Any] = {}
        for layer in _items(get(source.layers, "OCGs")):
            size = _mupdf.pdf_xref_len(self._pdf)
            copied = source.copy(layer)
            # A layer that a copied page uses is there already, so this copy adds nothing to the file. What it adds for
            # another layer is used by nothing, and the save drops it.
            if source.whole or _mupdf.pdf_xref_len(self._pdf) == size:
                here[_mupdf.pdf_to_num(layer)] = copied
        if not here:
            return
        says = get(source.layers, "D")
        on, off = ({_mupdf.pdf_to_num(layer) for layer in _items(get(says, key))} for key in ("ON", "OFF"))
        all_off = name_in(get(says, "BaseState")) == "OFF"
        for number, layer in here.items():
            self._listed["OCGs"].append(layer)
            self._listed["OFF" if number in off or (all_off and number not in on) else "ON"].append(layer)
        for key in ("Order", "RBGroups", "Locked"):
            self._listed[key] += self._those_here(get(says, key), here, set())
        for rule in _items(get(says, "AS")):   # a layer can show on the screen and not on paper
            layers = self._those_here(get(rule, "OCGs"), here, set())
            if layers:
                plain = _mupdf.pdf_copy_dict(rule)
                _mupdf.pdf_dict_dels(plain, "OCGs")
                made = source.copy(plain)
                _mupdf.pdf_dict_puts(made, "OCGs", self._array(layers))
                self._listed["AS"].append(made)
        intents = get(says, "Intent")
        for intent in _items(intents) if _mupdf.pdf_is_array(intents) else [intents]:
            self._intents[name_in(intent) or "View"] = None

    def _those_here(self, several: Any, here: dict[int, Any], seen: set[int]) -> list[Any]:
        """A list of layers, with only those that are in the new file. It can hold lists, each with a heading. A list
        that comes after a layer belongs to it, and moves up when that layer is gone."""
        number = _mupdf.pdf_to_num(several)
        if number in seen:   # a damaged file can lead back to itself
            return []
        if number:
            seen.add(number)
        found: list[Any] = []
        above_is_gone = False
        for one in _items(several):
            if _mupdf.pdf_is_array(one):
                inner = self._those_here(one, here, seen)
                if above_is_gone and not _mupdf.pdf_is_string(_mupdf.pdf_array_get(one, 0)):
                    found += inner
                elif any(not _mupdf.pdf_is_string(part) for part in inner):
                    found.append(self._array(inner))
            elif _mupdf.pdf_is_string(one):
                found.append(_mupdf.pdf_new_text_string(text_in(one)))
            elif _mupdf.pdf_to_num(one) in here:
                found.append(here[_mupdf.pdf_to_num(one)])
            above_is_gone = _mupdf.pdf_is_dict(one) and _mupdf.pdf_to_num(one) not in here
        return found

    def _array(self, things: list[Any]) -> Any:
        array = _mupdf.pdf_new_array(self._pdf, len(things))
        for thing in things:
            _mupdf.pdf_array_push(array, thing)
        return array

    def finish(self) -> None:
        """Write the list itself. Other lists that a file can have to choose from (``/Configs``) are left out."""
        if not self._listed["OCGs"]:
            return
        says = _mupdf.pdf_new_dict(self._pdf, 8)
        for key, things in self._listed.items():
            if things and key != "OCGs":
                _mupdf.pdf_dict_puts(says, key, self._array(things))
        if list(self._intents) != ["View"]:
            _mupdf.pdf_dict_puts(says, "Intent", self._array([_mupdf.pdf_new_name(one) for one in self._intents]))
        held = _mupdf.pdf_new_dict(self._pdf, 2)
        _mupdf.pdf_dict_puts(held, "OCGs", self._array(self._listed["OCGs"]))
        _mupdf.pdf_dict_puts(held, "D", says)
        root = get(_mupdf.pdf_trailer(self._pdf), "Root")
        _mupdf.pdf_dict_puts(root, "OCProperties", _mupdf.pdf_add_object(self._pdf, held))
