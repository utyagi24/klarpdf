"""PDFs that a test writes object by object, and what is left in one after a redaction (M215)."""

from __future__ import annotations

import pymupdf as fitz

from klarpdf.model.page_letters import drawn_letters
from klarpdf.model.page_parts import Part


class File:
    """A PDF that a test writes object by object. Its pages are 400 by 200 points, and have ``/H`` and ``/C``: Helvetica
    and Courier. Letters in 10 point Courier are 6 points wide."""

    def __init__(self):
        self.doc = fitz.open()
        font = "<</Type/Font/Subtype/Type1/BaseFont/{}/Encoding/WinAnsiEncoding>>".format
        self.fonts = f"/H {self.add(font('Helvetica'))}/C {self.add(font('Courier'))}"

    def add(self, about, stream=None):
        xref = self.doc.get_new_xref()
        self.doc.update_object(xref, about)
        if stream is not None:
            self.doc.update_stream(xref, stream)
        return f"{xref} 0 R"

    def drawing(self, body, resources="", more=""):
        return self.add(f"<</Type/XObject/Subtype/Form/BBox[0 0 400 200]{more}/Resources<</Font<<{self.fonts}>>"
                        f"{resources}>>>>", body)

    def picture(self, about="/Width 8/Height 8/ColorSpace/DeviceGray/BitsPerComponent 8", samples=None):
        """Squares of two greys, unless ``samples`` says otherwise."""
        return self.add(f"<</Type/XObject/Subtype/Image{about}>>",
                        samples or bytes(220 if (n + n // 8) % 2 else 60 for n in range(64)))

    def pattern(self, size, body, resources=""):
        return self.add(f"<</Type/Pattern/PatternType 1/PaintType 1/TilingType 1/BBox[0 0 {size} {size}]/XStep {size}"
                        f"/YStep {size}/Resources<</Font<<{self.fonts}>>{resources}>>>>", body)

    def pages(self, *bodies, resources=""):
        """The file, with a page for each of ``bodies``. They share their list of names."""
        shared = self.add(f"<</Font<<{self.fonts}>>{resources}>>")
        for body in bodies:
            page = self.doc.new_page(width=400, height=200)
            self.doc.xref_set_key(page.xref, "Resources", shared)
            self.doc.xref_set_key(page.xref, "Contents", self.add("<<>>", body))
        return fitz.open("pdf", self.doc.tobytes())


def letters(page):
    """Every letter that ``page`` draws, seen or not, in the order it draws them."""
    return "".join(char for char, _at, _ink in drawn_letters(Part("page", page, every_layer=True)))


def same(one, other):
    """Are two pictures the same? The edge of a letter can come out one step lighter."""
    return one == other or max(abs(a - b) for a, b in zip(one, other, strict=True)) <= 2


def unspaced(text):
    """``text`` with no spaces. MuPDF adds some, where letters stand far apart."""
    return "".join(text.split())


def everything(doc):
    """What every part of the file says."""
    return b"".join(doc.xref_object(n).encode() + (doc.xref_stream(n) or b"" if doc.xref_is_stream(n) else b"")
                    for n in range(1, doc.xref_length()))
