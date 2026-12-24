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

**One limit.** MuPDF does not say when a tag ends, only when the next one starts. So where a tag that has such
words holds other tags, text after it that is in no tag counts as the tag's, and a match in its words covers
that text too. None of the 1,850 tagged pages in the test corpus has a tag like that.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_letters import union
from klarpdf.model.page_parts import parts_of
from klarpdf.model.page_text import boxes_touch, shown_area
from klarpdf.model.spelling import SOFT_HYPHEN, same_letter, spelled, squeezed

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

    from klarpdf.model.page_letters import PageLetters
    from klarpdf.model.page_parts import Part
    from klarpdf.model.tuples import Box, Point

_mupdf = fitz.mupdf
#: The kinds of words that stand in place of what is drawn. A picture's description (Alt) does not.
_IN_PLACE = {_mupdf.FZ_METATEXT_ACTUALTEXT: "ActualText", _mupdf.FZ_METATEXT_ABBREVIATION: "E"}


class TagWords(NamedTuple):
    """One tag's words, and what they stand for."""

    words: str
    #: The letters the tag covers, as :class:`~klarpdf.model.page_letters.PageLetters` numbers them.
    letters: tuple[int, ...]
    #: The box around what it draws, on the unturned page, when it covers no letter: a signature.
    drawing: Box | None


class _Piece:
    """What the device saw drawn inside one tag."""

    def __init__(self, words: str, *, inline: bool = False) -> None:
        self.words = words
        self.inline = inline   # written in the page itself, not in the tree of tags
        self.spots: set[tuple[int, int]] = set()   # where its letters stand
        self.drawn: list[Box] = []


def tag_words(letters: PageLetters) -> tuple[TagWords, ...]:
    """The tags of a page whose words differ from the letters they cover.

    One thing is mended in ``letters`` on the way. Some files draw a letter that has no text of its own, or a
    look-alike of the letter meant, and give the right one in a tag. Where a tag gives one letter for each
    letter drawn, such a letter is read as the tag's. It is what the page shows, so a match in it is an
    ordinary one (measured for M209).
    """
    page = letters.page
    pieces = _pieces(page, letters.part)
    if not pieces:
        return ()
    at: dict[tuple[int, int], list[int]] = {}
    for i, origin in enumerate(letters.origins):
        at.setdefault(_spot(origin), []).append(i)
    found: list[TagWords] = []
    for piece in pieces:
        covered = tuple(sorted({i for spot in piece.spots for near in _around(spot) for i in at.get(near, ())}))
        _mend(letters, covered, piece.words)
        differs = squeezed(piece.words) != squeezed("".join(letters.chars[i] for i in covered))
        drawing = None if covered or not piece.drawn else union(piece.drawn)
        if drawing is not None and not boxes_touch(drawing, shown_area(page)):
            drawing = None
        if differs and (covered or drawing is not None):
            found.append(TagWords(piece.words, covered, drawing))
        if differs and len(covered) == len(piece.words) == 1:
            letters.read_as[covered[0]] = piece.words
    return tuple(found)


def words_left(doc: fitz.Document, pages: Iterable[int]) -> list[str]:
    """The words of every tag in ``doc``, also of those that stand for nothing any more, and the words written
    in ``pages`` themselves. A redaction's check reads this: a tag can keep its words after its letters are gone.
    """
    words = [value for xref in range(1, doc.xref_length()) for key in _IN_PLACE.values()
             for kind, value in (doc.xref_get_key(xref, key),) if kind == "string"]
    return words + [piece.words for number in pages for piece in _pieces(doc[number]) if piece.inline]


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


def _spot(point: Point) -> tuple[int, int]:
    """Where a letter stands, to a tenth of a point: two readings of a page can differ in the last digits."""
    return (round(point[0] * 10), round(point[1] * 10))


