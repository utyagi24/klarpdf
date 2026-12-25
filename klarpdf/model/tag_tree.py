"""The words in a file's tree of tags, and whether each tag still stands for something (M214).

A tagged PDF describes itself in a tree of tags. A tag can hold words for screen readers: a picture's description
(Alt), replacement text (ActualText), or the full form of an abbreviation (E). An editor can delete a signature from
the page and leave its tag behind. The page shows nothing, and the file still says ``Signed: John Smith``. A search
finds no place for that, so Find and Redact reports it (``docs/redaction-scope.md``, row ``tags-to-nothing``).

**What counts as nothing.** A tag points at pieces of pages, each by a number, and at objects such as a comment. It is
lost when no page draws anything in any of its pieces, and none of its objects is in the file. A piece can still be in
the page's instructions and draw nothing: that is what a redaction leaves.

**Why this does not ask MuPDF which tag it is drawing.** :mod:`klarpdf.model.tag_words` does, and gets the outline of
each piece that way. But MuPDF says nothing for a tag that names its pieces by a dictionary, which the standard allows
(ISO 32000-1, 14.7.4.2), and it stops at a tree with a wrong link. That was 57 of 291 tagged pages of real documents
(M214). Here a wrong answer would call a picture deleted that is on the page. So the tree says which pieces a tag has,
and the page's own instructions say which of them draw something, in any layer.
"""

from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING, Any

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterator

_mupdf = fitz.mupdf
#: A piece of a page: the number of the page, or of the drawing shared by pages that the piece is in, and its own.
_PieceOfPage = tuple[int, int]


class TagTree:
    """The tags of ``doc`` that hold words."""

    def __init__(self, doc: fitz.Document) -> None:
        self._pdf = _mupdf.pdf_document_from_fz_document(doc.this)
        self._drawn: dict[int, set[int]] = {}

    @cached_property
    def tags(self) -> list[Tag]:
        """Every tag that holds words, in the order of the tree."""
        return [tag for tag in self.every() if tag.texts]

    @cached_property
    def root(self) -> Any:
        """The dictionary of the tree itself."""
        return _mupdf.pdf_dict_getp(_mupdf.pdf_trailer(self._pdf), "Root/StructTreeRoot")

    def every(self) -> Iterator[Tag]:
        """Every tag, in the order of the tree. The first is the tree itself."""
        waiting = [Tag(self, self.root)]
        seen: set[int] = set()   # a broken tree can lead back to itself
        while waiting:
            tag = waiting.pop()
            yield tag
            for part in reversed(list(tag.parts())):
                xref = _mupdf.pdf_to_num(part)
                if is_tag(part) and not (xref and xref in seen):
                    seen.add(xref)
                    waiting.append(Tag(self, part, tag))

    def draws(self, xref: int, piece: int) -> bool:
        """Does piece number ``piece`` of the page ``xref``, or of the shared drawing ``xref``, draw anything?"""
        if xref not in self._drawn:
            self._drawn[xref] = self._pieces_drawn(_mupdf.pdf_new_indirect(self._pdf, xref, 0)) if xref else set()
        return piece in self._drawn[xref]

    def _pieces_drawn(self, holder: Any) -> set[int]:
        instructions = holder if _mupdf.pdf_is_stream(holder) else _mupdf.pdf_dict_gets(holder, "Contents")
        resources = _mupdf.pdf_dict_get_inheritable(holder, _mupdf.pdf_new_name("Resources"))
        if _mupdf.pdf_is_null(instructions):
            return set()
        reader = _PiecesDrawn()
        _mupdf.pdf_process_contents(reader, self._pdf, resources, instructions, _mupdf.FzCookie())
        _mupdf.pdf_close_processor(reader)
        return reader.found


