"""The sanitized copy of a document (M219.2, ``klarpdf/model/sanitized_copy.py``): files that no test PDF has.

The cases in ``functional_tests/cases/SANITIZE.md`` check the rest from the outside, on whole files.
"""

from __future__ import annotations

import gc
import sys
from collections import Counter

import pymupdf as fitz
import pytest

from klarpdf.model import letters_shown, sanitized_copy, unseen
from klarpdf.model.hidden_data import KINDS, NOT_TICKED, HiddenData
from klarpdf.model.letters_shown import Drawings
from klarpdf.model.page_letters import PageLetters
from klarpdf.model.sanitized_copy import SanitizedCopy, StillThere
from klarpdf.model.unseen import PageUnseen, Stayed
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import PDFS, File, everything, letters, same, sealed_pdf, unspaced
from tests.test_apply_marks import FONT, SAYS, add, item, number_of, on_page
from tests.test_flattened_copy import layers, with_a_form

TICKED = [kind for kind in KINDS if kind not in NOT_TICKED]
SQUARE = "q 40 0 0 40 {} {} cm /{} Do Q".format


def look(page):
    return page.get_pixmap(matrix=fitz.Matrix(3, 3), alpha=False).samples


def sanitized(doc, folder, *kinds, looks_the_same=True):
    """``doc`` after Sanitize with ``kinds``, or with those that have a tick. And what it found, but for what a program
    wrote about the file. The pages look the same."""
    doc.save(folder / "before.pdf")
    copy = SanitizedCopy(VirtualDocument.from_path(str(folder / "before.pdf")))
    try:
        found = [(thing.kind, thing.page, thing.text) for thing in copy.found]
        copy.write(str(folder / "after.pdf"), kinds or TICKED)
    finally:
        copy.close()
    after = fitz.open(folder / "after.pdf")
    if looks_the_same:
        assert all(same(look(one), look(other)) for one, other in zip(doc, after, strict=True))
    return after, found


# ---- what the file keeps about itself --------------------------------------------------------------


def test_what_runs_by_itself_and_what_a_part_of_the_file_keeps(tmp_path):
    """A script runs when page 2 opens, and another when the file is closed. A font and page 1 have details of their
    own. The samples of a picture are in another file, which the picture names."""
    def about(words):
        return f"/Metadata {add(doc, '<</Type/Metadata/Subtype/XML>>', f'<a:title>{words}</a:title>'.encode())}"

    file = File()
    outside = file.picture("/Width 8/Height 8/ColorSpace/DeviceGray/BitsPerComponent 8/F(harbour-photo.bin)", b"\0")
    doc = file.pages(b"BT /C 9 Tf 9 9 Td (page) Tj ET", b"/Out Do", resources=f"/XObject<</Out {outside}>>")
    script = "<</S/JavaScript/JS(app.alert\\('{}'\\))>>".format
    doc.xref_set_key(doc[1].xref, "AA", f"<</O {script('opens')}>>")
    doc.xref_set_key(doc.pdf_catalog(), "AA", f"<</WC {script('closes')}>>")
    font = next(n for n in range(1, doc.xref_length()) if "Courier" in doc.xref_object(n))
    for xref, words in ((font, "Font made by Dana"), (doc[0].xref, "Page made by Dana")):
        doc.xref_set_key(xref, "Metadata", about(words).split(" ", 1)[1])
    doc, found = sanitized(doc, tmp_path)
    assert found == [
        ("properties", None, "The details of a part of the file"), ("properties", 0, "The details of the page"),
        ("scripts", None, "When the file is closed, saved or printed: app.alert('closes')"),
        ("scripts", 1, "When the page opens or closes: app.alert('opens')"),
        ("file_links", None, "A picture kept outside the file: harbour-photo.bin")]
    said = everything(doc)
    assert not [words for words in (b"alert", b"Dana", b"harbour", b"/AA") if words in said]


def test_the_extensions_for_adobe_reader_go(tmp_path):
    copy = SanitizedCopy(VirtualDocument.from_path(sealed_pdf(tmp_path)))
    try:
        assert copy.asks_first and copy.write(str(tmp_path / "after.pdf"), TICKED).reader_extensions
    finally:
        copy.close()
    after = fitz.open(tmp_path / "after.pdf")
    assert after.xref_get_key(after.pdf_catalog(), "Perms")[0] == "null"


