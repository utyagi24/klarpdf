"""What Find and Redact marks, what it can only report, and what its options leave out (M214).

A file can hold the words searched for where no mark can go: in its title, in a comment, in a layer that is off. Find
and Redact removes what is under its marks, so those words stay in the file. This lists each such place, with its kind
and what to do about it. ``docs/redaction-scope.md`` decides which places are looked at, and what is a mark and what a
report ("What gets a mark, and what is reported").

**How to use it.** :class:`RedactionSearch` is one search of one document. Ask it for each page in turn (``on_page``),
and then once for the whole file (``in_file``). It remembers what it has reported, so that the name on 40 comments is
one report. The app gives it each page with the changes not saved yet. It takes the crop, the bookmarks and the details
of the file from the document.

**The second check.** PDFium reads the same pages for the same words (:mod:`klarpdf.model.second_reader`). A match
counts as known when the middle of each of its letters lies in a match of ours, whether that one gets a mark or a
report. That is a yes or a no, with no distance to choose. ``not_checked`` has the pages that PDFium could not read.

**One report for each place.** Text on a page has a place of its own for each match. Any other text is one place,
however often it holds the words: a comment, a choice in a form field, a title.

**The marks** have the shape they need, and say what else they cover (:mod:`klarpdf.model.redaction_marks`).

**What Match case and Whole words leave out.** With either on, the same pages are searched with both off too. Each
place found only then is left out, whether it would get a mark or a report.
"""

from __future__ import annotations

from collections import Counter
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import pymupdf as fitz

from klarpdf.model.field_texts import field_texts, plain_text
from klarpdf.model.file_texts import FileTexts
from klarpdf.model.find_text import ReadPage, Search, in_place, touches
from klarpdf.model.hidden_text import OUTSIDE
from klarpdf.model.mark_words import words_of
from klarpdf.model.page_edits import Redaction
from klarpdf.model.page_letters import box_outline, union
from klarpdf.model.page_parts import PageParts, Part
from klarpdf.model.page_text import boxes_touch, shares_line
from klarpdf.model.pymupdf_constants import PDF_ANNOT_REDACT
from klarpdf.model.redaction_marks import Marking, bare_word
from klarpdf.model.second_reader import SecondReader
from klarpdf.model.spelling import squeezed

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Hashable, Iterable, Iterator

    from klarpdf.model.find_text import Found, InText
    from klarpdf.model.page_letters import LetterId
    from klarpdf.model.redaction_marks import Mark
    from klarpdf.model.tag_tree import Tag
    from klarpdf.model.tuples import Box, Quad
    from klarpdf.model.virtual_document import VirtualDocument

_mupdf = fitz.mupdf
#: The kind of place a report is about, and what to do about it.
Kind = Literal["Cut off", "Outside the page", "Hidden layer", "Picture description", "Deleted content", "Comment",
               "Hidden comment", "Comment author", "Form data", "Hidden form field", "Old form data", "Bookmark",
               "Second check", "Document properties"]
RUN_SANITIZE = "Run Sanitize"
ADVICE: dict[Kind, str] = {
    "Cut off": RUN_SANITIZE,
    "Outside the page": RUN_SANITIZE,
    "Hidden layer": RUN_SANITIZE,
    "Picture description": "Draw a region over the picture",
    "Deleted content": RUN_SANITIZE,
    "Comment": "Edit or delete the comment",
    "Hidden comment": RUN_SANITIZE,
    "Comment author": RUN_SANITIZE,
    "Form data": "Flatten the field",
    "Hidden form field": RUN_SANITIZE,
    "Old form data": RUN_SANITIZE,
    "Bookmark": RUN_SANITIZE,
    "Second check": "Draw a region over the word",
    "Document properties": RUN_SANITIZE,
}


class Report(NamedTuple):
    """A place that holds the words and gets no mark."""

    kind: Kind
    #: The words, with a few around them.
    text: str
    #: The page it is on, counted from 0. ``None`` for the whole file.
    page: int | None = None
    #: Where on the page it is, on the unturned page. Empty when that is nowhere a viewer shows.
    boxes: tuple[Box, ...] = ()
    #: The shape each box covers.
    outlines: tuple[Quad, ...] = ()

    @property
    def advice(self) -> str:
        """What to do about it."""
        return ADVICE[self.kind]


class LeftOut(NamedTuple):
    """A place that only the options leave out."""

    #: The words it holds: ``ZX4471old`` for a search for ``ZX4471``.
    words: tuple[str, ...]
    #: The mark it can get, or why it can get none.
    found: Mark | Report


