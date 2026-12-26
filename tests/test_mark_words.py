"""The words that another program's redaction mark asks for (M215.7, ``klarpdf/model/mark_words.py``).

REDACT-30, in ``functional_tests/cases/REDACT.md``, shows them on a letter. ``test_the_approved_cases`` in
``tests/test_apply_marks.py`` runs it until M216 and M217 build it.
"""

from __future__ import annotations

from typing import NamedTuple

import pymupdf as fitz
import pytest

from klarpdf.model.apply_marks import all_marks, apply_marks
from klarpdf.model.redaction_checks import Fault, faults_in
from tests.built_pdf import File, letters, saved_after

WHITE_ON_BLACK = "/IC[0 0 0]/DA(1 g /Helv 10 Tf)"


def marked(*marks, body=b"", turn=0):
    """A page of 400 by 200 points with redaction ``marks``: the box of each as the file places it, and the rest."""
    doc = File().pages(body)
    items = []
    for box, about in marks:
        items.append(doc.get_new_xref())
        doc.update_object(items[-1], f"<</Type/Annot/Subtype/Redact/F 4/Rect[{box}]{about}>>")
    doc.xref_set_key(doc[0].xref, "Annots", f"[{' '.join(f'{xref} 0 R' for xref in items)}]")
    doc.xref_set_key(doc[0].xref, "Rotate", str(turn))
    return fitz.open("pdf", doc.tobytes())


class Written(NamedTuple):
    text: str
    size: float
    #: The way the line runs, on the unturned page.
    way: tuple[float, float]
    ink: fitz.Rect
    colour: int
    font: str
    #: Do the letters stand on their line, and not hang from it?
    stands: bool


def written(doc):
    """The lines of words on the first page, once its marks are applied."""
    return lines_of(saved_after(doc, apply_marks, {})[0][0])


def lines_of(page):
    lines = []
    for block in page.get_text("rawdict", flags=fitz.TEXT_ACCURATE_BBOXES)["blocks"]:
        for line in block["lines"]:
            chars = [char for span in line["spans"] for char in span["chars"] if char["c"] != " "]
            ink = fitz.Rect(chars[0]["bbox"])
            for char in chars:
                ink |= char["bbox"]
            first = line["spans"][0]
            across, down = (chars[0]["bbox"][n] + chars[0]["bbox"][n + 2] - 2 * chars[0]["origin"][n] for n in (0, 1))
            text = "".join(char["c"] for span in line["spans"] for char in span["chars"]).strip()
            lines.append(Written(text, round(first["size"], 1), tuple(round(one, 2) for one in line["dir"]), ink,
                                 first["color"], first["font"], across * line["dir"][1] - down * line["dir"][0] > 0))
    return lines


@pytest.mark.parametrize(("asks", "side"), [("/Q 0", "left"), ("/Q 1", "both"), ("/Q 2", "right")])
def test_the_side_of_the_bar(asks, side):
    """The words are where the mark asks, between the top and the bottom, in its own typeface, size and colour. All of
    each letter shows, and the bar has no border."""
    look = f"/IC[0 0 1]/DA(1 0 0 rg /TiBo 12 Tf){asks}/OverlayText(\\311xempt)"
    page = saved_after(marked(("100 100 200 130", look)), apply_marks, {})[0][0]
    (line,) = lines_of(page)
    assert (line.text, line.size, line.colour, line.font) == ("\u00c9xempt", 12, 0xFF0000, "Times-Roman")
    accent = page.get_pixmap(clip=(line.ink.x0, line.ink.y0, line.ink.x1, line.ink.y0 + 0.5), dpi=576)
    assert max(accent.samples[::3]) > 200
    beside = (100, 70, line.ink.x0 - 1, 100) if side == "right" else (line.ink.x1 + 1, 70, 200, 100)
    assert page.get_pixmap(clip=beside).color_count() == 1
    left, right = line.ink.x0 - 100, 200 - line.ink.x1
    assert {"left": 1 < left < 2, "both": abs(left - right) < 1, "right": 1 < right < 2}[side]
    assert abs((line.ink.y0 + line.ink.y1) / 2 - 85) < 0.1


#: A mark from the lower left to the upper right, and the corners of a level one, as the PDF standard lists them.
TILTED, GOING_ROUND = "[80 120 160 180 92 104 172 164]", "[100 100 200 100 200 120 100 120]"


@pytest.mark.parametrize(("about", "turn", "way"), [
    (f"/QuadPoints{TILTED}", 0, (0.8, -0.6)), (f"/QuadPoints{GOING_ROUND}", 0, (1, 0)), ("", 90, (0, -1)),
    (f"/QuadPoints{GOING_ROUND}", 90, (1, 0))])
def test_the_way_the_words_run(about, turn, way):
    """Along the text that the mark is on. For a mark that does not say what it is on, as the reader sees the page."""
    (line,) = written(marked(("80 100 172 180", f"{WHITE_ON_BLACK}/OverlayText(b6){about}"), turn=turn))
    assert (line.text, line.way, line.stands) == ("b6", way, True)


@pytest.mark.parametrize(("box", "asks", "size", "lines"), [
    ("100 100 200 130", "/DA(1 g /Helv 0 Tf)/OverlayText(Exempt)", 25, 1),         # a line as tall as the bar
    ("100 100 140 160", "/DA(1 g /Helv 0 Tf)/OverlayText(Exempt)", 11.1, 1),       # as wide as the bar
    ("100 100 140 112", "/DA(1 g /Helv 12 Tf)/OverlayText(Exempt)", 10.5, 1),      # as tall as the bar
    ("100 100 160 160", "/DA(1 g /Helv 12 Tf)/OverlayText(one two three four)", 12, 2),
    ("100 100 200 130", "/DA(1 g /Helv .5 Tf)/OverlayText(Exempt)", 4, 1),         # nobody can read half a point
])
def test_the_size_of_the_words(box, asks, size, lines):
    found = written(marked((box, f"/IC[0 0 0]{asks}")))
    assert len(found) == lines and {line.size for line in found} == {size}
    x0, y0, x1, y1 = map(int, box.split())
    assert all(line.ink in fitz.Rect(x0, 200 - y1, x1, 200 - y0) for line in found)


