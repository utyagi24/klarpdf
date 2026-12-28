"""The file after a redaction: it is clean, keeps its lock, and is not there when a check finds something (M215.5)."""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model import redact_page, redacted_copy, redaction_checks
from klarpdf.model.apply_marks import Applied, apply_marks
from klarpdf.model.page_edits import Redaction
from klarpdf.model.page_letters import box_outline
from klarpdf.model.redact_page import Area
from klarpdf.model.redacted_copy import NotRedacted, RedactedCopy
from klarpdf.model.redaction_checks import Fault, faults_in
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import File, letters, unspaced

#: "one two three", 100 points up, and "four" in a layer that is off. "two" is 44 to 62 points from the left.
LINE = b"BT /C 10 Tf 1 0 0 1 20 100 Tm (one two three) Tj ET /OC /Off BDC BT /C 10 Tf 120 100 Td (four) Tj ET EMC "
#: "two" on each page. Places are measured from the corner of the part that shows. On page 2, the first mark ends where
#: "three" starts, give or take a hundredth of a point. The second is thin, and goes on past the edge of that part.
MARKS = {0: [Area(box_outline((43, 90, 63, 105)), (1.0, 0.0, 0.0))],
         1: [Area(box_outline((33, 70, 58.0095, 85)), (1.0, 0.0, 0.0)), Area(box_outline((340, 50, 400, 50.3)))]}


def as_edit(areas):
    """The mark that the app keeps for ``areas``. It has one colour."""
    outlines = tuple(area.outline for area in areas)
    return Redaction(tuple((ul[0], ul[1], lr[0], lr[1]) for ul, _ur, _ll, lr in outlines), areas[0].fill, outlines)


def two_pages():
    """Two pages with the same line. The first has a note, with a word on its picture, that is partly under the mark.
    The second is turned, and a viewer shows only a part of it. It has a stamp that cuts off the end of its words, which
    would lie under the thin mark. The title of the file looks like a pointer."""
    file = File()
    layer = file.add("<</Type/OCG/Name(Off)>>")
    items = []
    for kind, box, words in ("Text", "61 105 101 115", b"note"), ("Stamp", "300 125 340 135", b"stamp stamp stamp"):
        shows = file.add(f"<</BBox[0 0 40 10]/Resources<</Font<<{file.fonts}>>>>>>",
                         b"BT /C 10 Tf 2 2 Td (%s) Tj ET" % words)
        items.append(file.add(f"<</Type/Annot/Subtype/{kind}/Rect[{box}]/F 4/AP<</N {shows}>>>>"))
    file.doc.xref_set_key(file.doc.pdf_catalog(), "OCProperties", f"<</OCGs[{layer}]/D<</OFF[{layer}]>>>>")
    file.doc.set_metadata({"title": "99999 0 R"})
    doc = file.pages(LINE, LINE, resources=f"/Properties<</Off {layer}>>")
    for page, one in zip(doc, items, strict=True):
        doc.xref_set_key(page.xref, "Annots", f"[{one}]")
    doc[1].set_cropbox(fitz.Rect(10, 20, 390, 180))
    doc[1].set_rotation(90)
    return doc


# ---- the checks ------------------------------------------------------------------------------------


def adds(instructions):
    def damage(doc):
        page = doc[1]
        page.wrap_contents()
        xref = page.get_contents()[-1]
        doc.update_stream(xref, doc.xref_stream(xref) + instructions)
    return damage


def puts(old, new):
    def damage(doc):
        for xref in doc[1].get_contents():
            doc.update_stream(xref, doc.xref_stream(xref).replace(old, new))
    return damage


def takes(words):
    return puts(words, b"")


def adds_a_note(doc):
    doc[1].add_highlight_annot(fitz.Quad((50, 72), (90, 72), (50, 84), (90, 84)))


def adds_a_link(doc):
    items = doc.xref_get_key(doc[1].xref, "Annots")[1]
    doc.xref_set_key(doc[1].xref, "Annots", f"{items[:-1]}<</Type/Annot/Subtype/Link/Rect[60 98 90 108]>>]")


def drops_the_items(doc):
    doc.xref_set_key(doc[1].xref, "Annots", "[]")


@pytest.mark.parametrize("damage, found", {
    "none": (lambda doc: None, ()),
    "a hidden letter under a mark": (adds(b" /OC /Off BDC q 0 0 1 1 re W n BT /C 10 Tf 50 100 Td (w) Tj ET Q EMC"),
                                     ("PDFium reads text under a mark", "text under a mark")),
    "no letters beside a mark": (takes(b"three"), ("no text beside a mark",)),
    "all letters a little to the left, and higher": (puts(b" 20 100 Tm", b" 19.999 100.001 Tm"), ()),
    "all letters lower": (puts(b" 100 Tm", b" 99 Tm"), ("no text beside a mark",)),
    "no stamp": (drops_the_items, ("no text beside a mark",)),
    "a page that only MuPDF can read": (lambda doc: doc.xref_set_key(doc[1].xref, "Type", "null"),
                                        ("PDFium cannot read it",)),
    "a highlight": (adds_a_note, ("an item under a mark",)),
    "a link": (adds_a_link, ("an item under a mark",)),
    "a thin line over a mark": (adds(b" 0 g 43 97 20 .5 re f"), ("a mark is not painted",)),
    "a line over a thin mark": (adds(b" 1 g 380 129.7 3 .3 re f"), ("a mark is not painted",)),
    "a mark with no colour": (takes(b" f Q"), ("a mark is not painted",)),
}.values())
def test_each_check_finds_what_is_wrong(damage, found):
    before, doc = two_pages(), two_pages()
    removed = apply_marks(doc, MARKS).removed
    damage(doc)
    assert faults_in(doc.tobytes(garbage=2), None, before, MARKS, removed) == [Fault(what, 1) for what in found]


