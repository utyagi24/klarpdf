"""What a PDF holds that its pages do not show, by the kinds that Sanitize lists (M219.2).

``docs/redaction-scope.md`` decides what belongs to each kind, in its Sanitize column and in ``sanitize-categories``.
:class:`HiddenData` looks through a whole file and changes nothing. It keeps what
:mod:`klarpdf.model.hidden_data_removal` needs to remove each kind. The same look reads the finished file again
(``sanitize-looks-again``).

**Each thing is in one kind** (``sanitize-one-category``). What is in a layer that is off is in Hidden layers, whatever
it is.
"""

from __future__ import annotations

import re
from collections import defaultdict
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.field_texts import _inherited, field_texts
from klarpdf.model.file_texts import FileTexts
from klarpdf.model.flatten import fields_of, items_of
from klarpdf.model.page_items import catalog_of, field_name, form_of, kind_of, list_of, name_of_kind
from klarpdf.model.page_letters import PageLetters
from klarpdf.model.pdf_objects import entries_of, get, is_there, name_in, object_of, text_in
from klarpdf.model.picture_blanks import holds_something
from klarpdf.model.shared_drawings import place_of
from klarpdf.model.spelling import squeezed
from klarpdf.model.tag_tree import TagTree
from klarpdf.model.unseen import COVERS, CUT_OFF, HIDDEN, INVISIBLE, LAYERS, SCAN, PageUnseen, what_stays

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Collection, Iterable, Iterator

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Quad
    from klarpdf.model.unseen import Shot, Stayed

_mupdf = fitz.mupdf
COMMENTS, PROPERTIES, BOOKMARKS, FILES = "comments", "properties", "bookmarks", "attached_files"
FIELDS, OLD_FORM, MEDIA, SCRIPTS = "hidden_fields", "old_form_data", "media", "scripts"
FILE_LINKS, LEFTOVERS, WEB_LINKS, FORM_DATA = "file_links", "leftovers", "web_links", "form_data"
FIELD_SCRIPTS = "field_scripts"
#: Every kind, by its name in the bridge, and as the reader knows it. In the order they are listed.
KINDS = {
    COMMENTS: "Comments and author names", PROPERTIES: "Document properties", BOOKMARKS: "Bookmarks",
    FILES: "Attached files", HIDDEN: "Hidden text", COVERS: "Covered text and pictures",
    CUT_OFF: "Cut-off text and pictures", LAYERS: "Hidden layers", FIELDS: "Hidden form fields",
    OLD_FORM: "Old copy of the form's answers", MEDIA: "Video, sound and 3D", SCRIPTS: "Scripts and actions",
    FILE_LINKS: "Links to files and programs", LEFTOVERS: "Leftovers", WEB_LINKS: "Web links",
    FORM_DATA: "Form data that never shows", FIELD_SCRIPTS: "Field checks and calculations",
    SCAN: "Searchable text over a scan", INVISIBLE: "Invisible characters",
}
#: The kinds that have no tick by default.
NOT_TICKED = frozenset({WEB_LINKS, FORM_DATA, FIELD_SCRIPTS, SCAN, INVISIBLE})
#: The marks that hold a video, a sound or a 3D model.
MEDIA_MARKS = ("Screen", "Movie", "RichMedia", "Sound", "3D")
#: The events of a field that check, format or calculate what it holds (ISO 32000-1, 12.6.3).
CHECKS = ("K", "F", "V", "C")
#: What other parts lead to and Sanitize does not look into: a second version of a picture and the small picture of a
#: page are removed whole, with Leftovers.
_REMOVED_WHOLE = ("Alternates", "Thumb")
_PASSWORD, _DROPDOWN = 1 << 13, 1 << 17


class Thing(NamedTuple):
    """Something that the file holds and its pages do not show."""

    kind: str
    #: Its page, counted from 0. ``None`` for the whole file.
    page: int | None
    text: str
    #: Where it is, on the unturned page. Empty when it has no place there.
    outlines: tuple[Quad, ...] = ()