@pytest.mark.parametrize(("page", "left"), [
    pytest.param(b"1 g BT /C 9 Tf 9 9 Td (white) Tj ET", "Hidden text: white", id="text"),
    pytest.param(b".5 g 20 20 40 40 re f 0 g 20 20 40 40 re f", "Covered text and pictures: Drawn shapes",
                 id="a shape as large as its cover"),
    pytest.param(b".3 g 20 20 40 40 re f .5 g 20 20 40.09 40.05 re f .7 g 20 20 40 40.14 re f 0 g 10 10 50 50 re f",
                 "Covered text and pictures: Drawn shapes", id="a shape beside two that stay"),
])
def test_no_file_is_left_when_something_is_still_there(page, left, tmp_path, monkeypatch):
    """KlarPDF looks through the new file again. Here, the removal does nothing. A shape can have one that stays on its
    place, or in a row of two that are each less than 0.1 points from the next."""
    monkeypatch.setattr(sanitized_copy, "remove", lambda *_all: None)
    doc = File().pages(page)
    with pytest.raises(StillThere, match=rf"still in it: {left}\.$"):
        sanitized(doc, tmp_path)
    assert [one.name for one in tmp_path.iterdir()] == ["before.pdf"]


# ---- letters ---------------------------------------------------------------------------------------


def test_a_soft_hyphen_that_shows_is_not_an_invisible_character(tmp_path):
    """The space after it is one: it has no width in the text."""
    doc = File().pages(b"BT /C 9 Tf 9 9 Td (co- op) Tj ET")
    says = add(doc, "<<>>", b"1 begincodespacerange <00> <ff> endcodespacerange "
                            b"2 beginbfchar <2d> <00ad> <20> <200b> endbfchar")
    for font, *_about in doc[0].get_fonts():
        doc.xref_set_key(font, "ToUnicode", says)
    doc, found = sanitized(doc, tmp_path, "invisible_characters")
    assert [kind for kind, _page, _text in found] == ["invisible_characters"]
    assert unspaced(letters(doc[0])) == "co\u00adop"


def test_signs_of_a_font_that_does_not_name_them(tmp_path):
    """A chart can have a font that does not say which letter each sign is. Its signs have the numbers 24, 28, 30 and
    32 here. Python counts 28 to 32 as spaces. The first one draws nothing, the others a square. On the first line the
    black ones show. On the second line all are white but the last. So nobody sees them, and nor a white tick, which
    reads as another letter in the file."""
    file = File()
    square, nothing = file.add("<<>>", b"9 0 0 0 7 7 d1 0 0 7 7 re f"), file.add("<<>>", b"9 0 0 0 0 0 d1")
    font = file.add("<</Type/Font/Subtype/Type3/FontBBox[0 0 9 9]/FontMatrix[.1 0 0 .1 0 0]/CharProcs"
                    f"<</qA {nothing}/qB {square}/qC {square}/qD {square}>>"
                    "/Encoding<</Differences[24/qA 28/qB 30/qC 32/qD]>>"
                    "/FirstChar 24/LastChar 32/Widths[9 0 0 0 9 0 9 0 9]>>")
    ticks = file.add("<</Type/Font/Subtype/Type1/BaseFont/ZapfDingbats>>")
    file.fonts += f"/Signs {font}/Ticks {ticks}"
    doc = file.pages(b"BT /Signs 10 Tf 20 60 Td <1C181E1820> Tj 1 g 0 -20 Td <1C181E18> Tj 0 g <20> Tj 1 g <201C> Tj "
                     b"/Ticks 10 Tf 0 -20 Td (3) Tj ET")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("hidden_text", 0, words) for words in ("\ufffd \ufffd", "\ufffd\ufffd", "✓")]
    assert letters(doc[0]) == "\x1c\x18\x1e\x18 " "\x18 "


