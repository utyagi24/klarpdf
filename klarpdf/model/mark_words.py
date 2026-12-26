"""Writes the words that a redaction mark asks for (M215.7).

A redaction mark made in another program can say what to show in its place, once what was under it is gone: words, such
as "Exemption 6", or a drawing (ISO 32000-1, table 192). KlarPDF paints the mark first, and then writes them on it.

* **The words** have the size, the colour and the side that the mark asks for. When they do not fit on the bar, they
  get smaller until they do. A mark with no size of its own leaves that to KlarPDF: a line as tall as the bar.
* **A mark over several lines** has a bar for each. It asks for its words once. So they are on the bar where they come
  out largest, and on the first of those that are equal.
* **A mark that asks for no colour** has a black bar, and its words are white. It can ask for black words, and nobody
  could read those.
* **Repeated words** fill each bar, with as many whole copies as there is room for.
* **A drawing** takes the place of the words. What of it lies outside the bars is left out: it would cover text that is
  still there.

MuPDF writes the words as it writes a text box, so they can be in any script. A mark can name other typefaces than
Helvetica, Times and Courier. The words are in the nearest of the three then, and not in bold.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, NamedTuple

import pymupdf as fitz

from klarpdf.model.page_letters import drawn_letters, drawn_text
from klarpdf.model.page_parts import Part
from klarpdf.model.pymupdf_constants import PDF_ANNOT_FREE_TEXT

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Sequence

    from klarpdf.model.page_instructions import Move
    from klarpdf.model.tuples import Quad

_mupdf = fitz.mupdf
#: From one line of words to the next, in sizes of the letters. MuPDF's own.
_LINE = 1.2
#: The room on each side of the words, in sizes of the letters.
_ROOM = 0.1
#: A mark cannot ask for smaller letters than this. Nobody could read them, and a page has room for a million of them
#: when they are repeated.
_SMALLEST = 4.0
#: How often the size is halved in, when the words do not fit.
_TRIES = 8


class Look(NamedTuple):
    """What a mark asks for on one of its bars: a drawing in a file, and where on the page it goes, in the measure of
    the page's file."""

    doc: fitz.Document
    xref: int
    placed: Move


class _Style(NamedTuple):
    """How a mark asks for its words to be written."""

    #: The instruction that sets the colour.
    colour: str
    font: str
    #: 0 when KlarPDF is to choose.
    size: float
    #: 0 for the left, 1 for the middle, 2 for the right.
    side: int


class _Written(NamedTuple):
    """Words that MuPDF has written, in a drawing. The sizes are those of the ink of the letters."""

    xref: int
    #: How high the middle of it is in the drawing.
    middle: float
    tall: float
    wide: float
    lines: int


