"""What a page takes along into a new file, and what it leaves (M239.1, ``klarpdf/model/page_copy.py``).

The functional cases PAGES-25, PAGES-26, FORM-23 and FORM-25 cover what a person sees: a deleted page is gone, a layer
that is off stays off, and a form keeps its fields. These cover the shapes of a file that those do not have.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf as fitz
import pytest

from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.virtual_document import VirtualDocument

SECRET = "KESTREL"


def _pages(count: int, secret_on: int | None = None) -> fitz.Document:
    doc = fitz.open()
    for n in range(count):
        doc.new_page().insert_text((72, 72), SECRET if n == secret_on else f"page {n + 1}")
    return doc


def _add_object(doc: fitz.Document, source: str) -> int:
    xref = int(doc.get_new_xref())
    doc.update_object(xref, source)
    return xref


def _field(doc: fitz.Document, page: int, name: str, extra: str = "") -> int:
    """A text field on ``page``, named and filled with ``name``, listed by the form."""
    widget = fitz.Widget()
    widget.field_name, widget.field_type, widget.field_value = name, fitz.PDF_WIDGET_TYPE_TEXT, name
    sheet = doc[page]
    top = 100 + 30 * len(list(sheet.widgets()))
    widget.rect = fitz.Rect(72, top, 300, top + 20)
    sheet.add_widget(widget)
    xref = [int(w.xref) for w in sheet.widgets()][-1]
    for part in extra.split("|") if extra else ():
        key, value = part.split("=", 1)
        doc.xref_set_key(xref, key, value)
    return xref


def _save(doc: fitz.Document, path: Path) -> str:
    doc.save(path)
    doc.close()
    return str(path)


def _with_pages(path: str, order: list[int], out: Path, then: str | None = None) -> fitz.Document:
    """The pages ``order`` of ``path``, and then all pages of ``then``, in a new file."""
    vdoc = VirtualDocument.from_path(path)
    vdoc.ordered = [vdoc.ordered[n] for n in order]
    if then:
        vdoc.append_pages(vdoc.source_pages(vdoc.open_source(then)))
    PyMuPDFEngine().materialize(vdoc, str(out))
    vdoc.close()
    return fitz.open(out)


def _holds(doc: fitz.Document, word: str) -> bool:
    """Whether any part of the file has ``word``, as letters or as their numbers."""
    parts = [doc.xref_object(n).encode() for n in range(1, doc.xref_length())]
    parts += [doc.xref_stream(n) or b"" for n in range(1, doc.xref_length()) if doc.xref_is_stream(n)]
    return any(word.encode() in part or word.encode().hex().encode() in part.lower() for part in parts)


def _names(doc: fitz.Document) -> list[list[str]]:
    return [[widget.field_name for widget in page.widgets()] for page in doc.pages()]


@pytest.mark.parametrize(("jump", "left"), [
    ("<< /S /GoTo /D (there) >>", None),
    ("<< /S /GoTo /D [2 /Fit] >>", None),
    ("<< /S /GoTo /D [PAGE 0 R /Fit] /Next << /S /URI /URI (https://a.example) >> >>", "/URI"),
    ("<< /S /URI /URI (https://a.example) /Next [<< /S /GoTo /D [PAGE 0 R /Fit] >>] >>", "/URI"),
], ids=["a named place", "a page by its number", "something after the jump", "something before the jump"])
def test_a_jump_to_a_deleted_page_is_cut_and_the_rest_stays(tmp_path: Path, jump: str, left: str | None) -> None:
    doc = _pages(3, secret_on=2)
    target = doc.page_xref(2)
    doc.xref_set_key(doc.pdf_catalog(), "Dests", f"<< /there [{target} 0 R /Fit] >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<< /Dests << /Names [(there) [{target} 0 R /Fit]] >> >>")
    jump = jump.replace("PAGE", str(target))
    _field(doc, 0, "go", f"A={jump}|AA=<< /E {jump} >>")
    path = _save(doc, tmp_path / "in.pdf")

    shorter = _with_pages(path, [0, 1], tmp_path / "shorter.pdf")
    button = next(w.xref for page in [shorter[0]] for w in page.widgets())
    for key in ("A/S", "AA/E/S"):
        assert shorter.xref_get_key(button, key)[1] == (left or "null")
    assert shorter.xref_get_key(button, "A/Next")[0] == "null"
    assert not _holds(shorter, SECRET)

    moved = _with_pages(path, [2, 0], tmp_path / "moved.pdf")
    button = next(w.xref for page in [moved[1]] for w in page.widgets())
    where = "A/Next" if left and jump.startswith("<< /S /URI") else "A/D"
    assert f"{moved.page_xref(0)} 0 R" in moved.xref_get_key(button, where)[1]


def test_a_button_that_clears_or_hides_something_on_a_deleted_page(tmp_path: Path) -> None:
    """Such a button names the fields, and a mark, by their places in the file."""
    doc = _pages(2)
    here, box = _field(doc, 0, "here"), _field(doc, 1, "box")
    gone = _add_object(doc, f"<< /FT /Tx /T (gone) /V ({SECRET}) /Kids [{box} 0 R] >>")   # the answer is not in its box
    doc.xref_set_key(box, "Parent", f"{gone} 0 R")
    sheet = doc[1]
    note = sheet.add_text_annot((300, 300), "OSPREY").xref
    _field(doc, 0, "clear", f"A=<< /S /ResetForm /Fields [{here} 0 R {gone} 0 R] >>"
                            f"|AA=<< /E << /S /Hide /T {note} 0 R >> >>")
    out = _with_pages(_save(doc, tmp_path / "in.pdf"), [0], tmp_path / "out.pdf")
    assert [word for word in (SECRET, "OSPREY") if _holds(out, word)] == []
    field, button = (w.xref for page in [out[0]] for w in page.widgets())
    assert f"[{field} 0 R" in out.xref_get_key(button, "A/Fields")[1], "the field on its own page"


def test_a_signature_and_the_older_form_data_do_not_bring_the_whole_document(tmp_path: Path) -> None:
    doc = _pages(2, secret_on=1)
    _field(doc, 0, "name")
    doc.set_toc([[1, "HERON", 2]])
    _field(doc, 0, "signed", f"FT=/Sig|V=<< /Type /Sig /Reference [<< /Data {doc.pdf_catalog()} 0 R >>] >>")
    data = _add_object(doc, "<<>>")
    doc.update_stream(data, b"<reason>OSPREY</reason>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", f"[(datasets) {data} 0 R]")
    out = _with_pages(_save(doc, tmp_path / "in.pdf"), [0], tmp_path / "out.pdf")
    assert [word for word in (SECRET, "HERON", "OSPREY") if _holds(out, word)] == []
    assert _names(out) == [["name", "signed"]]


def test_a_page_takes_along_only_the_pictures_it_draws(tmp_path: Path) -> None:
    """All pages share one list. "Im 2" is drawn inside a drawing that has no list of its own."""
    doc = _pages(2)
    pictures = []
    for word in ("first", "inner", SECRET):
        pictures.append(_add_object(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources << >> >>"))
        doc.update_stream(pictures[-1], f"% {word}".encode(), compress=False)
    frame = _add_object(doc, "<< /Type /XObject /Subtype /Form /BBox [0 0 9 9] >>")
    doc.update_stream(frame, b"/Im#202 Do")
    shared = _add_object(doc, f"<< /XObject << /Im1 {pictures[0]} 0 R /Im#202 {pictures[1]} 0 R "
                              f"/Im3 {pictures[2]} 0 R /Frame {frame} 0 R >> >>")
    for page, content in ((0, b"/Im1 Do /Frame Do"), (1, b"/Im3 Do")):
        doc.update_stream(doc[page].get_contents()[0], content)
        doc.xref_set_key(doc.page_xref(page), "Resources", f"{shared} 0 R")
    out = _with_pages(_save(doc, tmp_path / "in.pdf"), [0], tmp_path / "out.pdf")
    assert [_holds(out, word) for word in ("first", "inner", SECRET)] == [True, True, False]


def test_a_page_keeps_how_its_see_through_colours_mix(tmp_path: Path) -> None:
    doc = _pages(2)
    doc.xref_set_key(doc.page_xref(1), "Group", "<< /S /Transparency /CS /DeviceCMYK >>")
    out = _with_pages(_save(doc, tmp_path / "in.pdf"), [1, 0], tmp_path / "out.pdf")
    assert out.xref_get_key(out.page_xref(0), "Group/CS") == ("name", "/DeviceCMYK")


def test_names_that_are_taken(tmp_path: Path) -> None:
    """Two fields of one file with one name keep it. A copy, and a second file, get names that nothing else has."""
    doc = _pages(2)
    for page in (0, 1):
        _field(doc, page, "who")
    path = _save(doc, tmp_path / "in.pdf")
    second = _save(fitz.open(path), tmp_path / "second.pdf")

    names = _names(_with_pages(path, [0, 1, 0, 1], tmp_path / "copied.pdf", then=second))
    firsts, copies, others = names[:2], names[2:4], names[4:]
    assert firsts == [["who"], ["who"]]
    assert copies[0] == copies[1] and copies[0][0].startswith("who [")
    assert others[0] == others[1] and others[0][0].startswith("who [")
    assert copies[0] != others[0]

    doc = _pages(2)
    _field(doc, 0, "who")
    for number in range(60, 120):
        _field(doc, 1, f"who [{number}]")
    page, copy, _ = _names(_with_pages(_save(doc, tmp_path / "many.pdf"), [0, 0, 1], tmp_path / "out.pdf"))
    assert page == ["who"] and copy[0] not in ["who", *(f"who [{number}]" for number in range(60, 120))]


def test_the_order_of_sums_is_kept_for_the_fields_that_are_there(tmp_path: Path) -> None:
    doc = _pages(3)
    fields = [_field(doc, page, name) for page, name in enumerate(("net", "gone", "total"))]
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[" + " ".join(f"{xref} 0 R" for xref in fields[::-1]) + "]")
    out = _with_pages(_save(doc, tmp_path / "in.pdf"), [0, 2], tmp_path / "out.pdf")
    order = out.xref_get_key(out.pdf_catalog(), "AcroForm/CO")[1].strip("[]").split(" 0 R")[:-1]
    assert [out.xref_get_key(int(xref), "T")[1] for xref in order] == ["total", "net"]


def test_an_answer_typed_before_the_page_was_copied_is_on_both(tmp_path: Path) -> None:
    doc = _pages(1)
    _field(doc, 0, "who")
    vdoc = VirtualDocument.from_path(_save(doc, tmp_path / "in.pdf"))
    vdoc.set_field_value("who", "Tobias Reed")
    vdoc.ordered = vdoc.ordered * 2
    PyMuPDFEngine().materialize(vdoc, str(tmp_path / "out.pdf"))
    vdoc.close()
    with fitz.open(tmp_path / "out.pdf") as out:
        assert [w.field_value for page in out.pages() for w in page.widgets()] == ["Tobias Reed"] * 2


def test_a_save_prints_no_message(tmp_path: Path) -> None:
    """A message of MuPDF goes to the agent's log, one for each page."""
    path = _save(_pages(3), tmp_path / "a.pdf")
    fitz.TOOLS.mupdf_warnings()   # this also forgets them
    _with_pages(path, [2, 0], tmp_path / "b.pdf").close()
    assert fitz.TOOLS.mupdf_warnings() == ""


