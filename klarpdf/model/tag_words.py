"""The words a page's tags give screen readers in place of what the page draws (M213, #579).

A tagged PDF can say that a piece of a page reads as something else. A tag has two ways to: replacement text
(ActualText), and the full form of an abbreviation (E). The page draws ``No. US`` and the tag says ``Number
United States``. It draws ``Dr.`` and the tag says ``Doctor``. A signature drawn as a line can say ``Signed:
John Smith``. A search looks for these words too (``docs/redaction-scope.md``, rows
``actualtext`` and ``abbreviation``), and a match covers everything the tag stands for.

**How they are read.** MuPDF runs the page through a device, and tells it where each tagged piece starts and
ends, and what is drawn between. So which letters a tag stands for is what the file says, and is not worked
out from the text. MuPDF says nothing about words on a tag that holds other tags, so those are read from
the file's tree of tags.

**Two uses.** A search looks for both kinds of words (:class:`PageTags`). Copying and reading a page use
replacement text alone (:func:`actual_text`): the full form of an abbreviation is for reading aloud.

**A picture's description** (Alt text) says what a picture shows. It does not take the place of anything, so a search
does not match it, and Find and Redact reports it (M214, :mod:`klarpdf.model.reports`). The same goes for the words of a
tag whose content no viewer shows.

**One limit.** MuPDF does not say when a tag ends, only when the next one starts. So where a tag that has such
words holds other tags, text after it that is in no tag counts as the tag's, and a match in its words covers
that text too. None of the 1,850 tagged pages in the test corpus has a tag like that.
"""

from __future__ import annotations

import math
import re
from functools import cached_property
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_letters import PageLetters, union
from klarpdf.model.page_parts import parts_of
from klarpdf.model.page_text import boxes_touch, shown_area
from klarpdf.model.spelling import SOFT_HYPHEN, same_letter, spelled, squeezed

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point

_mupdf = fitz.mupdf
#: The kinds of words that stand in place of what is drawn. A picture's description (Alt) does not.
_ACTUAL_TEXT: int = _mupdf.FZ_METATEXT_ACTUALTEXT
_IN_PLACE = {_ACTUAL_TEXT: "ActualText", _mupdf.FZ_METATEXT_ABBREVIATION: "E"}
_ALT: int = _mupdf.FZ_METATEXT_ALT
_KINDS = {**_IN_PLACE, _ALT: "Alt"}


class InFile(NamedTuple):
    """Where a drawing comes in the order the page draws things in, which is the order of its text."""

    #: Its place among the page's drawings.
    number: int
    #: The letters drawn just before it and just after it, as ``PageLetters`` numbers them. Spaces do not count.
    before: int | None
    after: int | None
    #: How many spaces the page had drawn by the letter before it, by the drawing, and by the letter after it. So two
    #: of these are the same when no space is between.
    spaces: tuple[int, int, int]


class TagWords(NamedTuple):
    """One tag's words, and what they stand for."""

    words: str
    #: The letters the tag covers, as :class:`~klarpdf.model.page_letters.PageLetters` numbers them.
    letters: tuple[int, ...]
    #: The box around what it draws, on the unturned page, when it covers no letter: a signature.
    drawing: Box | None
    in_file: InFile | None = None


#: Where a letter stands, to a tenth of a point, and the letter: two can stand on one point.
_Spot = tuple[int, int, str]


class _Piece:
    """What the device saw drawn inside one tag."""

    def __init__(self, kind: int, words: str, *, inline: bool = False) -> None:
        self.kind = kind
        self.words = words
        self.inline = inline   # written in the page itself, not in the tree of tags
        self.spots: set[_Spot] = set()   # its letters, and where they stand
        self.drawn: list[Box] = []
        self.inner = False   # a tag around it has replacement text too, and that takes the place of all inside it
        # For a drawing: the spots of the letters around it, and the count of spaces at each of the three.
        self.before: _Spot | None = None
        self.after: _Spot | None = None
        self.spaces = [0, 0, 0]
        self.number = 0

    @property
    def in_place(self) -> bool:
        """Its words stand in place of what is drawn. A picture's description does not."""
        return self.kind != _ALT