class Finds(NamedTuple):
    """What a search found on a page, or in the whole file."""

    #: The matches that get a mark, in reading order.
    marks: list[Mark]
    reports: list[Report]
    left_out: list[LeftOut]


class _Match(NamedTuple):
    """A match that gets a mark, and the part of the page it is in."""

    part: Part
    found: Found


class _Place(NamedTuple):
    """A place with a match: what it is known by, the words the match is in, and what it gets."""

    key: Hashable
    words: tuple[str, ...]
    gets: _Match | Report


class RedactionSearch:
    """One search of Find and Redact through ``vdoc``. The options are those of
    :class:`~klarpdf.model.find_text.Search`."""

    def __init__(self, vdoc: VirtualDocument, query: str, *, match_case: bool = False,
                 whole_words: bool = False) -> None:
        self._vdoc = vdoc
        self._search = Search(query, match_case=match_case, whole_words=whole_words)
        #: The same words with both options off. It finds all the other one does.
        self._wide = Search(query) if match_case or whole_words else self._search
        self._found: set[Hashable] = set()
        self._found_wide: set[Hashable] = set()
        self._files: dict[str, FileTexts] = {}
        self._tags: dict[str, list[Tag]] = {}
        self._second: dict[tuple[str, bool], SecondReader] = {}
        #: The pages that PDFium could not read, counted from 0. There, only KlarPDF looked for the words.
        self.not_checked: list[int] = []

    def on_page(self, number: int, parts: PageParts | None = None) -> Finds:
        """What page ``number`` of the document holds, counted from 0. ``parts`` is the page as the reader sees it, when
        that is not as the file has it. It can be a page of a copy of the file.

        A mark that is on the page already is for some words. No new mark says that it covers those too."""
        ref = self._vdoc.ordered[number]
        in_file = self._vdoc.page_of(ref)
        read = ReadPage(parts or PageParts(in_file), ref.crop_override)
        source = ref.source_id, ref.uncropped
        if source not in self._second:
            self._second[source] = SecondReader(in_file.parent)
        page = _PageLook(number, read, in_file, self._texts_of(ref.source_id), self._tags_of(ref.source_id),
                         self._second[source])
        if page.second_text is None:
            self.not_checked.append(number)
        found, left_out = self._sorted_out(lambda search: [*page.places(search)])
        others = [letter for edit in ref.annotations if isinstance(edit, Redaction) for letter in edit.own]
        marks, more = (page.marks(places, others) for places in (found, left_out))
        return Finds([marks[place.key] for place in found if place.key in marks], _reports(found),
                     [LeftOut(place.words, place.gets if isinstance(place.gets, Report) else more[place.key])
                      for place in left_out])

    def in_file(self) -> Finds:
        """What the file holds that belongs to no page. Ask for this last.

        A deleted tag that names a page is left to :meth:`on_page`, also when nobody asked for that page."""
        origin = self._vdoc.origin_source_id
        if origin is None:   # a new document, not saved yet: no file
            return Finds([], [], [])
        held = self._texts_of(origin)
        file = self._vdoc.sources[origin]
        pages = {file.page_xref(ref.source_page_index) for ref in self._vdoc.ordered if ref.source_id == origin}

        def places(search: Search) -> Iterator[_Place]:
            for tag in self._tags_of(origin):
                if tag.lost and tag.page_xref in pages:
                    continue
                if tag.lost:
                    yield from _held(search, "Deleted content", tag.texts, tag)
                elif not tag.drawn_on:   # it describes an object, not a drawing
                    yield from _held(search, "Picture description", (tag.description,), tag)
            texts: list[tuple[Kind, list[str]]] = [
                ("Bookmark", [str(entry[1]) for entry in self._vdoc.remapped_toc()]),
                ("Bookmark", held.places),
                ("Old form data", held.older_form_data),
                ("Document properties", held.details(self._vdoc)),
            ]
            for kind, several in texts:
                for text in several:
                    yield from _held(search, kind, (text,), (kind, " ".join(text.split())))

        found, left_out = self._sorted_out(lambda search: [*places(search)])
        return Finds([], _reports(found),
                     [LeftOut(place.words, place.gets) for place in left_out if isinstance(place.gets, Report)])

    def _texts_of(self, source: str) -> FileTexts:
        if source not in self._files:
            self._files[source] = FileTexts(self._vdoc.sources[source])
        return self._files[source]

    def _tags_of(self, source: str) -> list[Tag]:
        """The tags of the file ``source`` that hold the words."""
        if source not in self._tags:
            tags = self._texts_of(source).tags.tags
            self._tags[source] = [tag for tag in tags if any(map(self._wide.within, tag.texts))]
        return self._tags[source]

    def _sorted_out(self, places: Callable[[Search], list[_Place]]) -> tuple[list[_Place], list[_Place]]:
        """The places a search finds, and those that only its options leave out. Each place counts once in all the
        document."""
        found = _new(places(self._search), self._found)
        if self._wide is self._search:
            return found, []
        return found, [place for place in _new(places(self._wide), self._found_wide) if place.key not in self._found]