def test_a_mark_with_several_bars():
    """Words are there once, on the bar where they are largest. Repeated ones are on each bar, also when another mark
    has the same words once."""
    bars = "/QuadPoints[300 160 330 160 300 145 330 145 20 140 200 140 20 125 200 125 20 120 120 120 20 105 120 105]"
    once = f"{WHITE_ON_BLACK}/OverlayText(Exempt 6){bars}"
    (line,) = written(marked(("20 105 330 160", once)))
    assert line.size == 10 and line.ink in fitz.Rect(20, 60, 200, 75)
    lines = written(marked(("20 20 200 35", f"{WHITE_ON_BLACK}/OverlayText(Exempt 6)"),
                           ("20 105 330 160", f"{once}/Repeat true")))
    assert [(line.text, line.size) for line in lines] == [
        ("Exempt 6", 10), ("Exempt", 7), ("6", 7), ("Exempt 6 Exempt 6 Exempt 6 Exempt 6", 10),
        ("Exempt 6 Exempt 6", 10)]


@pytest.mark.parametrize(("box", "lines"), [
    ("20 10 120 50", ["Exempt 6 Exempt 6"] * 3),
    ("20 10 108.7 50", ["Exempt 6"] * 3),            # half a point too narrow for two of them
    ("20 10 120 32", ["Exempt 6 Exempt 6"]),         # a point too low for two lines
    ("20 10 60 60", ["Exempt", "6"] * 2),
])
def test_repeated_words_are_whole(box, lines):
    found = written(marked((box, f"{WHITE_ON_BLACK}/OverlayText(Exempt 6)/Repeat true")))
    assert [line.text for line in found] == lines and {line.size for line in found} == {10}


def test_a_drawing_of_its_own():
    """It takes the place of the colour and the words. Its corner is the lower left one of the mark. None of it lies
    outside the bar, over a letter that stays."""
    def drawn(doc):
        doc.update_object(look := doc.get_new_xref(), "<</Type/XObject/BBox[0 0 100 40]>>")
        doc.update_stream(look, b"0 1 0 rg 10 0 90 40 re f")
        doc.xref_set_key(doc[0].first_annot.xref, "RO", f"{look} 0 R")
        return doc

    doc = drawn(marked(("100 100 150 120", "/IC[1 0 0]/DA(0 g /Helv 9 Tf)/OverlayText(not this)"),
                       body=b"BT /C 10 Tf 152 104 Td (beside) Tj ET"))
    page = saved_after(doc, apply_marks, {})[0][0]
    shown = page.get_pixmap()
    assert [shown.pixel(x, y) for x, y in ((105, 90), (115, 90), (145, 82), (145, 78), (160, 82))] == [
        (255, 255, 255), (0, 255, 0), (0, 255, 0), (255, 255, 255), (255, 255, 255)]
    assert letters(page) == "beside"


def test_words_with_no_colour_under_them():
    """The bar is white, as on paper. The page has nothing else on it, not even a list of names."""
    doc = marked(("100 100 200 130", "/DA(1 0 0 rg /Helv 10 Tf)/OverlayText(Exempt)"),
                 body=b"0 0 1 rg 90 90 120 50 re f")
    doc.xref_set_key(doc[0].xref, "Resources", "null")
    shown = saved_after(doc, apply_marks, {})[0][0].get_pixmap()
    assert [shown.pixel(x, 75) for x in (95, 195)] == [(0, 0, 255), (255, 255, 255)]


def test_the_letters_of_another_script_come_with_the_file():
    """And no more of them than the words have: the whole font has 88 kB."""
    doc, _said = saved_after(marked(("100 100 200 130", f"{WHITE_ON_BLACK}/OverlayText<FEFF062D06300641>")),
                             apply_marks, {})
    assert len(letters(doc[0])) == 3 and len(doc.tobytes(deflate=True)) < 40_000


@pytest.mark.parametrize("left", [b"(Ex) Tj", b"3 0 Td (Exempt) Tj"])
def test_a_letter_that_is_left_under_the_words(left):
    """The checks let the words of a mark pass, and nothing else: not another letter in the place of one of them, and
    not one of them in another place."""
    before = marked(("100 100 200 130", "/IC[0 0 0]/DA(1 g /Cour 10 Tf)/OverlayText(Ab)"))
    doc = fitz.open("pdf", before.tobytes())
    apply_marks(doc, {})
    page = doc[0]
    (at,) = {tuple(char["origin"]) for block in page.get_text("rawdict")["blocks"] for line in block["lines"]
             for span in line["spans"] for char in span["chars"] if char["c"] == "A"}
    xref = page.get_contents()[0]
    under = b"BT /C 10 Tf %.4f %.4f Td %s ET " % (at[0], 200 - at[1], left.replace(b"Exempt", b"Ab"))
    doc.update_stream(xref, under + doc.xref_stream(xref))
    faults = faults_in(doc.tobytes(garbage=2), None, before, all_marks(before, {})[0], ())
    assert faults == [Fault("PDFium reads text under a mark", 0), Fault("text under a mark", 0)]