class _Letters:
    """The letters of a page by where they stand, to find those a tag covers. ``shown`` is the part of the page that a
    viewer shows."""

    def __init__(self, letters: PageLetters, shown: Box) -> None:
        self._letters = letters
        self._shown = shown
        self._at: dict[tuple[int, int], list[int]] = {}
        for i, origin in enumerate(letters.origins):
            self._at.setdefault(_point(origin), []).append(i)

    def at(self, spot: _Spot | None) -> list[int]:
        """The letters at ``spot``. Where another letter stands on the same point, only those that are its letter."""
        if spot is None:
            return []
        x, y, letter = spot
        here = [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in self._at.get((x + dx, y + dy), ())]
        return [i for i in here if self._letters.chars[i] == letter] or here

    def under(self, piece: _Piece) -> tuple[int, ...]:
        """The letters ``piece`` covers. A letter with no text of its own is read as the tag's (:func:`_mend`)."""
        covered = tuple(sorted({i for spot in piece.spots for i in self.at(spot)}))
        _mend(self._letters, covered, piece.words)
        return covered

    def outline(self, piece: _Piece) -> Box | None:
        """The box around all ``piece`` stands for. ``None`` when a viewer shows none of it."""
        boxes = piece.drawn + [self._letters.boxes[i] for spot in piece.spots for i in self.at(spot)]
        box = union(boxes) if boxes else None
        return box if box is not None and boxes_touch(box, self._shown) else None

    def drawing(self, piece: _Piece) -> tuple[Box, InFile] | None:
        """The box around what ``piece`` draws, and where it comes in the page's order. ``None`` when a viewer shows
        none of it. ``piece`` covers no letter."""
        box = self.outline(piece)
        if box is None:
            return None
        before, after = self.at(piece.before), self.at(piece.after)
        a, b, c = piece.spaces
        return box, InFile(piece.number, max(before, default=None), min(after, default=None), (a, b, c))


class PageTags:
    """The words that the tags of a page hold, or those of the part of it that ``letters`` are of, and what each
    stands for. ``shown`` is the part of the page that a viewer shows."""

    def __init__(self, letters: PageLetters, shown: Box) -> None:
        self._letters = letters
        self._shown = shown
        self._pieces = _pieces(letters.page, letters.part)

    @cached_property
    def in_place(self) -> tuple[TagWords, ...]:
        """The tags whose words differ from the letters they cover.

        One thing is mended in the letters on the way. Some files draw a letter that has no text of its own, or a
        look-alike of the letter meant, and give the right one in a tag. Where a tag gives one letter for each
        letter drawn, such a letter is read as the tag's. It is what the page shows, so a match in it is an
        ordinary one (measured for M209).
        """
        letters = self._letters
        # Many files give a tag to each space, of another width for example. Without them, most of their pages need no
        # reading letter by letter.
        pieces = [piece for piece in self._pieces if piece.in_place and (
            _says_something(piece.words) or not all(letter.isspace() for _x, _y, letter in piece.spots))]
        if not pieces:
            return ()
        on_page = _Letters(letters, self._shown)
        found: list[TagWords] = []
        for piece in pieces:
            covered = on_page.under(piece)
            if squeezed(piece.words) == squeezed("".join(letters.chars[i] for i in covered)):
                continue
            if covered:
                found.append(TagWords(piece.words, covered, None))
                if len(covered) == len(piece.words) == 1 and _says_something(piece.words):
                    letters.read_as[covered[0]] = piece.words
            elif drawing := on_page.drawing(piece):
                found.append(TagWords(piece.words, (), *drawing))
        return tuple(found)

    def descriptions(self) -> list[tuple[str, Box | None]]:
        """What each picture says to screen readers, and the picture's box: ``None`` when a viewer shows none of it."""
        pictures = [piece for piece in self._pieces if not piece.in_place and (piece.drawn or piece.spots)]
        on_page = _Letters(self._letters, self._shown) if pictures else None
        return [(piece.words, on_page.outline(piece)) for piece in pictures] if on_page else []

    def drawn_out_of_view(self) -> list[str]:
        """The words that stand for a drawing, where a viewer shows none of the drawing."""
        drawn = [piece for piece in self._pieces if piece.in_place and piece.drawn and not piece.spots]
        on_page = _Letters(self._letters, self._shown) if drawn else None
        return [piece.words for piece in drawn if not on_page.outline(piece)] if on_page else []

    def for_nothing(self) -> list[str]:
        """The words written in the page itself for a piece of it that draws nothing. The words of a
        tag in the file's tree can be among them: :mod:`klarpdf.model.tag_tree` says whether it has other content."""
        return [piece.words for piece in self._pieces if piece.inline and not piece.drawn and not piece.spots]


