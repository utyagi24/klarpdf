"""Applying all the marks of a document, with the comments and form fields under them (M215.4,
``klarpdf/model/apply_marks.py`` and ``klarpdf/model/flatten.py``).

``test_the_approved_cases`` has the cases of ``functional_tests/cases/REDACT.md`` that notice a mistake no built page
here does. When M216 and M217 build the cases, they check this from the outside, and that test goes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

import pymupdf as fitz
import pytest

from klarpdf.model.apply_marks import Applied, apply_marks
from klarpdf.model.page_letters import box_outline
from klarpdf.model.redact_page import Area
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import File, everything, letters, noted, same, saved_after, unspaced

PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


def applied(doc, marks):
    """``doc`` as it is saved after ``marks``, boxes or outlines by the number of the page, and what KlarPDF says."""
    areas = {number - 1: [Area(place if isinstance(place[0], tuple) else box_outline(place)) for place in places]
             for number, places in marks.items()}
    _open = [*doc]   # MuPDF keeps an open page in memory, with the comments that were on it
    return saved_after(doc, apply_marks, areas)


# ---- the approved cases ----------------------------------------------------------------------------


class Case(NamedTuple):
    name: str
    pdf: str
    words: tuple[str, ...] = ()
    regions: tuple[tuple[int, tuple[float, float, float, float]], ...] = ()
    #: What KlarPDF says, besides the number of shapes that are left whole.
    said: dict[str, Any] = {}
    left_whole: int = 0
    #: What a page says afterwards, and what the file does not say any more.
    says: tuple[tuple[int, str], ...] = ()
    gone: tuple[str, ...] = ()


CASES = [
    Case("REDACT-18", "page-content.pdf", ("WORD",), ((4, (369.6, 163, 425, 189)), (4, (377.2, 200, 425, 218))),
         left_whole=1, says=((1, "VISIBLE"), (1, "WHITE"), (1, "TINY"), (2, "PHOTO"), (4, "SCAN")),
         gone=("ZERO", "NARROW", "VISIBLEWORD")),
    Case("REDACT-23", "whole-file.pdf", ("PAGEWORD",), ((1, (360, 130, 391, 151)), (2, (320, 162, 350, 190))),
         says=((1, "click "),), gone=("PAGEWORD", "LINKWORD", "VIDEOWORD")),
    Case("REDACT-24, the matches", "annotations.pdf", ("WORD",), said={
        "flattened": (("FreeText", "TYPEDWORD", (0,)), ("FreeText", "STALEWORD", (0,)), ("Stamp", "Approved", (0,)),
                      ("Square", "", (0,))),
        "removed": (("Highlight", "Check the REMARKWORD here.", (0,)), ("Underline", "ECHOWORD", (0,))),
        "marks_in_file": 2}, says=((1, "TYPED"), (1, "SHOWN"), (1, "STAMP"), (1, "COVERED")),
         gone=("REMARKWORD", "ECHOWORD", "STALEWORD", "OUTLINED", "FILLED", "TYPEDWORD")),
    Case("REDACT-25, the claim form", "settlement.pdf", (), ((3, (228, 210, 452, 234)),),
         {"flattened": (("Widget", "witness", (2,)),), "answers_kept": True}),
    Case("REDACT-26", "lease.pdf", ("Once", "Northgate", "3 May", "Doctor", "John"), ((1, (470, 385, 505, 445)),),
         {"descriptions": ("Seal of the ALTWORD Trust",)}, 2,
         ((1, " a year the tenant pays"), (1, "The quay is let to  for ten years."), (1, "Seen by , harbour master.")),
         ("Northgate", "3 May", "Doctor", "John Smith", "ALTWORD")),
    Case("REDACT-30", "released.pdf", ("Holm",), said={"marks_in_file": 9}, says=(
        (1, "(b)(6)Exemption 6Ask Mr HolmExemption 5, the advice of a lawyerExemption 4WITHHELD"),
        (1, "WITHHELDRemoved by the Records Office"), (2, "Exemption 4\u975e\u516c\u958b")),
         gone=("Varn", "lives", "Quay", "0142", "lawyer says", "417", "crane was", "48,200", "Brandt", "lighthouse")),
]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_the_approved_cases(case):
    vdoc = VirtualDocument.from_path(str(PDFS / case.pdf))
    marks = {n + 1: [outline for word in case.words for mark in RedactionSearch(vdoc, word).on_page(n).marks
                     for outline in mark.outlines] for n in range(len(vdoc.ordered))}
    for number, box in case.regions:
        marks[number].append(box)
    doc, said = applied(fitz.open(PDFS / case.pdf), marks)
    assert len(said.left_whole) == case.left_whole
    assert said._replace(left_whole=()) == Applied(**case.said)
    text = {n + 1: letters(doc[n]) for n in range(len(doc))}
    for number, words in case.says:
        assert words in text[number]
    whole_file = everything(doc)
    for words in case.gone:
        assert words.encode() not in whole_file and not any(words in one for one in text.values()), words


# ---- built pages -----------------------------------------------------------------------------------


def add(doc, about, stream=None):
    """A new object in ``doc``."""
    xref = doc.get_new_xref()
    doc.update_object(xref, about)
    if stream is not None:
        doc.update_stream(xref, stream)
    return f"{xref} 0 R"


def item(doc, kind, box, more="", shows=None, picture="/BBox[0 0 40 20]"):
    """An item on a page. ``shows`` are the instructions that draw it."""
    look = f"/AP<</N {add(doc, f'<<{picture}/Resources<<{FONT}>>>>', shows)}>>" if shows is not None else ""
    return add(doc, f"<</Type/Annot/Subtype/{kind}/Rect[{box}]/F 4{look}{more}>>")


def on_page(doc, number, *items):
    doc.xref_set_key(doc[number - 1].xref, "Annots", f"[{' '.join(items)}]")


def number_of(item):
    return int(item.split()[0])


FONT = "/Font<</C<</Type/Font/Subtype/Type1/BaseFont/Courier>>>>"
SAYS = "BT /C 10 Tf 2 5 Td ({}) Tj ET".format


def test_an_item_looks_as_it_did():
    """What the page draws for an item is what a viewer drew for it. The page is turned, its corner is elsewhere, and it
    leaves its settings changed. It shares its list of names with page 2, which has a drawing by the name that KlarPDF
    would give first. The items: a stamp whose picture is turned and has another size, a text box with no picture, a
    tick box with a picture for each state, and a field that cuts off its first letters. That field is on page 2 too,
    beside a stamp with the same picture, which stays."""
    file = File()
    drawing = file.drawing(b"1 0 0 rg 300 150 50 20 re f")
    doc = file.pages(b"0 0 1 rg 250 20 50 20 re f .5 0 0 .5 9 9 cm /Flat1 Do", b"/Flat1 Do",
                     resources=f"/XObject<</Flat1 {drawing}>>")
    yes, no = (add(doc, "<</BBox[0 0 9 9]>>", drawn) for drawn in (b"1 1 7 7 re f", b""))
    fields = [item(doc, "Widget", "30 60 50 80", f"/FT/Btn/T(tick)/AS/Yes/AP<</N<</Yes {yes}/Off {no}>>>>"),
              add(doc, "<<>>")]
    shown = add(doc, f"<</BBox[0 0 60 20]{noted(doc)}/Resources<<{FONT}>>>>",
                b"17 0 60 20 re W n " + SAYS("OUTside").encode())
    long, copy, stamp = (add(doc, f"<</Type/Annot/Subtype/{kind}/Rect[{box}]/F 4/Parent {fields[1]}/AP<</N {shown}>>>>")
                         for kind, box in (("Widget", "100 60 160 80"), ("Widget", "20 60 80 80"),
                                           ("Stamp", "100 60 160 80")))
    doc.update_object(number_of(fields[1]), f"<</FT/Tx/T(long)/Kids[{long} {copy}]>>")
    on_page(doc, 2, copy, stamp)
    on_page(doc, 1, item(doc, "Stamp", "30 100 70 180", "", SAYS("PAID").encode(),
                         "/BBox[0 0 40 20]/Matrix[0 1 -1 0 0 0]"),
            item(doc, "FreeText", "100 120 180 150", "/DA(0 g /Helv 9 Tf)/Contents(typed)"), fields[0], long)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{' '.join(fields)}]>>")
    doc[0].set_mediabox(fitz.Rect(20, 10, 420, 210))
    doc[0].set_rotation(90)
    before = [page.get_pixmap() for page in fitz.open("pdf", doc.tobytes())]
    marks = [(8, 28, 12, 32), (158, 88, 161, 91), (8, 148, 11, 151), (138, 128, 141, 131)]   # at a corner of each
    turned = [(fitz.Rect(mark) * doc[0].rotation_matrix).irect for mark in marks]
    doc, said = applied(doc, {1: marks})
    assert [one.text for one in said.flattened] == ["", "typed", "tick", "long"] and not said.removed
    assert unspaced(letters(doc[0])) == "PAIDtypedTside"
    assert [*doc[0].annots()] == [*doc[0].widgets()] == [] and len(doc[1].get_xobjects()) == 2
    for was, page in zip(before, doc, strict=True):
        now = page.get_pixmap()
        for box in turned if page.number == 0 else ():
            was.set_rect(box, (0, 0, 0))
            now.set_rect(box, (0, 0, 0))
        assert same(was.samples, now.samples), page.number + 1


def test_a_field_goes_with_all_its_copies():
    """Field ``a`` has two fields in it. One is on both pages, and a mark lies on page 2 only. A second copy of it on
    page 2 is hidden. ``b`` has no mark. ``c`` is hidden, so nothing is drawn for it. When both the fields in ``a`` go,
    so does ``a``."""
    def form():
        doc = File().pages(b"", b"")
        first = item(doc, "Widget", "20 20 60 40", "/FT/Tx/T(one)/V(ONE)", SAYS("one").encode())
        kids = [item(doc, "Widget", box, flags, SAYS("two").encode())
                for box, flags in (("80 20 120 40", ""), ("20 20 60 40", ""), ("80 20 120 40", "/F 2"))]
        second = add(doc, f"<</FT/Tx/T(two)/V(TWO)/Kids[{' '.join(kids)}]>>")
        a = add(doc, f"<</T(a)/Kids[{first} {second}]>>")
        b, c = (item(doc, "Widget", box, f"/FT/Tx/T({name}){flags}", SAYS(name).encode())
                for name, box, flags in (("b", "140 20 180 40", ""), ("c", "200 20 240 40", "/F 2")))
        for kid, parent in ((first, a), (second, a), *((kid, second) for kid in kids)):
            doc.xref_set_key(number_of(kid), "Parent", parent)
        on_page(doc, 1, first, kids[0], b, c)
        on_page(doc, 2, *kids[1:])
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{a} {b} {c}]/CO[{second} {b}]>>")
        return doc

    doc, said = applied(form(), {1: [(18, 175, 22, 182), (198, 175, 202, 182)], 2: [(18, 175, 22, 182)]})
    assert (said.flattened, said.removed) == ((("Widget", "a.one", (0,)), ("Widget", "a.two", (0, 1))),
                                              (("Widget", "c", (0,)),))
    assert [unspaced(letters(page)) for page in doc] == ["onetwo", "two"]
    assert [field.field_name for page in doc for field in page.widgets()] == ["b"]
    b = f"{next(doc[0].widgets()).xref} 0 R"
    assert [doc.xref_get_key(doc.pdf_catalog(), f"AcroForm/{key}")[1] for key in ("Fields", "CO")] == [f"[{b}]"] * 2
    assert not {b"(ONE)", b"(TWO)", b"(a)", b"(c)"} & {word for word in (b"(ONE)", b"(TWO)", b"(a)", b"(c)")
                                                       if word in everything(doc)}
    doc, _said = applied(form(), {1: [(18, 175, 22, 182)]})
    assert [field.field_name for page in doc for field in page.widgets()] == ["a.two", "b", "c", "a.two", "a.two"]


def test_what_goes_with_an_item():
    """A note goes with the replies to it, those to them, and the windows they open in. A mark that is only grouped with
    it stays, and so does a highlight when the mark lies between its two lines. So does a highlight on page 2 that is
    also on page 1, as it is after an editor duplicated the page. A file attached to the page goes as a whole, and so
    does a video, with the words on its picture."""
    doc = File().pages(b"", b"")
    note, reply, again, window, grouped, other = (add(doc, "<<>>") for _n in range(6))

    def fill(which, kind, box, more):
        doc.update_object(number_of(which), f"<</Type/Annot/Subtype/{kind}/Rect[{box}]/F 4{more}>>")

    shown = add(doc, f"<</BBox[0 0 40 20]/Resources<<{FONT}>>>>", SAYS("shown").encode())
    fill(note, "Text", "20 20 40 40", f"/Contents(NOTE)/Popup {window}")
    fill(reply, "Text", "300 20 320 40", f"/Contents(REPLY)/IRT {note}")
    fill(again, "FreeText", "340 20 380 40", f"/Contents(AGAIN)/IRT {reply}/RT/R/AP<</N {shown}>>")
    fill(window, "Popup", "200 100 300 150", f"/Parent {note}/Contents(WINDOW)")
    fill(grouped, "Ink", "60 20 90 40", f"/Contents(GROUPED)/IRT {note}/RT/Group/InkList[[60 20 90 40]]")
    fill(other, "Text", "100 20 120 40", "/Contents(OTHER)")
    lines = item(doc, "Highlight", "20 100 90 160", "/Contents(LINES)/QuadPoints[20 160 90 160 20 150 90 150 20 110 90 "
                                                    "110 20 100 90 100]")
    both = item(doc, "Highlight", "200 20 240 30", "/Contents(BOTH)/QuadPoints[200 30 240 30 200 20 240 20]")
    data = add(doc, "<</Type/EmbeddedFile>>", b"ATTACHED")
    paper = item(doc, "FileAttachment", "130 20 150 40", f"/Contents(PAPER)/FS<</Type/Filespec/F(a)/EF<</F {data}>>>>")
    video = item(doc, "Screen", "160 20 200 40", "/T(VIDEO)", SAYS("video").encode())
    on_page(doc, 1, note, reply, again, window, grouped, other, lines, both, paper, video)
    on_page(doc, 2, both)
    doc, said = applied(doc, {1: [(25, 165, 30, 170), (30, 60, 60, 80), (210, 172, 220, 178), (135, 165, 140, 170),
                                  (195, 165, 199, 167)]})
    assert [(one.kind, one.text) for one in said.removed] == [
        ("Text", "NOTE"), ("Highlight", "BOTH"), ("FileAttachment", "PAPER"), ("Text", "REPLY"), ("FreeText", "AGAIN")]
    left = everything(doc)
    assert {word for word in (b"NOTE", b"REPLY", b"AGAIN", b"WINDOW", b"GROUPED", b"OTHER", b"LINES", b"BOTH", b"PAPER",
                              b"ATTACHED", b"VIDEO") if word in left} == {b"GROUPED", b"OTHER", b"LINES", b"BOTH"}
    assert [[annot.info["content"] for annot in page.annots()] for page in doc] == [["GROUPED", "OTHER", "LINES"],
                                                                                    ["BOTH"]]


def test_a_tag_stands_for_what_is_drawn():
    """A field on both pages, with a tag for each copy, a note with a tag, and a stamp and a note with none. Marks lie
    on the first copy, the stamp and the notes. The tag of the first copy loses its words, and does not name a page.
    Page 1 has tags of its own. Page 2 has none, and the tag of the copy there is for a piece of page 1 too."""
    pieces = [f"/P <</MCID {n}>> BDC {SAYS(word)} EMC ".encode() for n, word in enumerate(("page", "about"))]
    doc = File().pages(b"".join(pieces), b"")
    pages = [f"{page.xref} 0 R" for page in doc]
    copies = [item(doc, "Widget", "120 20 160 40", f"/FT/Tx/T(name)/StructParent {n}", SAYS("name").encode())
              for n in (0, 2)]
    note = item(doc, "Text", "20 100 40 120", "/Contents(NOTE)/StructParent 5")
    no_number = "<</Type/Annot/Subtype/Text/Rect[20 100 40 120]/F 4/Contents(NOTE)>>"
    on_page(doc, 1, copies[0], note, item(doc, "Stamp", "20 150 60 170", "", SAYS("stamp").encode()), no_number)
    on_page(doc, 2, copies[1])
    root = add(doc, "<<>>")
    kids = [add(doc, f"<</Type/StructElem/P {root}{rest}>>") for rest in (
        f"/S/P/Pg {pages[0]}/K 0", f"/S/Form/ActualText(FIRST)/K<</Type/OBJR/Pg {pages[0]}/Obj {copies[0]}>>",
        f"/S/Part/Pg {pages[0]}/ActualText(SECOND)/K[1 <</Type/OBJR/Pg {pages[1]}/Obj {copies[1]}>>]",
        f"/S/Annot/Pg {pages[0]}/Alt(ABOUT)/K<</Type/OBJR/Obj {note}>>")]
    lists = [add(doc, "<</Limits[{} {}]/Nums[{}]>>".format(*one)) for one in (
        (0, 1, f"0 {kids[1]} 1[{kids[0]} {kids[2]}]"), (2, 5, f"2 {kids[2]} 5 {kids[3]}"))]
    doc.update_object(number_of(root), f"<</Type/StructTreeRoot/K[{' '.join(kids)}]/ParentTree<</Kids"
                                       f"[{' '.join(lists)}]>>>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", root)
    doc.xref_set_key(doc[0].xref, "StructParents", "1")
    doc, _said = applied(doc, {1: [(122, 170, 126, 180), (25, 85, 30, 90), (22, 32, 26, 36)]})
    left = everything(doc)
    assert b"SECOND" in left and not any(word in left for word in (b"FIRST", b"NOTE", b"ABOUT"))
    objects = {n: doc.xref_object(n, compressed=True) for n in range(1, doc.xref_length())}
    tags = {doc.xref_get_key(n, "S")[1]: n for n, about in objects.items() if "/StructElem" in about}
    assert set(tags) == {"/P", "/Form", "/Part"}
    assert [doc.xref_get_key(tags["/Form"], key)[1] for key in ("Pg", "K")] == [f"{doc[0].xref} 0 R", "2"]
    assert doc.xref_get_key(tags["/Part"], "K")[1] == f"[1<</Type/MCR/Pg {doc[1].xref} 0 R/MCID 0>>]"
    assert all(b"/Span<</MCID %d>>" % n in page.read_contents().replace(b"/Span <<", b"/Span<<")
               for n, page in ((2, doc[0]), (0, doc[1])))
    assert doc[0].read_contents().count(b"BDC") == 3
    assert doc.xref_get_key(doc[1].xref, "StructParents")[1] == "6"
    parents = [about for about in objects.values() if "/Nums" in about]
    assert parents == ["<</Limits[0 1]/Nums[0 {/Form} 0 R 1[{/P} 0 R {/Part} 0 R {/Form} 0 R]]>>".format(**tags),
                       "<</Limits[2 6]/Nums[2 {/Part} 0 R 6[{/Part} 0 R]]>>".format(**tags)]


def test_what_is_said_of_pictures():
    """Page 2 has four pictures with a letter on each. Marks cut the first, the third and the last, and a border. The
    first and the second are the same stored picture. Page 1 has it too, in a drawing, and page 3 in a stamp. The last
    was cut in an earlier redaction. The mark on the border also touches a video, which has a frame. It goes, so it is
    not left whole."""
    file = File()
    boat, seal = (f"/XObject<</P {file.picture(samples=bytes(range(n, n + 64)))}>>" for n in (0, 100))
    drawing, other = (file.drawing(b"q 40 0 0 40 0 0 cm /P Do Q", names) for names in (boat, seal))
    places = [f"/Figure <</MCID {n}>> BDC q 1 0 0 1 {20 + 80 * n} 40 cm /{'BBSS'[n]} Do "
              "BT /C 10 Tf 12 22 Td (x) Tj ET Q EMC " for n in range(4)]
    doc = file.pages(b"/B Do", "".join(places).encode() + b"9 w 20 120 60 60 re S", b"", b"/S Do",
                     resources=f"/XObject<</B {drawing}/S {other}>>")
    doc.xref_set_key(doc[3].xref, "Contents", "null")
    stamp = add(doc, f"<</Type/XObject/Subtype/Form/BBox[0 0 40 40]/Resources<<{boat}>>>>", b"40 0 0 40 0 0 cm /P Do")
    on_page(doc, 3, add(doc, f"<</Type/Annot/Subtype/Stamp/Rect[20 20 60 60]/F 4/AP<</N {stamp}>>>>"))
    on_page(doc, 2, item(doc, "Screen", "25 60 35 70", "", b"2 w 1 1 8 8 re S", "/BBox[0 0 10 10]"))
    root = add(doc, "<<>>")
    about = ("A boat", "The same boat", "A seal", "Picture, partly redacted")
    kids = [add(doc, f"<</Type/StructElem/S/Figure/P {root}/Pg {doc[1].xref} 0 R/K {n}/Alt({words})>>")
            for n, words in enumerate(about)]
    tags = " ".join(kids)
    doc.update_object(number_of(root), f"<</Type/StructTreeRoot/K[{tags}]/ParentTree<</Nums[0[{tags}]]>>>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", root)
    doc.xref_set_key(doc[1].xref, "StructParents", "0")
    doc, said = applied(doc, {2: [(30, 130, 40, 140), (190, 130, 200, 140), (270, 130, 280, 140), (10, 40, 30, 50)]})
    assert said._replace(left_whole=()) == Applied(descriptions=("A boat", "A seal"), pictures=(((1,), (0, 2)),))
    assert [page for page, _box in said.left_whole] == [1]
    assert [doc.xref_get_key(n, "Alt")[1] for n in range(1, doc.xref_length()) if "/Alt" in doc.xref_object(n)] == [
        "Picture, partly redacted", "The same boat", *["Picture, partly redacted"] * 2]


def test_the_marks_a_file_holds():
    """They are applied with their own colours, on each of their lines, and with no mark of ours."""
    doc = File().pages(SAYS("one two").encode() + b" " + SAYS("next").replace("2 5 Td", "2 50 Td").encode(), b"")
    lines = "/QuadPoints[0 15 20 15 0 0 20 0 0 60 30 60 0 45 30 45]"
    on_page(doc, 1, item(doc, "Redact", "0 0 200 100", f"/IC[0 1 1 .5]{lines}"),
            item(doc, "Redact", "100 100 120 120", "/IC[.2]"), item(doc, "Redact", "150 100 170 120"))
    on_page(doc, 2, item(doc, "Redact", "100 100 120 120", "/IC[0 0 1]"))
    doc, said = applied(doc, {})
    assert said == Applied(marks_in_file=4) and unspaced(letters(doc[0])) == "two"
    colours = [doc[page].get_pixmap().pixel(x, y) for page, x, y in ((0, 10, 190), (0, 25, 145), (0, 110, 90),
                                                                     (0, 160, 90), (1, 110, 90))]
    assert colours[0] == colours[1] and 160 > colours[0][0] > 100 > 40 > colours[0][1]   # dark red, of four inks
    assert {round(one, -1) for one in colours[2]} == {50} and colours[3:] == [(0, 0, 0), (0, 0, 255)]
    assert not any([*page.annots()] for page in doc)


def test_a_signature_goes_only_with_a_mark():
    """The file has a signature with no name, on page 2, and extensions for Adobe Reader. Its field is in another field.
    A second field for a signature is empty, and stays."""
    doc = File().pages(b"", b"")
    signed = item(doc, "Widget", "20 20 60 40", "/FT/Sig/T(signed)/V<</Type/Sig/Contents<5345414C>>>",
                  SAYS("sign").encode())
    empty = item(doc, "Widget", "80 20 120 40", "/FT/Sig/T(empty)")
    on_page(doc, 2, signed, empty)
    root = doc.pdf_catalog()
    page = add(doc, f"<</T(page)/Kids[{signed}]>>")
    doc.xref_set_key(number_of(signed), "Parent", page)
    doc.xref_set_key(root, "AcroForm", f"<</SigFlags 3/Fields[{page} {empty}]>>")
    doc.xref_set_key(root, "Perms", "<</UR3<</Type/Sig/Contents<5345414C>>>>>")
    doc.xref_set_key(root, "DSS", "<</Certs[(KEPT)]>>")
    same_file, said = applied(fitz.open("pdf", doc.tobytes()), {1: []})
    assert said == Applied() and same_file.get_sigflags() == 3 and b"(KEPT)" in everything(same_file)
    doc, said = applied(doc, {1: [(300, 20, 310, 30)]})
    assert said == Applied(signed_by=("",), reader_extensions=True)
    assert letters(doc[1]) == "sign" and [field.field_name for field in doc[1].widgets()] == ["empty"]
    left = everything(doc)
    assert not any(word in left for word in (b"SEAL", b"KEPT", b"SigFlags", b"/Type/Sig", b"/Type /Sig"))