def _new(places: Iterable[_Place], known: set[Hashable]) -> list[_Place]:
    """Those of ``places`` that are not ``known`` yet. They are from now on."""
    new: list[_Place] = []
    for place in places:
        if place.key not in known:
            known.add(place.key)
            new.append(place)
    return new


def _reports(places: Iterable[_Place]) -> list[Report]:
    return [place.gets for place in places if isinstance(place.gets, Report)]


class _PageLook:
    """One page, read once, to look through with one search after another."""

    def __init__(self, number: int, read: ReadPage, page: fitz.Page, texts: FileTexts, tags: list[Tag],
                 second: SecondReader) -> None:
        self._number = number
        self._read = read
        self._page = page   # as the file has it
        self._texts = texts
        self._tags = tags   # those of the file that hold the words
        self._second = second
        #: What PDFium reads on it.
        self.second_text = second.text(page.number)

    def places(self, search: Search) -> Iterator[_Place]:
        """Every place on the page that ``search`` finds: the marks first, and then the reports in their order."""
        by_part = search.by_part(self._read)
        shown = [(part, [one for one in found if one.in_view]) for part, found in by_part]
        part_of = {id(one): part for part, found in shown for one in found}
        for one in in_place(shown, [], self._page):
            yield _Place((self._number, one.boxes), _tidy([one.words]), _Match(part_of[id(one)], one))
        yield from self._out_of_sight(search, by_part)
        yield from self._in_tags(search)
        found_in = {id(part): found for part, found in by_part}
        for part in self._read.over:
            if part.kind != "field":
                yield from self._in_mark(search, part, found_in.get(id(part), []))
        for part in self._read.over:
            if author := part.author():
                yield from _held(search, "Comment author", (author,), ("author", author), self._number)
        for part in self._read.over:
            if part.kind == "field":
                yield from self._in_field(search, part, found_in.get(id(part), []))
        yield from self._by_the_second(search, by_part)
        for text, picture in self._texts.details_on(self._page):
            for place in _held(search, "Document properties", (text,), ("details of a page", text), self._number):
                rects = self._page.get_image_rects(picture) if picture else []
                boxes = [(rect.x0, rect.y0, rect.x1, rect.y1) for rect in rects]
                yield place._replace(gets=self._with_shapes(place.gets, [(box, box_outline(box)) for box in boxes]))

    def marks(self, places: list[_Place], others: list[LetterId]) -> dict[Hashable, Mark]:
        """The marks for those of ``places`` that can get one, by what each is known by. ``others`` are the letters that
        the marks already on the page are for."""
        marking = Marking(self._read)
        matches = {place.key: place.gets for place in places if isinstance(place.gets, _Match)}
        marks = marking.flagged([marking.mark(part, found) for part, found in matches.values()], others)
        return dict(zip(matches, marks, strict=True))

    def _with_shapes(self, report: Any, shapes: Iterable[tuple[Box, Quad]]) -> Report:
        """``report`` with those of ``shapes`` that a viewer shows."""
        seen = [shape for shape in shapes if touches([shape], self._read.shown)]
        return Report(report.kind, report.text, self._number, tuple(b for b, _o in seen), tuple(o for _b, o in seen))

    def _by_the_second(self, search: Search, by_part: list[tuple[Part, list[Found]]]) -> Iterator[_Place]:
        """The matches that only PDFium finds."""
        text = self.second_text
        if text is None or not (matches := search.within(text)):
            return
        ours = [*by_part, *(search.by_part(self._every_layer) if self._every_layer else ())]
        known = [shape for _part, found in ours for one in found for shape in zip(one.boxes, one.outlines, strict=True)]
        inked = [[i for i in range(match.start, match.end) if not text[i].isspace()] for match in matches]
        boxes = self._second.boxes(self._page.number, {i for one in inked for i in one})   # at once: it opens the page
        for match, one in zip(matches, inked, strict=True):
            letters = [boxes[i] for i in one]
            if all(_lies_in_one(letter, known) for letter in letters):
                continue
            lines = letters[:1]
            for letter in letters[1:]:   # a box for each line the match is on
                if shares_line(letter, lines[-1]):
                    lines[-1] = union([lines[-1], letter])
                else:
                    lines.append(letter)
            on_page = any(boxes_touch(box, self._read.shown) for box in lines)
            kind: Kind = "Second check" if on_page else "Outside the page"
            first, end = text.rfind("\n", 0, match.start) + 1, text.find("\n", match.end)
            line = match._replace(text=text[first:end if end > 0 else None], start=match.start - first,
                                  end=match.end - first)
            report = self._with_shapes(Report(kind, line.snippet), ((box, box_outline(box)) for box in lines))
            yield _Place((self._number, "second", match.start), _tidy([match.words]), report)

    # ---- text the page draws, and nobody sees ---------------------------------------

    def _out_of_sight(self, search: Search, by_part: list[tuple[Part, list[Found]]]) -> Iterator[_Place]:
        """The text that is cut off, outside the page or in a layer that is off, down the page."""
        out: list[tuple[Kind, Found]] = []
        for part, matches in by_part:
            if part.kind != "field":
                for one in matches:
                    if not one.in_view:
                        outside = self._read.of(part).shown.hidden(one.letters) == OUTSIDE
                        out.append(("Outside the page" if outside else "Cut off", one))
        if self._every_layer:
            ordinary = {one.boxes for _part, matches in by_part for one in matches}
            out += [("Hidden layer", one) for _part, matches in search.by_part(self._every_layer) for one in matches
                    if (any(self._in_no_layer_that_is_on(i) for i in one.letters) if one.letters
                        else one.boxes not in ordinary)]
        turn = self._page.rotation_matrix
        for kind, one in sorted(out, key=lambda entry: (fitz.Rect(entry[1].boxes[0]) * turn).y0):
            report = self._with_shapes(Report(kind, one.snippet), zip(one.boxes, one.outlines, strict=True))
            yield _Place((self._number, kind, one.boxes), _tidy([one.words]), report)

    @cached_property
    def _every_layer(self) -> ReadPage | None:
        """The page itself with every layer on, for a file that has layers. What the reader drew is in no layer."""
        if not self._texts.has_layers:
            return None
        return ReadPage(PageParts(self._page, [Part("page", self._page, every_layer=True)]), self._read.shown)

    def _in_no_layer_that_is_on(self, letter: int) -> bool:
        """Is this letter of :attr:`_every_layer` left out of the page as it is?"""
        assert self._every_layer is not None
        letters = self._every_layer.of(self._every_layer.page_itself[0]).letters
        return _spot(letters.origins[letter], letters.chars[letter]) not in self._spots

    @cached_property
    def _spots(self) -> set[tuple[float, float, str]]:
        """Each letter of the page as it is, by where it stands."""
        return {_spot(at, letter) for part in self._read.page_itself for read in [self._read.of(part).letters]
                for at, letter in zip(read.origins, read.chars, strict=True)}

    # ---- words for screen readers ---------------------------------------------------

    def _in_tags(self, search: Search) -> Iterator[_Place]:
        for number, (kind, text, box) in enumerate(self.tag_texts):
            for place in _held(search, kind, (text,), (self._number, "tag", number)):
                yield place._replace(gets=self._with_shapes(place.gets, [(box, box_outline(box))] if box else []))
        for tag in self._tags:
            if tag.lost and tag.page_xref == self._page.xref:
                yield from _held(search, "Deleted content", tag.texts, tag, self._number)

    @cached_property
    def tag_texts(self) -> list[tuple[Kind, str, Box | None]]:
        """The words of tags that take the place of nothing a viewer shows, and the box of what they are about."""
        read = [self._read.of(part).tags for part in self._read.page_itself]
        pictures = [one for tags in read for one in tags.descriptions()]
        texts: list[tuple[Kind, str, Box | None]] = [
            ("Picture description" if box else "Outside the page", text, box) for text, box in pictures]
        texts += [("Outside the page", text, None) for tags in read for text in tags.drawn_out_of_view()]
        if self._every_layer:
            read = [self._every_layer.of(self._every_layer.page_itself[0]).tags]
            texts += [("Hidden layer", *one) for one in read[0].descriptions() if one not in pictures]
        in_tree = {text for tag in self._tags for text in tag.texts}
        texts += [("Deleted content", text, None) for tags in read for text in tags.for_nothing()
                  if text not in in_tree]
        # MuPDF gives no outline for some tags (klarpdf.model.tag_tree). The picture is still on this page.
        given = {text for _kind, text, _box in texts}
        texts += [("Picture description", tag.description, None) for tag in self._tags
                  if tag.description and tag.description not in given and self._page.xref in tag.drawn_on]
        return texts

    # ---- marks and form fields ------------------------------------------------------

    def _in_mark(self, search: Search, part: Part, drawn: list[Found]) -> Iterator[_Place]:
        """The text a comment or another mark keeps, and does not show on the page. A redaction mark's words are on the
        page once it is applied."""
        if part.kind != "text box" and not part.holds_a_comment:
            return
        texts = [part.text("Contents"), plain_text(part.text("RC"))]   # plain, and with its formatting
        if _mupdf.pdf_annot_type(part.annot) == PDF_ANNOT_REDACT:
            texts += words_of(part.object)
        if part.kind == "text box":   # it draws one of the two, and that is searched as the page's text is
            texts = [text for text in texts if _holds_more(search, text, drawn)]
        shapes = part.shapes()
        kind: Kind = "Comment"
        if part.in_a_layer_that_is_off():
            kind = "Hidden layer"
        elif part.kind == "text box" or not part.on_screen:
            kind = "Hidden comment"
        elif not touches(shapes, self._read.shown):
            kind = "Outside the page"
        for place in _held(search, kind, texts, (self._number, "mark", self._read.over.index(part))):
            yield place._replace(gets=self._with_shapes(place.gets, shapes))

    def _in_field(self, search: Search, part: Part, drawn: list[Found]) -> Iterator[_Place]:
        """What a form field holds and does not show."""
        name, answers, others = field_texts(part.object)
        shapes = part.shapes()
        kind: Kind = "Form data"
        if part.in_a_layer_that_is_off():
            kind = "Hidden layer"
        elif not part.on_screen or not all(map(_has_size, shapes)) or not touches(shapes, self._read.shown):
            kind = "Hidden form field"
        held = [text for text in answers if _holds_more(search, text, [one for one in drawn if one.in_view])]
        held += [text for text in others if search.within(text) and not self._shows(search, part, text)]
        # Its picture can be older than its answer, and can run on past its edge.
        kept = squeezed(" ".join([*answers, *others]))
        held += [one.snippet for one in drawn if not one.in_view and squeezed(one.words) not in kept]
        for text in held:
            for place in _held(search, kind, (text,), ("field", name, squeezed(text))):
                yield place._replace(gets=self._with_shapes(place.gets, shapes))

    def _shows(self, search: Search, part: Part, text: str) -> bool:
        """Does a line of the field ``part`` show the choice ``text``, or as much of it as holds the matches?"""
        read = self._read.of(part)
        chars, in_view = read.letters.chars, read.shown.in_view
        lines = ["".join(chars[i] for i in line if chars[i].isspace() or in_view([i])) for line in read.letters.lines]
        return any(squeezed(line) and squeezed(text).startswith(squeezed(line))
                   and len(search.within(line)) >= len(search.within(text)) for line in [*lines, " ".join(lines)])


