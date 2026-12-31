"""harbour-bill.pdf: a bill whose letters state a wrong size (M234, #708).

``make_pdfs.py`` makes it, and `README.md` says what it holds. Some billing programs write a page like this. They draw
each letter as a small picture, and keep these pictures in the file as a font (a Type 3 font). Each letter also says how
large it is, and here that is wrong: it gives its size in dots, where the file counts in points.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH

#: The size of the letters, and of one dot of their pictures: 300 dots to the inch.
_SIZE, _DOT = 12, 0.24
_NUMBER = "551203847"

#: Where each piece of text starts, and what it says. The lines of the stub are as close as on a real bill.
_LINES = (
    (72, 60, "Harbour Office"), (320, 60, "Berth Account #: " + _NUMBER), (320, 77.3, "Bill Date: 12 May 2025"),
    (72, 130, "Berth 4, from April to June"), (400, 130, "$580.00"),
    (72, 147.3, "Paid in March"), (400, 147.3, "-$532.39"),
    (72, 200, "Please send this part with your payment."),
    (320, 540, "Berth Account #"), (480, 540, _NUMBER),
    (320, 557.3, "Due Date"), (480, 557.3, "DUE TODAY"),
    (320, 574.6, "Amount Due"), (480, 574.6, "$47.61"),
    (320, 740, "1048090" + _NUMBER + "0000004761"),
)


def harbour_bill() -> fitz.Document:
    """One page: the account at the top, and again in the stub at the foot, which is to be sent back."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    font = _font(doc, sorted({char for _x, _y, text in _LINES for char in text}))
    contents = _add(doc, "<<>>", "\n".join(
        f"BT /F1 {_SIZE} Tf {x} {HEIGHT - y:.1f} Td <{text.encode('ascii').hex()}> Tj ET" for x, y, text in _LINES
    ).encode())
    doc.xref_set_key(page.xref, "Resources", f"<</Font<</F1 {font}>>>>")
    doc.xref_set_key(page.xref, "Contents", contents)
    return doc


def _font(doc: fitz.Document, chars: list[str]) -> str:
    """A font of pictures of ``chars``. It counts in points, at the size that the page uses."""
    letters = {char: _add(doc, "<<>>", _letter(char)) for char in chars}
    codes = [ord(char) for char in chars]
    names = " ".join(f"{code} /C{code}" for code in codes)
    widths = " ".join(f"{_width(chr(code)):.2f}" if code in codes else "0" for code in range(codes[0], codes[-1] + 1))
    meant = "\n".join(f"<{code:02X}> <{code:04X}>" for code in codes)
    to_unicode = _add(doc, "<<>>", (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Bill def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{len(codes)} beginbfchar\n{meant}\nendbfchar\nendcmap end end").encode())
    drawn = "".join(f"/C{ord(char)} {xref}" for char, xref in letters.items())
    return _add(doc, f"<</Type/Font/Subtype/Type3/FontBBox[0 -2.64 12.24 13.92]/FontMatrix[{1 / _SIZE:.6f} 0 0 "
                     f"{1 / _SIZE:.6f} 0 0]/FirstChar {codes[0]}/LastChar {codes[-1]}/Widths[{widths}]"
                     f"/Encoding<</Type/Encoding/Differences[{names}]>>/CharProcs<<{drawn}>>/ToUnicode {to_unicode}"
                     "/Resources<<>>>>")


def _letter(char: str) -> bytes:
    """The instructions that draw ``char``: its width, the size that it states, and its picture."""
    dots, left, foot = _dots(char)
    if not dots:
        return f"{_width(char):.2f} 0 0 0 0 0 d1".encode()
    across, down = len(dots[0]), len(dots)
    rows = b"".join(int("".join("01"[not dot] for dot in row).ljust(-(-across // 8) * 8, "1"), 2).to_bytes(
        -(-across // 8), "big") for row in dots)
    # The left and the lower edge are in points, and the other two are in dots.
    return (f"{_width(char):.2f} 0 {left * _DOT:.2f} {foot * _DOT:.2f} {across * 1.3:.1f} {foot + down} d1\n"
            f"{across * _DOT:.2f} 0 0 {down * _DOT:.2f} {left * _DOT:.2f} {foot * _DOT:.2f} cm\n"
            f"BI\n/IM true/W {across}/H {down}/BPC 1/F/AHx ID\n{rows.hex()}>\nEI\n").encode()


def _width(char: str) -> float:
    return fitz.Font("helv").text_length(char, fontsize=_SIZE)


def _dots(char: str) -> tuple[list[list[bool]], int, int]:
    """The dots of ``char``, row by row from the top, and how many dots right of its start and above its line they
    begin."""
    page = fitz.open().new_page(width=40, height=40)
    page.insert_text((10, 30), char, fontsize=_SIZE)
    picture = page.get_pixmap(matrix=fitz.Matrix(1 / _DOT, 1 / _DOT), colorspace=fitz.csGRAY)
    dark = [[picture.pixel(x, y)[0] < 128 for x in range(picture.width)] for y in range(picture.height)]
    rows = [y for y, row in enumerate(dark) if any(row)]
    columns = [x for x in range(picture.width) if any(row[x] for row in dark)]
    if not rows:
        return [], 0, 0
    dots = [row[columns[0]:columns[-1] + 1] for row in dark[rows[0]:rows[-1] + 1]]
    return dots, columns[0] - round(10 / _DOT), round(30 / _DOT) - rows[-1] - 1


def _add(doc: fitz.Document, about: str, stream: bytes | None = None) -> str:
    xref = doc.get_new_xref()
    doc.update_object(xref, about)
    if stream is not None:
        doc.update_stream(xref, stream)
    return f"{xref} 0 R"
