"""PDFs that a test writes object by object, and what is left in one after a redaction (M215)."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf as fitz

from klarpdf.model.apply_marks import all_marks
from klarpdf.model.flattened_copy import FlattenedCopy
from klarpdf.model.page_letters import drawn_letters
from klarpdf.model.page_parts import Part
from klarpdf.model.redaction_checks import faults_in

PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


class File:
    """A PDF that a test writes object by object. Its pages are 400 by 200 points, and have ``/H`` and ``/C``: Helvetica
    and Courier. Letters in 10 point Courier are 6 points wide."""

    def __init__(self):
        self.doc = fitz.open()
        self.add("<</Unused true>>")   # a save leaves this out, and gives every later part another number
        font = "<</Type/Font/Subtype/Type1/BaseFont/{}/Encoding/WinAnsiEncoding>>".format
        self.fonts = f"/H {self.add(font('Helvetica'))}/C {self.add(font('Courier'))}"

    def add(self, about, stream=None):
        xref = self.doc.get_new_xref()
        self.doc.update_object(xref, about)
        if stream is not None:
            self.doc.update_stream(xref, stream)
        return f"{xref} 0 R"

    def drawing(self, body, resources="", more=""):
        return self.add(f"<</Type/XObject/Subtype/Form/BBox[0 0 400 200]{noted(self.doc)}{more}"
                        f"/Resources<</Font<<{self.fonts}>>{resources}>>>>", body)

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


def written_down(content):
    """A page whose letters run from top to bottom. ``content`` has the instructions of its text, with the letters
    between brackets, and ``/Down`` is the font. It has the letters of ``downwards.pdf`` only."""
    doc = fitz.open(PDFS / "downwards.pdf")
    font = fitz.Font("cjk")
    text = re.sub(r"\((.*?)\)", lambda some: f"<{''.join(f'{font.has_glyph(ord(c)):04x}' for c in some[1])}>", content)
    one, *others = doc[0].get_contents()
    for xref in others:
        doc.update_stream(xref, b" ")
    doc.update_stream(one, f"BT {text} ET".encode())
    return doc


def sealed_pdf(folder):
    """The path of a file with extensions for Adobe Reader, which no test PDF of the functional cases has."""
    doc = File().pages(b"BT /C 9 Tf 9 9 Td (page) Tj ET")
    doc.xref_set_key(doc.pdf_catalog(), "Perms", "<</UR3<</Type/Sig/Contents<5345414C>>>>>")
    path = str(folder / "sealed.pdf")
    doc.save(path)
    return path


def noted(doc):
    """What a program can note about a drawing that it makes. A copy of the drawing points to the same part of the file.
    When a save goes wrong, nothing points to it."""
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, b" ")
    return f"/PieceInfo<</Test<</Private {xref} 0 R>>>>"


def saved_after(doc, apply, areas):
    """``doc`` as it is saved after ``apply`` has applied ``areas`` to it, and what ``apply`` says. No check of the
    written file may find anything (M215.5), and the save may not complain."""
    before = fitz.open("pdf", doc.tobytes())
    said = apply(doc, areas)
    fitz.TOOLS.reset_mupdf_warnings()
    data = doc.tobytes(garbage=3, use_objstms=1)
    assert "cannot find object" not in fitz.TOOLS.mupdf_warnings()   # it goes to the reader's console
    assert faults_in(data, None, before, all_marks(before, areas)[0], getattr(said, "removed", ())) == []
    return fitz.open("pdf", data), said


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


def flatten_to(vdoc, out):
    """Write a flattened copy of ``vdoc`` to ``out``, as the app does when it has nothing to ask. Gives what changed."""
    copy = FlattenedCopy(vdoc)
    try:
        assert not copy.asks_first
        return copy.write(out)
    finally:
        copy.close()