def test_the_same_words_in_two_layers(tmp_path):
    """A bill has its words in a layer for each language, and only one is on. A number is the same in both, and stands
    on the same place. Another layer rule shows a word while the layer "two" is off."""
    doc = File().pages(b"/OC /One BDC BT /C 9 Tf 9 9 Td (No. 42) Tj ET EMC "
                       b"/OC /Two BDC BT /C 9 Tf 9 9 Td (Nr. 42) Tj ET EMC "
                       b"/OC /Rule BDC BT /C 9 Tf 9 50 Td (Rule) Tj ET EMC")
    both = layers(doc, off="two")
    rule = add(doc, f"<</Type/OCMD/OCGs[{both['two']}]/P/AllOff>>")
    doc.xref_set_key(number_of(doc.xref_get_key(doc[0].xref, "Resources")[1]), "Properties",
                     f"<</One {both['one']}/Two {both['two']}/Rule {rule}>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("hidden_layers", 0, "Nr. 42")]
    assert letters(doc[0]) == "No. 42Rule" and [layer["name"] for layer in doc.get_ocgs().values()] == ["one"]


# ---- shapes ----------------------------------------------------------------------------------------


def test_shapes_under_other_shapes(tmp_path):
    """All of these are covered: a ring, which is one shape with two outlines, a grey square with a smaller one in the
    same grey on it, the black square over them, and a square filled with a pattern that draws a letter. A second square
    with that pattern shows. A white shape on the paper is not covered."""
    file = File()
    tile = file.pattern(20, b"0 g BT /C 9 Tf 2 5 Td (t) Tj ET")
    ring = b"0 0 1 rg 20 20 40 40 re 30 30 20 20 re f* "
    doc = file.pages(ring + b"0 g 10 10 60 60 re f .5 g 110 30 20 20 re f 115 35 9 9 re f 0 g 100 20 40 40 re f "
                            b"1 g 90 10 60 60 re f /Pattern cs /T scn 200 20 40 40 re f 0 g 190 10 60 60 re f "
                            b"/Pattern cs /T scn 300 20 40 40 re f 1 g 300 100 20 20 re f",
                     resources=f"/Pattern<</T {tile}>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("covered", 0, "Drawn shapes")]
    shapes = [tuple(round(v) for v in one["rect"]) for one in doc[0].get_cdrawings()]
    assert shapes == [(10, 130, 70, 190), (90, 130, 150, 190), (190, 130, 250, 190), (300, 80, 320, 100)]
    assert letters(doc[0]) == "t"


def test_what_covers_a_shape(tmp_path):
    """A picture, a stencil, a gradient and a box that is an annotation each cover a red line, and these go. Three more
    are under a thick line, and stay: one on a filled panel, one half a point from a picture that is cut off there, and
    one beside the gradient, which would have no end without its frame."""
    file = File()
    stencil = file.picture("/Width 8/Height 8/ImageMask true/BitsPerComponent 1", bytes(8))
    shade = ("<</ShadingType 2/ColorSpace/DeviceGray/Coords[200 0 260 0]/Extend[true true]"
             "/Function<</FunctionType 2/Domain[0 1]/C0[0]/C1[.5]/N 1>>>>")
    soft = file.drawing(b"1 g 0 0 400 200 re f", more="/Group<</S/Transparency/CS/DeviceGray>>")
    red, thick = "1 0 0 RG 4 w {} {y} m {} {y} l S ".format, "0 G 20 w {} {y} m {} {y} l S ".format
    doc = file.pages(" ".join([
        red(30, 50, y=40), SQUARE(20, 20, "P"), red(110, 130, y=40), "0 g", SQUARE(100, 20, "M"),
        ".9 g 300 20 60 40 re f", red(320, 340, y=40), thick(310, 350, y=40),
        red(60, 80, y=140), thick(50, 80, y=140),
        "q 82.5 100 28 80 re W n q /Soft gs 90 110 5 5 re f Q 100 0 0 100 20 90 cm /P Do Q",
        red(130, 150, y=140), red(210, 230, y=40), red(320, 340, y=140), thick(310, 350, y=140),
        "q 200 20 40 40 re W n /S sh Q"]).encode(),
        resources=f"/XObject<</P {file.picture()}/M {stencil}>>/Shading<</S {shade}>>"
                  f"/ExtGState<</Soft<</SMask<</S/Luminosity/G {soft}>>>>>>")
    page = doc[0]
    box = page.add_rect_annot((120, 50, 160, 70))
    box.set_colors(stroke=(0, 0, 0), fill=(0, 0, 0))
    box.update()
    doc, found = sanitized(doc, tmp_path)
    assert found == [("covered", 0, "Drawn shapes")]
    assert [one["rect"][:2] for one in doc[0].get_cdrawings() if one.get("color") == (1, 0, 0)] == [
        (320, 160), (60, 60), (320, 60)]


def test_only_shapes_under_a_cover_are_compared(monkeypatch):
    """A page with thousands of lines took minutes (#749). Page 1 has no filled area, so the page is never drawn without
    some of its lines. Nor is page 2, when the file was just written and has all that was to stay."""
    drawn, less = set(), Drawings.less
    monkeypatch.setattr(Drawings, "less", lambda self, calls: drawn.add(self.page.number) or less(self, calls))
    with fitz.open(PDFS / "pump-manual.pdf") as doc:
        first = HiddenData(doc)
        assert drawn == {1}
        drawn.clear()
        HiddenData(doc, [page.staying(()) for page in first.pages])
        assert not drawn


def _crowded():
    """A page with 24 red squares side by side, each under a black one, and four grey ones on one place under another.
    Two black squares lie on each other, with a white dot on them, and only one of the two can go. Beside them are five
    lines of text, and three pictures on one place."""
    file = File()
    squares = [("1 0 0 rg", 20 + 30 * (n % 12), 20 + 150 * (n // 12)) for n in range(24)]
    squares += [(f"0.{grey} g", 20, 60) for grey in (3, 5, 7, 9)]
    over = [("0 g", x, y) for x, y in dict.fromkeys(square[1:] for square in squares)]
    body = "".join(f"{colour} {x} {y} 20 20 re f " for colour, x, y in squares + over + [("0 g", 80, 60)] * 2)
    lines = "".join(f"BT /C 9 Tf 20 {100 + 10 * n} Td (line) Tj ET " for n in range(5))
    pictures = f"{SQUARE(300, 100, 'P')} " * 3
    return file.pages(f"{body} 1 g 85 65 5 5 re f 0 g {lines} {pictures}".encode(),
                      resources=f"/XObject<</P {file.picture()}>>")


def test_a_page_that_takes_too_many_drawings(monkeypatch):
    """Its shapes are judged all or not at all. The number of drawings decides, and not that of the shapes, here 30. The
    look at the new file leaves the same page out, also when MuPDF has written its shapes in another way. And it judges
    every page that the first look did (#753)."""
    def found(one):
        return one.seen.shapes_left_out, sum(shape.kind == "covered" for shape in one.seen.shapes)

    page, looks = _crowded()[0], []
    for most in range(2, 30, 3):
        monkeypatch.setattr(unseen, "MOST_DRAWINGS", most)
        looks.append(PageUnseen(page))
    enough = [*map(found, looks)].count((False, 29))
    assert 0 < enough < 7 and [*map(found, looks)] == [(True, 0)] * (10 - enough) + [(False, 29)] * enough
    # Four shapes lie on one place, so two drawings cannot be enough, and none is made.
    assert [one.drawings.made for one in looks[:3]] == [0, 5, 8]
    monkeypatch.setattr(unseen, "MOST_DRAWINGS", 1)
    assert found(PageUnseen(page, Stayed([], []))) == (False, 29)
    assert found(PageUnseen(page, looks[0].staying(TICKED)._replace(shapes=[]))) == (True, 0)


def test_every_long_step_calls_back(tmp_path, monkeypatch):
    """The window takes no click until the core calls back. A page can have 20,000 shapes, so each loop over them calls
    back for each. A pass that writes a large page anew takes a second, so each pass calls back too. One picture of a
    page can take 5 seconds, so it is drawn in strips, and they give the same result (#753)."""
    called = Counter()

    def step(_part):
        frame = sys._getframe(1)
        while frame.f_code.co_name in ("<lambda>", "pause", "_on_page"):
            frame = frame.f_back
        called[frame.f_code.co_name] += 1

    _crowded().save(tmp_path / "before.pdf")
    in_one = SanitizedCopy(VirtualDocument.from_path(str(tmp_path / "before.pdf")))
    in_one.close()
    monkeypatch.setattr(letters_shown, "_STRIP_PIXELS", 3000)
    copy = SanitizedCopy(VirtualDocument.from_path(str(tmp_path / "before.pdf")), step)
    assert copy.found == in_one.found
    copy.write(str(tmp_path / "after.pdf"), TICKED)
    copy.close()
    least = {"_shapes_look": 56, "_near": 30, "_apart": 30, "differs_at_page_size": 30, "_by_what_comes_later": 30,
             "_draw": 200, "_letters_look": 5, "_pictures_look": 3, "_through": 1, "read": 1}
    assert not {name: called[name] for name, times in least.items() if called[name] < times}


def test_shapes_that_nearly_go(tmp_path):
    """Two black squares lie on a grey one. The page looks the same without either of the black ones, but not without
    both, so one stays. Beside them, a red square is under a black one that is not quite solid. It shows by a few levels
    of 255, so it stays. A line on both places makes sure that something is drawn after them."""
    doc = File().pages(b".5 g 30 30 20 20 re f 0 g 20 20 60 60 re f 20 20 60 60 re f 1 0 0 rg 210 30 20 20 re f "
                       b"q /Thin gs 0 g 200 20 60 60 re f Q 0 0 1 rg 20 22 280 2 re f",
                       resources="/ExtGState<</Thin<</ca .98>>>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("covered", 0, "Drawn shapes")]
    assert [one["fill"] for one in doc[0].get_cdrawings()] == [(0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 0, 1)]


def test_a_shape_and_its_edge(tmp_path):
    """A program can fill a square and draw its edge in one instruction, or in two. A black square covers one of each.
    Beside them, a square is filled with a change of colour, and a black one covers all of it but its edge. That one is
    one shape, so it stays."""
    file = File()
    fade = file.add("<</Type/Pattern/PatternType 2/Shading<</ShadingType 2/ColorSpace/DeviceGray/Coords[130 0 170 0]"
                    "/Function<</FunctionType 2/Domain[0 1]/C0[0]/C1[1]/N 1>>>>>>")
    doc = file.pages(b"5 w 1 0 0 rg 30 30 20 20 re f 30 30 20 20 re S 60 30 20 20 re B 0 g 20 20 70 40 re f "
                     b"/Pattern cs /Fade scn 0 0 1 RG 130 30 40 40 re B 0 g 132 32 36 36 re f",
                     resources=f"/Pattern<</Fade {fade}>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("covered", 0, "Drawn shapes")]
    assert doc[0].read_contents().count(b" re") == 3


# ---- pictures --------------------------------------------------------------------------------------


def test_pictures_on_one_place(tmp_path):
    """The second picture covers the left half of the first one, and is see-through in its right half. Each loses what
    does not show, and a picture that shows whole elsewhere on the page loses nothing. A last one is black, and only its
    mask says what it shows, as with a signature. A box covers its left half."""
    file = File()
    half = file.picture(samples=bytes(255 if n % 8 < 4 else 0 for n in range(64)))
    under, whole, signed = (file.picture(samples=bytes(range(first, first + 64))) for first in (10, 80, 180))
    over = file.picture(f"/Width 8/Height 8/ColorSpace/DeviceGray/BitsPerComponent 8/SMask {half}",
                        bytes(range(150, 214)))
    signature = file.picture(f"/Width 8/Height 8/ColorSpace/DeviceGray/BitsPerComponent 8/SMask {signed}", bytes(64))
    doc = file.pages(" ".join([SQUARE(20, 20, "A"), SQUARE(20, 20, "B"), SQUARE(100, 20, "W"), SQUARE(100, 20, "B"),
                               SQUARE(200, 20, "W"), SQUARE(300, 20, "S"), "300 20 20 40 re f"]).encode(),
                     resources=f"/XObject<</A {under}/B {over}/W {whole}/S {signature}>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [*[("covered", 0, "A part of a picture")] * 2, ("cut_off", 0, "A part of a picture")]
    pictures = {item[7]: item for item in doc[0].get_images()}
    rows = {doc.xref_stream(xref)[:8] for xref, mask, *_about in pictures.values() for xref in (xref, mask) if xref}
    # The point next to the edge of what shows stays: where that is, is known to about a pixel of the screen.
    assert rows == {bytes([0, 0, 0, 13, 14, 15, 16, 17]), bytes([150, 151, 152, 153, 154, 0, 0, 0]),
                    bytes([255] * 4 + [0] * 4), bytes(range(80, 88)), bytes(8),
                    bytes([0, 0, 0, 183, 184, 185, 186, 187])}


def test_what_a_soft_mask_draws(tmp_path):
    """A mask says where something else shows. It draws a square and a picture, and three grey bars use it. The first is
    in a layer that is off, and each of the others shows in one of the two. So nothing of the mask goes. A triangle that
    reaches as far as the square is under a black one, and goes. A picture at the edge of the page has a mask of its
    own, so it does not use the one that the page sets for it, which has the same outlines. The half that is cut off
    goes in all three. A gradient in a mask stays, also outside the page."""
    file = File()
    own, set_for_it, in_mask = (file.picture(samples=bytes(range(first, first + 64))) for first in (180, 100, 150))
    picture = file.picture(f"/Width 8/Height 8/ColorSpace/DeviceGray/BitsPerComponent 8/SMask {own}",
                           bytes(range(10, 74)))
    group = "/Group<</S/Transparency/CS/DeviceGray>>"
    both = file.drawing(f"1 g 50 100 20 20 re f {SQUARE(150, 100, 'I')}".encode(), f"/XObject<</I {in_mask}>>", group)
    outlines = file.drawing(SQUARE(380, 20, "O").encode(), f"/XObject<</O {set_for_it}>>", group)
    fades = ("/Shading<</S<</ShadingType 2/ColorSpace/DeviceGray/Coords[0 0 9 0]/Function<</FunctionType 2/Domain[0 1]"
             "/C0[0]/C1[1]/N 1>>>>>>")
    fading = file.drawing(b"1 g 0 0 30 30 re f 500 9 9 9 re W n /S sh", fades, group)
    masks = "".join(f"/{name}<</SMask<</Type/Mask/S/Luminosity/G {mask}>>>>"
                    for name, mask in (("Both", both), ("Outlines", outlines), ("Fading", fading)))
    body = (b"0.5 g q /Both gs /OC /Off BDC 40 90 160 60 re f EMC Q q /Fading gs 9 9 5 5 re f Q "
            b"q /Both gs 40 90 60 60 re f 140 90 60 60 re f Q "
            b"1 0 0 rg 50 100 m 70 100 l 70 120 l f 0 g 46 98 m 73 98 l 73 125 l f "
            b"q /Outlines gs "
            + SQUARE(380, 20, "P").encode() + b" Q")
    doc = file.pages(body, resources=f"/ExtGState<<{masks}>>/XObject<</P {picture}>>")
    doc.xref_set_key(number_of(doc.xref_get_key(doc[0].xref, "Resources")[1]), "Properties",
                     f"<</Off {layers(doc, off='two')['two']}>>")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("covered", 0, "Drawn shapes"), ("cut_off", 0, "A part of a picture"),
                     ("hidden_layers", 0, "Drawn shapes")]
    rows = {doc.xref_stream(xref)[:8] for xref in range(1, doc.xref_length())
            if doc.xref_get_key(xref, "Subtype")[1] == "/Image"}
    # The point next to the page stays: a viewer mixes it with the last one on the page.
    halves = {bytes([*range(first, first + 5), 0, 0, 0]) for first in (10, 100, 180)}
    assert rows == {*halves, bytes(range(150, 158))}


def test_what_shows_by_next_to_nothing(tmp_path):
    """MuPDF writes the numbers of a page again, and can round them. Then a grey line beside a black box, and the edge
    of a picture, show no more. The look at the new file does not take them for something that was to go. Another shape
    is 0.11 points from the grey one, and 0.05 in the new file. So it stands on the same place only there (#749)."""
    file = File()
    pages = [f"0.2 g 20 20 40 40.{beside} re f 0.5 g 20 20 40.{more} 40 re f 0 g 20 20 40 40 re f "
             f"q 100 20 20.{more} 40 re W n {SQUARE(100, 20, 'P')} Q" for more, beside in (("09", "11"), ("00", "05"))]
    doc = file.pages(*map(str.encode, pages), resources=f"/XObject<</P {file.picture()}>>")
    before = PageUnseen(doc[0])
    alone, after = PageUnseen(doc[1]), HiddenData(doc, [Stayed([], []), before.staying(TICKED)]).pages[1]
    assert [[shape.kind for shape in one.seen.shapes] for one in (before, alone, after)] == [
        [None, None, None], [None, "covered", None], [None, None, None]]
    assert after.seen.shots[0].cells == before.seen.shots[0].cells != alone.seen.shots[0].cells


def test_the_details_of_a_photograph_that_is_packed_twice(tmp_path):
    pixels = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8))
    pixels.clear_with(90)
    jpeg = pixels.tobytes("jpeg")
    comment = b"Taken by Dana"
    jpeg = jpeg[:2] + b"\xff\xfe" + (len(comment) + 2).to_bytes(2, "big") + comment + jpeg[2:]
    file = File()
    photo = file.picture("/Width 8/Height 8/ColorSpace/DeviceRGB/BitsPerComponent 8", b"-")
    doc = file.pages(SQUARE(20, 20, "P").encode(), resources=f"/XObject<</P {photo}>>")
    [(xref, *_about)] = doc[0].get_images()
    doc.update_stream(xref, jpeg)   # it packs the photograph once more
    doc.xref_set_key(xref, "Filter", "[/FlateDecode/DCTDecode]")
    doc, found = sanitized(doc, tmp_path)
    assert found == [("properties", 0, "The details of a picture")]
    assert comment not in doc.extract_image(doc[0].get_images()[0][0])["image"]


# ---- the form --------------------------------------------------------------------------------------


def test_fields_in_a_black_box(tmp_path):
    """Two of them have one name, and their black letters are lost in the box. An empty field in the box can still be
    filled in, so it stays. So does one beside the box, which has a default answer, and which the form lists twice."""
    doc = File().pages(b"")
    under, again, empty, shows = (
        item(doc, "Widget", f"{x} 20 {x + 40} 40", f"/FT/Tx/T({name})/V({says})", SAYS(says).encode() if says else b"")
        for x, name, says in ((20, "one", "under"), (70, "one", "under"), (120, "empty", ""), (200, "shows", "shows")))
    doc.xref_set_key(number_of(shows), "DV", "(first)")
    box = item(doc, "Square", "10 10 170 50", "/BS<</W 0>>/IC[0]", b"0 g 0 0 40 20 re f")
    on_page(doc, 1, under, again, empty, shows, box)
    doc, found = sanitized(with_a_form(doc, under, again, empty, shows, shows), tmp_path)
    assert found == [("covered", 0, "one"), ("form_data", 0, "shows")]
    assert [field.field_name for field in doc[0].widgets()] == ["empty", "shows"]
    assert b"(under)" not in everything(doc)


def test_answers_in_white_letters(tmp_path):
    """The answer of "one" is in white letters on white paper, in both of its boxes. The group around the field holds
    it, with a formatted copy, and the field has another picture for a click. "two" has the same picture on a black
    shape, where it shows. "three" is a password."""
    doc = File().pages(b"0 g 200 20 40 20 re f")
    box, words = f"<</BBox[0 0 40 20]/Resources<<{FONT}>>>>", SAYS("Dana")
    white, clicked = (add(doc, box, shows.encode()) for shows in (f"1 g {words} 1 0 0 RG 0 0 40 20 re S", words))
    looks = f"/F 4/AP<</N {white}/D {clicked}>>"
    left, right = (add(doc, f"<</Type/Annot/Subtype/Widget/Rect[{x} 20 {x + 40} 40]{looks}>>")
                   for x in (20, 80))
    one = add(doc, f"<</T(one)/Kids[{left} {right}]>>")
    group = add(doc, f"<</FT/Tx/T(who)/V(Dana)/RV(<p>Dana</p>)/Kids[{one}]>>")
    for inner, outer in ((left, one), (right, one), (one, group)):
        doc.xref_set_key(number_of(inner), "Parent", outer)
    two, three = (
        add(doc, f"<</Type/Annot/Subtype/Widget/Rect[{box}]/FT/Tx/T({name})/V({says}){more}{looks}>>")
        for box, name, says, more in (("200 20 240 40", "two", "Dana", ""),
                                      ("80 60 120 80", "three", "secret", "/Ff 8192")))
    on_page(doc, 1, left, right, two, three)
    doc, found = sanitized(with_a_form(doc, group, two, three), tmp_path)
    assert found == [("hidden_text", 0, "Dana"), ("form_data", 0, "three")]
    assert [(field.field_name, field.field_value) for field in doc[0].widgets()] == [
        ("who.one", ""), ("who.one", ""), ("two", "Dana"), ("three", "secret")]
    assert b"<p>" not in everything(doc)
    drawn = [doc.xref_stream(int(doc.xref_get_key(field.xref, "AP/N")[1].split()[0])) for field in doc[0].widgets()]
    assert [b"Tj" in one for one in drawn] == [False, False, True, True] and b" S" in drawn[0]
    assert doc.xref_get_key(next(doc[0].widgets()).xref, "AP/D")[0] == "null"


# ---- where it is -----------------------------------------------------------------------------------


@pytest.mark.parametrize("turned", [0, 90])
def test_where_each_thing_is(turned, tmp_path):
    """On the unturned page, from the corner of its crop. The app draws an outline there (SANITIZE-24)."""
    def picture(grey):
        pixmap = fitz.Pixmap(fitz.csGRAY, (0, 0, 8, 8), 0)
        pixmap.clear_with(grey)
        pixmap.set_pixel(1, 1, (200,))
        return pixmap

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((100, 200), "White", color=(1, 1, 1))
    page.draw_line((100, 250), (200, 250), color=(1, 0, 0))
    page.insert_image((100, 300, 140, 340), pixmap=picture(0))
    page.insert_image((180, 300, 220, 340), pixmap=picture(50))
    page.draw_rect((90, 240, 200, 350), fill=(0, 0, 1), color=None)
    page.insert_image((300, 300, 340, 340), pixmap=picture(100), oc=doc.add_ocg("Old", on=False))
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(100, 400, 200, 420), "uri": "https://example.com/"})
    box = fitz.Widget()
    box.field_name, box.field_type, box.rect = "hidden", fitz.PDF_WIDGET_TYPE_TEXT, fitz.Rect(100, 450, 200, 470)
    page.add_widget(box)
    doc.xref_set_key(next(page.widgets()).xref, "F", "2")
    page.add_text_annot((300, 100), "A note").set_info(title="")
    page.add_highlight_annot((100, 500, 200, 520)).set_info(title="Dana", content="On a highlight")
    page.set_cropbox(fitz.Rect(50, 40, 500, 700))
    page.set_rotation(turned)
    doc.save(tmp_path / "places.pdf")
    copy = SanitizedCopy(VirtualDocument.from_path(str(tmp_path / "places.pdf")))
    found = {(thing.kind, thing.text): thing.outlines for thing in copy.found if thing.page == 0}
    copy.close()
    where = {
        ("hidden_text", "White"): (100, 188.2, 128.1, 203.3),   # as high as the font's letters can be
        ("covered", "Drawn shapes"): (99.5, 249.5, 200.5, 250.5),
        ("covered", "A picture"): (100, 300, 140, 340),
        ("covered", "A part of a picture"): (180, 300, 220, 340),
        ("hidden_layers", "A picture"): (300, 300, 340, 340),
        ("web_links", "https://example.com/"): (100, 400, 200, 420),
        ("hidden_fields", "hidden"): (100, 450, 200, 470),
        ("comments", "A note"): (300, 84, 316, 100) if turned else (300, 100, 316, 116),   # its icon stays upright
        ("comments", "Dana: On a highlight"): (100, 500, 200, 520)}
    assert found.keys() == where.keys()
    for thing, area in where.items():
        [outline] = found[thing]
        x, y = zip(*outline, strict=True)
        assert (min(x), min(y), max(x), max(y)) == pytest.approx(
            (area[0] - 50, area[1] - 40, area[2] - 50, area[3] - 40), abs=0.6), thing


def test_the_lock_is_that_of_the_document_as_it_was(tmp_path):
    """The reader can change the password while KlarPDF writes the file."""
    with fitz.open() as doc:
        doc.new_page()
        doc.save(tmp_path / "open.pdf")
    vdoc = VirtualDocument.from_path(str(tmp_path / "open.pdf"))
    vdoc.set_opening_password("before")
    copy = SanitizedCopy(vdoc)
    vdoc.set_opening_password("after")
    copy.write(str(tmp_path / "new.pdf"), KINDS)
    copy.close()
    with fitz.open(tmp_path / "new.pdf") as doc:
        assert doc.needs_pass and doc.authenticate("before")


def test_no_page_is_read_twice(tmp_path, monkeypatch):
    """As long as nothing changes, also when the reader chose Cancel halfway. Then the look goes on where it stopped.
    Of a page that was read, only what was found is kept. The rest takes many times as much memory."""
    reads, parts, whole = [], [], unseen._Look
    monkeypatch.setattr(unseen, "_Look", lambda of, stayed: reads.append(of.page.number) or whole(of, stayed))

    def written(word):
        doc = fitz.open()
        for number in range(4):
            page = doc.new_page()
            page.insert_text((100, 200), "An old price")
            page.draw_rect((90, 180, 200, 210), fill=(1, 1, 1), color=None)
            page.insert_text((100, 200), "A new price")
            page.insert_text((100, 300), f"{word} {number}", color=(1, 1, 1))
        doc.save(tmp_path / "words.pdf")
        return str(tmp_path / "words.pdf")

    def step(part):
        if part not in parts:   # another page begins
            parts.append(part)
            assert not [one for one in gc.get_objects() if isinstance(one, (whole, PageLetters)) or isinstance(
                one, Drawings) and (one._made or one._less or vars(one).keys() & {"_log", "_painted"})]

    def cancel(part):
        if part >= 0.5:
            raise InterruptedError

    def look(step):
        reads.clear()
        copy = SanitizedCopy(vdoc, step)
        copy.close()
        return reads, [thing.text for thing in copy.found if thing.kind == "hidden_text"]

    vdoc = VirtualDocument.from_path(written("White"))
    with pytest.raises(InterruptedError):
        look(cancel)
    assert reads == [0, 1]
    white = ["White 0", "White 1", "White 2", "White 3"]
    assert look(step) == ([2, 3], white)
    assert look(step) == ([], white)
    vdoc.reload_from_file(written("Paper"))
    parts.clear()
    assert look(step) == ([0, 1, 2, 3], [word.replace("White", "Paper") for word in white])
    vdoc.close()
    assert vdoc.last_look is None   # something else can keep the document in memory