class NeedsFlatten(NamedTuple):
    """A field or a text box that shows something else than it holds. Only Flatten makes the two the same."""

    kind: str
    text: str
    pages: tuple[int, ...]


# ---- the parts of a file -----------------------------------------------------------------------------


def is_a_password(field: Any) -> bool:
    return name_in(_inherited(field, "FT")) == "Tx" and bool(_mupdf.pdf_to_int(_inherited(field, "Ff")) & _PASSWORD)


def script_of(action: Any) -> str:
    """The script of ``action``, or what else says what it does."""
    says = get(action, "JS")
    if _mupdf.pdf_is_stream(says):   # a long one can be in a part of its own
        return str(_mupdf.pdf_load_stream_or_string_as_utf8(says))
    return text_in(says) or text_in(get(action, "F")) or name_in(get(action, "S"))


def kind_of_action(action: Any) -> str | None:
    """The kind that ``action`` is in. ``None`` for one that only goes to a place in the document."""
    does, address = name_in(get(action, "S")), text_in(get(action, "URI"))
    if does == "URI" and not address.lower().startswith("file:"):
        return WEB_LINKS
    if does in ("URI", "GoToR", "GoToE", "Launch"):
        return FILE_LINKS
    return None if does in ("", "GoTo") else SCRIPTS


def actions_from(action: Any) -> Iterator[Any]:
    """``action``, and those that follow it."""
    waiting, seen = [action], set()
    while waiting:
        one = waiting.pop(0)
        if _mupdf.pdf_is_array(one):
            waiting = [*items_of(one), *waiting]
        elif _mupdf.pdf_is_dict(one) and (number := _mupdf.pdf_to_num(one)) not in seen:
            seen |= {number} - {0}
            yield one
            waiting.append(get(one, "Next"))


def _file_name(about: Any) -> str:
    return text_in(get(about, "UF")) or text_in(get(about, "F")) or "A file"


def _where_to(action: Any) -> str:
    """What ``action`` opens: a web address, or the name of a file."""
    where = get(action, "F")
    return (re.sub("^file:/*", "", text_in(get(action, "URI")), flags=re.IGNORECASE) or text_in(where)
            or text_in(get(where, "UF")) or text_in(get(where, "F")))


# ---- the look ----------------------------------------------------------------------------------------


