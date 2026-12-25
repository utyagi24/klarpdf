"""Reads the instructions that draw a page, as MuPDF's filter writes them (M215.3).

What a mark takes away is decided for each letter, shape and picture, and MuPDF asks for them one by one
(:mod:`klarpdf.model.content_filter`). It does not say which tag one belongs to, which shared drawing it is in, or what
it is painted with. So :class:`Drawing` reads that from the instructions, in the same order.

Only MuPDF's own output is read here. It is plain ASCII, and it writes each thing in one way.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, NamedTuple, TypeAlias

import pymupdf as fitz

from klarpdf.model.shared_drawings import WORDS, mask_of

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Container, Iterable, Iterator

_mupdf = fitz.mupdf

#: The parts of the instructions: a picture written there, a string, the marks of a dictionary, a string in hexadecimal,
#: the marks of a list, a name, and a number or an operator.
_TOKEN = re.compile(rb"""BI\s.*?\sID\s[^>]*>\s*EI(?=\s|$) | \((?:[^()\\]|\\.)*\) | <<|>> | <[0-9A-Fa-f\s]*> | [\[\]]
                         | /[^\s()<>\[\]{}/%]* | [^\s()<>\[\]{}/%]+""", re.DOTALL | re.VERBOSE)
_LETTER = re.compile(rb"\\(?:[0-7]{1,3}|.)|[^\\]", re.DOTALL)
_WRITES = frozenset((b"Tj", b"TJ", b"'", b'"'))
_NEW_LINES = frozenset((b"Td", b"TD", b"T*", b"Tm"))
#: What ends a shape, and which of the two colours it is painted in.
_ENDS = {b"n": "", b"f": "f", b"F": "f", b"f*": "f", b"S": "s", b"s": "s", b"B": "fs", b"B*": "fs", b"b": "fs",
         b"b*": "fs"}
#: What sets the colour to fill with, and the colour of lines. A pattern is set by its name.
_FILL_COLOURS = frozenset((b"g", b"rg", b"k", b"cs", b"sc", b"scn"))
_LINE_COLOURS = frozenset((b"G", b"RG", b"K", b"CS", b"SC", b"SCN"))
_WORDS = tuple(word.encode() for word in WORDS)
#: What the names start with that KlarPDF gives to things for a while.
OURS = "KlarPDF."
#: What an empty pattern says about itself when it stands for one that draws letters or pictures.
OF_THINGS = OURS + "Things"
_ASIDE = OURS.encode()
#: The settings that MuPDF takes to hold where a drawing starts. It leaves out an instruction that sets one of these.
START = b"1 w 0 J 0 j 10 M 0 Tc 0 Tw 100 Tz 0 TL 0 Ts 0 Tr "
#: The name that MuPDF writes for a font that a graphics state sets. No list has it.
_STATE_FONT = b"/ExtGState"
#: A shape that draws nothing. MuPDF asks for it, so it shows how far a pass has come.
SIGN = b" 0 0 0 0 re n "

#: How something is moved, scaled and turned: the six numbers of a ``cm`` instruction.
Move: TypeAlias = tuple[float, float, float, float, float, float]
_NOT_MOVED: Move = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


class Piece:
    """A piece of a page's instructions, between the two that mark it."""

    def __init__(self, tag: tuple[int, int], about: tuple[int, int], number: int | None) -> None:
        #: Where the name of its tag starts and ends in the instructions.
        self.tag = tag
        #: Where what the file says about it starts and ends. Both are the same place when it says nothing.
        self.about = about
        #: The number that a tag knows it by.
        self.number = number
        #: How much it draws: its letters in bytes, and its shapes and pictures.
        self.draws = 0


class Picture(NamedTuple):
    """A picture that some instructions draw."""

    #: Its name there. ``None`` for one that is written in the instructions themselves, from ``start`` to ``end``.
    name: str | None
    start: int = 0
    end: int = 0
    #: Whether it is a stencil that is painted with a :class:`Pattern`.
    of_things: bool = False


class Pattern:
    """A pattern that some instructions set as a colour."""

    def __init__(self, what: Any, start: Move, span: tuple[int, int]) -> None:
        self.object = what
        #: How the drawing that set it is moved and scaled on the page. The pattern is laid out from there.
        self.start = start
        #: Where the instruction that sets it starts and ends.
        self.span = span
        #: Whether it draws letters or pictures.
        self.of_things = not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(what, OF_THINGS))
        #: Whether anything is painted with it.
        self.painted = False