# ---- layers (M239.2) --------------------------------------------------------------------------


def _layered(path: Path, pages: list[str], says: str, order: str = "[]", unused: str = "", intent: str = "View") -> str:
    """A file with words, each in a layer of its name: "ONE" is in the layer "One". All pages have the same list of
    layers, and ``unused`` is in the file's list only. ``says`` is what the file says of them, with the word for each
    layer. In ``order``, ORDER is that list itself."""
    doc = _pages(len(pages))
    numbers = {word: _add_object(doc, f"<</Type/OCG/Name({word.title()})/Intent/{intent}>>")
               for word in " ".join([*pages, unused]).split()}
    in_pages = " ".join(f"/{word} {xref} 0 R" for word, xref in numbers.items() if word != unused)
    for page, words in zip(doc.pages(), pages, strict=True):
        drawn = "".join(f"/OC /{word} BDC BT /helv 12 Tf 72 {600 - 30 * n} Td ({word}) Tj ET EMC\n"
                        for n, word in enumerate(words.split()))
        [content] = page.get_contents()
        doc.update_stream(content, doc.xref_stream(content) + drawn.encode())
        listed = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])
        doc.xref_set_key(listed, "Properties", f"<<{in_pages}>>")
    layers = " ".join(f"{xref} 0 R" for xref in numbers.values())
    numbers["ORDER"] = _add_object(doc, "null")

    def numbered(text: str) -> str:
        return re.sub(r"(?<!/)\b[A-Z]{3,}\b", lambda word: f"{numbers[word[0]]} 0 R", text)

    doc.update_object(numbers["ORDER"], numbered(order))
    doc.xref_set_key(doc.pdf_catalog(), "OCProperties", f"<</OCGs[{layers}]/D<<{numbered(says + '/Order ORDER')}>>>>")
    return _save(doc, path)