class Looks:
    """What the redaction marks of a file ask for. The drawings are in a file of their own, :attr:`doc`."""

    def __init__(self) -> None:
        self.doc = fitz.open()
        self._page = self.doc.new_page()
        self._tries = fitz.open()
        self._try_page = self._tries.new_page()
        self._try = _text_box(self._try_page)
        # Many marks ask for the same words on bars of the same size.
        self._sizes: dict[tuple[str, _Style, float, float], float] = {}
        self._written: dict[tuple[str, _Style, float, float, bool], _Written | None] = {}

    def on(self, mark: Any, bars: Sequence[Quad]) -> list[Look | None]:
        """What ``mark`` asks for on each of its ``bars``, which are as the file places them."""
        if (drawing := own_drawing(mark)) is not None:
            corner = _mupdf.pdf_dict_get_rect(mark, _mupdf.pdf_new_name("Rect"))
            copy = _mupdf.pdf_graft_object(_mupdf.pdf_document_from_fz_document(self.doc.this), drawing)
            _mupdf.pdf_dict_puts(copy, "Subtype", _mupdf.pdf_new_name("Form"))   # some files leave this out
            return [Look(self.doc, int(_mupdf.pdf_to_num(copy)), (1, 0, 0, 1, corner.x0, corner.y0))] * len(bars)
        words = _text(mark, "OverlayText")
        if not words.strip():   # as in most marks
            return [None] * len(bars)
        style = _style_of(mark)
        repeated = bool(_mupdf.pdf_to_bool(_mupdf.pdf_dict_gets(mark, "Repeat")))
        sizes = [self._size(words, style, *_lengths(bar)) for bar in bars]
        return [self._look(words, style._replace(size=size), bar, repeated=repeated)
                if size and (repeated or n == sizes.index(max(sizes))) else None
                for n, (bar, size) in enumerate(zip(bars, sizes, strict=True))]

    def finish(self) -> None:
        """Leave out of the fonts the letters that no words have. Helvetica, Times and Courier are not in the file."""
        if self._written:
            self.doc.subset_fonts()

    def _size(self, words: str, style: _Style, across: float, down: float) -> float:
        """The size for ``words`` on a bar: the one asked for, or the largest one that fits. 0 when nothing does."""
        if not across or not down:
            return 0.0
        asked = words, style, across, down
        if asked in self._sizes:
            return self._sizes[asked]
        size = max(style.size, _SMALLEST) if style.size else down / _LINE

        def fits(size: float) -> bool:
            one = self._write(words, style._replace(size=size), across, down)
            return one is not None and one.wide <= across - 2 * _ROOM * size and one.tall <= down - 2 * _ROOM * size

        if not fits(size):
            low = 0.0
            for _try in range(_TRIES):
                middle = (low + size) / 2
                low, size = (middle, size) if fits(middle) else (low, middle)
            size = low
        self._sizes[asked] = size
        return size

    def _look(self, words: str, style: _Style, bar: Quad, *, repeated: bool) -> Look | None:
        """``words`` on ``bar``, in the middle between its top and its bottom."""
        across, down = _lengths(bar)
        asked = words, style, across, down, repeated
        if asked not in self._written:
            if repeated:
                words = self._filling(words, style, across, down)
            self._written[asked] = self._write(words, style, across, down, to_keep=True)
        one = self._written[asked]
        if one is None:
            return None
        ul, _ur, ll, lr = bar
        (a, b), (c, d) = (((to[0] - ll[0]) / far, (to[1] - ll[1]) / far) for to, far in ((lr, across), (ul, down)))
        right = _ROOM * style.size
        up = down / 2 - one.middle
        return Look(self.doc, one.xref, (a, b, c, d, ll[0] + right * a + up * c, ll[1] + right * b + up * d))

    def _filling(self, words: str, style: _Style, across: float, down: float) -> str:
        """As many copies of ``words`` as there is room for."""
        def row(copies: int, across: float) -> _Written:
            written = self._write(" ".join([words] * copies), style, across, down)
            assert written is not None   # it was, to find its size
            return written

        beside, one = 1, row(1, across)
        if one.lines == 1:
            alone, two = (row(n, 2 * (len(words) + 1) * style.size) for n in (1, 2))
            beside += math.floor((across - alone.wide) / (two.wide - alone.wide))
            while beside > 1 and row(beside, across).lines > 1:   # MuPDF needs some room beside them
                beside -= 1
        below = 1 + math.floor((down - 2 * _ROOM * style.size - one.tall) / (one.lines * _LINE * style.size))
        return "\n".join([" ".join([words] * beside)] * below)

    def _write(self, words: str, style: _Style, across: float, down: float, *,
               to_keep: bool = False) -> _Written | None:
        """Have MuPDF write ``words`` on a drawing for a bar this wide and this tall. ``None`` when it writes no letter
        that has ink."""
        width = across - 2 * _ROOM * style.size
        if width <= 0:
            return None
        page, box = (self._page, _text_box(self._page)) if to_keep else (self._try_page, self._try)
        _mupdf.pdf_set_annot_rect(box, _mupdf.FzRect(0, 0, width, 2 * down + 4 * style.size))
        _mupdf.pdf_dict_put_text_string(_mupdf.pdf_annot_obj(box), _mupdf.pdf_new_name("DA"),
                                        f"{style.colour} /{style.font} {style.size:.4f} Tf")
        _mupdf.pdf_set_annot_quadding(box, style.side)
        _mupdf.pdf_set_annot_contents(box, "\n" + words)   # a letter can reach above its line, and would be cut off
        _mupdf.pdf_update_annot(box)
        part = Part("text box", page, box)
        inks = [ink for char, _at, ink in drawn_letters(part) if not char.isspace()]
        if not inks:
            return None
        xs, ys = zip(*(corner for ink in inks for corner in ink), strict=True)
        return _Written(int(_mupdf.pdf_to_num(_mupdf.pdf_annot_ap(box))), page.rect.height - (min(ys) + max(ys)) / 2,
                        max(ys) - min(ys), max(xs) - min(xs),
                        sum(bool(line.strip()) for line in drawn_text(part).splitlines()))