def actual_text(page: fitz.Page) -> tuple[PageLetters, tuple[TagWords, ...]] | None:
    """The letters a viewer shows on ``page``, and the replacement text to read in place of some of them, or of a
    drawing (scope table, "Selecting and copying ActualText"). ``None`` for a page with no replacement text.

    Replacement text that holds the same words as the letters it covers is left out. Then the letters say which part of
    it is where, so each word can be selected alone.
    """
    pieces = [piece for piece in _pieces(page) if piece.kind == _ACTUAL_TEXT and not piece.inner]
    if not pieces:
        return None
    letters = PageLetters(page, everything=False)
    on_page = _Letters(letters, shown_area(page))
    found: list[TagWords] = []
    for piece in pieces:
        covered = on_page.under(piece)
        if covered:
            drawn = " ".join("".join(letters.chars[i] for i in run) for run in letters.runs(covered))
            if _in_words(piece.words) != _in_words(drawn):
                found.append(TagWords(piece.words, covered, None))
        elif not piece.spots and _says_something(piece.words) and (drawing := on_page.drawing(piece)):
            found.append(TagWords(piece.words, (), *drawing))
    return letters, tuple(found)


def words_left(doc: fitz.Document, pages: Iterable[int]) -> list[str]:
    """The words of every tag in ``doc``, also of those that stand for nothing any more, and the words written
    in ``pages`` themselves. A redaction's check reads this: a tag can keep its words after its letters are gone.
    """
    words = [value for xref in range(1, doc.xref_length()) for key in _IN_PLACE.values()
             for kind, value in (doc.xref_get_key(xref, key),) if kind == "string"]
    return words + [piece.words for number in pages for piece in _pieces(doc[number])
                    if piece.in_place and piece.inline and _says_something(piece.words)]


def ends_word(ch: str) -> bool:
    """Does ``ch`` end a word that is selected and copied? A plain space and a no-break one do, as in MuPDF's words. A
    thin space, as in ``20\u2009min``, does not."""
    return ch <= " " or ch == "\xa0"


def _in_words(text: str) -> list[str]:
    """``text`` split at its plain spaces, however many there are together. One at an end counts. Any other kind of
    space is kept, as a letter is."""
    return re.split("[\x00-\x20]+", text)


def _says_something(words: str) -> bool:
    """Do ``words`` hold more than spaces and soft hyphens?"""
    return any(ch != SOFT_HYPHEN and spelled(ch).strip() for ch in words)


def _mend(letters: PageLetters, covered: tuple[int, ...], words: str) -> None:
    """Read each drawn letter with no text of its own, or a look-alike, as the tag's letter in its place."""
    drawn = [i for i in covered if not letters.chars[i].isspace()]
    meant = [ch for ch in words if not ch.isspace()]
    if len(drawn) != len(meant):
        return
    pairs = [(i, ch) for i, ch in zip(drawn, meant, strict=True) if letters.chars[i] != ch]
    if all(same_letter(letters.chars[i], ch) for i, ch in pairs):
        for i, ch in pairs:
            letters.chars[i] = ch
            letters.mended = True


def _point(point: Point) -> tuple[int, int]:
    """``point`` to a tenth of a point: two readings of a page can differ in the last digits."""
    return (round(point[0] * 10), round(point[1] * 10))


