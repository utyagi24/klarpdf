"""No write leaves an entry whose value is ``null`` (M198, #512, #516).

The PDF standard reads an entry whose value is null as a missing one, but pypdf does not: it failed
on ``/A null`` in a bookmark and ``/AP null`` in a form field, and gave the title as a null object
for ``/Title null``. Each came from a different place, and two of them did not look like the first:
one was KlarPDF's own ``xref_set_key(…, "null")``, the other PyMuPDF's ``set_metadata``. So this
test does not look for a way of writing ``null`` in the code. It reads what every write tool, and
the app's save, wrote, and fails on any dictionary entry that is null.

A ``null`` inside an array is not counted. ``/XYZ null 600 0`` uses it on purpose: keep the reader's
left edge.
"""

from __future__ import annotations

from collections.abc import Callable

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import annotation_edits, annotations, redaction
from klarpdf.mcp_bridge import transforms as T
from klarpdf.mcp_bridge.flattening import flatten
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.virtual_document import VirtualDocument


def null_entries(path: str) -> list[str]:
    """Every dictionary entry in the file whose value is ``null``, as ``obj 12/A``."""
    mupdf = fitz.mupdf
    doc = fitz.open(path)
    pdf = mupdf.pdf_document_from_fz_document(doc.this)
    found: list[str] = []

    def walk(obj, where: str, depth: int) -> None:
        if depth > 40 or (depth and mupdf.pdf_is_indirect(obj)):
            return  # another object: it is read in its own turn
        if mupdf.pdf_is_dict(obj):
            for i in range(mupdf.pdf_dict_len(obj)):
                key = mupdf.pdf_to_name(mupdf.pdf_dict_get_key(obj, i))
                value = mupdf.pdf_dict_get_val(obj, i)
                if not mupdf.pdf_is_indirect(value) and mupdf.pdf_is_null(value):
                    found.append(f"{where}/{key}")
                else:
                    walk(value, f"{where}/{key}", depth + 1)
        elif mupdf.pdf_is_array(obj):
            for i in range(mupdf.pdf_array_len(obj)):
                walk(mupdf.pdf_array_get(obj, i), f"{where}[{i}]", depth + 1)

    try:
        for xref in range(1, doc.xref_length()):
            walk(mupdf.pdf_load_object(pdf, xref), f"obj {xref}", 0)
        walk(mupdf.pdf_trailer(pdf), "trailer", 0)
    finally:
        doc.close()
    return found


def test_the_scan_finds_a_null_entry_and_not_a_null_in_an_array(tmp_path):
    path = str(tmp_path / "nulls.pdf")
    doc = fitz.open()
    doc.new_page()
    item = doc.get_new_xref()
    doc.update_object(item, f"<< /Title (B) /A null /Dest [{doc.page_xref(0)} 0 R /XYZ null 600 0] "
                            "/C << /Inner null >> >>")
    doc.xref_set_key(doc.pdf_catalog(), "KlarTest", f"{item} 0 R")
    doc.save(path)
    doc.close()
    assert sorted(null_entries(path)) == [f"obj {item}/A", f"obj {item}/C/Inner"]


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> str:
    """Four pages with every part a write carries over: a filled text field, a link to a spot on
    page 3, and bookmarks with and without a position. No document details, which is the case
    that wrote nine null details (#516). It holds no null entry itself."""
    folder = tmp_path_factory.mktemp("nulls")
    plain = str(folder / "plain.pdf")
    doc = fitz.open()
    for i in range(4):
        doc.new_page().insert_text((72, 100), f"Page {i + 1} has secret words")
    widget = fitz.Widget()
    widget.field_name, widget.field_type = "name", fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect, widget.field_value = fitz.Rect(72, 200, 300, 230), "Alice"
    doc[0].add_widget(widget)
    doc[0].insert_link(
        {"kind": fitz.LINK_GOTO, "from": fitz.Rect(72, 300, 200, 320), "page": 2, "to": fitz.Point(0, 400)}
    )
    doc.save(plain)
    doc.close()
    path = str(folder / "source.pdf")
    T.set_outline(
        plain,
        [{"level": 1, "title": "One", "page": 1, "top": 90},
         {"level": 2, "title": "One-a", "page": 2},
         {"level": 1, "title": "Three", "page": 3, "top": 400}],
        path,
    )
    assert null_entries(plain) == []
    return path


def _annotated(src: str, out: str) -> object:
    return annotations.annotate(src, [{"type": "highlight", "page": 1, "box": [72, 88, 200, 104]}], out)


def _edited(src: str, out: str) -> object:
    marked = out + ".marked.pdf"
    _annotated(src, marked)
    mark = annotations.get_annotations(marked)["annotations"][0]["id"]
    return annotation_edits.edit_annotations(marked, [{"id": mark, "color": "green", "note": "n"}], out)


def _redacted(src: str, out: str) -> object:
    redaction.mark_text(src, ["secret"], out)
    return redaction.apply_redactions(out)


_TOOLS: dict[str, Callable[[str, str], object]] = {
    "set_outline": lambda src, out: T.set_outline(
        src, [{"level": 1, "title": "Two", "page": 2, "top": 50}], out, replace_outline=True
    ),
    "organize_pages": lambda src, out: T.organize_pages(src, [4, 3, 3, 1], out),
    "delete_pages": lambda src, out: T.delete_pages(src, [2], out),
    "merge": lambda src, out: T.merge([src, src], out),
    "rotate": lambda src, out: T.rotate(src, 90, out),
    "flatten": flatten,
    "fill_form": lambda src, out: T.fill_form(src, {"name": ""}, out),
    "annotate": _annotated,
    "edit_annotations": _edited,
    "mark_text": lambda src, out: redaction.mark_text(src, ["secret"], out),
    "mark_regions": lambda src, out: redaction.mark_regions(src, [{"page": 1, "box": [72, 88, 200, 104]}], out),
    "apply_redactions": _redacted,
}


@pytest.mark.parametrize("tool", sorted(_TOOLS))
def test_no_write_tool_leaves_a_null_entry(source, tmp_path, tool):
    out = str(tmp_path / f"{tool}.pdf")
    _TOOLS[tool](source, out)
    assert null_entries(out) == []


def test_no_part_split_writes_has_a_null_entry(source, tmp_path):
    reply = T.split(source, str(tmp_path), ranges=["1-2", "3-4"])
    assert [null_entries(part["out"]) for part in reply["parts"]] == [[], []]


def _move_and_empty_the_field(vdoc: VirtualDocument) -> None:
    vdoc.move_pages([3], 0)
    vdoc.set_field_value("name", "")


def _blank_the_title(vdoc: VirtualDocument) -> None:
    values = vdoc.effective_metadata()
    values["title"], values["author"] = "", "Ann"
    vdoc.set_metadata_override(values)


@pytest.mark.parametrize(
    "change",
    [_move_and_empty_the_field, _blank_the_title, lambda vdoc: vdoc.set_metadata_override({})],
    ids=["page move and an emptied field", "details edited", "details removed"],
)
def test_the_apps_save_leaves_no_null_entry(source, tmp_path, change):
    vdoc = VirtualDocument.from_path(source)
    change(vdoc)
    out = str(tmp_path / "saved.pdf")
    PyMuPDFEngine().materialize(vdoc, out)
    assert null_entries(out) == []
