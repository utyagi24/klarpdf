"""PDFium gets the right size for letters that a PDF draws itself (M234, #708). The case is REDACT-60."""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.page_letters import box_outline
from klarpdf.model.redact_page import Area
from klarpdf.model.redaction_checks import Fault, faults_in
from klarpdf.model.second_reader import SecondReader
from tests.built_pdf import File

#: A picture of 4 by 7 dots, drawn 5 points wide and 7 high. PDFium cannot read the second: it has no mark at its end.
PICTURE = b" 5 0 0 7 0 0 cm BI /W 4/H 7/BPC 1/IM true ID \x0f\x0f\x0f\x0f\x0f\x0f\x0f EI "
UNREADABLE = b" 5 0 0 7 0 0 cm BI /W 4/H 7/BPC 1/IM true/F/RL ID \xfa\x0f EI "
#: Letters, and the box that each has: its left, lower, right and upper edge, in points from where it stands.
LETTERS = {
    "A": (b"20 0 0 0 40 50 d1" + PICTURE, (0, 0, 5, 7)),
    "B": (b" q 20 0 0 0 40 50 d1" + UNREADABLE + b"Q", (0, 0, 5, 7)),
    "C": (b"20 0 d0" + UNREADABLE, (0, 0, 5, 7)),
    "D": (b"20 0 0 0 40 50 d1 5 0 0 7 0 0 cm /Named Do", (0, 0, 5, 7)),
    "E": (b"20 0 -9 -9 40 50 d1 -1 -2 5 7 re f", (-1, -2, 4, 5)),
    "F": (b"20 0 0 0 5 7 d1", (0, 0, 5, 7)),   # it draws nothing, so what it says stays
}


def own_letters():
    """A page with those letters, 20 points apart, from 20 points from the left and 100 from the top."""
    file = File()
    named = file.picture("/Width 4/Height 7/BitsPerComponent 1/ImageMask true", b"\x0f" * 7)
    drawings = "".join(f"/{name} {file.add('<<>>', drawing)}" for name, (drawing, _box) in LETTERS.items())
    font = file.add("<</Type/Font/Subtype/Type3/FontBBox[-1 -2 10 10]/FontMatrix[.1 0 0 .1 0 0]"
                    f"/FirstChar 65/LastChar 70/Widths[{'20 ' * 6}]"
                    f"/Encoding<</Differences[65/A/B/C/D/E/F]>>/CharProcs<<{drawings}>>"
                    f"/Resources<</XObject<</Named {named}>>>>>>")
    file.fonts += f"/Own {font}"
    return file.pages(b"BT /Own 10 Tf 20 100 Td (ABCDEF) Tj ET")


def without_a_number(data):
    """The same file, where the list of its parts leaves one number out, as Brave writes it (#501). Nothing uses it."""
    unused = next(n for n in range(1, 99) if b"\n%d 0 obj\n<</Unused true>>" % n in data)
    start = data.index(b"xref\n0 ")
    first, *entries = data[start:data.index(b"trailer")].splitlines(keepends=True)[1:]
    count = int(first.split()[1])
    return (data[:start] + b"xref\n0 %d\n" % unused + b"".join(entries[:unused])
            + b"%d %d\n" % (unused + 1, count - unused - 1) + b"".join(entries[unused + 1:])
            + data[data.index(b"trailer"):])


@pytest.mark.parametrize("password, change", [
    (None, bytes), ("harbour", bytes), (None, without_a_number)], ids=["plain", "locked", "a number left out"])
def test_pdfium_takes_the_size_that_a_letter_draws(password, change):
    """So the check after a redaction finds a letter that is left under a mark. With the size that the letter states,
    its middle is above the mark."""
    lock = {"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": password} if password else {}
    doc = fitz.open("pdf", change(own_letters().tobytes(**lock)))
    doc.authenticate(password or "")
    second = SecondReader(doc, password)
    assert second.text(0) == "ABCDEF"
    for number, box in second.boxes(0, range(6)).items():
        left, foot, right, top = LETTERS["ABCDEF"[number]][1]
        start = 20 + 20 * number
        assert box == pytest.approx((start + left, 100 - top, start + right, 100 - foot), abs=0.02), "ABCDEF"[number]
    mark = Area(box_outline((19, 92, 27, 101)), (0, 0, 0))   # on the first letter, and not applied
    assert Fault("PDFium reads text under a mark", 0) in faults_in(doc.tobytes(), None, doc, {0: [mark]}, ())