class HiddenData:
    """What ``doc`` holds and its pages do not show. ``doc`` is not changed.

    ``stayed`` says for each page what was to stay, when ``doc`` was just written. ``step`` is called again and again
    with the part of the pages that was looked at, from 0 to 1. ``known`` has what an earlier look at the same document
    found on its first pages. What this look finds on the others is added to it."""

    def __init__(self, doc: fitz.Document, stayed: Iterable[Stayed] = (),
                 step: Callable[[float], None] = lambda part: None, known: list[bytes] | None = None) -> None:
        self._doc = doc
        self._step = step
        self._stayed = iter(stayed)
        self._known = [] if known is None else known
        #: Everything, by kind and then by page.
        self.found: list[Thing] = []
        self.pages: list[PageUnseen] = []
        #: The numbers of the marks, links and videos of each kind.
        self.items: dict[str, set[int]] = defaultdict(set)
        #: Each stored picture, by its number: the pages that draw it, and how.
        self.shots: dict[int, list[tuple[int, Shot]]] = defaultdict(list)
        #: The names of the fields that go, each with its kind.
        self.fields: set[tuple[str, str]] = set()
        #: The fields that hold what never shows.
        self.form_data: list[Any] = []
        #: What each box with an answer draws, by its number, and why its letters do not show.
        self._drawn: dict[int, tuple[str, set[str | None]]] = {}
        #: The fields whose answer nobody sees, each with its boxes.
        self.unseen_answers: list[tuple[Any, list[Part]]] = []
        #: The fields that run something when they are used, and their boxes.
        self.pressed: list[Any] = []
        #: The fields that check, format or calculate what they hold.
        self.checked: list[Any] = []
        #: The names of the scripts of the whole file that such a field needs.
        self.kept_scripts: set[str] = set()
        self.cut_boxes: list[NeedsFlatten] = []
        self.differing_fields: list[NeedsFlatten] = []
        #: The pages with too many shapes on each other to look for the covered ones, counted from 0.
        self.shapes_left_out: list[int] = []
        self._texts = FileTexts(doc)
        self._look()

    def _add(self, kind: str, page: int | None, text: str, outlines: Iterable[Quad] = ()) -> None:
        self.found.append(Thing(kind, page, " ".join(text.split()), tuple(outlines)))

    def _look(self) -> None:
        boxes: dict[str, list[tuple[int, Part]]] = defaultdict(list)
        for number in range(self._doc.page_count):
            page = PageUnseen(self._doc[number], next(self._stayed, None),
                              partial(self._step, number / self._doc.page_count),
                              self._known[number] if number < len(self._known) else None)
            if number == len(self._known):
                self._known.append(page.packed)
            self.pages.append(page)
            self._look_at_page(number, page, boxes)
            page.forget_drawings()
        for xref, several in self.shots.items():
            self._step(1)
            self._look_at_picture(xref, [one for one in several if not one[1].in_layer_off])
        self._look_at_file()
        self._look_at_scripts()
        self._look_at_form(boxes)
        for page in self.pages:
            page.forget_drawings()
        self._look_at_details()
        order = list(KINDS)
        self.found.sort(key=lambda thing: (order.index(thing.kind), -1 if thing.page is None else thing.page))

    # ---- a page

    def _look_at_page(self, number: int, page: PageUnseen, boxes: dict[str, list[tuple[int, Part]]]) -> None:
        seen = page.seen
        if seen.shapes_left_out:
            self.shapes_left_out.append(number)
        for piece in seen.pieces:
            self._add(piece.kind, number, piece.text, piece.outlines)
        for shot in seen.shots:
            if shot.in_layer_off:
                self._add(LAYERS, number, "A picture", [page.outline(shot.corners)])
            self.shots[shot.xref].append((number, shot))
        for part in page.over:
            if part.kind == "field":
                boxes[field_name(part.object)].append((number, part))
                if _has_an_answer(part.object):
                    self._drawn[part.xref] = page.text_of(part)
            else:
                self._look_at_mark(number, page, part)
        for item in items_of(list_of(self._doc, number)):
            if name_of_kind(item) == "Link":
                self._look_at_link(number, item)
        own = object_of(self._doc, self._doc.page_xref(number))
        if is_there(get(own, "Thumb")):
            self._add(LEFTOVERS, number, "A stored small picture of the page")
        for key, _value in entries_of(get(own, "PieceInfo")):
            self._add(LEFTOVERS, number, f"Data of the program {key}")
        for _key, action in entries_of(get(own, "AA")):
            self._add(SCRIPTS, number, f"When the page opens or closes: {script_of(action)}")

    def _item(self, kind: str, number: int, part: Part, text: str) -> None:
        self.items[kind].add(part.xref)
        self._add(kind, number, text, _outlines_of(part))

    def _look_at_mark(self, number: int, page: PageUnseen, part: Part) -> None:
        kind, author, text = kind_of(part), part.text("T"), part.text("Contents")
        said = f"{author}: {text}" if author and text.strip() else text.strip() or author
        if part.in_a_layer_that_is_off():
            self._item(LAYERS, number, part, text or "A mark")
        elif kind in MEDIA_MARKS:
            self._item(MEDIA, number, part, author or "A video")
        elif kind == "FileAttachment":
            self._item(FILES, number, part, _file_name(get(part.object, "FS")))
        elif kind == "Text" or not part.on_screen:
            self._item(COMMENTS, number, part, said or "A comment")
        else:
            drawn, reasons = page.text_of(part) if kind in ("FreeText", "Stamp") else ("", set())
            # A text box can lie over the same words on the page, which looks the same without it. Its letters show.
            why = None if None in reasons else page.why_unseen(part)
            if why and (why != HIDDEN or drawn or text.strip()):   # a white square on white paper holds nothing
                self._item(why, number, part, drawn or text or f"A mark ({kind})")
                return
            if kind == "FreeText" and reasons & page.CUT:
                self.cut_boxes.append(NeedsFlatten("text box", drawn, (number,)))
            # A text box keeps a plain copy of what it shows. It is a note only when it says something else.
            note = text.strip() if kind != "FreeText" or squeezed(text) != squeezed(drawn) else ""
            if note or author or any(part.text(key) for key in ("CreationDate", "M")):
                self._add(COMMENTS, number, f"{author}: {note}" if author and note else note or author or "A date",
                          _outlines_of(part))

    def _look_at_link(self, number: int, item: Any) -> None:
        rect = _mupdf.pdf_to_rect(get(item, "Rect"))
        place = self.pages[number].outline_of((rect.x0, rect.y0, rect.x1, rect.y1))
        for action in actions_from(get(item, "A")):
            if kind := kind_of_action(action):
                self.items[kind].add(int(_mupdf.pdf_to_num(item)))
                self._add(kind, number, text_in(get(action, "URI")) if kind == WEB_LINKS else _where_to(action)
                          if kind == FILE_LINKS else f"A link that runs something: {script_of(action)}", [place])

    # ---- the pictures

    def _look_at_picture(self, xref: int, several: list[tuple[int, Shot]]) -> None:
        shown: list[tuple[int, Quad]] = []
        for number, shot in several:
            place = self.pages[number].outline(shot.corners)
            if shot.kind:
                self._add(shot.kind, number, "A picture", [place])
            else:
                shown.append((number, place))
        if not shown:
            return
        pages = {number for number, _place in shown}
        first, places = shown[0][0], [place for number, place in shown if number == shown[0][0]]
        covered = self.what_stays(xref, {COVERS}) is not None
        if covered or self.what_stays(xref, {COVERS, CUT_OFF}) is not None:
            self._add(COVERS if covered else CUT_OFF, first if len(pages) == 1 else None, "A part of a picture",
                      places if len(pages) == 1 else ())
        if xref > 0 and is_there(get(object_of(self._doc, xref), "Alternates")):
            self._add(LEFTOVERS, first, "A second version of a picture", places)
        if xref > 0 and self._texts.has_picture_details(xref):
            self._add(PROPERTIES, first, "The details of a picture", places)

    def what_stays(self, xref: int, kinds: Collection[str]) -> list[Quad] | None:
        """The areas of the stored picture ``xref`` that stay when ``kinds`` go. ``None`` when all of it stays, also
        because the rest has one flat colour."""
        stays = what_stays([shot for _number, shot in self.shots[xref]], kinds)
        return stays if stays is not None and (xref < 0 or holds_something(self._doc, xref, stays)) else None

    # ---- the file

    def _look_at_file(self) -> None:
        catalog = catalog_of(self._doc)
        own = [*self._texts.own_details.values()]
        for text in [*own, *(one for one in self._texts.packet_of(catalog) if one not in own)]:
            self._add(PROPERTIES, None, text)
        for _level, title, page in self._doc.get_toc():
            self._add(BOOKMARKS, page - 1 if page > 0 else None, title)
        for name in self._texts.places:
            self._add(BOOKMARKS, None, name)
        if is_there(get(catalog, "PageLabels")):
            self._add(BOOKMARKS, None, "The names of the pages")
        for name in self._doc.embfile_names():
            self._add(FILES, None, name)
        for text in self._texts.older_form_data:
            self._add(OLD_FORM, None, text)
        for key, _value in entries_of(get(catalog, "PieceInfo")):
            self._add(LEFTOVERS, None, f"Data of the program {key}")
        for tag in TagTree(self._doc).tags:
            if tag.lost:
                self._add(LEFTOVERS, None, " ".join(tag.texts))

    def _look_at_scripts(self) -> None:
        catalog, form = catalog_of(self._doc), form_of(self._doc)
        self.checked = [field for field in fields_of(form) if any(is_there(get(field, "AA", key)) for key in CHECKS)]
        used = " ".join(script_of(get(field, "AA", key)) for field in self.checked for key in CHECKS)
        pdf = _mupdf.pdf_document_from_fz_document(self._doc.this)
        for name, action in entries_of(_mupdf.pdf_load_name_tree(pdf, _mupdf.pdf_new_name("JavaScript"))):
            defined = re.findall(r"function\s+(\w+)|(\w+)\s*=\s*function", script_of(action))
            if any(re.search(rf"\b{re.escape(first or second)}\b", used) for first, second in defined):
                self.kept_scripts.add(name)
            else:
                self._add(SCRIPTS, None, f"When the file opens: {script_of(action)}")
        for action in actions_from(get(catalog, "OpenAction")):
            if kind := kind_of_action(action):
                self._add(kind, None, f"When the file opens: {_where_to(action) or script_of(action)}")
        for _key, action in entries_of(get(catalog, "AA")):
            self._add(SCRIPTS, None, f"When the file is closed, saved or printed: {script_of(action)}")

    def _look_at_details(self) -> None:
        """The details that a page, a font or a drawing keeps for itself, the pictures that are kept outside the PDF,
        and the files that belong to a part of it."""
        page_of = {self._doc.page_xref(number): number for number in range(self._doc.page_count)}
        known = {_mupdf.pdf_to_num(get(part.object, "FS")) for page in self.pages for part in page.over}
        known |= {_mupdf.pdf_to_num(about) for _name, about in entries_of(_mupdf.pdf_load_name_tree(
            _mupdf.pdf_document_from_fz_document(self._doc.this), _mupdf.pdf_new_name("EmbeddedFiles")))}
        for number, one in _reached(self._doc):
            if name_in(get(one, "Subtype")) == "Image":
                if is_there(get(one, "F")):
                    self._add(FILE_LINKS, None, f"A picture kept outside the file: {_where_to(one)}")
            elif name_in(get(one, "Type")) != "Catalog" and self._texts.packet_of(one):
                self._add(PROPERTIES, page_of.get(number), "The details of the page" if number in page_of else
                          "The details of a part of the file")
            for about in items_of(get(one, "AF")):
                if (file := _mupdf.pdf_to_num(about)) not in known:
                    known.add(file)
                    self._add(FILES, page_of.get(number), _file_name(about))

    # ---- the form

    def _look_at_form(self, boxes: dict[str, list[tuple[int, Part]]]) -> None:
        listed = {place_of(field): field for field in fields_of(form_of(self._doc))}   # one can be there twice
        for field in listed.values():
            name = field_name(field)
            places = boxes.get(name, [])
            page = places[0][0] if places else None
            there = [outline for number, part in places if number == page for outline in _outlines_of(part)]
            if why := self._why_unseen(places):
                if (why, name) not in self.fields:   # two can have one name, and are one field then
                    self._add(why, page, name, there)
                self.fields.add((why, name))
                self.items[why] |= {part.xref for _number, part in places}
                continue
            if any(is_there(get(field, "AA", key)) for key in CHECKS):
                self._add(FIELD_SCRIPTS, page, name, there)
            pressed = [*(part.object for _number, part in places), field]
            if any(kind_of_action(get(one, "A")) or any(
                    key not in CHECKS for key, _action in entries_of(get(one, "AA"))) for one in pressed):
                self.pressed += pressed
                self._add(SCRIPTS, page, text_in(get(pressed[0], "MK", "CA")) or name, there)
            if self._holds_unshown_data(field):
                self.form_data.append(field)
                self._add(FORM_DATA, page, name, there)
            if answer := self._unseen_answer(places):
                self.unseen_answers.append((field, [part for _number, part in places]))
                self._add(HIDDEN, page, answer, there)
            elif places and self._shows_something_else(field, *places[0]):
                pages = tuple(number for number, _part in places)
                self.differing_fields.append(NeedsFlatten("form field", name, pages))

    def _why_unseen(self, places: list[tuple[int, Part]]) -> str | None:
        """The kind that a field with these boxes goes with. ``None`` when a page shows one, or has a place for it."""
        whys = {self._why_unseen_there(number, part) for number, part in places}
        if None in whys:
            return None
        return LAYERS if whys == {LAYERS} else COVERS if COVERS in whys else FIELDS

    def _why_unseen_there(self, number: int, part: Part) -> str | None:
        if part.in_a_layer_that_is_off():
            return LAYERS
        x0, y0, x1, y1 = part.shapes()[0][0]
        has_size = x0 < x1 and y0 < y1
        if not part.on_screen or not has_size or not fitz.Rect(x0, y0, x1, y1).intersects(fitz.Rect(part.shown)):
            return FIELDS
        # A field that shows nothing can still be filled in. It goes only when it would show without what is there too.
        return COVERS if self.pages[number].is_lost_in_others(part) else None

    def _unseen_answer(self, places: list[tuple[int, Part]]) -> str:
        """The answer that is drawn in these boxes, when none of its letters shows in any of them."""
        drawn = [self._drawn[part.xref] for _number, part in places if part.xref in self._drawn]
        if any(None in reasons for _text, reasons in drawn):
            return ""
        return next((text for text, _reasons in drawn if text), "")

    @staticmethod
    def _holds_unshown_data(field: Any) -> bool:
        """Has ``field`` a default answer, a choice that is stored as something else than it shows, or a password?"""
        choices = [one for one in items_of(_inherited(field, "Opt")) if _mupdf.pdf_is_array(one)]
        has_code = any(text_in(_mupdf.pdf_array_get(one, 0)) != text_in(_mupdf.pdf_array_get(one, 1))
                       for one in choices)
        return (has_code or bool(text_in(_inherited(field, "DV")).strip())
                or is_a_password(field) and bool(text_in(_inherited(field, "V"))))

    def _shows_something_else(self, field: Any, number: int, box: Part) -> bool:
        """Does the page show another answer than ``field`` holds? A list shows other rows too."""
        kind = name_in(_inherited(field, "FT"))
        if kind not in ("Tx", "Ch") or is_a_password(field):
            return False
        labels = {squeezed(text_in(_mupdf.pdf_array_get(one, 0))): squeezed(text_in(_mupdf.pdf_array_get(one, 1)))
                  for one in items_of(_inherited(field, "Opt")) if _mupdf.pdf_is_array(one)}
        answer = squeezed(" ".join(field_texts(field).answers))
        answer = labels.get(answer, answer)
        drawn = squeezed("".join(PageLetters(self._doc[number], box).chars))
        if kind == "Ch" and not _mupdf.pdf_to_int(_inherited(field, "Ff")) & _DROPDOWN:
            return answer not in drawn
        return drawn != answer