@pytest.mark.parametrize("damage", [takes(b"three"), drops_the_items])
def test_a_page_with_no_mark_must_stay_the_same(damage):
    before, doc = two_pages(), two_pages()
    damage(doc)
    assert faults_in(doc.tobytes(garbage=2), None, before, {}, ()) == [Fault("no text beside a mark", 1)]


def test_a_mark_must_have_a_colour_everywhere(monkeypatch):
    """The check asks the code that paints the marks how they should look. That can be wrong too."""
    for module in (redact_page, redaction_checks):
        monkeypatch.setattr(module, "painted", lambda *_asked: b"")
    before, doc = two_pages(), two_pages()
    removed = apply_marks(doc, MARKS).removed
    assert faults_in(doc.tobytes(garbage=2), None, before, MARKS, removed) == [
        Fault("a mark is not painted", 0), Fault("a mark is not painted", 1)]


def changed_later(doc, path):
    doc.save(path, garbage=2)
    with fitz.open(path) as same:
        same[0].set_rotation(90)
        same.saveIncr()


def with_more_at_the_end(doc, path):
    doc.save(path, garbage=2)
    with path.open("ab") as file:
        file.write(b"two")


@pytest.mark.parametrize("write, found", {
    "what went is still in it": (lambda doc, path: doc.save(path), "a part that nothing uses"),
    "written at the end of the old file": (changed_later, "an earlier version"),
    "with something at its end": (with_more_at_the_end, "something after the end"),
}.values())
def test_the_file_is_clean(write, found, tmp_path):
    before, doc = two_pages(), two_pages()
    removed = apply_marks(doc, MARKS).removed
    write(doc, tmp_path / "out.pdf")
    faults = faults_in((tmp_path / "out.pdf").read_bytes(), None, before, MARKS, removed)
    assert Fault(found) in faults and all(fault.page is None for fault in faults)


# ---- the copy --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("pages", "lock"), [
    ([0, 1], None),
    ([0, 1], {"encryption": fitz.PDF_ENCRYPT_RC4_128, "owner_pw": "own", "permissions": fitz.PDF_PERM_PRINT}),
    ([1, 0], {"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": "open", "owner_pw": "own",
              "permissions": fitz.PDF_PERM_PRINT}),
])
def test_a_redacted_copy(pages, lock, tmp_path):
    """One part of the file has the list of how it was compressed in another part. MuPDF does not write that list where
    it is used, and leaves it behind."""
    source, out = tmp_path / "source.pdf", tmp_path / "out.pdf"
    doc = two_pages()
    packed, how = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(how, "[/FlateDecode]")
    doc.update_object(packed, "<<>>")
    doc.update_stream(packed, b"kept " * 99)
    doc.xref_set_key(packed, "Filter", f"{how} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "PieceInfo", f"<</Test<</Private {packed} 0 R>>>>")
    doc[0].add_redact_annot((19, 90, 38, 105))   # "one"
    doc.save(source, **(lock or {}))
    vdoc = VirtualDocument.from_path(str(source), lambda _path, _again: "open")
    vdoc.ordered = [vdoc.ordered[number] for number in pages]
    for number, areas in MARKS.items():
        vdoc.add_annotation(pages.index(number), as_edit(areas))
    copy = RedactedCopy(vdoc)
    assert copy.applied.marks_in_file == 1
    copy.write(str(out))
    copy.close()
    with fitz.open(source) as before, fitz.open(out) as after:
        assert after.needs_pass == before.needs_pass
        for each in (before, after):
            assert each.authenticate("open" if each.needs_pass else "")
        assert after.metadata["encryption"] == before.metadata["encryption"]
        assert after.permissions == before.permissions
        assert [unspaced(letters(after[pages.index(number)])) for number in (0, 1)] == ["threefour", "onethreefour"]


def test_no_file_is_left_when_a_check_finds_something(tmp_path, monkeypatch):
    two_pages().save(tmp_path / "source.pdf")
    vdoc = VirtualDocument.from_path(str(tmp_path / "source.pdf"))
    vdoc.add_annotation(0, as_edit(MARKS[0]))
    monkeypatch.setattr(redacted_copy, "apply_marks", lambda _doc, _marks: Applied())
    with pytest.raises(NotRedacted, match="Page 1: a mark does not cover all of its place. Page 1: a second PDF "
                                          "program still reads text under a mark. Page 1: there is still text"):
        RedactedCopy(vdoc).write(str(tmp_path / "out.pdf"))
    assert [path.name for path in tmp_path.iterdir()] == ["source.pdf"]
