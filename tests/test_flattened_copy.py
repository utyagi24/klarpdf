"""The flattened copy of a document (M218.2, ``klarpdf/model/flattened_copy.py``): files that no test PDF has.

The cases in ``functional_tests/cases/FLATTEN.md`` check the rest from the outside, on whole files.
"""

from __future__ import annotations

import os
from io import BytesIO

import pymupdf as fitz
import pytest
from pypdf import PdfReader

from klarpdf.model import flattened_copy
from klarpdf.model.flattened_copy import Flattened, FlattenedCopy, NotClean, Thing, flatten_all
from klarpdf.model.page_edits import Highlight
from klarpdf.model.redaction_checks import Fault
from klarpdf.model.virtual_document import VirtualDocument
from tests.built_pdf import PDFS, File, everything, flatten_to, letters, same, sealed_pdf
from tests.test_apply_marks import SAYS, add, item, number_of, on_page


def flattened(doc):
    """``doc`` as it is saved after Flatten, and what KlarPDF says."""
    _open = [*doc]   # MuPDF keeps an open page in memory, with the comments that were on it
    said = flatten_all(doc)
    return fitz.open("pdf", doc.tobytes(garbage=2)), said


def field(doc, box, name, more="", shows="x"):
    return item(doc, "Widget", box, f"/FT/Tx/T({name}){more}", SAYS(shows).encode())


def with_a_form(doc, *fields, more=""):
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{' '.join(fields)}]{more}>>")
    return doc


def layers(doc, off=""):
    """Two layers. ``off`` names the one that is turned off."""
    both = {name: add(doc, f"<</Type/OCG/Name({name})>>") for name in ("one", "two")}
    closed = f"/OFF[{both[off]}]" if off else ""
    doc.xref_set_key(doc.pdf_catalog(), "OCProperties", f"<</OCGs[{' '.join(both.values())}]/D<<{closed}>>>>")
    return both


def test_each_layer_still_turns_off_what_was_in_it():
    """Three stamps have one picture. One is in a layer, one in another, and one in none. The page has a list of layers
    already, with the name that KlarPDF would give first."""
    doc = File().pages(b"/OC /Flat0 BDC BT /C 9 Tf 9 9 Td (page) Tj ET EMC")
    both = layers(doc)
    look = add(doc, "<</BBox[0 0 40 20]/Resources<</Font<</C<</Type/Font/Subtype/Type1/BaseFont/Courier>>>>>>>>",
               SAYS("s").encode())
    on_page(doc, 1, *(add(doc, f"<</Type/Annot/Subtype/Stamp/Rect[{x} 20 {x + 40} 40]/F 4/AP<</N {look}>>{layer}>>")
                      for x, layer in ((20, f"/OC {both['one']}"), (80, f"/OC {both['two']}"), (140, ""))))
    doc.xref_set_key(number_of(doc.xref_get_key(doc[0].xref, "Resources")[1]), "Properties",
                     f"<</Flat0 {both['two']}>>")
    doc, said = flattened(doc)
    assert said == Flattened(shown=(Thing("stamp", "", (0,)),) * 3)
    shown = {}
    for off in ("", "one", "two"):
        config = [[], [xref for xref, layer in doc.get_ocgs().items() if layer["name"] == off]]
        doc.set_layer(-1, on=[*{*doc.get_ocgs()} - {*config[1]}], off=config[1])
        again = fitz.open("pdf", doc.tobytes())
        shown[off] = [round(word[0]) for word in again[0].get_text("words")]
    assert shown == {"": [9, 22, 82, 142], "one": [9, 82, 142], "two": [22, 142]}