def _shown(doc: fitz.Document) -> list[list[str]]:
    """The words in capitals that each page shows."""
    return [re.findall(r"\b[A-Z]{3,}\b", page.get_text()) for page in doc.pages()]


def _said_of_layers(doc: fitz.Document) -> str:
    """What the file says of its layers, with each layer's name in place of its number."""
    held = doc.xref_get_key(doc.pdf_catalog(), "OCProperties")[1]
    text = doc.xref_object(int(held.split()[0]), compressed=True) if held.endswith("R") else held
    return re.sub(r"(\d+) 0 R", lambda layer: str(doc.xref_get_key(int(layer[1]), "Name")[1]), text)


def test_each_layer_stays_on_or_off_as_its_own_file_has_it(tmp_path: Path) -> None:
    """The first file starts from "all off", which must not hide the layers of the second. What goes to the printer is
    read before it is saved."""
    first = _layered(tmp_path / "a.pdf", ["ONE TWO"], "/BaseState/OFF/ON[TWO]")
    second = _layered(tmp_path / "b.pdf", ["THREE FOUR"], "/OFF[FOUR]")
    vdoc = VirtualDocument.from_path(first)
    vdoc.append_pages(vdoc.source_pages(vdoc.open_source(second)))
    with PyMuPDFEngine().render_output(vdoc) as printed:
        assert _shown(printed) == [["TWO"], ["THREE"]]
    vdoc.close()
    with _with_pages(first, [0], tmp_path / "c.pdf", then=second) as doc:
        assert _shown(doc) == [["TWO"], ["THREE"]]