class Filled(NamedTuple):
    """An instruction that fills a shape with a :class:`Pattern`."""

    pattern: Pattern
    drawing: Drawing
    #: Where the shape starts, where it ends and the instruction starts, and where that ends.
    span: tuple[int, int, int]
    #: How the page is moved and scaled there.
    moved: Move
    #: How many shared drawings are drawn before it.
    after: int


class Paint(NamedTuple):
    """A shape, or a part of one that stands by itself. MuPDF asks for each of them, and for each clipping shape."""

    #: For a gradient, the clipping shapes around it, each with the numbers of its parts. MuPDF says how large a
    #: gradient could be, and not where it can be seen.
    gradient_in: tuple[range, ...] | None = None
    #: Set for a shape that is filled with a pattern which draws letters or pictures.
    filled: Filled | None = None
    #: Whether its line is drawn with such a pattern.
    drawn_with_things: bool = False


class Inner(NamedTuple):
    """A shared drawing at one place where a page or a drawing draws it."""

    name: str
    drawing: Drawing
    #: Where the instruction that draws it starts and ends.
    span: tuple[int, int]


class MaskSet(NamedTuple):
    """An instruction that sets a graphics state with a soft mask."""

    #: The drawing of the mask.
    drawing: Any
    #: Where the name of the state starts and ends.
    span: tuple[int, int]
    #: How the drawing is moved and scaled there, compared with where it starts.
    moved: Move


class ClipText(NamedTuple):
    """Letters that are a clipping shape. What is drawn after them shows only inside them, up to the ``Q`` that ends
    it."""

    #: The number of the first shape after the letters, and of the first one after the ``Q``.
    ends: int
    after: int
    #: Where the letters start and end in the instructions, and where the ``Q`` ends.
    span: tuple[int, int]
    until: int
    #: How letters are drawn there: the number that ``Tr`` sets.
    mode: int


class Gap(NamedTuple):
    """A number that moves the next letter along its line. It is at the start of a line, or right after the size or the
    width of letters has changed. There MuPDF can write the number for another size, and then it is wrong."""

    drawing: Drawing
    #: Where it starts in the instructions.
    start: int
    #: How many shapes MuPDF asks for before it.
    shapes: int


class _State(NamedTuple):
    """What the instructions have set, as far as it matters here."""

    moved: Move = _NOT_MOVED
    mode: int = 0
    #: The size of letters, and how wide they are drawn, in hundredths.
    size: tuple[float, float] = (0.0, 100.0)
    #: The font that a graphics state has set.
    font: Any = None
    clips: tuple[range, ...] = ()
    #: What shapes are filled with, and what lines are drawn with, where that is a pattern.
    fill: Pattern | None = None
    line: Pattern | None = None