def _pieces(page: fitz.Page, part: Part | None = None) -> list[_Piece]:
    """Every tag with words on ``page``, or on one ``part`` of it, with what it covers."""
    device = _run(page, part, in_order=False)
    if any(piece.in_place and piece.drawn and not piece.spots and _says_something(piece.words)
           for piece in device.pieces):
        # Words for a drawing. Their place in the text comes from the letters drawn before and after it. Few pages have
        # one, and noting every letter takes time, so the page is run once more for that.
        device = _run(page, part, in_order=True)
    return device.pieces


def _run(page: fitz.Page, part: Part | None, *, in_order: bool) -> _TagDevice:
    device = _TagDevice(_TagTree(page.parent), in_order=in_order)
    for drawn in parts_of(page) if part is None else (part,):
        drawn.draw(device)
        device.end_part()
    _mupdf.fz_close_device(device)
    return device


class _TagTree:
    """The document's tree of tags, for the words on a tag that holds other tags."""

    def __init__(self, doc: fitz.Document) -> None:
        trailer = _mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(doc.this))
        self._root = _mupdf.pdf_dict_getp(trailer, "Root/StructTreeRoot")

    def words(self, path: tuple[int, ...]) -> list[tuple[int, str]]:
        """The words of the tag at ``path``, each with its kind: at each level, its number among its parent's parts."""
        tag = self._root
        for number in path:
            parts = _mupdf.pdf_dict_gets(tag, "K")
            tag = _mupdf.pdf_array_get(parts, number) if _mupdf.pdf_is_array(parts) else parts
        found = ((kind, _mupdf.pdf_dict_gets(tag, key)) for kind, key in _KINDS.items())
        return [(kind, _mupdf.pdf_to_text_string(words)) for kind, words in found if _mupdf.pdf_is_string(words)]