def _held(search: Search, kind: Kind, texts: Iterable[str], key: Hashable, page: int | None = None) -> Iterator[_Place]:
    """The report on a place that holds ``texts``, when one of them has a match."""
    for text in texts:
        if matches := search.within(text):
            yield _Place(key, _tidy(one.words for one in matches), Report(kind, matches[0].snippet, page))
            return


def _holds_more(search: Search, text: str, drawn: list[Found]) -> bool:
    """Does ``text`` hold a match that is not among those ``drawn``? They are told apart by the words they are in, so
    an old answer that shows does not stand for the new one."""
    def words(matches: Iterable[InText | Found]) -> Counter[tuple[str, ...]]:
        return Counter(_tidy([one.words]) for one in matches)

    return bool(words(search.within(text)) - words(drawn))


def _tidy(words: Iterable[str]) -> tuple[str, ...]:
    """``words``, each once, without the comma or the bracket beside a word."""
    return tuple(dict.fromkeys(map(bare_word, words)))


def _has_size(shape: tuple[Box, Quad]) -> bool:
    (x0, y0, x1, y1), _outline = shape
    return x0 < x1 and y0 < y1


def _lies_in_one(letter: Box, shapes: list[tuple[Box, Quad]]) -> bool:
    """Is the middle of ``letter`` inside one of ``shapes``? Its box answers for most of them, and is far quicker."""
    x, y = (letter[0] + letter[2]) / 2, (letter[1] + letter[3]) / 2
    return any(box[0] <= x <= box[2] and box[1] <= y <= box[3] and fitz.Point(x, y) in fitz.Quad(outline)
               for box, outline in shapes)


def _spot(at: tuple[float, float], letter: str) -> tuple[float, float, str]:
    return round(at[0], 1), round(at[1], 1), letter