class Drawing:
    """The instructions of a page, or of a shared drawing on it."""

    def __init__(self, holder: Any, resources: Any, instructions: bytes, *, around: Drawing | None = None,
                 state: _State | None = None, start: Move = _NOT_MOVED) -> None:
        """``around`` is the drawing that draws it, ``state`` is what holds where it starts, and ``start`` is how it is
        moved and scaled on the page."""
        self.holder = holder
        self.resources = resources
        self.instructions = instructions
        self.pieces: list[Piece] = []
        #: What it draws besides letters and shapes, in order.
        self.items: list[Inner | Picture] = []
        self.masks: list[MaskSet] = []
        self.clip_texts: list[ClipText] = []
        #: Where the name of each font is that a graphics state has set, and the font.
        self.state_fonts: list[tuple[tuple[int, int], Any]] = []
        #: Each pattern that it sets as a colour.
        self.patterns: list[Pattern] = []
        #: What to write for each shape that is painted and clips too, so that it is two shapes.
        self.in_two: list[tuple[int, int, bytes]] = []
        self.draws = 0
        #: Every shape on the page, in the order MuPDF asks for them.
        self.paints: list[Paint] = around.paints if around else []
        #: The same for the gaps that can be wrong.
        self.gaps: list[Gap] = around.gaps if around else []
        self.start = start
        self._read(state or _State())

    def names(self, which: str) -> Any:
        """One of the lists of names that the instructions use: ``XObject``, ``ExtGState``, ``Pattern`` and others."""
        return _mupdf.pdf_dict_gets(self.resources, which)

    def add_name(self, which: str, name: str, what: Any) -> None:
        """Have ``name`` stand for ``what`` in one of the lists of names. A drawing need not have that list yet."""
        names = self.names(which)
        if _mupdf.pdf_is_null(names):
            names = _mupdf.pdf_dict_puts_dict(self.resources, which, 1)
        _mupdf.pdf_dict_puts(names, name, what)

    @property
    def inner(self) -> list[Inner]:
        """The shared drawings in it, one for each time that it draws one."""
        return [item for item in self.items if isinstance(item, Inner)]

    def every(self) -> Iterator[Drawing]:
        """This one, and each shared drawing in it, in the order they are drawn."""
        yield self
        for inner in self.inner:
            yield from inner.drawing.every()

    def pictures(self) -> Iterator[tuple[Drawing, Picture]]:
        """The pictures here and in the drawings inside, in the order they are drawn, each with the drawing it is in."""
        for item in self.items:
            if isinstance(item, Picture):
                yield self, item
            else:
                yield from item.drawing.pictures()

    @property
    def xref(self) -> int:
        """The number of the page or the drawing."""
        return int(_mupdf.pdf_to_num(self.holder))

    def _read(self, state: _State) -> None:
        open_now: list[Piece] = []
        saved: list[_State] = []
        text_at, clips_text = 0, False   # the text that is being written
        clipping: list[tuple[int, ClipText]] = []   # each with how many states were saved there
        parts, clips_at, shape_at = 0, None, 0   # of the shape that is being drawn
        line_size: tuple[float, float] | None = None   # of the last letter or gap in the line
        before: list[re.Match[bytes]] = []   # what stands before an operator
        for token in _TOKEN.finditer(self.instructions):
            text = token.group()
            first = text[:1]
            if first in b"(<>[]/+-.0123456789":
                before.append(token)
                continue
            drawn = 0
            if text in _WRITES:
                drawn = sum(map(_length, (one.group() for one in before)))
                if text == b"TJ" and before[1].group()[:1] in b"-.0123456789" and line_size != state.size:
                    self.gaps.append(Gap(self, before[0].start(), len(self.paints)))
                line_size = state.size
                _painted_with(state, fill=state.mode % 4 in (0, 2), line=state.mode % 4 in (1, 2))
                clips_text = clips_text or state.mode >= 4
            elif text == b"BT":
                text_at, clips_text, line_size = token.start(), False, None
            elif text in _NEW_LINES:
                line_size = None
            elif text == b"Tz":
                state = state._replace(size=(state.size[0], float(before[-1].group())))
            elif text == b"ET":
                if clips_text:
                    span = text_at, token.start()
                    clipping.append((len(saved), ClipText(len(self.paints), 0, span, 0, state.mode)))
            elif text == b"Tr":
                state = state._replace(mode=int(before[-1].group()))
            elif text in (b"m", b"re"):
                shape_at = shape_at if parts else before[0].start()
                parts += 1
            elif text in _ENDS:
                drawn = int(text != b"n")
                numbers = range(len(self.paints), len(self.paints) + parts)
                fill, line = _painted_with(state, fill="f" in _ENDS[text], line="s" in _ENDS[text])
                paint = Paint(drawn_with_things=line is not None and line.of_things)
                if fill is not None and fill.of_things:
                    paint = paint._replace(filled=Filled(fill, self, (shape_at, token.start(), token.end()),
                                                         joined(state.moved, self.start), len(self.inner)))
                self.paints += [paint] * parts
                if clips_at is not None:
                    state = state._replace(clips=(*state.clips, numbers))
                    if drawn:
                        path, rule = self.instructions[shape_at:clips_at], self.instructions[clips_at:token.start()]
                        self.in_two.append((clips_at, token.end(), text + b" " + path + rule + b"n"))
                parts, clips_at = 0, None
            elif text == b"sh":
                drawn = 1
                self.paints.append(Paint(gradient_in=state.clips))
            elif text == b"q":
                saved.append(state)
            elif text == b"Q":   # MuPDF writes one for each q
                while clipping and clipping[-1][0] == len(saved):
                    self.clip_texts.append(clipping.pop()[1]._replace(after=len(self.paints), until=token.end()))
                state = saved.pop()
            elif text in (b"W", b"W*"):
                clips_at = token.start()
            elif text in _FILL_COLOURS:
                state = state._replace(fill=self._pattern(before, token.end()))
            elif text in _LINE_COLOURS:
                state = state._replace(line=self._pattern(before, token.end()))
            elif text == b"BMC":
                open_now.append(Piece(before[-1].span(), (token.start(), token.start()), None))
                self.pieces.append(open_now[-1])
            elif text == b"BDC":
                open_now.append(self._piece(before))
                self.pieces.append(open_now[-1])
            elif text == b"EMC" and open_now:
                open_now.pop()
            elif text == b"cm":
                a, b, c, d, e, f = (float(one.group()) for one in before)
                state = state._replace(moved=joined((a, b, c, d, e, f), state.moved))
            elif text == b"Do":
                drawn = self._drawn(before[-1], token.end(), state)
            elif text == b"gs":
                sets = _mupdf.pdf_dict_gets(self.names("ExtGState"), before[-1].group()[1:].decode("latin-1"))
                if not _mupdf.pdf_is_null(mask_of(sets)):
                    self.masks.append(MaskSet(mask_of(sets), before[-1].span(), state.moved))
                font = _mupdf.pdf_dict_gets(sets, "Font")
                if _mupdf.pdf_is_array(font):
                    state = state._replace(font=_mupdf.pdf_array_get(font, 0))
            elif text == b"Tf":
                state = state._replace(size=(float(before[-1].group()), state.size[1]))
                if before[0].group() == _STATE_FONT:
                    self.state_fonts.append((before[0].span(), state.font))
            elif first == b"B" and text.endswith(b"EI"):
                fill, _line = _painted_with(state, fill=b"/IM true" in text)
                self.items.append(Picture(None, token.start(), token.end(), fill is not None and fill.of_things))
                drawn = 1
            before.clear()
            if drawn:
                self.draws += drawn
                for piece in open_now:
                    piece.draws += drawn

    def _pattern(self, colour: list[re.Match[bytes]], end: int) -> Pattern | None:
        """The pattern that a ``colour`` names, or ``None`` for a plain one. ``end`` is where the instruction ends."""
        name = colour[-1].group()[1:].decode("latin-1") if colour and colour[-1].group()[:1] == b"/" else ""
        what = _mupdf.pdf_dict_gets(self.names("Pattern"), name)
        if _mupdf.pdf_is_null(what):
            return None
        self.patterns.append(Pattern(what, self.start, (colour[0].start(), end)))
        return self.patterns[-1]

    def _drawn(self, token: re.Match[bytes], end: int, state: _State) -> int:
        """Note the picture or the shared drawing that ``token`` names. Gives how much it draws."""
        name = token.group()[1:].decode("latin-1")
        what = _mupdf.pdf_dict_gets(self.names("XObject"), name)
        if _mupdf.pdf_to_name(_mupdf.pdf_dict_gets(what, "Subtype")) != "Form":
            fill, _line = _painted_with(state, fill=bool(_mupdf.pdf_to_bool(_mupdf.pdf_dict_gets(what, "ImageMask"))))
            self.items.append(Picture(name, of_things=fill is not None and fill.of_things))
            return 1
        written = bytes(_mupdf.fz_buffer_extract_copy(_mupdf.pdf_load_stream(what)))
        start = joined(matrix_of(what), joined(state.moved, self.start))
        # MuPDF writes a drawing as if these had no other value before it. The drawing says it itself when they have.
        drawing = Drawing(what, _mupdf.pdf_dict_gets(what, "Resources"), written, around=self,
                          state=state._replace(moved=_NOT_MOVED, mode=0, size=_State().size), start=start)
        self.items.append(Inner(name, drawing, (token.start(), end)))
        return drawing.draws

    def _piece(self, before: list[re.Match[bytes]]) -> Piece:
        """The piece that starts after a tag and what the file says about it: a dictionary, or the name of a list."""
        tag, about = before[0].span(), (before[1].start(), before[-1].end())
        written = self.instructions[slice(*about)]
        if written.startswith(b"/"):
            number = _mupdf.pdf_dict_gets(self._words_of(written), "MCID")
            return Piece(tag, about, _mupdf.pdf_to_int(number) if _mupdf.pdf_is_int(number) else None)
        number = re.search(rb"/MCID\s+(\d+)", written)
        return Piece(tag, about, int(number.group(1)) if number else None)

    def about(self, piece: Piece) -> bytes:
        """What the file says about ``piece``."""
        return self.instructions[slice(*piece.about)]

    def unpainted(self) -> Iterator[tuple[int, int, bytes]]:
        """What to write so that it does not set a pattern which nothing is painted with. MuPDF writes the colour that
        holds at a clipping shape, painted with or not, and the pattern can have a picture in it."""
        for pattern in self.patterns:
            if not pattern.painted:
                yield *pattern.span, b""

    def signed(self) -> Iterator[tuple[int, int, bytes]]:
        """What to write so that a pass can tell where letters that clip start and end, and what shows in them. When
        they all go, MuPDF would leave out the rest up to the ``Q`` and not say so. It does not when ``Tr`` is 0 at the
        end."""
        for (start, end), until, mode in ((text.span, text.until, text.mode) for text in self.clip_texts):
            yield start, start, SIGN
            yield end, end + len(b"ET"), b" 0 Tr ET %d Tr" % mode + SIGN
            yield until, until, SIGN

    def counted(self) -> Iterator[tuple[int, int, bytes]]:
        """What to write so that each piece can be found again after a pass, which leaves out some with nothing in them:
        its place among the pieces goes in the name of its tag. The words in it get names that MuPDF passes over,
        because it leaves out a piece with words of its own when a letter in it goes."""
        for n, piece in enumerate(self.pieces):
            start, end = piece.tag
            yield start, end, b"/" + _ASIDE + b"%d." % n + self.instructions[start + 1:end]
            yield *piece.about, _renamed(self.about(piece), {b"/" + key: b"/" + _ASIDE + key for key in _WORDS})

    def place(self, piece: Piece) -> int:
        """The place of ``piece`` among the pieces that :meth:`counted` has counted."""
        return int(self.instructions[piece.tag[0] + 1 + len(_ASIDE):].split(b".", 1)[0])

    def uncounted(self, touched: Container[int]) -> Iterator[tuple[int, int, bytes]]:
        """What to write so that each piece has its own names again. Those ``touched`` lose their words."""
        for piece in self.pieces:
            start, end = piece.tag
            place = self.place(piece)
            yield start, end, b"/" + self.instructions[start:end].split(b".", 2)[2]
            about = self.about(piece)
            if place in touched and self.words_in_list(piece):
                about = b"<<>>" if piece.number is None else b"<</MCID %d>>" % piece.number
            elif place in touched and about.startswith(b"<<"):
                about = _without_words(about)
            yield *piece.about, _renamed(about, {b"/" + _ASIDE + key: b"/" + key for key in _WORDS})

    def words_in_list(self, piece: Piece) -> bool:
        """Does ``piece`` name a list that holds words?"""
        about = self.about(piece)
        return about.startswith(b"/") and any(
            not _mupdf.pdf_is_null(_mupdf.pdf_dict_gets(self._words_of(about), key.decode())) for key in _WORDS)

    def _words_of(self, name: bytes) -> Any:
        """What the file says about a piece that has only a ``name`` for it."""
        return _mupdf.pdf_dict_gets(self.names("Properties"), name[1:].decode("latin-1"))