class _TagDevice(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes the tags of a page run through it, and what is drawn inside each. ``in_order`` notes the letters around
    each drawing too."""

    def __init__(self, tree: _TagTree, *, in_order: bool) -> None:
        super().__init__()
        self.pieces: list[_Piece] = []
        self._in_order = in_order
        self._last: tuple[_Spot | None, int] = (None, 0)   # the last letter, and the spaces drawn by then
        self._spaces = 0
        self._drawings = 0
        self._waiting: list[_Piece] = []   # the drawings since the last letter
        self._tree = tree
        self._path: list[int] = []   # the open tag: at each level, its number among its parent's parts
        self._of_tag: dict[tuple[int, ...], list[_Piece]] = {}
        self._begun: list[_Piece | None] = []
        for name in ("begin_structure", "end_structure", "begin_metatext", "end_metatext", "fill_text",
                     "stroke_text", "ignore_text", "clip_text", "fill_path", "stroke_path", "fill_image",
                     "fill_image_mask", "fill_shade"):
            getattr(self, "use_virtual_" + name)()

    def begin_structure(self, _ctx: Any, _standard: int, _raw: str, number: int) -> None:
        self._path.append(number)

    def end_structure(self, _ctx: Any) -> None:
        self._path.pop()

    def begin_metatext(self, _ctx: Any, kind: int, words: str) -> None:
        """Words begin: those of the tag that holds what comes next, or words written in the page itself.

        A tag's words begin again at each piece of the page it holds, and those are one tag's.
        """
        piece = None
        if kind in _KINDS:
            own = [piece for piece in self._pieces_of(len(self._path)) if (piece.kind, piece.words) == (kind, words)]
            piece = own[0] if own else self._new(kind, words, inline=True)
        self._begun.append(piece)

    def end_metatext(self, _ctx: Any) -> None:
        self._begun.pop()

    def end_part(self) -> None:
        """A part of the page ends. What the next one draws does not follow on from it."""
        self._last, self._waiting = (None, self._spaces), []

    def _new(self, kind: int, words: str, *, inline: bool = False) -> _Piece:
        self.pieces.append(_Piece(kind, words, inline=inline))
        return self.pieces[-1]

    def _pieces_of(self, depth: int) -> list[_Piece]:
        """The words of the open tag that is ``depth`` tags deep."""
        path = tuple(self._path[:depth])
        if path not in self._of_tag:
            self._of_tag[path] = [self._new(kind, words) for kind, words in self._tree.words(path)]
        return self._of_tag[path]

    def _open(self) -> list[_Piece]:
        """The words that stand for what is drawn now: those of each tag around the one that holds it, and those
        that have begun, the outermost first. That one's own have begun. MuPDF leaves its tag open after them, so what
        the page draws next, in no tag at all, would count as the tag's."""
        found = [piece for depth in range(1, len(self._path)) for piece in self._pieces_of(depth)]
        found += [piece for piece in self._begun if piece is not None]
        if len(found) > 1:
            for piece in [piece for piece in found if piece.kind == _ACTUAL_TEXT][1:]:
                piece.inner = True
        return found

    def _letters(self, text: Any, ctm: Any) -> None:
        pieces = self._open()
        span = text.head if pieces or self._in_order else None
        while span:
            for n in range(span.len):
                item = _mupdf.FzTextSpan(span).items(n)
                at = _mupdf.fz_transform_point(_mupdf.FzPoint(item.x, item.y), _mupdf.FzMatrix(ctm))
                spot = (*_point((at.x, at.y)), chr(max(item.ucs, 0)))
                for piece in pieces:
                    piece.spots.add(spot)
                if self._in_order:
                    self._note_letter(spot)
            span = span.next

    def _note_letter(self, spot: _Spot) -> None:
        if spot[2].isspace():
            self._spaces += 1
            return
        for piece in self._waiting:
            piece.after, piece.spaces[2] = spot, self._spaces
        self._last, self._waiting = (spot, self._spaces), []

    def fill_text(self, _ctx: Any, text: Any, ctm: Any, *_paint: Any) -> None:
        self._letters(text, ctm)

    def stroke_text(self, _ctx: Any, text: Any, _stroke: Any, ctm: Any, *_paint: Any) -> None:
        self._letters(text, ctm)

    def ignore_text(self, _ctx: Any, text: Any, ctm: Any) -> None:
        self._letters(text, ctm)

    def clip_text(self, _ctx: Any, text: Any, ctm: Any, _scissor: Any) -> None:
        self._letters(text, ctm)

    def _drawing(self, rect: Any, around: float = 0.0) -> None:
        for piece in self._open():
            if self._in_order and not piece.drawn:
                piece.before, piece.spaces[0] = self._last
                piece.spaces[1] = self._spaces
                piece.number = self._drawings = self._drawings + 1
                self._waiting.append(piece)
            piece.drawn.append((rect.x0 - around, rect.y0 - around, rect.x1 + around, rect.y1 + around))

    def fill_path(self, _ctx: Any, path: Any, _even_odd: int, ctm: Any, *_paint: Any) -> None:
        self._drawing(_mupdf.ll_fz_bound_path(path, None, ctm))

    def stroke_path(self, _ctx: Any, path: Any, stroke: Any, ctm: Any, *_paint: Any) -> None:
        # The line as it runs, and half its width on each side. MuPDF's own box for a line leaves room for the
        # longest corner one could have, which reached the text above a signature.
        half = stroke.linewidth / 2 * math.sqrt(abs(ctm.a * ctm.d - ctm.b * ctm.c))
        self._drawing(_mupdf.ll_fz_bound_path(path, None, ctm), half)

    def fill_image(self, _ctx: Any, _image: Any, ctm: Any, *_paint: Any) -> None:
        # A picture fills a square of one by one, which ``ctm`` moves to its place. PyMuPDF works out the box: MuPDF
        # wants a pointer to the square, and Python can free the square before MuPDF reads it (M214).
        self._drawing(fitz.Rect(0, 0, 1, 1) * fitz.Matrix(ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f))

    def fill_image_mask(self, _ctx: Any, _image: Any, ctm: Any, *_paint: Any) -> None:
        self.fill_image(_ctx, _image, ctm)

    def fill_shade(self, _ctx: Any, shade: Any, ctm: Any, *_paint: Any) -> None:
        self._drawing(_mupdf.ll_fz_bound_shade(shade, ctm))