def test_only_the_layers_of_the_copied_pages_come_along(tmp_path: Path) -> None:
    path = _layered(
        tmp_path / "a.pdf", ["ONE", "TWO THREE", "FOUR"],
        "/OFF[ONE TWO]/Locked[TWO FOUR]/RBGroups[[ONE TWO][TWO THREE]]/AS[<</Event/View/Category[/View]/OCGs[ONE TWO]>>"
        "<</Event/Print/Category[/Print]/OCGs[TWO]>>]",
        order="[TWO[ONE][(Signs)THREE]THREE[(Lamps)THREE FOUR]ORDER]")
    with _with_pages(path, [0, 2], tmp_path / "b.pdf") as doc:
        assert not _holds(doc, "Two") and not _holds(doc, "Three") and not _holds(doc, "Signs")
        assert _said_of_layers(doc) == (
            "<</OCGs[One Four]/D<</ON[Four]/OFF[One]/AS[<</Event/View/Category[/View]/OCGs[One]>>]"
            "/Order[One[(Lamps)Four]]/RBGroups[[One]]/Locked[Four]>>>>")


def test_a_file_keeps_all_its_layers_when_all_its_pages_stay(tmp_path: Path) -> None:
    """Also one that nothing is in, and layers that are for a designer. A viewer leaves those out when the file does not
    say that it is for a designer."""
    drawing = _layered(tmp_path / "a.pdf", ["ONE", "TWO"], "/Intent/Design/OFF[TWO]", unused="THREE", intent="Design")
    plain = _layered(tmp_path / "b.pdf", ["FOUR"], "")
    with _with_pages(drawing, [1, 0], tmp_path / "c.pdf", then=plain) as doc:
        assert _shown(doc) == [[], ["ONE"], ["FOUR"]]
        assert "/OCGs[One Two Three Four]" in _said_of_layers(doc)
