"""What Find and Redact marks, reports and leaves out (M214, ``klarpdf/model/reports.py``).

The first test holds the core to the approved cases in ``functional_tests/cases/REDACT.md``. No window and no tool
shows reports yet. When M216 and M217 build the cases, they check this from the outside, and this test goes. The others
are about places those cases do not reach.
"""

from __future__ import annotations

import struct
import threading
from pathlib import Path

import pymupdf as fitz
import pytest

from app import PdfApp
from functional_tests.redact_expected import ADVICE, CASES, MATCH_CASE, WHOLE_WORDS
from klarpdf.model.page_edits import Highlight, Redaction
from klarpdf.model.picture_details import picture_details
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.second_reader import SecondReader
from klarpdf.model.tag_tree import TagTree
from klarpdf.model.virtual_document import VirtualDocument
from viewer.edited_page import edited_page
from viewer.pdf_view import PdfView


@pytest.fixture(scope="module")
def qapp():
    return PdfApp.instance() or PdfApp([])


PDFS = Path(__file__).parent.parent / "functional_tests" / "pdfs"


def look(vdoc, words, *, page=None, **options):
    """All that a search of ``vdoc`` finds: its marks by page, its reports, and what it leaves out. ``page`` gives each
    page as a window has it."""
    search = RedactionSearch(vdoc, words, **options)
    pages = [search.on_page(n, page(n) if page else None) for n in range(len(vdoc.ordered))]
    finds = [*pages, search.in_file()]
    return [one.marks for one in pages], [r for one in finds for r in one.reports], [
        words for one in finds for words in one.left_out]


def told(reports):
    return [(r.kind, r.text) for r in reports]


@pytest.mark.parametrize("case", CASES)
def test_the_approved_cases(case):
    for expected in CASES[case]:
        vdoc = VirtualDocument.from_path(str(PDFS / expected.pdf))
        marks, reports, left_out = look(vdoc, expected.words, match_case=MATCH_CASE in expected.ticked,
                                        whole_words=WHOLE_WORDS in expected.ticked)
        if len(expected.marks) == 1:   # all of them, wherever they are
            assert sum(map(len, marks)) == expected.marks[0], expected
        else:
            assert [len(one) for one in marks] == [*expected.marks, *[0] * (len(marks) - len(expected.marks))], expected
        assert expected.labels in (None, tuple(m.found.label for one in marks for m in one if m.found.label)), expected
        if isinstance(expected.reports, int):
            assert len(reports) == expected.reports, expected
        else:
            assert [(r.kind, r.page, bool(r.boxes)) for r in reports] == [
                (r.kind, None if r.page is None else r.page - 1, r.placed) for r in expected.reports], expected
            assert [r.text for r, one in zip(reports, expected.reports, strict=True) if one.text not in r.text] == []
        assert {r.kind: r.advice for r in reports}.items() <= ADVICE.items(), expected
        names = list(dict.fromkeys(word for words in left_out for word in words))
        assert (len(left_out), tuple(names[:10])) == (expected.left_out, expected.names), expected


def test_changes_not_saved_yet_count(qapp):
    """A window gives each page as a copy of the file, with the reader's changes on it. The reports go by those, and the
    file's own tags are still reported once."""
    vdoc = VirtualDocument.from_path(str(PDFS / "settlement.pdf"))
    before = told(look(vdoc, "Harkness")[1])
    vdoc.set_field_value("reference", "for Harkness")
    vdoc.add_annotation(1, Highlight(((60, 60, 120, 80),), note="Harkness again"))
    vdoc.add_annotation(3, Redaction(((72, 110, 332, 280),)))
    vdoc.set_metadata_override({"title": "The Harkness file"})
    vdoc.set_crop([3], (0, 0, 612, 420))   # the signature is below it
    view = PdfView(vdoc)
    marks, reports, _left_out = look(vdoc, "Harkness", page=lambda n: edited_page(view, n))
    now = told(reports)
    assert [one for one in now if one not in before] == [
        ("Comment", "Harkness again"), ("Outside the page", "Imogen Harkness"),
        ("Document properties", "The Harkness file")]
    assert [one for one in before if one not in now] == [
        ("Document properties", "Settlement agreement: Harkness"),
        ("Document properties", "settlement, harkness, confidential"),
        ("Document properties", "Send to Harkness on Friday")]   # a save writes these anew, without it
    assert now.count(("Deleted content", "Witness: Tobias Harkness")) == 1
    assert len(marks[2]) == 2 and [m.found.label for m in marks[3]] == [None]


