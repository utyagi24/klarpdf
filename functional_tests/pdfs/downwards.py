"""downwards.pdf: text written from top to bottom, as in Japanese and Chinese books (M215.6, #642).

``make_pdfs.py`` makes it, and `README.md` says what each column holds. The letters come with the file, so it looks the
same on every computer.
"""

from __future__ import annotations

import pymupdf as fitz
from documents import HEIGHT, WIDTH, add_content

_LEFT, _TOP = 72.0, 150.0
_GREY = (0.35, 0.35, 0.35)
_ACROSS, _DOWN = "Across", "Down"   # the names of the font for each kind of line

#: The middle of each column, and its letters: how large they are, and what they are.
_COLUMNS = (
    (500, ((24, "東京都港区の魚市場"),)),
    (440, ((24, "ZX4471"),)),
    (380, ((24, "魚市場"), (12, "注"), (24, "東京都"))),
)


def downwards() -> fitz.Document:
    """One page: three columns that are read downwards, and the same words in an ordinary line. The file draws each
    column in one go, so a small letter moves the ones after it."""
    doc = fitz.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((_LEFT, 72), "Text written from top to bottom", fontsize=16)
    for y, line in ((92, "Japanese and Chinese books are written like this. Each column is read downwards."),
                    (106, "The first column is on the right, and the next one is on its left.")):
        page.insert_text((_LEFT, y), line, fontsize=9, color=_GREY)
    page.insert_text((_LEFT, 460), "The same words, from left to right:", fontsize=9, color=_GREY)

    font = fitz.Font("cjk")
    page.insert_font(fontname=_ACROSS, fontbuffer=font.buffer)
    before = page.get_contents()
    for x, pieces in _COLUMNS:
        letters = "".join(f"/{_ACROSS} {size} Tf <{''.join(f'{font.has_glyph(ord(char)):04x}' for char in text)}> Tj "
                          for size, text in pieces)
        add_content(page, f"BT 1 0 0 1 {x} {HEIGHT - _TOP} Tm {letters}ET")
    columns = [xref for xref in page.get_contents() if xref not in before]
    page.insert_text((_LEFT, 480), "東京都港区の魚市場 ZX4471", fontname=_ACROSS, fontsize=12)
    doc.subset_fonts()   # keep only the letters on the page
    _write_downwards(page, columns)
    return doc


def _write_downwards(page: fitz.Page, columns: list[int]) -> None:
    """Give the page a second font, the same one written from top to bottom, and have ``columns`` use it."""
    doc = page.parent
    across = next(xref for xref, *_about, name, _encoding in page.get_fonts() if name == _ACROSS)
    down = doc.get_new_xref()
    doc.update_object(down, doc.xref_object(across).replace("/Identity-H", "/Identity-V"))
    resources = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])
    doc.xref_set_key(resources, f"Font/{_DOWN}", f"{down} 0 R")
    for xref in columns:
        doc.update_stream(xref, doc.xref_stream(xref).replace(f"/{_ACROSS} ".encode(), f"/{_DOWN} ".encode()))