class Tag:
    """A tag, and what it holds."""

    def __init__(self, tree: TagTree, tag: Any, inside: Tag | None = None) -> None:
        self._tree = tree
        #: Its dictionary in the file.
        self.object = tag
        #: The tag it is in.
        self.inside = inside
        #: What it says of a picture.
        self.description = self._text("Alt")
        #: Every text it has.
        self.texts = tuple(filter(None, (self._text("ActualText"), self.description, self._text("E"))))

    def _text(self, key: str) -> str:
        text = _mupdf.pdf_dict_gets(self.object, key)
        return str(_mupdf.pdf_to_text_string(text)) if _mupdf.pdf_is_string(text) else ""

    def parts(self) -> Iterator[Any]:
        """What it holds: other tags, pieces of a page, and objects."""
        parts = _mupdf.pdf_dict_gets(self.object, "K")
        if _mupdf.pdf_is_array(parts):
            yield from (_mupdf.pdf_array_get(parts, n) for n in range(_mupdf.pdf_array_len(parts)))
        elif not _mupdf.pdf_is_null(parts):
            yield parts

    @cached_property
    def page_xref(self) -> int:
        """The number of the page it says it is on, or 0."""
        return int(_mupdf.pdf_to_num(_mupdf.pdf_dict_gets(self.object, "Pg")))

    @cached_property
    def drawn_on(self) -> set[int]:
        """The numbers of the pages that draw something in it, or in a tag inside it."""
        return self._content - {0}

    @cached_property
    def lost(self) -> bool:
        """It points at nothing: no page draws anything in it, and no object of its own is in the file."""
        return not self._content

    @cached_property
    def _content(self) -> set[int]:
        """The page of each piece that draws something, and 0 for an object."""
        found: set[int] = set()
        waiting = [self]
        while waiting:
            tag = waiting.pop()
            for part in tag.parts():
                if is_tag(part):
                    waiting.append(Tag(self._tree, part))
                elif _mupdf.pdf_is_dict(_mupdf.pdf_dict_gets(part, "Obj")):
                    found.add(0)
                else:
                    page, holder, piece = tag.piece(part)
                    if self._tree.draws(holder, piece):
                        found.add(page)
        return found

    def piece(self, part: Any) -> tuple[int, int, int]:
        """The page of ``part``, what holds the piece, and the piece's number there."""
        if _mupdf.pdf_is_int(part):
            return self.page_xref, self.page_xref, _mupdf.pdf_to_int(part)
        page = _mupdf.pdf_to_num(_mupdf.pdf_dict_gets(part, "Pg")) or self.page_xref
        shared = _mupdf.pdf_to_num(_mupdf.pdf_dict_gets(part, "Stm"))
        return page, shared or page, _mupdf.pdf_to_int(_mupdf.pdf_dict_gets(part, "MCID"))


def is_tag(part: Any) -> bool:
    """Is ``part`` another tag? A piece of a page is a number or has the type MCR, and an object has the type OBJR."""
    return _mupdf.pdf_is_dict(part) and _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(part, "Type")) not in ("MCR", "OBJR")


class _PiecesDrawn(_mupdf.PdfProcessor2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """Reads the instructions of a page, and notes the number of each piece that draws something."""

    def __init__(self) -> None:
        super().__init__()
        self.found: set[int] = set()
        self._open: list[int] = []   # the pieces open now, with -1 for one with no number
        for name in ("op_BMC", "op_BDC", "op_EMC", *_PAINTS, *_WRITES):
            getattr(self, "use_virtual_" + name)()

    def op_BMC(self, _ctx: Any, _tag: str) -> None:
        self._open.append(-1)

    def op_BDC(self, _ctx: Any, _tag: str, _raw: Any, cooked: Any) -> None:
        number = _mupdf.ll_pdf_dict_gets(cooked, "MCID")
        self._open.append(_mupdf.ll_pdf_to_int(number) if number else -1)

    def op_EMC(self, _ctx: Any) -> None:
        if self._open:
            self._open.pop()

    def note(self) -> None:
        """Something is drawn."""
        self.found.update(self._open)


#: The instructions that paint a shape or a picture, and those that write text.
_PAINTS = ("op_S", "op_s", "op_F", "op_f", "op_fstar", "op_B", "op_Bstar", "op_b", "op_bstar", "op_sh", "op_BI",
           "op_Do_image", "op_Do_form")
_WRITES = ("op_TJ", "op_Tj", "op_squote", "op_dquote")


def _paint(self: _PiecesDrawn, _ctx: Any, *_what: Any) -> None:
    self.note()


def _write(self: _PiecesDrawn, _ctx: Any, *what: Any) -> None:
    """Text with no letter in it writes nothing. A redaction can leave that."""
    if isinstance(what[-1], int):   # one string: its letters, and how many bytes they are
        written = what[-1] > 0
    else:                           # an array of strings, with the gaps between them
        parts = (_mupdf.ll_pdf_array_get(what[0], n) for n in range(_mupdf.ll_pdf_array_len(what[0])))
        written = any(_mupdf.ll_pdf_is_string(part) and _mupdf.ll_pdf_to_str_len(part) for part in parts)
    if written:
        self.note()


for _name in _PAINTS:
    setattr(_PiecesDrawn, _name, _paint)
for _name in _WRITES:
    setattr(_PiecesDrawn, _name, _write)