def _around(spot: tuple[int, int]) -> list[tuple[int, int]]:
    return [(spot[0] + dx, spot[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]


def _pieces(page: fitz.Page, part: Part | None = None) -> list[_Piece]:
    """Every tag on ``page``, or on one ``part`` of it, whose words hold more than spaces, with what it covers.
    Many files give each space a tag of its own."""
    device = _TagDevice(_TagTree(page.parent))
    for drawn in parts_of(page) if part is None else (part,):
        drawn.draw(device)
    _mupdf.fz_close_device(device)
    return [piece for piece in device.pieces
            if any(ch != SOFT_HYPHEN and spelled(ch).strip() for ch in piece.words)]


class _TagTree:
    """The document's tree of tags, for the words on a tag that holds other tags."""

    def __init__(self, doc: fitz.Document) -> None:
        trailer = _mupdf.pdf_trailer(_mupdf.pdf_document_from_fz_document(doc.this))
        self._root = _mupdf.pdf_dict_getp(trailer, "Root/StructTreeRoot")

    def words(self, path: tuple[int, ...]) -> list[str]:
        """The words of the tag at ``path``: at each level, its number among its parent's parts."""
        tag = self._root
        for number in path:
            parts = _mupdf.pdf_dict_gets(tag, "K")
            tag = _mupdf.pdf_array_get(parts, number) if _mupdf.pdf_is_array(parts) else parts
        found = (_mupdf.pdf_dict_gets(tag, key) for key in _IN_PLACE.values())
        return [_mupdf.pdf_to_text_string(words) for words in found if _mupdf.pdf_is_string(words)]


class _TagDevice(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Notes the tags of a page run through it, and what is drawn inside each."""

    def __init__(self, tree: _TagTree) -> None:
        super().__init__()
        self.pieces: list[_Piece] = []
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
        if kind in _IN_PLACE:
            own = [piece for piece in self._pieces_of(len(self._path)) if piece.words == words]
            piece = own[0] if own else self._new(words, inline=True)
        self._begun.append(piece)

    def end_metatext(self, _ctx: Any) -> None:
        self._begun.pop()

    def _new(self, words: str, *, inline: bool = False) -> _Piece:
        self.pieces.append(_Piece(words, inline=inline))
        return self.pieces[-1]

    def _pieces_of(self, depth: int) -> list[_Piece]:
        """The words of the open tag that is ``depth`` tags deep."""
        path = tuple(self._path[:depth])
        if path not in self._of_tag:
            self._of_tag[path] = [self._new(words) for words in self._tree.words(path)]
        return self._of_tag[path]

    def _open(self) -> list[_Piece]:
        """The words that stand for what is drawn now: those that have begun, and those of each tag around the
        one that holds it. That one's own have begun. MuPDF leaves its tag open after them, so what the page
        draws next, in no tag at all, would count as the tag's."""
        found = [piece for piece in self._begun if piece is not None]
        for depth in range(1, len(self._path)):
            found += self._pieces_of(depth)
        return found

    def _letters(self, text: Any, ctm: Any) -> None:
        pieces = self._open()
        span = text.head if pieces else None
        while span:
            for n in range(span.len):
                item = _mupdf.FzTextSpan(span).items(n)
                at = _mupdf.fz_transform_point(_mupdf.FzPoint(item.x, item.y), _mupdf.FzMatrix(ctm))
                for piece in pieces:
                    piece.spots.add(_spot((at.x, at.y)))
            span = span.next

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
            piece.drawn.append((rect.x0 - around, rect.y0 - around, rect.x1 + around, rect.y1 + around))

    def fill_path(self, _ctx: Any, path: Any, _even_odd: int, ctm: Any, *_paint: Any) -> None:
        self._drawing(_mupdf.ll_fz_bound_path(path, None, ctm))

    def stroke_path(self, _ctx: Any, path: Any, stroke: Any, ctm: Any, *_paint: Any) -> None:
        # The line as it runs, and half its width on each side. MuPDF's own box for a line leaves room for the
        # longest corner one could have, which reached the text above a signature.
        half = stroke.linewidth / 2 * math.sqrt(abs(ctm.a * ctm.d - ctm.b * ctm.c))
        self._drawing(_mupdf.ll_fz_bound_path(path, None, ctm), half)

    def fill_image(self, _ctx: Any, _image: Any, ctm: Any, *_paint: Any) -> None:
        self._drawing(_mupdf.ll_fz_transform_rect(_mupdf.FzRect(_mupdf.FzRect.Fixed_UNIT).internal(), ctm))

    def fill_image_mask(self, _ctx: Any, _image: Any, ctm: Any, *_paint: Any) -> None:
        self.fill_image(_ctx, _image, ctm)

    def fill_shade(self, _ctx: Any, shade: Any, ctm: Any, *_paint: Any) -> None:
        self._drawing(_mupdf.ll_fz_bound_shade(shade, ctm))
