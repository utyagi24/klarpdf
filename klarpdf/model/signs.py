"""Reads a letter of a symbol font as the sign it shows (M218.2).

ZapfDingbats draws a sign in place of each letter. Most forms use it for their ticks: it draws a tick for "3". MuPDF
gives the "3", or the number that the font has in its own name for the tick, which is a character nobody can print. So a
copied page read "3" beside a ticked box, and a search for "3" found the tick (``docs/redaction-scope.md``,
``signs-read-as-shown``).

The font itself has a name for each of its signs: ``a19`` for the tick. MuPDF hands on which of its pictures a letter
draws, and the name of that picture says which sign it is. So this never guesses from the letter.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pymupdf as fitz

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable, Iterator

    from klarpdf.model.tuples import Point

_mupdf = fitz.mupdf
#: What the name of the font has in it, also when the file holds only a part of the font.
_FONT = "Dingbats"
#: The numbers in the font's names for its signs, and the signs, in the same order.
_NUMBERS = (
    "1 2 202 3 4 5 119 118 117 11 12 13 14 15 16 105 17 18 19 20 21 22 23 24 25 26 27 28 6 7 8 9 10 29 30 31 "
    "32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65 66 "
    "67 68 69 70 71 72 73 74 203 75 204 76 77 78 79 81 82 83 84 97 98 99 100 "
    "89 90 93 94 91 92 205 85 206 86 87 88 95 96 "
    "101 102 103 104 106 107 108 112 111 110 109 120 121 122 123 124 125 126 127 128 129 130 131 132 133 134 "
    "135 136 137 138 139 140 141 142 143 144 145 146 147 148 149 150 151 152 153 154 155 156 157 158 159 160 "
    "161 163 164 196 165 192 166 167 168 169 170 171 172 173 162 174 175 176 177 178 179 193 180 199 181 200 "
    "182 201 183 184 197 185 194 198 186 195 187 188 189 190 191 "
)
_SIGNS = (
    "✁✂✃✄☎✆✇✈✉☛☞✌✍✎✏✐✑✒✓✔✕✖✗✘✙✚✛✜✝✞✟✠✡✢✣✤✥✦✧★✩✪✫✬✭✮✯✰✱✲✳✴✵✶✷✸✹✺✻✼✽✾✿❀❁❂❃❄❅❆❇❈❉❊❋●❍■❏❐"
    "❑❒▲▼◆❖◗❘❙❚❛❜❝❞"
    "❨❩❪❫❬❭❮❯❰❱❲❳❴❵"
    "❡❢❣❤❥❦❧♣♦♥♠①②③④⑤⑥⑦⑧⑨⑩❶❷❸❹❺❻❼❽❾❿➀➁➂➃➄➅➆➇➈➉➊➋➌➍➎➏➐➑➒➓➔→↔↕➘➙➚➛➜➝➞➟➠➡➢➣➤➥➦➧➨➩➪➫➬➭➮➯➱"
    "➲➳➴➵➶➷➸➹➺➻➼➽➾"
)
_SIGN_OF = {f"a{number}": sign for number, sign in zip(_NUMBERS.split(), _SIGNS, strict=True)}
#: None of the signs is a character below this. A file can say itself what a letter reads as, and then MuPDF gives that.
_NO_SIGN_BELOW = 0x100
#: The calls that draw text, and which argument of each places it on the page.
_CALLS = {"fill_text": 1, "clip_text": 1, "ignore_text": 1, "stroke_text": 2, "clip_stroke_text": 2}


def with_signs_as_shown(textpage: fitz.TextPage, draw: Callable[[Any], None]) -> fitz.TextPage:
    """``textpage``, with each sign of ZapfDingbats in place of the letter that draws it. ``draw`` draws what was read
    into a device of MuPDF, at the same places. That is needed only for a page with such a font."""
    if not any(_FONT in span["font"] for block in textpage.extractDICT()["blocks"] for line in block.get("lines", ())
               for span in line["spans"]):
        return textpage
    signs = _Signs()
    draw(signs)
    _mupdf.fz_close_device(signs)
    for block in textpage.this:
        for line in block:
            for letter in line:
                one = letter.m_internal
                if one.c < _NO_SIGN_BELOW and (sign := signs.at((one.origin.x, one.origin.y))):
                    one.c = ord(sign)
    return textpage


class _Signs(_mupdf.FzDevice2):  # type: ignore[name-defined]  # MuPDF's classes have no types
    """A device that notes where a page draws a sign, and which."""

    def __init__(self) -> None:
        super().__init__()
        self._at: dict[tuple[int, int], str] = {}
        for name in _CALLS:
            getattr(self, "use_virtual_" + name)()

    def _note(self, name: str, args: tuple[Any, ...]) -> None:
        matrix = _mupdf.FzMatrix(args[_CALLS[name]])
        for sign, x, y in _drawn(args[0].head):
            at = _mupdf.fz_transform_point(_mupdf.FzPoint(x, y), matrix)
            self._at[_spot((at.x, at.y))] = sign

    def fill_text(self, _ctx: Any, *args: Any) -> None:
        self._note("fill_text", args)

    def stroke_text(self, _ctx: Any, *args: Any) -> None:
        self._note("stroke_text", args)

    def clip_text(self, _ctx: Any, *args: Any) -> None:
        self._note("clip_text", args)

    def clip_stroke_text(self, _ctx: Any, *args: Any) -> None:
        self._note("clip_stroke_text", args)

    def ignore_text(self, _ctx: Any, *args: Any) -> None:
        self._note("ignore_text", args)

    def at(self, point: Point) -> str | None:
        """The sign that stands on ``point``."""
        x, y = _spot(point)
        return next((sign for dx in (0, -1, 1) for dy in (0, -1, 1) if (sign := self._at.get((x + dx, y + dy)))), None)


def _drawn(span: Any) -> Iterator[tuple[str, float, float]]:
    """Each sign in one call of a page's drawing, and where it stands."""
    while span:
        font = _mupdf.FzFont(_mupdf.ll_fz_keep_font(span.font))
        if _FONT in _mupdf.fz_font_name(font):
            for n in range(span.len):
                item = _mupdf.FzTextSpan(span).items(n)
                if item.gid >= 0 and (sign := _SIGN_OF.get(_mupdf.fz_get_glyph_name2(font, item.gid))):
                    yield sign, item.x, item.y
        span = span.next


def _spot(point: Point) -> tuple[int, int]:
    """``point``, to a tenth of a point: two readings of a page can differ in the last digits."""
    return round(point[0] * 10), round(point[1] * 10)