def test_a_field_with_a_box_in_a_layer_that_is_off_stays():
    """Its other box is on page 1, where it shows. Another field is on no page. A reply to a comment that goes is in the
    layer too, and stays, but points to nothing. So does the link. The page's list has an entry with nothing
    behind it."""
    doc = File().pages(b"", b"")
    off = f"/OC {layers(doc, off='one')['one']}"
    boxes = [item(doc, "Widget", "20 20 60 40", more, SAYS("two").encode()) for more in ("", off)]
    both = add(doc, f"<</FT/Tx/T(both)/Kids[{' '.join(boxes)}]>>")
    for box in boxes:
        doc.xref_set_key(number_of(box), "Parent", both)
    lost = field(doc, "20 20 60 40", "lost")
    comment = item(doc, "Text", "80 20 100 40", "/Contents(Goes)")
    reply = item(doc, "Text", "80 20 100 40", f"/Contents(Stays)/IRT {comment}{off}")
    popup = item(doc, "Popup", "120 20 160 40", f"/Parent {reply}{off}")
    on_page(doc, 1, boxes[0])
    link = item(doc, "Link", "20 80 60 90", "/A<</S/URI/URI(https://harbour.example)>>")
    on_page(doc, 2, "999 0 R", boxes[1], comment, item(doc, "Popup", "120 20 160 40", f"/Parent {comment}"), reply,
            popup, link)
    doc, said = flattened(with_a_form(doc, both, lost))
    assert said == Flattened(
        shown=(Thing("form field", "both", (0,)),), unseen=(Thing("form field", "lost", ()),),
        in_layers_off=(Thing("note", "Stays", (1,)), Thing("form field", "both", (1,))),
        notes=(Thing("note", "Goes", (1,)),))
    assert [len(doc.xref_get_key(page.xref, "Annots")[1].split("R")) - 1 for page in doc] == [0, 4]
    assert [link["uri"] for link in doc[1].get_links()] == ["https://harbour.example"]
    assert letters(doc[0]) == "two" and doc.is_form_pdf
    assert not {b"(lost)", b"(Goes)", b"/IRT"} & {word for word in (b"(lost)", b"(Goes)", b"/IRT")
                                                  if word in everything(doc)}


def test_a_field_on_two_pages_is_one_field_after_a_move(tmp_path):
    """PyMuPDF then gives another name to the part of the field that holds both boxes (#689)."""
    doc = File().pages(b"", b"")
    boxes = [item(doc, "Widget", "20 20 60 40", "", SAYS("two").encode()) for _ in range(2)]
    both = add(doc, f"<</FT/Tx/T(both)/Kids[{' '.join(boxes)}]>>")
    for number, box in enumerate(boxes, 1):
        doc.xref_set_key(number_of(box), "Parent", both)
        on_page(doc, number, box)
    with_a_form(doc, both).save(tmp_path / "form.pdf")
    vdoc = VirtualDocument.from_path(str(tmp_path / "form.pdf"))
    vdoc.move_pages([1], 0)
    assert flatten_to(vdoc, str(tmp_path / "flat.pdf")) == Flattened(shown=(Thing("form field", "both", (0, 1)),))


def test_attached_files_keep_their_names():
    """The document has a list of files in two parts, one of them with the name "plan.txt". On the pages, another file
    has that name, one has a name that is not in plain letters, one hangs on two paperclips, one of which is hidden, and
    a last paperclip has no file."""
    doc = File().pages(b"", b"")

    def holds(name, words):
        inside = add(doc, "<</Type/EmbeddedFile>>", words)
        return add(doc, f"<</Type/Filespec/F({name})/UF({name})/EF<</F {inside}>>>>")

    first, last = (add(doc, f"<</Names[({name}){holds(name, name.encode())}]/Limits[({name})({name})]>>")
                   for name in ("plan.txt", "z.txt"))
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<</EmbeddedFiles<</Kids[{first} {last}]>>>>")
    other, twice = holds("plan.txt", b"another plan"), holds("notes.txt", b"notes")
    named = holds("x", b"named")
    doc.xref_set_key(number_of(named), "UF", fitz.get_pdf_str("Pläne.txt"))
    clip = "/Contents(A description){}".format
    on_page(doc, 1, item(doc, "FileAttachment", "20 20 40 40", clip(f"/FS {other}")),
            item(doc, "FileAttachment", "60 20 80 40", clip(f"/FS {twice}")),
            item(doc, "FileAttachment", "100 20 120 40", clip(f"/FS {named}")))
    hidden = item(doc, "FileAttachment", "20 20 40 40", clip(f"/FS {twice}"))
    doc.xref_set_key(number_of(hidden), "F", "2")
    on_page(doc, 2, hidden, item(doc, "FileAttachment", "60 20 80 40", clip("/FS(outside.txt)")))
    doc, said = flattened(doc)
    clips = [Thing("paperclip", "A description", (page,)) for page in (0, 0, 0, 1)]
    assert (said.shown, said.unseen, said.notes) == ((*clips[:3], clips[3]), (clips[3],), ())
    assert [(thing.text, thing.pages) for thing in said.files] == [
        ("plan.txt", (0,)), ("notes.txt", (0,)), ("Pläne.txt", (0,)), ("notes.txt", (1,))]
    held = PdfReader(BytesIO(doc.tobytes())).attachments   # PyMuPDF reads the name with an "ä" wrong
    assert [*held.items()] == [("notes.txt", [b"notes"]), ("plan.txt", [b"plan.txt", b"another plan"]),
                               ("plan.txt (2)", [b"another plan"]), ("z.txt", [b"z.txt"]), ("Pläne.txt", [b"named"])]