class PutIn:
    """Puts the drawings of looks in the file ``pdf``. The looks of one file share their fonts there."""

    def __init__(self, pdf: Any) -> None:
        self._pdf = pdf
        self._maps: dict[int, tuple[fitz.Document, Any]] = {}

    def name(self, resources: Any, name: str, look: Look) -> None:
        """Have ``name`` stand for the drawing of ``look`` in ``resources``, the lists of names of a page."""
        if id(look.doc) not in self._maps:   # the file is kept too, so that no other one gets its number
            self._maps[id(look.doc)] = look.doc, _mupdf.pdf_new_graft_map(self._pdf)
        drawing = _mupdf.pdf_new_indirect(_mupdf.pdf_document_from_fz_document(look.doc.this), look.xref, 0)
        names = _mupdf.pdf_dict_gets(resources, "XObject")
        if _mupdf.pdf_is_null(names):
            names = _mupdf.pdf_dict_puts_dict(resources, "XObject", 1)
        _mupdf.pdf_dict_puts(names, name, _mupdf.pdf_graft_mapped_object(self._maps[id(look.doc)][1], drawing))


def _text_box(page: fitz.Page) -> Any:
    return _mupdf.pdf_create_annot(_mupdf.pdf_page_from_fz_page(page.this), PDF_ANNOT_FREE_TEXT)


def words_of(mark: Any) -> list[str]:
    """The words that ``mark`` asks for, and those on the drawing that it asks for."""
    words = [_text(mark, "OverlayText")]
    if own_drawing(mark) is not None:
        for doc, xref, _placed in filter(None, Looks().on(mark, [((0, 0),) * 4])):
            page = doc[0]
            doc.xref_set_key(page.xref, "Resources", f"<</XObject<</Look {xref} 0 R>>>>")
            instructions = doc.get_new_xref()
            doc.update_object(instructions, "<<>>")
            doc.update_stream(instructions, b"/Look Do")
            doc.xref_set_key(page.xref, "Contents", f"{instructions} 0 R")
            words.append(drawn_text(Part("page", page)))
    return words


def own_drawing(mark: Any) -> Any | None:
    """The drawing that ``mark`` asks for, if it does."""
    drawing = _mupdf.pdf_dict_gets(mark, "RO")
    return drawing if _mupdf.pdf_is_stream(drawing) else None


def colour_of(mark: Any) -> tuple[float, ...]:
    """The colour that ``mark`` asks for, or nothing."""
    colour = _mupdf.pdf_dict_gets(mark, "IC")
    numbers = tuple(_mupdf.pdf_to_real(_mupdf.pdf_array_get(colour, n)) for n in range(_mupdf.pdf_array_len(colour)))
    return numbers if len(numbers) in (1, 3, 4) else ()


def _text(mark: Any, key: str) -> str:
    return str(_mupdf.pdf_to_text_string(_mupdf.pdf_dict_gets(mark, key)))


def _style_of(mark: Any) -> _Style:
    """What the mark's instructions for its words say, such as ``1 1 1 rg /Helv 10 Tf``."""
    said = _text(mark, "DA").split()
    font, size = "Helv", 0.0
    if "Tf" in said[2:]:
        at = said.index("Tf", 2)
        font, size = said[at - 2].lstrip("/"), _number(said[at - 1])
        del said[at - 2:at + 1]
    font = {"Ti": "TiRo", "Co": "Cour"}.get(font[:2], "Helv")
    colour = " ".join(said) if colour_of(mark) else "1 g"
    return _Style(colour, font, size, _mupdf.pdf_to_int(_mupdf.pdf_dict_gets(mark, "Q")))


def _number(text: str) -> float:
    try:
        return abs(float(text))
    except ValueError:
        return 0.0


def _lengths(bar: Quad) -> tuple[float, float]:
    """How long ``bar`` is, the way its words run, and how tall. In hundredths of a point, and never more than it is."""
    ul, _ur, ll, lr = bar
    return math.floor(100 * math.dist(ll, lr)) / 100, math.floor(100 * math.dist(ll, ul)) / 100
