"""The signs of the font ZapfDingbats read as what they show (M218.2, ``klarpdf/model/signs.py``)."""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.page_letters import PageLetters
from klarpdf.model.page_reading import page_text
from klarpdf.model.second_reader import SecondReader
from tests.built_pdf import File

#: Every code that the font has a sign for, but the last ones of its table: PDFium does not know those.
CODES = [*range(0x21, 0x7F), *range(0xA1, 0xF0), *range(0xF1, 0xFF)]


@pytest.mark.parametrize(("encoding", "turned"), [("", 0), ("/Encoding/WinAnsiEncoding", 90)])
def test_every_sign_reads_as_it_shows(encoding, turned):
    """As PDFium reads it, which knows the font. MuPDF gives other letters in both kinds of file, and not the same ones.
    A "3" in another font stays a "3"."""
    file = File()
    font = file.add(f"<</Type/Font/Subtype/Type1/BaseFont/ZapfDingbats{encoding}>>")
    signs = "".join(f"BT /Z 9 Tf {10 + 12 * (n % 30)} {180 - 14 * (n // 30)} Td <{code:02x}> Tj ET\n"
                    for n, code in enumerate(CODES))
    [page] = doc = file.pages(f"{signs}BT /C 9 Tf 10 20 Td (3) Tj ET".encode(), resources=f"/Font<</Z {font}>>")
    fonts = doc.xref_get_key(page.xref, "Resources/Font")[1][:-2]
    doc.xref_set_key(page.xref, "Resources", f"<</Font{fonts}/Z {font}>>>>")
    page.set_cropbox(fitz.Rect(5, 5, 395, 195))
    page.set_rotation(turned)
    [page] = doc = fitz.open("pdf", doc.tobytes())
    read = "".join(SecondReader(doc).text(0).split())
    assert len(read) == len(CODES) + 1 and read.endswith("3") and "\N{CHECK MARK}" in read
    assert "".join(page_text(page).split()) == read
    assert "".join(PageLetters(page).chars).replace(" ", "") == read