def _painted_with(state: _State, *, fill: bool, line: bool = False) -> tuple[Pattern | None, Pattern | None]:
    """The patterns that something is painted with, which is filled, drawn as a line, or both. It notes that."""
    patterns = state.fill if fill else None, state.line if line else None
    for pattern in patterns:
        if pattern is not None:
            pattern.painted = True
    return patterns


def matrix_of(drawing: Any) -> Move:
    """How a drawing or a pattern says that it is moved and scaled."""
    numbers = _mupdf.pdf_dict_gets(drawing, "Matrix")
    if _mupdf.pdf_array_len(numbers) != 6:
        return _NOT_MOVED
    a, b, c, d, e, f = (_mupdf.pdf_to_real(_mupdf.pdf_array_get(numbers, n)) for n in range(6))
    return a, b, c, d, e, f


def joined(first: Move, then: Move) -> Move:
    """Both moves, one after the other."""
    a, b, c, d, e, f = first
    a2, b2, c2, d2, e2, f2 = then
    return (a * a2 + b * c2, a * b2 + b * d2, c * a2 + d * c2, c * b2 + d * d2, e * a2 + f * c2 + e2,
            e * b2 + f * d2 + f2)


def rewritten(drawing: Drawing, changes: Iterable[tuple[int, int, bytes]]) -> bytes:
    """The instructions of ``drawing``, with others in some places: where one starts and ends, and what to write."""
    parts, at = [], 0
    for start, end, instead in sorted(changes):
        parts += [drawing.instructions[at:start], instead]
        at = end
    return b"".join((*parts, drawing.instructions[at:]))


