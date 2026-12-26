"""Applying marks to what a page draws (M215.3, ``klarpdf/model/redact_page.py`` and the modules it uses).

``test_the_approved_cases`` holds the core to some of the cases in ``functional_tests/cases/REDACT.md``. When M216 and
M217 build the cases, they check this from the outside, and that test goes.

``test_only_what_is_under_the_marks_goes`` has a page for each thing that MuPDF's filter does not do, or does in the
wrong place. A real page seldom has more than one of them.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import pymupdf as fitz
import pytest

from klarpdf.model.page_letters import box_outline, drawn_letters
from klarpdf.model.page_parts import Part
from klarpdf.model.picture_blanks import blanked
from klarpdf.model.redact_page import Applying, Area, _Under
from klarpdf.model.redaction_marks import overlap
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.virtual_document import VirtualDocument

PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


def apply(doc, marks):
    """Apply ``marks`` to ``doc``: for each page number, the outlines or boxes on it. Gives the shapes left whole."""
    applying = Applying(doc)
    left = []
    for number, places in marks.items():
        areas = [Area(place if isinstance(place[0], tuple) else box_outline(place)) for place in places]
        left += applying.page(doc[number - 1], areas)
    applying.finish()
    return left


def applied(doc, marks):
    """``doc`` as it is saved after ``marks``, and the shapes left whole."""
    left = apply(doc, marks)
    return fitz.open("pdf", doc.tobytes(garbage=3)), left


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


# ---- the approved cases ----------------------------------------------------------------------------


class Case(NamedTuple):
    name: str
    pdf: str
    words: tuple[str, ...] = ()
    regions: tuple[tuple[int, tuple[float, float, float, float]], ...] = ()
    left_whole: int = 0
    #: What a page says afterwards, and what the file does not say any more.
    says: tuple[tuple[int, str], ...] = ()
    gone: tuple[str, ...] = ()


CASES = [
    Case("REDACT-15", "phrases.pdf", ("SAMPLE",), says=((3, "John Smith, account 4417-990"), (3, "-9902-5531"))),
    Case("REDACT-18", "page-content.pdf", ("WORD",), ((4, (369.6, 163, 425, 189)), (4, (377.2, 200, 425, 218))), 1,
         ((1, "VISIBLE"), (1, "WHITE"), (1, "TINY"), (2, "PHOTO"), (4, "SCAN")), ("ZERO", "NARROW", "VISIBLEWORD")),
    Case("REDACT-23", "whole-file.pdf", ("PAGEWORD",), ((1, (360, 130, 391, 151)), (2, (320, 162, 350, 190))),
         says=((1, "click "),), gone=("PAGEWORD", "LINKWORD", "VIDEOWORD")),
    Case("REDACT-26", "lease.pdf", ("Once", "Northgate", "3 May", "Doctor", "John"), ((1, (470, 385, 505, 445)),), 2,
         ((1, " a year the tenant pays"), (1, "The quay is let to  for ten years."), (1, "Seen by , harbour master.")),
         ("Northgate", "3 May", "Doctor", "John Smith", "ALTWORD")),
]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_the_approved_cases(case):
    vdoc = VirtualDocument.from_path(str(PDFS / case.pdf))
    marks = {n + 1: [outline for word in case.words for mark in RedactionSearch(vdoc, word).on_page(n).marks
                     for outline in mark.outlines] for n in range(len(vdoc.ordered))}
    for number, box in case.regions:
        marks[number].append(box)
    doc, left = applied(fitz.open(PDFS / case.pdf), marks)
    assert len(left) == case.left_whole
    text = {n + 1: letters(doc[n]) for n in range(len(doc))}
    for number, words in case.says:
        assert words in text[number]
    whole_file = everything(doc)
    for words in case.gone:
        assert words.encode() not in whole_file and not any(words in one for one in text.values()), words


# ---- built pages -----------------------------------------------------------------------------------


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


#: Three words, 100 points up. "two" is 44 to 62 points from the left.
LINE = b"BT /C 10 Tf 1 0 0 1 20 100 Tm (one two three) Tj ET "
TWO = (43, 90, 63, 105)
SQUARE = b"300 20 20 20 re f "
GRADIENT = ("/Shading<</S<</ShadingType 2/ColorSpace/DeviceRGB/Coords[0 0 400 0]/Extend[true true]/Function<<"
            "/FunctionType 2/Domain[0 1]/C0[1 0 0]/C1[0 0 1]/N 1>>>>>>")
SETTINGS = b"9 w 1 J 1 j 2 M 3 Tc 9 Tw 150 Tz 30 TL 5 Ts 1 Tr "
DEFAULTS = b"1 w 0 J 0 j 10 M 0 Tc 0 Tw 100 Tz 0 TL 0 Ts 0 Tr "
CORNER = b"150 30 m 180 50 l 200 30 l S "

PAGES = {}


def built(marks, text="", left=0, whole=()):
    """A page to try: the marks on it, the letters that stay, how many shapes are named as left whole, and the boxes
    where something went whole that a mark only touches. The function under it makes the file."""
    def note(make):
        PAGES[make.__name__] = (make, marks, text, left, whole)
        return make
    return note


def with_drawing(before, body, **more):
    file = File()
    return file.pages(before + b"/F Do", resources=f"/XObject<</F {file.drawing(body, **more)}>>")


# A shared drawing starts with the settings around it. MuPDF gives it none of them.

@built([(43, 84, 61, 101)], "one  three four")
def a_drawing_takes_over_settings():
    return with_drawing(b"BT 5 Tc 3 Tw 50 Tz 4 Ts 14 TL ET 2 Tr .5 w 1 J ",
                        LINE.replace(b"Tj", b"Tj T* 0 TL (four) Tj") + CORNER)


@built([TWO], "-one  three")
def a_drawing_sets_the_defaults_itself():
    return with_drawing(b"BT " + SETTINGS + b"/C 9 Tf 5 150 Td (-) Tj ET ", DEFAULTS + LINE + CORNER)


@built([(43, 90, 68, 105)], "above" "one  three" "one two three")
def a_drawing_twice_in_a_drawing_with_other_settings():
    file = File()
    inner = file.drawing(b"BT 1 0 0 1 20 100 Tm (one two three) Tj ET")
    outer = file.drawing(b"BT /C 10 Tf 1 0 0 1 20 140 Tm (above) Tj ET /F Do BT /H 9 Tf 2 Tc ET 1 0 0 1 0 -60 cm /F Do",
                         f"/XObject<</F {inner}>>")
    return file.pages(b"/F Do", resources=f"/XObject<</F {outer}>>")


# A graphics state can set them too.

@built([(300, 160, 320, 180)])
def a_graphics_state_and_then_the_defaults():
    return File().pages(b"q /G gs " + DEFAULTS + CORNER + b"Q " + SQUARE,
                        resources="/ExtGState<</G<</LW 9/LC 1/LJ 1/ML 2>>>>")


@built([(54, 85, 80, 108)], "one  three")
def a_graphics_state_sets_the_font():
    file = File()
    return file.pages(b"BT /G gs 1 0 0 1 20 100 Tm (one two three) Tj ET",
                      resources=f"/ExtGState<</G<</Font[{file.fonts.split('/C ')[1]} 14]>>>>")


# MuPDF changes soft masks, patterns and fonts made of drawings where they are, for every page.

def masked(body, page_2=b""):
    """A soft mask with ``body`` at its corner, set at two places. The font is set outside it. Page 2 is the same, if
    ``page_2`` does not say otherwise."""
    file = File()
    mask = file.drawing(body, f"/XObject<</P {file.picture()}>>", "/Group<</S/Transparency/CS/DeviceGray>>")
    page = (b"BT /C 15 Tf ET q 1 0 0 1 20 50 cm q /G gs 1 0 0 rg 0 0 100 100 re f Q Q "
            b"q 1 0 0 1 200 50 cm q /G gs 0 0 1 rg 0 0 100 100 re f Q Q")
    return file.pages(page, page_2 or page, resources=f"/ExtGState<</G<</SMask<</Type/Mask/S/Luminosity/G {mask}>>>>>>")


@built([(32.5, 62.5, 57.5, 87.5)])
def a_picture_in_a_soft_mask():
    return masked(b"q 100 0 0 100 0 0 cm /P Do Q")


@built([(20.5, 70, 47, 95)], " word" "two word")
def letters_in_a_soft_mask():
    return masked(b"1 g BT 0 65 Td (two word) Tj ET")


@built([(40, 120, 55, 140), (264.5, 125, 281, 145)], "HIDWORD" "HRD",
       whole=[(261, 125, 285, 145)])
def three_patterns():
    """A pattern of pictures, one of lines, and one of letters. The tile of letters at the mark becomes a drawing."""
    file = File()
    patterns = (file.pattern(20, b"q 20 0 0 20 0 0 cm /P Do Q", f"/XObject<</P {file.picture()}>>"),
                file.pattern(10, b"1 0 0 RG 0 0 m 10 10 l S"),
                file.pattern(50, b"BT /C 10 Tf 5 15 Td (HIDWORD) Tj ET"))
    return file.pages(b"/Pattern cs /A scn 20 20 100 100 re f /B scn 140 20 40 100 re f /L scn 250 0 100 150 re f",
                      resources="/Pattern<</A {}/B {}/L {}>>".format(*patterns))


@built([(25, 75, 62.5, 125)], left=1)
def a_shape_filled_with_one_picture():
    file = File()
    pattern = file.pattern(100, b"q 100 0 0 100 0 0 cm /P Do Q", f"/XObject<</P {file.picture()}>>")
    return file.pages(b"/Pattern cs /A scn 1 w 0 0 1 RG 0 0 100 100 re B 0 g " + SQUARE,
                      resources=f"/Pattern<</A {pattern}>>")


@built([(120, 80, 160, 120)])
def a_pattern_in_a_drawing_that_is_moved():
    """A tile is 40 points wide on the page. The mark covers one of them, and the pattern shows the others."""
    file = File()
    pattern = file.pattern(20, b"q 20 0 0 20 0 0 cm /P Do Q", f"/XObject<</P {file.picture()}>>")
    drawing = file.drawing(b"/Pattern cs /A scn 0 0 150 70 re f", f"/Pattern<</A {pattern}>>", "/Matrix[1 0 0 1 10 10]")
    return file.pages(b"2 0 0 2 20 20 cm /F Do", resources=f"/XObject<</F {drawing}>>")


@built([(20, 80, 60, 120)], "abcabc")
def letters_painted_with_a_pattern():
    file = File()
    pattern = file.pattern(4, b"1 0 0 RG 0 0 m 4 4 l S")
    return file.pages(b"/Pattern cs /A scn /Pattern CS /A SCN "
                      b"BT /H 60 Tf 100 100 Td (abc) Tj 1 Tr 0 -60 Td (abc) Tj ET",
                      resources=f"/Pattern<</A {pattern}>>")


@built([(30, 90, 50, 110)], whole=[(0, 80, 110, 120)])
def a_line_drawn_with_pictures():
    file = File()
    pattern = file.pattern(20, b"q 20 0 0 20 0 0 cm /P Do Q", f"/XObject<</P {file.picture()}>>")
    return file.pages(b"/Pattern CS /A SCN 20 w 20 100 m 100 100 l S 20 40 m 100 40 l S",
                      resources=f"/Pattern<</A {pattern}>>")


@built([(40, 40, 60, 60)], whole=[(20, 20, 110, 100)])
def a_stencil_painted_with_pictures():
    file = File()
    pattern = file.pattern(20, b"q 20 0 0 20 0 0 cm /P Do Q", f"/XObject<</P {file.picture()}>>")
    stencil = file.picture("/Width 8/Height 8/BitsPerComponent 1/ImageMask true", bytes((170, 85) * 4))
    return file.pages(b"/Pattern cs /A scn q 90 0 0 80 20 100 cm /S Do Q q 90 0 0 80 220 100 cm /S Do Q",
                      resources=f"/Pattern<</A {pattern}>>/XObject<</S {stencil}>>")


@built([(34, 85, 46, 105)], "a a")
def a_font_made_of_drawings():
    file = File()
    letter = file.add("<<>>", b"700 0 0 0 600 600 d1 0 0 600 600 re f 0 0 100 100 re f")
    font = file.add("<</Type/Font/Subtype/Type3/FontBBox[0 0 700 700]/FontMatrix[.001 0 0 .001 0 0]/CharProcs<</a "
                    f"{letter}>>/Encoding<</Type/Encoding/Differences[97/a]>>/FirstChar 97/LastChar 97/Widths[700]"
                    "/Resources<<>>>>")
    return file.pages(b"BT /T 20 Tf 20 100 Td (aaa) Tj ET " + SQUARE + b"340 20 20 20 re f",
                      resources=f"/Font<</T {font}>>")


# What shows only in a clipping shape.

@built([(43, 90, 63, 105)], "four five sixone  three")
def a_drawing_in_an_empty_clip():
    """MuPDF leaves it out, and draws the same drawing after it."""
    file = File()
    one, two = file.drawing(LINE), file.drawing(b"BT /C 10 Tf 20 60 Td (four five six) Tj ET")
    return file.pages(b"q 5 5 0 0 re W n /A Do Q /B Do /A Do", resources=f"/XObject<</A {one}/B {two}>>")


@built([(38, 68, 50, 80)], ".", whole=[(18, 68, 50, 94), (29, 94, 50, 104)])
def two_letters_on_one_point():
    """The mark touches the T, and not the dot at its foot."""
    return File().pages(b"BT /H 40 Tf 20 100 Td (T) Tj 0 0 Td (.) Tj ET")


def clipped(letters_that_clip):
    file = File()
    names = f"/XObject<</P {file.picture()}/F {file.drawing(b'0 0 1 rg 0 0 400 100 re f')}>>"
    return file.pages(b"q BT 7 Tr /C 40 Tf 20 100 Td (" + letters_that_clip + b") Tj ET q 192 0 0 100 20 80 cm /P Do Q "
                      b"/F Do Q q 50 0 0 50 300 20 cm /P Do Q 0 g 5 5 10 10 re f " + LINE.replace(b"100 Tm", b"40 Tm"),
                      resources=names)


@built([(15, 60, 80, 115)], "one two three")
def all_the_letters_of_a_clip():
    return clipped(b"ab")


@built([(15, 60, 44, 115)], "bone two three", left=1)
def one_letter_of_a_clip():
    return clipped(b"ab")


# Shapes and pictures.

@built([(35, 35, 65, 65), (235, 35, 255, 65)], left=2)
def shapes_that_are_painted_and_clip():
    """The first goes. The line that shows in it is longer than the mark, so it stays."""
    return File().pages(b"q 1 0 0 rg 40 140 20 20 re W f 0 1 0 RG 4 w 0 150 m 400 150 l S Q "
                        b"q 0 0 1 rg 240 140 40 20 re W* B 0 g 270 100 5 100 re f Q")


@built([(30, 30, 60, 60), (150, 95, 250, 105), (300, 100, 320, 120), (350, 100, 370, 120)], left=2)
def shapes_that_cross_a_mark():
    """The first lies behind all of its mark, so it is not named. The line is named. Then a curve goes over its mark and
    does not touch it. The same curve is filled the next time, so it has a line from its end to its start."""
    return File().pages(b".8 g 5 105 100 90 re f 0 G 8 w 100 100 m 280 100 l S 1 w "
                        b"290 90 m 290 140 330 140 330 90 c S 340 90 m 340 140 380 140 380 90 c f")


@built([(40, 100, 60, 120), (140, 100, 160, 120)])
def pictures_in_the_instructions():
    grey = b"/CS /N " + b"/W 8 /H 8 /BPC 8 /F /AHx ID " + bytes(range(64)).hex().encode()
    return File().pages(b"0 .5 0 rg q 80 0 0 80 20 40 cm BI " + grey + b"> EI Q q 80 0 0 80 120 40 cm BI /W 8 /H 8 "
                        b"/IM true /D [1 0] /F /AHx ID AA55AA55AA55AA55> EI Q",
                        resources="/ColorSpace<</N[/CalGray<</WhitePoint[.95 1 1.09]>>]>>")


@built([(40, 100, 60, 120), (160, 120, 180, 140)])
def one_picture_twice():
    """With a mark on another part of it each time."""
    file = File()
    return file.pages(b"q 80 0 0 80 20 40 cm /P Do Q q 80 0 0 80 120 40 cm /P Do Q",
                      resources=f"/XObject<</P {file.picture()}>>")


def named_too(body, stamped):
    """Page 1 shows a picture. Page 2 has a letter or a stamp that shows it, by the name in the list that all use."""
    file = File()
    letter = file.add("<<>>", b"700 0 d0 q 600 0 0 600 0 0 cm /P Do Q")
    font = file.add("<</Type/Font/Subtype/Type3/FontBBox[0 0 700 700]/FontMatrix[.001 0 0 .001 0 0]/CharProcs<</a "
                    f"{letter}>>/Encoding<</Type/Encoding/Differences[97/a]>>/FirstChar 97/LastChar 97/Widths[700]>>")
    stamp = file.drawing(b"q 80 0 0 80 20 40 cm /P Do Q")
    plain = file.add("<</Type/XObject/Subtype/Form/BBox[0 0 400 200]>>", b"0 0 9 9 re f")
    doc = file.pages(b"q 80 0 0 80 20 40 cm /P Do Q", body,
                     resources=f"/XObject<</P {file.picture()}>>/Font<</T {font}>>")
    if stamped:   # and a second one, which has no list
        about = "<</Type/Annot/Subtype/Stamp/Rect[0 0 400 200]/AP<</N {}>>>>".format
        doc.xref_set_key(doc[1].xref, "Annots", f"[{about(stamp)}{about(plain)}]")
    doc.xref_set_key(int(stamp.split()[0]), "Resources", doc.xref_get_key(doc[1].xref, "Resources")[1])
    return doc


@built([(40, 90, 70, 120)])
def a_picture_that_a_font_names_too():
    return named_too(b"BT /T 60 Tf 200 50 Td (a) Tj ET", stamped=False)


@built([(40, 90, 70, 120)])
def a_picture_that_a_stamp_names_too():
    return named_too(b" ", stamped=True)


@built([TWO], "one  three")
def a_turned_page_with_a_corner_elsewhere():
    doc = File().pages(b"1 0 0 1 50 30 cm " + LINE)
    doc[0].set_mediabox(fitz.Rect(50, 30, 450, 230))
    doc[0].set_rotation(90)
    return doc


@pytest.mark.parametrize("name", PAGES)
def test_only_what_is_under_the_marks_goes(name):
    make, marks, text, left_whole, whole = PAGES[name]
    before = make()
    before = fitz.open("pdf", before.tobytes())
    doc, left = applied(fitz.open("pdf", before.tobytes()), {1: marks})
    assert unspaced(letters(doc[0])) == unspaced(text)
    assert len(left) == left_whole
    assert b"0 0 0 0 re" not in doc[0].read_contents()   # what tells how far a pass has come
    black = [(fitz.Rect(mark) * before[0].rotation_matrix).irect for mark in marks]

    def under(page):
        """The colours under the marks, at every third point."""
        drawn = page.get_pixmap(colorspace=fitz.csRGB)
        return {drawn.pixel(x, y) for box in black for x in range(box.x0 + 1, box.x1 - 1, 3)
                for y in range(box.y0 + 1, box.y1 - 1, 3)}

    assert under(doc[0]) == {(0, 0, 0)}
    for number, page in enumerate(doc):
        was, now = (one.get_pixmap(colorspace=fitz.csRGB) for one in (before[number], page))
        if number == 0:
            for box in map(fitz.IRect, whole):   # the page is white there
                was.set_rect(box, (255, 255, 255))
            for one in (was, now):   # nothing beside the marks may change
                for box in black:
                    one.set_rect(box, (0, 0, 0))
        assert same(was.samples, now.samples), number + 1
    if not left:   # without the black there is nothing under a mark: the page is white there, or a picture is black
        doc.update_stream(doc[0].get_contents()[0], doc[0].read_contents().split(b"/Artifact")[0])
        assert under(doc[0]) <= {(0, 0, 0), (255, 255, 255)}


# ---- what is left in the file ----------------------------------------------------------------------


def test_pages_share_the_copies_too():
    """Two pages with the same mark get one copy of the header between them, of the drawing in it, and of the picture. A
    page with no mark keeps the header that the file had. All pages keep the footer, which no mark touches."""
    file = File()
    inner = file.drawing(LINE + b"q 20 0 0 20 40 90 cm /P Do Q", f"/XObject<</P {file.picture()}>>")
    header, footer = file.drawing(b"/I Do " + SQUARE, f"/XObject<</I {inner}>>"), file.drawing(SQUARE)
    doc = file.pages(*[b"/F Do /L Do"] * 3, resources=f"/XObject<</F {header}/L {footer}>>")
    apply(doc, {1: [TWO], 2: [TWO]})
    assert [unspaced(letters(page)) for page in doc] == ["onethree", "onethree", "onetwothree"]
    first, second, third = ([one[0] for one in (*page.get_xobjects(), *page.get_images())] for page in doc)
    assert first == second and [a == b for a, b in zip(first, third, strict=True)] == [False, True, False, False]


def test_a_picture_on_two_pages():
    """REDACT-21: a photograph with a description, on two pages of a file that keeps a small picture of each page."""
    number, small = (2, (165, 318, 240, 342)), (3, (405, 125, 545, 220))
    doc, _left = applied(fitz.open(PDFS / "survey.pdf"), {number[0]: [number[1]]})
    before = fitz.open(PDFS / "survey.pdf")
    assert same(doc[2].get_pixmap().samples, before[2].get_pixmap().samples)
    assert b"LM 417" not in everything(doc) and b"Picture, partly redacted" in everything(doc)
    assert before.xref_get_key(before[1].xref, "Thumb")[0] == "xref"
    assert all(doc.xref_get_key(page.xref, "Thumb")[0] == "null" for page in doc)
    doc, _left = applied(fitz.open(PDFS / "survey.pdf"), {n: [box] for n, box in (number, small)})
    pictures = [n for n in range(1, doc.xref_length()) if "/Subtype /Image" in doc.xref_object(n)]
    assert b"Exif" not in everything(doc) and pictures and not doc[2].get_images()   # a mark covers all of that one
    assert all(doc.xref_get_key(n, "Filter")[1] == "/FlateDecode" for n in pictures)


def names_a_picture_that_another_page_lists():
    file = File()
    return file.pages(b"q 80 0 0 80 20 40 cm /P Do Q", LINE, resources=f"/XObject<</P {file.picture()}>>")


def has_a_picture_and_a_word_in_a_soft_mask():
    return masked(b"q 100 0 0 100 0 0 cm /P Do Q 1 g BT /C 10 Tf 5 40 Td (HIDWORD) Tj ET", LINE)


def has_a_picture_in_a_drawing_that_nothing_uses():
    file = File()
    unused = file.drawing(b"q 80 0 0 80 20 40 cm /P Do Q", f"/XObject<</P {(picture := file.picture())}>>")
    return file.pages(b"q 80 0 0 80 20 40 cm /P Do Q", LINE, resources=f"/XObject<</P {picture}/U {unused}>>")


def fills_a_shape_with_a_picture_and_a_word():
    """And clips to another one with the same colour set, which MuPDF then writes there. Page 2 lists the pattern."""
    file = File()
    pattern = file.pattern(100, b"q 100 0 0 100 0 0 cm /P Do Q BT /C 10 Tf 45 90 Td (HIDWORD) Tj ET",
                           f"/XObject<</P {file.picture()}>>")
    return file.pages(b"/Pattern cs /A scn 0 0 100 100 re f 5 5 200 200 re W n 0 g " + SQUARE, LINE,
                      resources=f"/Pattern<</A {pattern}>>")


@pytest.mark.parametrize(("make", "marks"), [
    (names_a_picture_that_another_page_lists, {1: [(15, 75, 105, 165)]}),   # all of it is under the mark
    (has_a_picture_in_a_drawing_that_nothing_uses, {1: [(40, 90, 70, 120)]}),
    (has_a_picture_and_a_word_in_a_soft_mask, {1: [(40, 90, 70, 120), (220, 90, 250, 120)]}),
    (fills_a_shape_with_a_picture_and_a_word, {1: [(40, 90, 70, 120)]}),
])
def test_the_picture_does_not_stay_in_the_file(make, marks):
    doc = make()
    whole = next(doc.xref_stream(n) for n in range(1, doc.xref_length()) if "/Subtype /Image" in doc.xref_object(n))
    doc, _left = applied(doc, marks)
    streams = [doc.xref_stream(n) for n in range(1, doc.xref_length()) if doc.xref_is_stream(n)]
    assert whole not in streams and b"HIDWORD" not in everything(doc)


def test_gradients():
    """One is under the mark, one shows in two clipping shapes that only together are under it, and one has a clipping
    shape of two parts there. They go. One is only in part under it, and one is the background. They stay."""
    doc = File().pages(b"/S sh q 20 20 20 20 re W n /S sh Q q 10 10 200 200 re W n 22 0 10 40 re W n 0 22 90 9 re W n "
                       b"/S sh Q q 20 20 5 5 re 30 20 5 5 re W n /S sh Q q 30 20 90 90 re W n /S sh Q",
                       resources=GRADIENT)
    doc, _left = applied(doc, {1: [(15, 155, 45, 185)]})
    assert doc[0].read_contents().count(b"/S sh") == 2


def test_words_in_the_page_itself():
    """A piece of the page can hold replacement text of its own, or name a list that holds it."""
    pieces = [b"/Span <</ActualText(SECRET)/Lang(en)>> BDC ", b"/Span /W BDC ", b"/Span <</ActualText(KEPT)>> BDC ",
              b"/Span /X BDC "]
    lines = [LINE.replace(b"100 Tm", b"%d Tm" % at) for at in (140, 100, 60, 20)]
    body = b"".join(b"%s%s EMC " % both for both in zip(pieces, lines, strict=True))
    doc = File().pages(body, LINE, resources="/Properties<</W<</MCID 7/ActualText(HIDDEN)>>/X<</ActualText(ALSO)>>>>")
    doc, _left = applied(doc, {1: [TWO, (43, 50, 63, 65)]})
    said = everything(doc)
    assert b"SECRET" not in said and b"HIDDEN" not in said
    assert all(words in said for words in (b"KEPT", b"ALSO", b"/Lang", b"/MCID 7"))


def test_links_and_tags():
    """Page 1 has a link on two lines, one that is written in the page itself, and one no mark touches. It has three
    tags that a mark touches: for a word, for a link, and for a picture in a shared drawing. The last one is in a tag
    with words of its own. The page is turned, and its corner is elsewhere. Page 2 has one of the same links, as it has
    after an editor duplicated the page."""
    file = File()
    figure = file.drawing(b"/Figure <</MCID 0>> BDC 300 20 20 20 re f 330 20 20 20 re f EMC")
    doc = file.pages(b"1 0 0 1 50 30 cm /P <</MCID 0>> BDC " + LINE.replace(b"one two three", b"two") + b"EMC "
                     b"/P <</MCID 1>> BDC " + LINE.replace(b"100 Tm", b"60 Tm") + b"EMC /F Do", b"",
                     resources=f"/XObject<</F {figure}>>")
    page = doc[0].xref

    def add(about):
        xref = doc.get_new_xref()
        doc.update_object(xref, about)
        return xref

    links = [add(f"<</Type/Annot/Subtype/Link/Rect[{box}]{quads}/A<</S/URI/URI(https://{name}.example)>>>>")
             for name, box, quads in (("lines", "70 40 200 100", "/QuadPoints[70 100 200 100 70 90 200 90 "
                                                                  "70 50 90 50 70 40 90 40]"),
                                      ("between", "70 40 200 100", "/QuadPoints[70 100 90 100 70 92 90 92]"),
                                      ("both", "70 40 90 50", ""))]
    written = "<</Type/Annot/Subtype/Link/Rect[70 40 90 50]/A<</S/URI/URI(https://written.example)>>>>"
    doc.xref_set_key(page, "Annots", "[{} 0 R {} 0 R {} 0 R {}]".format(*links, written))
    doc.xref_set_key(doc[1].xref, "Annots", f"[{links[2]} 0 R]")
    root = add("<<>>")
    kids = [add(f"<</Type/StructElem/P {root} 0 R/Pg {page} 0 R{rest}>>") for rest in (
        "/S/Span/K 0/ActualText(second)", f"/S/Link/K<</Type/OBJR/Obj {links[0]} 0 R>>",
        f"/S/Figure/Alt(Two squares)/K<</Type/MCR/MCID 0/Stm {figure}>>", "/S/P/K 1/ActualText(kept)")]
    around = add(f"<</Type/StructElem/P {root} 0 R/S/Part/ActualText(squared)/E(Square Ltd)/K {kids[2]} 0 R>>")
    doc.xref_set_key(kids[2], "P", f"{around} 0 R")
    parents = add("<</Nums[0[{0} 0 R {3} 0 R] 1 {1} 0 R 2[{2} 0 R]]>>".format(*kids))
    top = " ".join(f"{tag} 0 R" for tag in (*kids[:2], around, kids[3]))
    doc.update_object(root, f"<</Type/StructTreeRoot/K[{top}]/ParentTree {parents} 0 R>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    doc[0].set_mediabox(fitz.Rect(50, 30, 450, 230))
    doc[0].set_rotation(90)
    # On the unturned page: the word, the second line of the first link, and one of the squares.
    doc, _left = applied(doc, {1: [(19, 90, 39, 105), (22, 182, 30, 188), (298, 158, 322, 182)]})
    assert unspaced(letters(doc[0])) == "onetwothree"
    said = everything(doc)
    assert b"lines.example" not in said and b"written.example" not in said
    assert [[link["uri"] for link in page.get_links()] for page in doc] == [["https://between.example"],
                                                                            ["https://both.example"]]
    assert not any(words in said for words in (b"second", b"Two squares", b"squared", b"Square Ltd"))
    assert b"(kept)" in said and b"/Artifact BMC" in doc[0].read_contents()   # no tag has the marks
    tags = {doc.xref_get_key(n, "S")[1]: n for n in range(1, doc.xref_length()) if "/StructElem" in doc.xref_object(n)}
    assert set(tags) == {"/Figure", "/P", "/Part"}
    assert doc.xref_get_key(tags["/Figure"], "K/Stm")[1] == f"{doc[0].get_xobjects()[0][0]} 0 R"
    tree = doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[1].split()[0]
    assert doc.xref_get_key(int(doc.xref_get_key(int(tree), "ParentTree")[1].split()[0]), "Nums")[1] == (
        f"[0[null {tags['/P']} 0 R]2[{tags['/Figure']} 0 R]]")


def test_a_mark_has_its_own_colour():
    doc = File().pages(LINE)
    Applying(doc).page(doc[0], [Area(box_outline(TWO), (1.0, 0.0, 0.0))])
    assert doc[0].get_pixmap().pixel(50, 97) == (255, 0, 0)


def test_an_error_does_not_leave_the_page_as_it_was(monkeypatch):
    """MuPDF asks what to leave out, and cannot pass an error on. The marks must not look applied."""
    monkeypatch.setattr(_Under, "letter", lambda *_asked: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        applied(File().pages(LINE), {1: [TWO]})


# ---- pictures --------------------------------------------------------------------------------------

#: The points of a picture of 7 by 8 that the area covers: from the left, and from the top.
COLUMNS, ROWS = range(2, 5), range(3, 5)
AREA = ((2 / 7, 5 / 8), (5 / 7, 5 / 8), (2 / 7, 3 / 8), (5 / 7, 3 / 8))


def cleared(samples, bits):
    """``samples`` with the area zero, where each point has ``bits``. Every row starts on a new byte."""
    size = len(samples) // 8
    rows = [f"{int.from_bytes(samples[n * size:(n + 1) * size]):0{size * 8}b}" for n in range(8)]
    for n in ROWS:
        rows[n] = rows[n][:COLUMNS.start * bits] + "0" * len(COLUMNS) * bits + rows[n][COLUMNS.stop * bits:]
    return b"".join(int(row, 2).to_bytes(size) for row in rows)


def test_only_the_points_under_an_area_change():
    """The samples are changed where they are. So is each other version of the picture: its mask, and one to print. The
    file stores two rows fewer than it says."""
    file = File()
    size, grey, mask = "/Width 7/Height 8", bytes(range(1, 57)), bytes(range(0xFE, 0xEE, -2))
    samples = bytes((n * 37 + 11) % 251 | 0x11 for n in range(11 * 6)) + bytes(11 * 2)
    others = (f"/Mask {file.picture(f'{size}/ImageMask true', mask)}/Alternates[<</DefaultForPrinting true"
              f"/Image {file.picture(f'{size}/ColorSpace/DeviceGray/BitsPerComponent 8', grey)}>>]")
    picture = int(file.picture(f"{size}/ColorSpace/DeviceRGB/BitsPerComponent 4/Decode[1 0 1 0 1 0]{others}",
                               samples[:-22]).split()[0])
    doc = file.doc
    copy = blanked(doc, picture, [AREA])
    assert doc.xref_stream(copy) == cleared(samples, 12)
    assert doc.xref_get_key(copy, "Decode") == doc.xref_get_key(picture, "Decode")
    stencil, printed = (int(doc.xref_get_key(copy, key)[1].split("0 R")[0].split()[-1])
                        for key in ("Mask", "Alternates"))
    assert doc.xref_stream(stencil) == cleared(mask, 1)
    assert doc.xref_stream(printed) == cleared(grey, 8)


#: A JPEG 2000 picture of 4 by 4 points, with the numbers 0 to 3 in each row.
JPEG_2000 = bytes.fromhex(
    "ff4fff510029000000000004000000040000000000000000000000040000000400000000000000000001070101ff52000c000000010000"
    "04040001ff5c00044040ff90000a0000000000210001ff93df808011622bbb6e12f52008f242e46023c075ffd9")


def test_a_packed_picture_keeps_its_colours():
    """The numbers in the picture stand for colours in a list: black, red, green and blue. For such a picture ``Decode``
    means nothing."""
    file = File()
    colours = "/ColorSpace[/Indexed/DeviceRGB 3<000000FF000000FF000000FF>]"
    picture = file.picture(f"/Width 4/Height 4{colours}/Decode[3 0]")
    doc = file.doc
    xref = int(picture.split()[0])
    doc.update_stream(xref, JPEG_2000, compress=False)
    doc.xref_set_key(xref, "Filter", "/JPXDecode")
    copy = fitz.Pixmap(fitz.csRGB, fitz.Pixmap(doc, blanked(doc, xref, [((0, 1), (1, 1), (0, .5), (1, .5))])))
    assert [copy.pixel(x, 0) for x in range(4)] == [(0, 0, 0)] * 4
    assert [copy.pixel(x, 3) for x in range(4)] == [(0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)]


def test_a_tilted_area_blanks_each_point_it_touches():
    file = File()
    size = 20
    picture = file.picture(f"/Width {size}/Height {size}/ColorSpace/DeviceGray/BitsPerComponent 8", b"\xff" * size ** 2)
    area = ((.2, .55), (.75, .9), (.3, .35), (.85, .7))
    samples = file.doc.xref_stream(blanked(file.doc, int(picture.split()[0]), [area]))
    for n, sample in enumerate(samples):
        x, y = n % size / size, 1 - n // size / size
        point = ((x, y), (x + 1 / size, y), (x, y - 1 / size), (x + 1 / size, y - 1 / size))
        larger = [tuple((x * 1000, y * 1000) for x, y in shape) for shape in (point, area)]
        assert (sample == 0) == overlap(*larger), (n % size, n // size)