def _outlines_of(part: Part) -> list[Quad]:
    return [outline for _box, outline in part.shapes()]


def _has_an_answer(field: Any) -> bool:
    """Has ``field`` words for an answer? A password shows none of them, and is in Form data that never shows."""
    return (name_in(_inherited(field, "FT")) in ("Tx", "Ch") and not is_a_password(field)
            and bool(field_texts(field).answers))


def _reached(doc: fitz.Document) -> Iterator[tuple[int, Any]]:
    """Each part of ``doc`` that its main record leads to, with its number. 0 for one that is written in another part.
    What nothing leads to is not in the file any more once it is saved."""
    waiting = [(0, _mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(doc.this)))]
    seen: set[int] = set()
    while waiting:
        number, one = waiting.pop()
        if _mupdf.pdf_is_array(one):
            inner = [*items_of(one)]
        else:
            yield number, one
            inner = [value for key, value in entries_of(one) if key not in _REMOVED_WHOLE]
        for value in inner:
            if not _mupdf.pdf_is_dict(value) and not _mupdf.pdf_is_array(value):
                continue
            its_number = int(_mupdf.pdf_to_num(value)) if _mupdf.pdf_is_indirect(value) else 0
            if its_number not in seen:
                seen |= {its_number} - {0}
                waiting.append((its_number, value))