def test_a_level_line_with_no_picture_of_itself_shows():
    """Its place in the file has no height. MuPDF draws the line, and its true place."""
    doc = File().pages(b"")
    on_page(doc, 1, item(doc, "Line", "20 50 120 50", "/L[20 50 120 50]/C[1 0 0]/BS<</W 4>>"))
    before = fitz.open("pdf", doc.tobytes())[0].get_pixmap()
    assert before.pixel(70, 150)[:2] == (255, 0)
    doc, said = flattened(doc)
    assert said == Flattened(shown=(Thing("drawn shape", "", (0,)),))
    assert same(before.samples, doc[0].get_pixmap().samples)


def test_a_script_can_be_in_the_field_above_or_come_second():
    doc = File().pages(b"")
    script = "<</S/JavaScript/JS(run)>>"
    kid = item(doc, "Widget", "20 20 60 40", "", SAYS("a").encode())
    above = add(doc, f"<</FT/Tx/T(above)/Kids[{kid}]/AA<</K {script}>>>>")
    doc.xref_set_key(number_of(kid), "Parent", above)
    second = field(doc, "80 20 120 40", "second", f"/A<</S/ResetForm/Next[<</S/Named/N/Print>>{script}]>>")
    none = field(doc, "140 20 180 40", "none", "/A<</S/ResetForm>>")
    on_page(doc, 1, kid, second, none)
    _doc, said = flattened(with_a_form(doc, above, second, none))
    assert [thing.text for thing in said.scripts] == ["above", "second"]


def test_the_seal_for_adobe_reader_goes(tmp_path):
    copy = FlattenedCopy(VirtualDocument.from_path(sealed_pdf(tmp_path)))
    assert copy.asks_first and copy.applied.reader_extensions
    out = str(tmp_path / "flat.pdf")
    assert copy.write(out) == Flattened(reader_extensions=True)
    copy.close()
    assert b"SEAL" not in everything(fitz.open(out)) and letters(fitz.open(out)[0]) == "page"


def test_a_file_that_is_not_clean_is_not_kept(a_pdf, tmp_path, monkeypatch):
    """The check looks at the file as it was written."""
    vdoc = VirtualDocument.from_path(a_pdf)
    vdoc.add_annotation(0, Highlight(((72, 90, 200, 105),)))
    monkeypatch.setattr(flattened_copy, "flatten_all", lambda doc: (doc.get_new_xref(), Flattened())[1])
    monkeypatch.setattr(flattened_copy.PyMuPDFEngine, "save_keywords", lambda *_asked: {"garbage": 0})
    out = str(tmp_path / "flat.pdf")
    copy = FlattenedCopy(vdoc)
    with pytest.raises(NotClean, match=Fault("a part that nothing uses").sentence):
        copy.write(out)
    copy.close()
    assert not os.path.exists(out)


def test_a_document_with_marks_for_redaction_is_refused():
    """Another program's marks. Flatten would take them off, and leave the words that are under them."""
    vdoc = VirtualDocument.from_path(str(PDFS / "annotations.pdf"))
    with pytest.raises(ValueError, match="redaction marks that are not applied"):
        FlattenedCopy(vdoc)