def page_of(drawing, *, tags=(), extra=None):
    """A document of one page, which draws ``drawing``. ``tags`` are the entries of its tree. In them, PAGE is the
    page's number, and SHARED that of ``extra``, a drawing the page uses."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((400, 700), "The rest.")
    shared, root, whole, content = (doc.get_new_xref() for _ in range(4))
    doc.update_object(shared, "<< /Type /XObject /Subtype /Form /BBox [0 0 600 800] >>")
    doc.update_stream(shared, (extra or "").encode())
    font = page.get_fonts()[0][4]
    fonts = doc.xref_get_key(page.xref, "Resources")[1].split()[0]
    doc.xref_set_key(int(fonts), "XObject", f"<< /Shared {shared} 0 R >>")
    doc.update_object(content, "<<>>")
    doc.update_stream(content, drawing.replace("FONT", f"/{font} 12 Tf").encode())
    doc.xref_set_key(page.xref, "Contents", f"[{page.get_contents()[0]} 0 R {content} 0 R]")
    numbers = [doc.get_new_xref() for _ in tags]
    for number, tag in zip(numbers, tags, strict=True):
        entries = tag
        for name, xref in (("PAGE", page.xref), ("SHARED", shared), ("WHOLE", whole)):
            entries = entries.replace(name, f"{xref} 0 R")
        doc.update_object(number, f"<< /Type /StructElem /P {whole} 0 R {entries} >>")
    kids = " ".join(f"{xref} 0 R" for xref in numbers)
    doc.update_object(whole, f"<< /Type /StructElem /S /Document /P {root} 0 R /K [{kids}] >>")
    doc.update_object(root, f"<< /Type /StructTreeRoot /K {whole} 0 R /ParentTree << /Nums [0 [{kids}]] >> >>")
    if tags:
        doc.xref_set_key(page.xref, "StructParents", "0")
        doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    return doc


def saved(doc, path):
    doc.save(path)
    return VirtualDocument.from_path(str(path))


def test_which_tags_point_at_nothing():
    """A tag is lost when nothing is drawn in its pieces, wherever they are, and it has no object either."""
    pieces = "\n".join([
        "/P << /MCID 0 >> BDC BT FONT 72 700 Td (Text) Tj ET EMC",
        "/P << /MCID 1 >> BDC BT FONT 72 680 Td [(In) -20 (pieces)] TJ ET EMC",
        "/P << /MCID 2 >> BDC q 0 0 40 20 re f Q EMC",
        "/P << /MCID 3 >> BDC /Span << /Lang (en) >> BDC q 0 0 40 20 re S Q EMC EMC",
        "/P << /MCID 4 >> BDC EMC",                             # what a redaction leaves
        "/P << /MCID 5 >> BDC BT FONT 72 660 Td () Tj [-20] TJ ET 0 0 40 20 re W n EMC",
        "/P << /MCID 6 >> BDC EMC q 0 0 40 20 re f Q",          # the shape is after the piece
        "/Shared Do"])
    alive = ["/Pg PAGE /K 0", "/Pg PAGE /K [1]", "/K << /Type /MCR /Pg PAGE /MCID 2 >>", "/Pg PAGE /K 3",
             "/Pg PAGE /K << /Type /MCR /Stm SHARED /MCID 0 >>", "/K << /Type /OBJR /Obj PAGE >>",
             "/Pg PAGE /K [4 << /Type /StructElem /S /Span /Pg PAGE /K 0 >>]"]
    lost = ["/Pg PAGE /K 4", "/Pg PAGE /K 5", "/Pg PAGE /K 6", "/Pg PAGE /K 7", "/K 0", "",
            "/Pg PAGE /K << /Type /MCR /Stm SHARED /MCID 1 >>", "/K << /Type /OBJR >>"]
    doc = page_of(pieces, extra="/P << /MCID 0 >> BDC 0 0 40 20 re f EMC /P << /MCID 1 >> BDC EMC",
                  tags=[f"/S /Span /ActualText ({'here' if k in alive else 'lost'}) {k}" for k in [*alive, *lost]])
    found = [(tag.texts[0], tag.lost) for tag in TagTree(doc).tags]
    assert found == [("here", False)] * len(alive) + [("lost", True)] * len(lost)


def test_a_tree_of_tags_that_leads_back_to_itself_is_read_once():
    doc = page_of("/P << /MCID 0 >> BDC EMC", tags=["/S /Span /ActualText (round) /K [WHOLE]"])
    assert [tag.texts for tag in TagTree(doc).tags] == [("round",)]


def test_tags_that_mupdf_does_not_follow(tmp_path):
    """The first tag gives its piece as a dictionary. The second has a wrong link to the tag around it, and its piece
    draws nothing. MuPDF names neither while it draws. The third describes an object, and is on no page."""
    vdoc = saved(page_of("/Figure << /MCID 0 >> BDC 100 100 50 50 re f EMC /Span << /MCID 1 >> BDC EMC", tags=[
        "/S /Figure /Alt (The harbour) /Pg PAGE /K << /Type /MCR /MCID 0 >>",
        "/S /Span /ActualText (harbour sign) /Pg PAGE /K 1 /P PAGE",
        "/S /Figure /Alt (A plan of the harbour) /K << /Type /OBJR /Obj PAGE >>"]), tmp_path / "a.pdf")
    assert [(r.kind, r.text, r.page) for r in look(vdoc, "harbour")[1]] == [
        ("Picture description", "The harbour", 0), ("Deleted content", "harbour sign", 0),
        ("Picture description", "A plan of the harbour", None)]


def exif(*entries, more=()):
    """Exif data with a table of ``entries``: the number of a field, its kind and its bytes. ``more`` are in a second
    table, which the first leads to."""
    head = b"MM\0*" + struct.pack(">I", 8)

    def table(at, rows):
        after = at + 2 + 12 * len(rows) + 4
        packed, data = b"", b""
        for number, kind, value in rows:
            where = value.ljust(4, b"\0") if len(value) <= 4 else struct.pack(">I", after + len(data))
            packed += struct.pack(">HHI", number, kind, len(value)) + where
            data += value if len(value) > 4 else b""
        return struct.pack(">H", len(rows)) + packed + bytes(4) + data

    rows = list(entries)
    if more:
        rows.append((0x8769, 4, bytes(4)))
        second = len(head) + len(table(8, rows))
        rows[-1] = (0x8769, 4, struct.pack(">I", second))
        return b"Exif\0\0" + head + table(8, rows) + table(second, more)
    return b"Exif\0\0" + head + table(8, rows)


PRESS = (b"8BIM\x04\x0c\0\0" + struct.pack(">I", 3) + b"abc\0"   # another block, padded to an even size
         + b"8BIM\x04\x04\0\0" + struct.pack(">I", 26) + b"\x1c\x02\0\0\x02\0\x04" + b"\x1c\x02\x50\0\x05Harry"
         + b"\x1c\x02\x78\0\x04quay")


@pytest.mark.parametrize(("kind", "piece", "texts"), [
    (0xFE, "Café".encode("latin-1"), ["Café"]),
    (0xE1, exif((0x010E, 2, b"The quay at noon\0"), (0x013B, 2, b"Bo\0"), 
                (0x9C9D, 1, "Åsa Holm\0".encode("utf-16-le"))), ["The quay at noon", "Bo", "Åsa Holm"]),
    (0xE1, exif((0x0112, 3, b"\0\1"), more=[(0x9286, 7, b"UNICODE\0" + "naïve".encode("utf-16-be")),
                                           (0xA430, 2, b"Owner of it\0")]), ["naïve", "Owner of it"]),
    (0xE1, exif((0x013B, 2, b"Cut short\0"))[:24], []),
    (0xED, b"Photoshop 3.0\0" + PRESS, ["Harry", "quay"]),
])
def test_the_words_in_a_photograph(kind, piece, texts):
    head = b"\xff\xd8" + b"\xff\xe0\0\x04ab" + bytes([0xFF, kind]) + struct.pack(">H", len(piece) + 2)
    assert picture_details(head + piece + b"\xff\xda") == (texts, [])


def test_places_the_test_pdfs_do_not_have(tmp_path):
    """The older form data in pieces, the older table of names, a formatted note, a note beside the page, a video's
    title, a picture in a layer that is off, and the details of a page, of a drawing placed on it and of a font. And
    form fields: one in two places, one in a layer that is off, one beside the page, one that shows an old answer cut
    short, a formatted answer, a row of a list that is cut short, and a tick box."""
    doc = page_of("/Figure << /MCID 0 /Alt (WORD in no layer) >> BDC 300 90 20 20 re f EMC "
                  "/OC /Off BDC /Figure << /MCID 1 /Alt (WORD in a layer) >> BDC 300 60 20 20 re f EMC EMC")
    page, catalog = doc[0], doc.pdf_catalog()

    def new(entries, stream=None):
        xref = doc.get_new_xref()
        doc.update_object(xref, entries)
        if stream is not None:
            doc.update_stream(xref, stream)
        return xref

    layer = doc.add_ocg("Off", on=False)
    down = iter(range(100, 700, 30))

    def field(name, value, *, kind=fitz.PDF_WIDGET_TYPE_TEXT, left=72, choices=None, **entries):
        made, top = fitz.Widget(), next(down)
        made.field_name, made.field_type, made.text_fontsize, made.choice_values = name, kind, 12, choices
        made.field_value, made.rect = value, fitz.Rect(left, top, left + 40, top + 15)
        page.add_widget(made)
        [*_others, xref] = [one.xref for one in page.widgets() if one.field_name == name]
        for key, entry in entries.items():
            doc.xref_set_key(xref, key, entry)
        return xref

    field("both", "far too long for this box, WORD")
    field("both", "far too long for this box, WORD")
    field("off", "offWORD", OC=f"{layer} 0 R")
    field("beside", "besideWORD", left=-90)
    field("old", "it was far too long, oldWORD", V="(new)")
    field("rich", "plain", RV='(<body xmlns="http://www.w3.org/1999/xhtml"><p>One.</p><p>rich<b>WORD</b></p></body>)')
    field("list", "no", kind=fitz.PDF_WIDGET_TYPE_LISTBOX, choices=["WORD, and all the rest of it, WORD", "no"])
    tick = field("tick", False, kind=fitz.PDF_WIDGET_TYPE_CHECKBOX)
    states = doc.xref_get_key(tick, "AP/N")[1]
    assert "/Yes" in states
    doc.xref_set_key(tick, "AP/N", states.replace("/Yes", "/tickWORD"))

    video = page.add_text_annot((300, 300), "")
    video.set_info(title="WORD, the video")
    doc.xref_set_key(video.xref, "Subtype", "/Screen")
    page.add_text_annot((-90, 300), "WORD beside the page")
    note = page.add_text_annot((300, 400), "")
    doc.xref_set_key(note.xref, "RC", '(<body xmlns="http://www.w3.org/1999/xhtml"><p>bold <b>WORD</b></p></body>)')

    def packet(word):
        return new("<< /Type /Metadata >>", (
            '<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="toolWORD">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            f'<rdf:Description xmlns:a="a:" a:by="{word}" xmlns:g="http://ns.adobe.com/xap/1.0/g/img/">'
            "<g:image>smallpictureWORD</g:image></rdf:Description></rdf:RDF></x:xmpmeta>").encode())

    resources = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])
    placed = f"<< /Metadata {packet('placedWORD')} 0 R >>"
    doc.xref_set_key(resources, "Properties", f"<< /Off {layer} 0 R /Placed {placed} >>")
    doc.xref_set_key(page.xref, "Metadata", f"{packet('pageWORD')} 0 R")
    file = new(f"<< /Subtype /Type1C /Metadata {packet('fontWORD')} 0 R >>", b"")
    doc.xref_set_key(resources, "Font/Extra", "<< /Type /Font /Subtype /Type0 /DescendantFonts [<< /Type /Font "
                                              f"/FontDescriptor << /FontFile3 {file} 0 R >> >>] >>")
    doc.xref_set_key(catalog, "Dests", f"<< /placeWORD [{page.xref} 0 R /Fit] >>")
    pieces = [b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">', b"<template><field>askWORD</field></template>",
              b"<datasets><name>dataWORD</name></datasets>", b"</xdp:xdp>"]
    form = " ".join(f"(piece) {new('<<>>', piece)} 0 R" for piece in pieces)
    where, fields = doc.xref_get_key(catalog, "AcroForm")
    holder, key = (int(fields.split()[0]), "XFA") if where == "xref" else (catalog, "AcroForm/XFA")
    doc.xref_set_key(holder, key, f"[{form}]")

    reports = look(saved(doc, tmp_path / "a.pdf"), "WORD")[1]
    assert told(reports) == [
        ("Picture description", "WORD in no layer"), ("Hidden layer", "WORD in a layer"),
        ("Outside the page", "WORD beside the page"), ("Comment", "bold WORD"),
        ("Form data", "… long for this box, WORD"), ("Hidden layer", "offWORD"), ("Hidden form field", "besideWORD"),
        ("Form data", "… was far too long, oldWORD"), ("Form data", "One. richWORD"),
        ("Form data", "WORD, and all the rest …"), ("Form data", "tickWORD"),
        ("Document properties", "pageWORD"), ("Document properties", "placedWORD"),
        ("Document properties", "fontWORD"),
        ("Bookmark", "placeWORD"), ("Old form data", "dataWORD")]


# ---- the second check --------------------------------------------------------------------------


def test_where_the_second_check_says_a_word_is(tmp_path):
    """Digits that stand apart, which only PDFium reads as a number: over two lines, and on a page that is turned and
    has a visible area of its own. One of them is below that area."""
    split = "BT FONT 3 Tc 72 700 Td (4417) Tj 0 -20 Td (9902) Tj ET"
    apart = "BT FONT 3 Tc 72 {} Td (44179902) Tj ET "
    for turned, query, drawing, lines in ((0, "4417 9902", split, 2),
                                          (90, "44179902", apart.format(700) + apart.format(90), 1)):
        doc = page_of(drawing)
        page = doc[0]
        if turned:
            page.set_cropbox(fitz.Rect(50, 40, 560, 600))
            page.set_rotation(turned)
        marks, reports, _left_out = look(saved(doc, tmp_path / f"{turned}.pdf"), query)
        assert marks == [[]] and {report.kind: report.text for report in reports} == (
            {"Second check": query, "Outside the page": query} if turned else {"Second check": query})
        reports = sorted(reports, key=lambda report: report.kind == "Outside the page")   # PDFium has its own order
        letters = [char["bbox"] for block in page.get_text("rawdict")["blocks"] for line in block["lines"]
                   for span in line["spans"] for char in span["chars"] if char["c"].isdigit()]
        for box, first in zip(reports[0].boxes, range(0, 8, 8 // lines), strict=True):
            drawn = fitz.Rect(letters[first]) | letters[first + 8 // lines - 1]
            assert box in drawn and box[2] - box[0] > 0.8 * drawn.width
        assert not any(report.boxes for report in reports[1:])


@pytest.mark.parametrize(("query", "drawing"), [
    ("4417", "BT FONT 0.7 0.7 -0.7 0.7 72 500 Tm 40 Tf (4417) Tj ET BT FONT 3 Tc 100 510 Td (4417) Tj ET"),
    ("111", "BT FONT 72 700 Td 3 Tc (11) Tj 0 Tc 16.34 0 Td (111) Tj ET"),
], ids=["it is beside a tilted mark, and inside its upright box", "a mark covers only a part of it"])
def test_a_word_near_a_mark_is_not_under_it(tmp_path, query, drawing):
    marks, reports, _left_out = look(saved(page_of(drawing), tmp_path / "a.pdf"), query)
    assert len(marks[0]) == 1 and [report.kind for report in reports] == ["Second check"]


def test_the_second_check_reads_a_split_word_as_one():
    """PDFium has a character of its own for the hyphen that ends a line."""
    vdoc = VirtualDocument.from_path(str(PDFS / "words.pdf"))
    assert "Second check" not in {report.kind for report in look(vdoc, "tele", whole_words=True)[1]}


def test_a_page_that_only_klarpdf_can_read(tmp_path):
    doc = fitz.open()
    for number in range(2):
        doc.new_page().insert_text((72, 72), f"WORD {number}")
    doc.xref_set_key(doc[1].xref, "Type", "null")
    vdoc = saved(doc, tmp_path / "a.pdf")
    vdoc.append_pages(vdoc.source_pages(vdoc.open_blank_source(200, 200)))   # it was never a file
    search = RedactionSearch(vdoc, "WORD")
    assert [len(search.on_page(number).marks) for number in range(3)] == [1, 1, 0]
    assert search.not_checked == [1]

    (tmp_path / "b.pdf").write_bytes((tmp_path / "a.pdf").read_bytes()[9:])   # without the line that says it is a PDF
    search = RedactionSearch(VirtualDocument.from_path(str(tmp_path / "b.pdf")), "WORD")
    assert [len(search.on_page(number).marks) for number in range(2)] == [1, 1] and search.not_checked == [0, 1]


def test_a_code_that_is_no_character():
    """PDFium gives the code itself when the font names no character for it. This one is half of a pair, which no text
    can hold when it is sent on."""
    doc = page_of("BT /Own 20 Tf 72 500 Td <D801 0041> Tj ET")
    font, inner = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(inner, "<< /Type /Font /Subtype /CIDFontType0 /BaseFont /Any "
                             "/FontDescriptor << /FontName /Any >> "
                             "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>")
    doc.update_object(font, "<< /Type /Font /Subtype /Type0 /BaseFont /Any /Encoding /Identity-H "
                            f"/DescendantFonts [{inner} 0 R] >>")
    doc.xref_set_key(int(doc.xref_get_key(doc[0].xref, "Resources")[1].split()[0]), "Font/Own", f"{font} 0 R")
    assert SecondReader(doc).text(0) == "The rest.\r\n\ufffdA"


def test_searches_in_several_threads():
    """PDFium reads for one at a time. Without that, this ends the program."""
    data = (PDFS / "annual-report.pdf").read_bytes()
    files = [fitz.open(stream=data) for _ in range(4)]
    read = []

    def search(file):
        for _ in range(3):
            second = SecondReader(file)
            read.append([second.text(number) for number in range(file.page_count)])

    threads = [threading.Thread(target=search, args=(file,)) for file in files]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(read) == 12 and all(one == read[0] for one in read)