def _length(token: bytes) -> int:
    """How many bytes a string holds, and 0 for what is not a string."""
    if token[:1] == b"(":
        return sum(1 for _one in _LETTER.finditer(token, 1, len(token) - 1))
    return (len(b"".join(token.split())) - 1) // 2 if token[:1] == b"<" and token[1:2] != b"<" else 0


def _renamed(about: bytes, names: dict[bytes, bytes]) -> bytes:
    """``about``, what the file says about a piece, with other names for some of it."""
    if not about.startswith(b"<<"):
        return about
    return b"<<" + b" ".join(names.get(one, one) if depth == 1 and is_key else one
                             for one, depth, is_key in _entries(about)) + b">>"


def _without_words(about: bytes) -> bytes:
    """``about`` with none of its words."""
    kept: list[bytes] = []
    dropping = False
    for one, depth, is_key in _entries(about):
        if depth == 1 and is_key:
            dropping = one in {b"/" + _ASIDE + key for key in _WORDS}
        if not dropping:
            kept.append(one)
    return b"<<" + b" ".join(kept) + b">>"


def _entries(about: bytes) -> Iterator[tuple[bytes, int, bool]]:
    """The parts of a dictionary, how deep each is in it, and whether it is a key."""
    depth, is_key = 0, True
    for token in _TOKEN.finditer(about, 2, len(about) - 2):
        text = token.group()
        depth -= text in (b">>", b"]")
        if depth == 0:
            yield text, 1, is_key and text not in (b">>", b"]")
            is_key = not is_key if text not in (b"<<", b"[") else is_key
        else:
            yield text, depth + 1, False
        depth += text in (b"<<", b"[")


#: The short names of a picture that is written in a page's instructions (ISO 32000-1, 8.9.7).
_SHORT = {b"/BPC": b"BitsPerComponent", b"/CS": b"ColorSpace", b"/D": b"Decode", b"/DP": b"DecodeParms",
          b"/F": b"Filter", b"/H": b"Height", b"/IM": b"ImageMask", b"/I": b"Interpolate", b"/W": b"Width"}
_SHORT_VALUES = {b"/G": b"/DeviceGray", b"/RGB": b"/DeviceRGB", b"/CMYK": b"/DeviceCMYK", b"/I": b"/Indexed",
                 b"/AHx": b"/ASCIIHexDecode", b"/A85": b"/ASCII85Decode", b"/LZW": b"/LZWDecode",
                 b"/Fl": b"/FlateDecode", b"/RL": b"/RunLengthDecode", b"/CCF": b"/CCITTFaxDecode",
                 b"/DCT": b"/DCTDecode"}


def stored_from(doc: fitz.Document, drawing: Drawing, picture: Picture) -> int:
    """Store ``picture``, which is written in the instructions of ``drawing``, as one of its own. Gives its number."""
    about, samples = re.split(rb"\sID\s", drawing.instructions[picture.start + 2:picture.end - 2], maxsplit=1)
    entries: dict[bytes, list[bytes]] = {}
    for one, _depth, is_key in _entries(b"<<" + about + b">>"):
        if is_key:
            value = entries.setdefault(_SHORT.get(one, one[1:]), [])
        else:
            value.append(_SHORT_VALUES.get(one, one))
    colours = b" ".join(entries.get(b"ColorSpace", []))
    named = _mupdf.pdf_dict_gets(drawing.names("ColorSpace"), colours[1:].decode("latin-1"))
    if not _mupdf.pdf_is_null(named):
        del entries[b"ColorSpace"]
    xref = int(doc.get_new_xref())
    written = b"".join(b"/" + key + b" " + b" ".join(value) for key, value in entries.items() if key != b"Filter")
    doc.update_object(xref, f"<</Type/XObject/Subtype/Image{written.decode('latin-1')}>>")
    doc.update_stream(xref, samples.strip(), compress=False)
    doc.xref_set_key(xref, "Filter", b" ".join(entries[b"Filter"]).decode("latin-1"))
    if not _mupdf.pdf_is_null(named):
        pdf = _mupdf.pdf_document_from_fz_document(doc.this)
        _mupdf.pdf_dict_puts(_mupdf.pdf_new_indirect(pdf, xref, 0), "ColorSpace", named)
    return xref
