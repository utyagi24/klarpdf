"""M40 — the transform tools: lossless, and physically unable to touch the input.

Two things are being tested and they are not the same thing.

**Losslessness** is asserted with the invariants ``tests/test_materialize.py`` pins for the GUI's
own Save, against the same `A.pdf`/`B.pdf` fixtures: OCR text rides along with a moved page, the
outline re-points at new indices and drops nothing dangling, colliding form fields are renamed
rather than lost. If those hold, the transforms inherited the shared engine correctly — which is the
whole architectural claim, and the reason the tools are thin.

**The safety model** is asserted separately and adversarially, because "agent-driven means untrusted
caller" only means something if the refusals actually fire: writing over the source through a
symlink, through `..`, or through an existing-file path all have to be rejected, and a failed
transform must leave no debris.
"""

from __future__ import annotations

import os

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import annotations as annotation_tools
from klarpdf.mcp_bridge import queries
from klarpdf.mcp_bridge import transforms as T
from tests.conftest import A_TEXT, B_TEXT


def _text(path: str, index: int) -> str:
    doc = fitz.open(path)
    try:
        return doc[index].get_text("text")
    finally:
        doc.close()


def _toc(path: str) -> list:
    doc = fitz.open(path)
    try:
        return doc.get_toc(simple=True)
    finally:
        doc.close()


def _field_names(path: str) -> list[str]:
    doc = fitz.open(path)
    try:
        return [w.field_name for page in doc for w in page.widgets()]
    finally:
        doc.close()


def _pages(path: str) -> int:
    doc = fitz.open(path)
    try:
        return doc.page_count
    finally:
        doc.close()


@pytest.fixture
def out(tmp_path) -> str:
    return str(tmp_path / "out.pdf")


# ---- delete_pages ---------------------------------------------------------------


def test_delete_removes_the_page_and_keeps_the_rest(a_pdf, out):
    result = T.delete_pages(a_pdf, [2], out)
    assert result["pages"] == 2
    assert A_TEXT[0] in _text(out, 0)
    assert A_TEXT[2] in _text(out, 1)


def test_delete_remaps_the_outline_and_drops_dangling_bookmarks(a_pdf, out):
    """The `test_materialize.py` invariant: "Section 1.1" targeted the deleted page, so it goes;
    the survivors point at their NEW 1-based positions and the levels are repaired."""
    T.delete_pages(a_pdf, [2], out)
    assert _toc(out) == [[1, "Chapter 1", 1], [1, "Chapter 2", 2]]


def test_delete_refuses_to_empty_the_document(a_pdf, out):
    with pytest.raises(ValueError, match="every page"):
        T.delete_pages(a_pdf, [1, 2, 3], out)
    assert not os.path.exists(out)


# ---- reorder ---------------------------------------------------------------------


def test_reorder_moves_pages_and_their_text(a_pdf, out):
    T.reorder(a_pdf, [3, 1, 2], out)
    assert A_TEXT[2] in _text(out, 0)
    assert A_TEXT[0] in _text(out, 1)
    assert A_TEXT[1] in _text(out, 2)


def test_reorder_remaps_the_outline_to_follow_its_pages(a_pdf, out):
    T.reorder(a_pdf, [3, 2, 1], out)
    titles = {entry[1]: entry[2] for entry in _toc(out)}
    assert titles["Chapter 1"] == 3  # was page 1, now last
    assert titles["Chapter 2"] == 1  # was page 3, now first


def test_reorder_demands_a_full_permutation(a_pdf, out):
    """A partial list would silently drop pages — which is what delete_pages is for."""
    with pytest.raises(ValueError, match="every page exactly once"):
        T.reorder(a_pdf, [1, 2], out)
    with pytest.raises(ValueError, match="every page exactly once"):
        T.reorder(a_pdf, [1, 1, 2], out)
    assert not os.path.exists(out)


# ---- rotate -----------------------------------------------------------------------


def test_rotate_turns_every_page_by_default(a_pdf, out):
    T.rotate(a_pdf, 90, out)
    doc = fitz.open(out)
    try:
        assert [page.rotation for page in doc] == [90, 90, 90]
    finally:
        doc.close()


def test_rotate_takes_a_page_subset(a_pdf, out):
    T.rotate(a_pdf, 180, out, pages=[2])
    doc = fitz.open(out)
    try:
        assert [page.rotation for page in doc] == [0, 180, 0]
    finally:
        doc.close()


def test_rotation_is_a_delta_not_an_absolute(a_pdf, tmp_path):
    """90 twice is 180 — the verb's meaning, and what keeps an already-rotated scan consistent."""
    once = str(tmp_path / "once.pdf")
    twice = str(tmp_path / "twice.pdf")
    T.rotate(a_pdf, 90, once)
    T.rotate(once, 90, twice)
    doc = fitz.open(twice)
    try:
        assert doc[0].rotation == 180
    finally:
        doc.close()


@pytest.mark.parametrize("degrees", [45, 1, -30, 100])
def test_rotate_rejects_a_non_quarter_turn(a_pdf, out, degrees):
    with pytest.raises(ValueError, match="multiple of 90"):
        T.rotate(a_pdf, degrees, out)


# ---- split --------------------------------------------------------------------------


def test_split_without_ranges_writes_one_file_per_page(a_pdf, tmp_path):
    result = T.split(a_pdf, str(tmp_path))
    assert result["count"] == 3
    for i, part in enumerate(result["parts"]):
        assert _pages(part["out"]) == 1
        assert A_TEXT[i] in _text(part["out"], 0)


def test_split_takes_print_dialog_ranges(a_pdf, tmp_path):
    result = T.split(a_pdf, str(tmp_path), ranges=["1-2", "3-"])
    assert [part["pages"] for part in result["parts"]] == [2, 1]
    assert result["parts"][0]["source_pages"] == [1, 2]
    assert A_TEXT[2] in _text(result["parts"][1]["out"], 0)


def test_split_parts_keep_the_bookmarks_that_landed_in_them(a_pdf, tmp_path):
    """Losslessness survives the extract: page 3 carries "Chapter 2" into its own file."""
    result = T.split(a_pdf, str(tmp_path), ranges=["3"])
    assert [entry[1] for entry in _toc(result["parts"][0]["out"])] == ["Chapter 2"]


def test_split_rejects_an_empty_range(a_pdf, tmp_path):
    """`parse_page_range("")` means *every page* — the right default for a dialog's untouched Pages
    box, and a trap in a split list, where `["1-2", ""]` would quietly make part two the whole
    document. Refused rather than obeyed."""
    with pytest.raises(ValueError, match="every page"):
        T.split(a_pdf, str(tmp_path), ranges=["1-2", ""])


def test_split_rejects_an_empty_list_of_ranges(a_pdf, tmp_path):
    """#521. It wrote nothing and reported success with `parts: []`."""
    parts = tmp_path / "parts"
    parts.mkdir()
    with pytest.raises(ValueError, match="`ranges` is an empty list"):
        T.split(a_pdf, str(parts), ranges=[])
    assert os.listdir(parts) == []


@pytest.mark.parametrize("ranges", [["7"], ["1-2", "5-6"], ["4-"]])
def test_split_refuses_a_page_past_the_end(a_pdf, tmp_path, ranges):
    """#523. `["7"]` on 3 pages wrote page 3 into a file named for page 7, and reported success."""
    from klarpdf.util.page_range import PageRangeError

    parts = tmp_path / "parts"
    parts.mkdir()
    with pytest.raises(PageRangeError, match="past the end"):
        T.split(a_pdf, str(parts), ranges=ranges)
    assert os.listdir(parts) == []


def test_split_rejects_a_nonsense_range(a_pdf, tmp_path):
    from klarpdf.util.page_range import PageRangeError

    with pytest.raises(PageRangeError):
        T.split(a_pdf, str(tmp_path), ranges=["not-a-page"])


def test_split_rejects_a_missing_directory(a_pdf, tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        T.split(a_pdf, str(tmp_path / "nope"))


# ---- extract_pages -----------------------------------------------------------------------


def test_extract_pulls_named_pages_into_one_file(a_pdf, out):
    """The tool that was missing. `split(ranges=["2-3"])` could already produce this file, but it
    is named for cutting a document up and picks its own filename, so an agent asked to *extract*
    did not find it and shelled out to `pdfunite` instead."""
    result = T.extract_pages(a_pdf, [2, 3], out)
    assert result["pages"] == 2  # the OUTPUT's count, not the source's
    assert result["source_pages"] == [2, 3]
    assert _pages(out) == 2
    assert A_TEXT[1] in _text(out, 0)
    assert A_TEXT[2] in _text(out, 1)


def test_extract_writes_pages_in_document_order(a_pdf, out):
    """Asking for [3, 1] extracts pages 1 and 3 in reading order — `reorder` is the tool for
    changing sequence, and quietly doing both here would make neither predictable."""
    T.extract_pages(a_pdf, [3, 1], out)
    assert A_TEXT[0] in _text(out, 0)
    assert A_TEXT[2] in _text(out, 1)


def test_extract_carries_the_bookmarks_of_the_pages_it_took(a_pdf, out):
    T.extract_pages(a_pdf, [3], out)
    assert [entry[1] for entry in _toc(out)] == ["Chapter 2"]


def test_extract_keeps_a_form_field_on_an_extracted_page(a_pdf, out):
    T.extract_pages(a_pdf, [1], out)
    assert _field_names(out) == ["name"]


def test_extract_a_single_page(a_pdf, out):
    T.extract_pages(a_pdf, [2], out)
    assert _pages(out) == 1


def test_extract_rejects_an_empty_selection(a_pdf, out):
    with pytest.raises(ValueError, match="must select something"):
        T.extract_pages(a_pdf, [], out)
    assert not os.path.exists(out)


def test_extract_rejects_an_out_of_range_page(a_pdf, out):
    with pytest.raises(ValueError, match="out of range"):
        T.extract_pages(a_pdf, [99], out)


def test_extract_will_not_write_over_its_input(a_pdf):
    with pytest.raises(ValueError, match="refusing to write over the input"):
        T.extract_pages(a_pdf, [1], a_pdf)


# ---- merge ----------------------------------------------------------------------------


def test_merge_concatenates_in_order(a_pdf, b_pdf, out):
    result = T.merge([a_pdf, b_pdf], out)
    assert result["pages"] == 5
    assert A_TEXT[0] in _text(out, 0)
    assert B_TEXT[0] in _text(out, 3)


def _marked_copy(a_pdf: str, tmp_path) -> str:
    """A.pdf with one highlight on page 1, written by the bridge's own `annotate`."""
    path = str(tmp_path / "A_marked.pdf")
    annotation_tools.annotate(a_pdf, [{"page": 1, "box": [70, 60, 200, 76]}], path)
    return path


def _marks(path: str) -> list[tuple[int, str]]:
    """``(page, id)`` of every annotation in ``path``, as `get_annotations` reports them."""
    return [(m["page"], m["id"]) for m in annotation_tools.get_annotations(path)["annotations"]]


def test_merge_keeps_our_marks_on_every_file_not_only_the_first(a_pdf, out, tmp_path):
    """#493: the pages of every file after the first lost the marks KlarPDF had made on them."""
    marked = _marked_copy(a_pdf, tmp_path)
    T.merge([a_pdf, marked], out)
    assert [page for page, _ in _marks(out)] == [4]


def test_merge_of_a_file_with_itself_gives_each_copy_of_a_mark_its_own_id(a_pdf, out, tmp_path):
    marked = _marked_copy(a_pdf, tmp_path)
    T.merge([marked, marked], out)
    marks = _marks(out)
    assert [page for page, _ in marks] == [1, 4]
    assert marks[0][1] != marks[1][1]


def test_merge_renames_colliding_form_fields_rather_than_dropping_one(a_pdf, b_pdf, out):
    """The `test_materialize.py` dedup invariant. A and B both have a field called `name`; both
    must survive as working fields, cross-checked with a different engine."""
    T.merge([a_pdf, b_pdf], out)
    # pypdf is the second engine this cross-checks with, and it is deliberately absent from the
    # bridge's own lock (M115) — so under the `bridge` job the merge itself is still asserted
    # below, only the cross-engine confirmation is skipped (M115.1).
    pytest.importorskip("pypdf", reason="the bridge lock has no pypdf; it is a dev cross-check")
    names = _field_names(out)
    assert len(names) == 2 and len(set(names)) == 2
    assert any(n == "name" for n in names)
    assert all(n.startswith("name") for n in names)

    from pypdf import PdfReader

    fields = PdfReader(out).get_fields()
    assert fields is not None and len(fields) == 2


def test_a_page_move_writes_no_null_document_details(tmp_path, out):
    """#516. `reorder` of a file with no details wrote all nine details as `null`."""
    src = str(tmp_path / "bare.pdf")
    doc = fitz.open()
    for i in range(2):
        doc.new_page().insert_text((72, 100), f"Page {i + 1}")
    doc.save(src)
    doc.close()

    T.reorder(src, [2, 1], out)
    with fitz.open(out) as result:
        assert result.xref_get_key(-1, "Info")[0] == "null"  # no Info dict is made at all

    pypdf = pytest.importorskip("pypdf", reason="the bridge lock has no pypdf; it is a dev cross-check")
    assert pypdf.PdfReader(out).metadata is None


def test_merge_needs_at_least_two_documents(a_pdf, out):
    with pytest.raises(ValueError, match="at least two"):
        T.merge([a_pdf], out)


# ---- fill_form ---------------------------------------------------------------------------


def test_fill_form_writes_the_value_and_keeps_the_field_editable(a_pdf, out):
    T.fill_form(a_pdf, {"name": "Ada Lovelace"}, out)
    doc = fitz.open(out)
    try:
        widgets = [w for page in doc for w in page.widgets()]
        assert len(widgets) == 1  # still a widget, not baked away
        assert widgets[0].field_value == "Ada Lovelace"
    finally:
        doc.close()


def test_fill_form_clears_a_field_without_a_null_appearance(a_pdf, out, tmp_path):
    """#512. An emptied field carried `/AP null`, and pypdf could not fill the form again."""
    T.fill_form(a_pdf, {"name": ""}, out)
    doc = fitz.open(out)
    try:
        page = doc[0]
        (widget,) = page.widgets()
        assert widget.field_value == ""
        assert "AP" not in doc.xref_get_keys(widget.xref)
    finally:
        doc.close()

    pypdf = pytest.importorskip("pypdf", reason="the bridge lock has no pypdf; it is a dev cross-check")
    writer = pypdf.PdfWriter(clone_from=out)
    writer.update_page_form_field_values(writer.pages[0], {"name": "again"})
    refilled = str(tmp_path / "refilled.pdf")
    writer.write(refilled)
    assert pypdf.PdfReader(refilled).get_fields()["name"]["/V"] == "again"


@pytest.fixture
def every_kind_of_field_pdf(tmp_path) -> str:
    """A form with one field of each kind, each with a value, and one more text field that the
    tests below leave out of the list."""
    path = str(tmp_path / "kinds.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for name, kind, rect, value, choices in (
        ("name", fitz.PDF_WIDGET_TYPE_TEXT, (72, 72, 300, 92), "Alice", None),
        ("agree", fitz.PDF_WIDGET_TYPE_CHECKBOX, (72, 110, 90, 128), True, None),
        ("size", fitz.PDF_WIDGET_TYPE_RADIOBUTTON, (72, 140, 90, 158), False, None),
        ("city", fitz.PDF_WIDGET_TYPE_COMBOBOX, (72, 170, 300, 190), "Paris", ["Paris", "Rome"]),
        ("pick", fitz.PDF_WIDGET_TYPE_LISTBOX, (72, 200, 300, 260), "Rome", ["Paris", "Rome"]),
        ("other", fitz.PDF_WIDGET_TYPE_TEXT, (72, 280, 300, 300), "keep me", None),
    ):
        widget = fitz.Widget()
        widget.field_name, widget.field_type, widget.rect = name, kind, fitz.Rect(*rect)
        if choices:
            widget.choice_values = choices
        widget.field_value = value
        page.add_widget(widget)
    doc.save(path)
    doc.close()
    # PyMuPDF cannot tick a lone radio button as it adds it, so the fill ticks it.
    ticked = str(tmp_path / "kinds_ticked.pdf")
    T.fill_form(path, {"size": True}, ticked)
    return ticked


def _values(path: str) -> dict[str, object]:
    return {field["name"]: field["value"] for field in queries.form_fields(path)}


def test_fill_form_null_empties_every_kind_of_field(every_kind_of_field_pdf, out):
    """#519. `null` kept each field's old value, and the reply listed the field under `filled`."""
    assert _values(every_kind_of_field_pdf) == {
        "name": "Alice", "agree": "Yes", "size": "Yes", "city": "Paris", "pick": "Rome", "other": "keep me",
    }
    emptied = ["agree", "city", "name", "pick", "size"]
    reply = T.fill_form(every_kind_of_field_pdf, dict.fromkeys(emptied), out)
    assert reply["filled"] == emptied
    assert _values(out) == {
        "name": "", "agree": "Off", "size": "Off", "city": "", "pick": "", "other": "keep me",
    }


def test_fill_form_rejects_an_unknown_field(a_pdf, out):
    """A typo that writes nothing and reports success is the worst outcome, so it is an error."""
    with pytest.raises(ValueError, match="no such form field"):
        T.fill_form(a_pdf, {"nmae": "typo"}, out)
    assert not os.path.exists(out)


def test_a_boolean_ticks_a_checkbox_whatever_its_export_value_is(awkward_form_pdf, out):
    """The convenience TC-002 found working and undocumented: a caller sends ``True`` and the
    widget's own on-state is written — ``"2"`` here, not the ``"Yes"`` a guess would produce.
    `get_form_fields` now reports it too, so the explicit route works as well."""
    T.fill_form(awkward_form_pdf, {"married": True}, out)
    doc = fitz.open(out)
    try:
        page = doc[0]
        values = {w.field_name: w.field_value for w in page.widgets()}
        assert values["married"] == "2"
    finally:
        doc.close()


def test_the_explicit_export_value_ticks_it_too(awkward_form_pdf, out):
    T.fill_form(awkward_form_pdf, {"married": "2"}, out)
    doc = fitz.open(out)
    try:
        page = doc[0]
        assert {w.field_name: w.field_value for w in page.widgets()}["married"] == "2"
    finally:
        doc.close()


# ---- fill_form on an XFA form (TC-002 ISSUE 3) ---------------------------------------------


def test_an_ordinary_form_says_nothing_about_xfa(a_pdf, out):
    result = T.fill_form(a_pdf, {"name": "Ada"}, out)
    assert "xfa" not in result and "warnings" not in result


def test_filling_a_static_xfa_form_warns_that_its_datasets_packet_is_stale(static_xfa_pdf, out):
    """The fill writes the AcroForm widgets and leaves the XFA ``datasets`` packet byte-identical,
    so the file asserts two different things. The owner's decision (2026-08-15) is to report that
    rather than resolve it, so what the bridge owes the caller is that they are told."""
    result = T.fill_form(static_xfa_pdf, {"remarks": "filled through the bridge"}, out)
    assert result["xfa"] == {"present": True, "dynamic": False, "datasets_updated": False}
    assert "datasets" in result["warnings"][0]
    assert "static" in result["warnings"][0]

    doc = fitz.open(out)
    try:
        page = doc[0]
        values = {w.field_name: w.field_value for w in page.widgets()}
        assert values["remarks"] == "filled through the bridge"   # the widgets really were filled
    finally:
        doc.close()


def test_a_dynamic_xfa_form_is_called_out_as_the_case_that_renders_wrong(dynamic_xfa_pdf, out):
    """The case TC-002 flagged as untested and the likeliest hard failure: Acrobat builds a dynamic
    form's pages from the XFA template, so filling only the AcroForm side can leave it *looking*
    empty as well as reading empty. The warning has to distinguish the two — a caller told "static"
    can pass the file on, and a caller told "dynamic" must check it first."""
    result = T.fill_form(dynamic_xfa_pdf, {"remarks": "filled"}, out)
    assert result["xfa"]["dynamic"] is True
    assert "dynamic" in result["warnings"][0] and "Acrobat" in result["warnings"][0]


def test_the_datasets_packet_is_left_untouched_rather_than_half_written(static_xfa_pdf, out):
    """Reporting is the whole behaviour: nothing writes a partial XFA data island."""
    before = _xfa_datasets(static_xfa_pdf)
    T.fill_form(static_xfa_pdf, {"remarks": "filled"}, out)
    assert _xfa_datasets(out) == before


def _xfa_datasets(path: str) -> bytes:
    """The bytes of the document's XFA ``datasets`` packet."""
    import re

    doc = fitz.open(path)
    try:
        _kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/XFA")
        packets = {n: int(x) for n, x in re.findall(r"\((.*?)\)\s*(\d+)\s+0\s+R", value)}
        return doc.xref_stream(packets["datasets"])
    finally:
        doc.close()


# ---- flatten ------------------------------------------------------------------------------


def test_flatten_bakes_the_field_away_but_keeps_the_text(a_pdf, out):
    filled = os.path.join(os.path.dirname(out), "filled.pdf")
    T.fill_form(a_pdf, {"name": "BAKED-VALUE"}, filled)
    T.flatten(filled, out)

    doc = fitz.open(out)
    try:
        assert [w for page in doc for w in page.widgets()] == []  # no editable widgets left
        assert "BAKED-VALUE" in doc[0].get_text("text")  # the value is now page content
        assert A_TEXT[0] in doc[0].get_text("text")  # the original text layer survives
    finally:
        doc.close()


# ---- export_images ---------------------------------------------------------------------------


def test_export_images_writes_one_file_per_page(a_pdf, tmp_path):
    result = T.export_images(a_pdf, str(tmp_path), dpi=36)
    assert result["count"] == 3
    for written in result["files"]:
        assert os.path.getsize(written) > 0
        assert written.endswith(".png")


def test_export_images_takes_a_page_subset_and_a_format(a_pdf, tmp_path):
    result = T.export_images(a_pdf, str(tmp_path), pages=[2], dpi=36, fmt="jpg")
    assert result["count"] == 1
    assert result["files"][0].endswith(".jpg")


def test_export_images_rejects_a_bad_format(a_pdf, tmp_path):
    with pytest.raises(ValueError, match="png or jpg"):
        T.export_images(a_pdf, str(tmp_path), fmt="webp")


def test_export_images_will_not_clobber_without_permission(a_pdf, tmp_path):
    T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36)
    with pytest.raises(ValueError, match="already exists"):
        T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36)
    T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36, overwrite=True)  # allowed when asked


# ---- M99: cropping the export to a region ----------------------------------------------------


def _png_size(path: str) -> tuple[int, int]:
    """Width/height straight out of the PNG IHDR — no image library needed for a 24-byte read."""
    import struct

    with open(path, "rb") as handle:
        header = handle.read(24)
    assert header[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", header[16:24])


def test_export_clip_crops_every_page_to_the_region(a_pdf, tmp_path):
    result = T.export_images(a_pdf, str(tmp_path), dpi=72, clip=[0, 0, 200, 100])
    assert result["count"] == 3
    assert result["clip"] == [0.0, 0.0, 200.0, 100.0]
    for written in result["files"]:
        assert _png_size(written) == (200, 100)


def test_export_without_a_clip_is_unchanged(a_pdf, tmp_path):
    """`clip=None` must be the identity — the whole page, exactly as before M99."""
    os.makedirs(tmp_path / "a")
    os.makedirs(tmp_path / "b")
    plain = T.export_images(a_pdf, str(tmp_path / "a"), pages=[1], dpi=72)
    explicit = T.export_images(a_pdf, str(tmp_path / "b"), pages=[1], dpi=72, clip=None)
    with open(plain["files"][0], "rb") as one, open(explicit["files"][0], "rb") as two:
        assert one.read() == two.read()
    assert plain["clip"] is None


def test_a_clip_that_overhangs_any_page_writes_nothing(a_pdf, tmp_path):
    """Validated for the whole set **before** the first file is written.

    The failure this prevents is the partial one: a clip legal on pages 1-2 and off the edge of
    page 3 would otherwise raise having already left two files on disk, so a caller that handled
    the error still has half an export to clean up. Page sizes vary within real documents, which is
    what makes this reachable rather than theoretical.
    """
    import pymupdf as fitz

    mixed = str(tmp_path / "mixed.pdf")
    doc = fitz.open()
    doc.new_page(width=600, height=800)
    doc.new_page(width=200, height=800)  # narrower — a 300-wide clip runs off it
    doc.save(mixed)
    doc.close()

    out_dir = tmp_path / "out"
    os.makedirs(out_dir)
    with pytest.raises(ValueError, match="outside page 2"):
        T.export_images(mixed, str(out_dir), dpi=36, clip=[0, 0, 300, 100])
    assert os.listdir(out_dir) == []


# ---- the safety model, tested adversarially -------------------------------------------------


ALL_TRANSFORMS = [
    ("delete_pages", lambda src, out: T.delete_pages(src, [1], out)),
    ("reorder", lambda src, out: T.reorder(src, [3, 2, 1], out)),
    ("rotate", lambda src, out: T.rotate(src, 90, out)),
    ("fill_form", lambda src, out: T.fill_form(src, {"name": "x"}, out)),
    ("flatten", T.flatten),
]


@pytest.mark.parametrize("name, run", ALL_TRANSFORMS, ids=[n for n, _ in ALL_TRANSFORMS])
def test_no_transform_will_write_over_its_input(a_pdf, name, run):
    before = open(a_pdf, "rb").read()
    with pytest.raises(ValueError, match="refusing to write over the input"):
        run(a_pdf, a_pdf)
    assert open(a_pdf, "rb").read() == before


@pytest.mark.parametrize("name, run", ALL_TRANSFORMS, ids=[n for n, _ in ALL_TRANSFORMS])
def test_every_transform_leaves_the_source_byte_identical(a_pdf, tmp_path, name, run):
    """The verification-matrix item: "every write tool leaves the input file byte-identical"."""
    before = open(a_pdf, "rb").read()
    run(a_pdf, str(tmp_path / f"{name}.pdf"))
    assert open(a_pdf, "rb").read() == before


def test_the_source_cannot_be_smuggled_in_through_a_relative_path(a_pdf, out):
    """A string compare would miss `dir/../A.pdf`; `normalize_path` does not."""
    sneaky = os.path.join(os.path.dirname(a_pdf), "sub", "..", os.path.basename(a_pdf))
    os.makedirs(os.path.join(os.path.dirname(a_pdf), "sub"), exist_ok=True)
    with pytest.raises(ValueError, match="refusing to write over the input"):
        T.delete_pages(a_pdf, [1], sneaky)


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink semantics")
def test_the_source_cannot_be_smuggled_in_through_a_symlink_posix_only(a_pdf, tmp_path):
    link = str(tmp_path / "link.pdf")
    os.symlink(a_pdf, link)
    with pytest.raises(ValueError, match="refusing to write over the input"):
        T.delete_pages(a_pdf, [1], link)


def test_merge_will_not_write_over_any_of_its_inputs(a_pdf, b_pdf):
    with pytest.raises(ValueError, match="refusing to write over the input"):
        T.merge([a_pdf, b_pdf], b_pdf)  # the *second* input, not just the first


def test_an_existing_target_is_not_clobbered_without_permission(a_pdf, tmp_path):
    target = tmp_path / "existing.pdf"
    target.write_bytes(b"do not lose me")
    with pytest.raises(ValueError, match="already exists"):
        T.delete_pages(a_pdf, [1], str(target))
    assert target.read_bytes() == b"do not lose me"

    T.delete_pages(a_pdf, [1], str(target), overwrite=True)
    assert target.read_bytes() != b"do not lose me"


def test_a_target_directory_is_rejected(a_pdf, tmp_path):
    with pytest.raises(ValueError, match="is a directory"):
        T.delete_pages(a_pdf, [1], str(tmp_path))


def test_a_missing_output_directory_is_rejected(a_pdf, tmp_path):
    with pytest.raises(ValueError, match="output directory"):
        T.delete_pages(a_pdf, [1], str(tmp_path / "nope" / "out.pdf"))


def test_a_transform_survives_a_transient_lock_on_its_temp(a_pdf, tmp_path, monkeypatch):
    """The transform write path goes through M38.5's `atomic_replace`, not a bare `os.replace`.

    Same Windows race as the GUI's Save: the rename needs exclusive access to both paths, and an
    antivirus scanner holding the just-written temp fails a write that would succeed 200 ms later.
    Two write paths in one codebase should not disagree about that.
    """
    from klarpdf.util import atomic

    calls: list[int] = []
    real = os.replace

    def flaky(src, dst):
        calls.append(1)
        if len(calls) <= 2:
            raise PermissionError(5, "Access is denied")
        return real(src, dst)

    monkeypatch.setattr(atomic.time, "sleep", lambda _s: None)
    monkeypatch.setattr(atomic.os, "replace", flaky)

    out = tmp_path / "locked.pdf"
    T.delete_pages(a_pdf, [1], str(out))

    assert out.exists()
    assert len(calls) == 3  # retried past the lock rather than failing the transform


def test_a_failed_write_leaves_no_debris(a_pdf, tmp_path, monkeypatch):
    """The temp-then-rename exists so a caller can never read back a half-written PDF."""
    from klarpdf.model.edit_engine import PyMuPDFEngine

    def boom(self, vdoc, out_path):
        with open(out_path, "wb") as handle:
            handle.write(b"%PDF-partial")  # a real materialise had started writing
        raise RuntimeError("engine exploded")

    monkeypatch.setattr(PyMuPDFEngine, "materialize", boom)
    target_dir = tmp_path / "dest"  # a directory of its own, so the fixture PDF is not in the glob
    target_dir.mkdir()
    out = target_dir / "out.pdf"
    with pytest.raises(RuntimeError, match="engine exploded"):
        T.delete_pages(a_pdf, [1], str(out))

    assert not out.exists()
    assert list(target_dir.iterdir()) == []  # and no orphaned temp either


# ---- TC-002 retest (2026-08-15): the three defects the review found in M94's own new surface ----


@pytest.mark.parametrize("value, written", [
    (True, "2"), (False, "Off"), ("2", "2"), ("Off", "Off"), ("Yes", "2"), (None, "Off"),
])
def test_every_accepted_way_to_set_a_checkbox_still_works(awkward_form_pdf, out, value, written):
    """The convenience is the point and must survive the validation: a boolean, the widget's own
    export value, and the boolean *words* PyMuPDF resolves all keep working."""
    T.fill_form(awkward_form_pdf, {"married": value}, out)
    doc = fitz.open(out)
    try:
        page = doc[0]
        assert {w.field_name: w.field_value for w in page.widgets()}["married"] == written
    finally:
        doc.close()


@pytest.mark.parametrize("typo", ["3", "Of", "ticked", 1])
def test_a_state_the_button_does_not_have_is_an_error_not_a_silent_clear(
    awkward_form_pdf, out, typo
):
    """NEW ISSUE 8. `fill_form` already refuses an unknown field *name* — "a typo that writes
    nothing and reports success is the worst outcome here" — and the guarantee stopped one argument
    short. An unrecognised state resolved as falsy and wrote `Off`, so asking to tick a box with
    `"3"` on a form whose states are `"1"` and `"2"` **cleared** it and listed the field under
    `filled`. Worse than the no-op the name check exists to prevent: a wrong answer, reported as
    success.

    `"Of"` is in here deliberately. It lands on `Off` today, which is what the caller meant — but
    by falling down the same silent path that mishandles `"3"`, and one wrong input working by luck
    is what makes the other hard to see (owner decision, 2026-08-16).
    """
    with pytest.raises(ValueError, match="is not a state of the button field"):
        T.fill_form(awkward_form_pdf, {"married": typo}, out)
    assert not os.path.exists(out)          # and nothing was written


def test_the_error_names_the_states_the_widget_actually_accepts(awkward_form_pdf, out):
    """Mirroring the field-name error, which lists the valid names: an error a caller can act on
    beats one that only says no."""
    with pytest.raises(ValueError, match=r"\['2', 'Off'\]"):
        T.fill_form(awkward_form_pdf, {"married": "3"}, out)


def test_a_text_field_still_takes_any_string(awkward_form_pdf, out):
    """Only buttons are checked. A text field accepts arbitrary text by definition, and validating
    it would break the tool's main job."""
    T.fill_form(awkward_form_pdf, {"remarks": "3"}, out)
    doc = fitz.open(out)
    try:
        assert {w.field_name: w.field_value for w in doc[0].widgets()}["remarks"] == "3"
    finally:
        doc.close()


def test_filling_a_read_only_field_is_allowed_but_reported(awkward_form_pdf, out):
    """NEW ISSUE 9. The caller may mean it — stamping a value into a field a person may not edit is
    a legitimate thing to want. Doing it without a word is not, now that the server reads the flag
    and reports it in `get_form_fields`."""
    result = T.fill_form(awkward_form_pdf, {"plumbing": "stamped"}, out)
    assert os.path.exists(result["out"])
    assert "plumbing" in "\n".join(result["warnings"])
    assert "read-only" in "\n".join(result["warnings"])


def test_filling_ordinary_fields_says_nothing_about_read_only(awkward_form_pdf, out):
    result = T.fill_form(awkward_form_pdf, {"remarks": "ordinary"}, out)
    assert "warnings" not in result


def test_the_read_only_warning_joins_the_xfa_one_rather_than_replacing_it(static_xfa_pdf, out):
    """Two warning sources, one key. A plain `**` merge would keep whichever was built last."""
    result = T.fill_form(static_xfa_pdf, {"plumbing": "stamped", "remarks": "x"}, out)
    assert len(result["warnings"]) == 2
    assert any("XFA" in w for w in result["warnings"])
    assert any("read-only" in w for w in result["warnings"])


def test_the_states_order_is_stable_across_a_round_trip(awkward_form_pdf, out):
    """NEW ISSUE 10. The order used to come from the `/AP/N` dictionary, which a write rebuilds —
    the same widget reported `["2", "Off"]` before a fill and `["Off", "2"]` after one, so a field
    changed under a round-trip that changed nothing about the widget."""
    before = {f["name"]: f for f in queries.form_fields(awkward_form_pdf)}["married"]
    T.fill_form(awkward_form_pdf, {"married": True}, out)
    after = {f["name"]: f for f in queries.form_fields(out)}["married"]
    assert before["states"] == after["states"] == ["2", "Off"]   # on-state first, then the rest
    assert before["states"][0] == before["on_state"]


# ---- M104 / TC-008 Finding 1: filenames that do not collide with themselves -------------------


def test_a_single_page_export_still_carries_its_page_number(a_pdf, tmp_path):
    """The scheme used to be `<stem>.png` for one page and `<stem>-3.png` for several. Non-uniform,
    and a caller could not predict a filename without knowing how many pages came back."""
    result = T.export_images(a_pdf, str(tmp_path), pages=[2], dpi=36)
    assert [os.path.basename(f) for f in result["files"]] == ["A-2.png"]


def test_two_clips_of_one_page_land_in_one_directory(a_pdf, tmp_path):
    """**The TC-008 deliverable.** Two ID cards off one page is the use `clip` was added for, and
    the naming scheme was at odds with it: both wanted `<stem>.png`, so the second call hit the
    no-clobber refusal and the workarounds were a directory per region or `overwrite: true`, which
    destroys the first card. The refusal was right; the names were wrong."""
    front = T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36,
                            clip=[0, 0, 200, 100], name="card_front")
    back = T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36,
                           clip=[0, 100, 200, 200], name="card_back")
    written = sorted(os.path.basename(f) for f in front["files"] + back["files"])
    assert written == ["card_back-1.png", "card_front-1.png"]
    assert all(os.path.getsize(f) > 0 for f in front["files"] + back["files"])


def test_the_no_clobber_check_still_sees_the_names_that_will_be_written(a_pdf, tmp_path):
    """A predictor that disagreed with the writer would pass the check on a name the writer then
    overwrote — this function's own failure mode, wearing the writer's clothes."""
    T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36, name="card")
    with pytest.raises(ValueError, match="already exists"):
        T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36, name="card")
    T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36, name="card", overwrite=True)


@pytest.mark.parametrize(
    "name, match",
    [
        ("../escape", "plain filename stem"),
        ("a/b", "plain filename stem"),
        ("..", "plain filename stem"),
        ("", "is empty"),
        ("   ", "is empty"),
        ("card.png", "carries an extension"),
    ],
)
def test_a_name_cannot_be_a_path(a_pdf, tmp_path, name, match):
    """`name` is joined onto `out_dir`, so left alone `../../etc/passwd` would walk out of it and
    around `--allow-root`. Refused rather than sanitised: quietly rewriting a name hands back a
    file under a different one than was asked for."""
    with pytest.raises(ValueError, match=match):
        T.export_images(a_pdf, str(tmp_path), pages=[1], dpi=36, name=name)
    assert [f for f in os.listdir(tmp_path) if f.endswith(".png")] == []


def test_the_app_export_keeps_the_filename_the_user_typed(a_pdf, tmp_path):
    """The model function is shared with Export ▸ Images, where the name comes from a save dialog.
    Turning `report.png` into `report-1.png` behind the user would be its own small betrayal, so
    `number_all` defaults off and only the bridge passes it."""
    from klarpdf.mcp_bridge.queries import open_document
    from klarpdf.model.export import export_page_images

    target = str(tmp_path / "report.png")
    with open_document(a_pdf) as vdoc:
        assert export_page_images(vdoc, [0], target, dpi=36) == [target]


# ---- the write mode, from this side (M116) -------------------------------------------


def test_no_transform_here_appends_to_its_input(a_pdf, b_pdf, tmp_path):
    """M116 gave the shared engine a third route — a save that only *adds* marks appends to the
    file it was given instead of rewriting it — and the core is reached by two consumers, so the
    question "did that change what a bridge tool writes?" has to be asked from this side rather
    than inferred from the app's.

    The answer is no, and structurally: not one tool in this module makes a purely additive edit.
    Every one of them rotates, fills, redacts, flattens or changes the page set, and each of those
    is refused by :meth:`VirtualDocument.edits_are_additive` for its own reason. So every output
    here is still a full rewrite, which is what the black-box check below asserts — an appended
    file *begins* with its source, byte for byte, and none of these may.

    ``annotate`` (M101) is the tool that will append, and it is deliberately not in this list.
    """
    from klarpdf.mcp_bridge import redaction

    source = open(a_pdf, "rb").read()
    writes = {
        "delete_pages": lambda o: T.delete_pages(a_pdf, [2], o),
        "reorder": lambda o: T.reorder(a_pdf, [3, 1, 2], o),
        "rotate": lambda o: T.rotate(a_pdf, 90, o),
        "extract_pages": lambda o: T.extract_pages(a_pdf, [1, 2, 3], o),
        "merge": lambda o: T.merge([a_pdf, b_pdf], o),
        "fill_form": lambda o: T.fill_form(a_pdf, {"name": "typed"}, o),
        "flatten": lambda o: T.flatten(a_pdf, o),
        "redact_text": lambda o: redaction.redact_text(a_pdf, "ALPHA-one-A1", o),
    }
    for name, run in writes.items():
        out_path = str(tmp_path / f"{name}.pdf")
        run(out_path)
        written = open(out_path, "rb").read()
        assert written[: len(source)] != source, f"{name} appended to its input"


# ---- outlines whose destinations are named (M138.4 / TC-022) -------------------


@pytest.fixture
def fit_outline_pdf(tmp_path) -> str:
    """A document whose 3-entry outline uses `/Dest [<page> 0 R /Fit]` — the InDesign shape.

    Shares its construction with `tests/test_toc_remap.py`; both are needed because the model test
    proves the remap and this one proves the tools a caller actually reaches.
    """
    path = str(tmp_path / "fitoutline.pdf")
    doc = fitz.open()
    for i in range(6):
        doc.new_page().insert_text((72, 72), f"PAGE {i + 1}", fontsize=20)
    items = [(doc.get_new_xref(), title, target)
             for title, target in (("Chapter One", 2), ("Chapter Two", 4), ("Chapter Three", 5))]
    root = doc.get_new_xref()
    for i, (xref, title, target) in enumerate(items):
        nxt = f"/Next {items[i + 1][0]} 0 R" if i + 1 < len(items) else ""
        prv = f"/Prev {items[i - 1][0]} 0 R" if i else ""
        doc.update_object(xref, f"<< /Title ({title}) /Parent {root} 0 R {prv} {nxt} "
                                f"/Dest [ {doc.page_xref(target)} 0 R /Fit ] >>")
    doc.update_object(root, f"<< /Type /Outlines /First {items[0][0]} 0 R "
                            f"/Last {items[-1][0]} 0 R /Count {len(items)} >>")
    doc.xref_set_key(doc.pdf_catalog(), "Outlines", f"{root} 0 R")
    doc.save(path)
    doc.close()
    return path


def _outline_of(path):
    doc = fitz.open(path)
    toc = doc.get_toc()
    doc.close()
    return toc


def test_reorder_keeps_named_outline_destinations_pointing_somewhere(fit_outline_pdf, tmp_path):
    """TC-022: every page-moving tool wrote bookmarks with no destination at all. They stayed in
    the outline, so a count looked right — `get_outline` then filtered the dead ones and reported
    2 of 39 on a real annual report, with nothing in any reply mentioning it."""
    out = str(tmp_path / "reordered.pdf")
    T.reorder(fit_outline_pdf, [6, 5, 4, 3, 2, 1], out)
    toc = _outline_of(out)
    assert len(toc) == 3
    assert not [e for e in toc if e[2] < 1]
    assert {title: page for _lvl, title, page in toc} == {
        "Chapter One": 4, "Chapter Two": 2, "Chapter Three": 1}


def test_merge_keeps_them_too(fit_outline_pdf, a_pdf, tmp_path):
    """The tool TC-022 ran first, and the one where the loss is largest — a merged annual report
    came back with 156 pages and no working navigation.

    `a_pdf` carries its own three-entry outline, which M138.5 now carries through as well, so the
    named destinations under test are the first three entries rather than the whole outline.
    """
    out = str(tmp_path / "merged.pdf")
    T.merge([fit_outline_pdf, a_pdf], out)
    toc = _outline_of(out)
    assert not [e for e in toc if e[2] < 1]
    named = {title: page for _lvl, title, page in toc if title.startswith("Chapter ")}
    assert {k: v for k, v in named.items() if k in
            ("Chapter One", "Chapter Two", "Chapter Three")} == {
        "Chapter One": 3, "Chapter Two": 5, "Chapter Three": 6}


def test_extract_pages_keeps_the_ones_it_takes(fit_outline_pdf, tmp_path):
    """And still drops the bookmarks whose target is not in the extract, which is the behaviour the
    fix must not loosen while making the survivors work."""
    out = str(tmp_path / "extracted.pdf")
    T.extract_pages(fit_outline_pdf, [3, 5, 6], out)
    toc = _outline_of(out)
    assert not [e for e in toc if e[2] < 1]
    assert {title: page for _lvl, title, page in toc} == {
        "Chapter One": 1, "Chapter Two": 2, "Chapter Three": 3}


def test_get_outline_reads_back_what_the_transform_wrote(fit_outline_pdf, tmp_path):
    """The end-to-end shape a caller sees: the write tool and the read tool have to agree, and it
    was their disagreement that made the loss look like a smaller one than it was."""
    out = str(tmp_path / "rot.pdf")
    T.reorder(fit_outline_pdf, [6, 5, 4, 3, 2, 1], out)
    assert len(queries.outline(out)) == 3


# ---- merge carries every document's outline (M138.5 / TC-023) ------------------


def _outlined(tmp_path, name, pages, entries) -> str:
    path = str(tmp_path / name)
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"{name} {i + 1}", fontsize=18)
    doc.set_toc(entries)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def outlined_pair(tmp_path):
    """Two documents that *both* have an outline — the case TC-022's fixtures could not cover,
    because its second document had none to lose."""
    return (_outlined(tmp_path, "one.pdf", 4, [[1, "F-One", 1], [2, "F-One-a", 2], [1, "F-Two", 3]]),
            _outlined(tmp_path, "two.pdf", 3, [[1, "S-One", 1], [1, "S-Two", 2], [2, "S-Two-a", 3]]))


def test_merge_keeps_the_second_documents_outline(outlined_pair, tmp_path):
    """TC-023: `merge` returned the first document's outline and discarded every later one, so a
    175-page annual report carrying 223 bookmarks eight levels deep merged into anything lost all
    223 — while its 281 links were re-pointed perfectly in the same call."""
    first, second = outlined_pair
    out = str(tmp_path / "merged.pdf")
    T.merge([first, second], out)
    assert [(lvl, title, page) for lvl, title, page in _outline_of(out)] == [
        (1, "F-One", 1), (2, "F-One-a", 2), (1, "F-Two", 3),
        (1, "S-One", 5), (1, "S-Two", 6), (2, "S-Two-a", 7),
    ]


def test_merge_order_decides_which_offset_each_outline_gets(outlined_pair, tmp_path):
    """The reverse order is what ruled out "the second document had nothing to lose" as an
    explanation, so it is worth pinning as well as the forward one."""
    first, second = outlined_pair
    out = str(tmp_path / "reversed.pdf")
    T.merge([second, first], out)
    assert [(lvl, title, page) for lvl, title, page in _outline_of(out)] == [
        (1, "S-One", 1), (1, "S-Two", 2), (2, "S-Two-a", 3),
        (1, "F-One", 4), (2, "F-One-a", 5), (1, "F-Two", 6),
    ]


def test_a_three_way_merge_carries_all_three(tmp_path):
    """TC-023 established the rule on two-document merges and said explicitly that documents 3..n
    were *inferred, not measured*. Measured here."""
    a = _outlined(tmp_path, "a.pdf", 2, [[1, "A", 1]])
    b = _outlined(tmp_path, "b.pdf", 3, [[1, "B", 2]])
    c = _outlined(tmp_path, "c.pdf", 2, [[1, "C", 1]])
    out = str(tmp_path / "three.pdf")
    T.merge([a, b, c], out)
    assert [(title, page) for _lvl, title, page in _outline_of(out)] == [
        ("A", 1), ("B", 4), ("C", 6)]


def test_merge_keeps_a_document_with_no_outline_out_of_the_way(outlined_pair, tmp_path):
    """A source with nothing to contribute must contribute nothing — not a gap, not a stray level.

    Built here rather than reusing `a_pdf`, which has an outline of its own: a fixture that only
    *looks* outline-less would make this assert the opposite of what it says.
    """
    first, _second = outlined_pair
    plain = str(tmp_path / "plain.pdf")
    doc = fitz.open()
    for i in range(2):
        doc.new_page().insert_text((72, 72), f"PLAIN {i + 1}", fontsize=18)
    doc.save(plain)
    doc.close()
    assert not _outline_of(plain), "the fixture is meant to have no outline"

    out = str(tmp_path / "withblank.pdf")
    T.merge([plain, first], out)
    assert [(lvl, title, page) for lvl, title, page in _outline_of(out)] == [
        (1, "F-One", 3), (2, "F-One-a", 4), (1, "F-Two", 5)]


# ---- a destination's in-page position survives the bridge's tools (M150, #373) ----


@pytest.fixture
def positioned_outline_pdf(tmp_path) -> str:
    """Six Letter pages with three bookmarks, each naming a *spot* in a different form.

    The forms are chosen for what they cost today: ``get_toc`` reports ``/XYZ null top`` with no
    position at all and ``/FitH`` as an unwritable ``view`` string, so before M150 both came back
    as the top of the page — 467 of the corpus's 886 positioned bookmarks between them.
    """
    path = str(tmp_path / "positioned.pdf")
    doc = fitz.open()
    for i in range(6):
        doc.new_page(width=612, height=792).insert_text((72, 72), f"PAGE {i + 1}", fontsize=20)
    spec = [("Exact", 1, "/XYZ 40 600 0"), ("NoLeft", 3, "/XYZ null 500 null"),
            ("Band", 4, "/FitH 200")]
    items = [(doc.get_new_xref(), title, target, tail) for title, target, tail in spec]
    root = doc.get_new_xref()
    for i, (xref, title, target, tail) in enumerate(items):
        nxt = f"/Next {items[i + 1][0]} 0 R" if i + 1 < len(items) else ""
        prv = f"/Prev {items[i - 1][0]} 0 R" if i else ""
        doc.update_object(xref, f"<< /Title ({title}) /Parent {root} 0 R {prv} {nxt} "
                                f"/Dest [ {doc.page_xref(target)} 0 R {tail} ] >>")
    doc.update_object(root, f"<< /Type /Outlines /First {items[0][0]} 0 R "
                            f"/Last {items[-1][0]} 0 R /Count {len(items)} >>")
    doc.xref_set_key(doc.pdf_catalog(), "Outlines", f"{root} 0 R")
    doc.save(path)
    doc.close()
    return path


def _destinations_of(path) -> dict:
    """``{bookmark title: its destination tail}`` — what the file says, not what a reader guesses."""
    from klarpdf.model.destinations import (
        outline_item_xrefs,
        page_index_map,
        read_destination,
    )

    doc = fitz.open(path)
    try:
        pages = page_index_map(doc)
        return {
            doc.xref_get_key(x, "Title")[1]: (
                lambda d: None if d is None else d.tail
            )(read_destination(doc, x, pages))
            for x in outline_item_xrefs(doc)
        }
    finally:
        doc.close()


def test_reorder_keeps_every_bookmarks_in_page_position(positioned_outline_pdf, tmp_path):
    """#373 through the bridge: the app and the tools share one save path, so the fix has to be
    checked at both surfaces rather than at whichever one the session had in hand."""
    out = str(tmp_path / "reordered.pdf")
    T.reorder(positioned_outline_pdf, [6, 5, 4, 3, 2, 1], out)
    assert _destinations_of(out) == {
        "Exact": "/XYZ 40 600 0", "NoLeft": "/XYZ null 500 null", "Band": "/FitH 200"}
    assert {t: p for _l, t, p in _outline_of(out)} == {"Exact": 5, "NoLeft": 3, "Band": 2}


def test_delete_pages_keeps_the_positions_of_the_bookmarks_that_remain(
    positioned_outline_pdf, tmp_path
):
    out = str(tmp_path / "deleted.pdf")
    T.delete_pages(positioned_outline_pdf, [1], out)
    assert _destinations_of(out) == {
        "Exact": "/XYZ 40 600 0", "NoLeft": "/XYZ null 500 null", "Band": "/FitH 200"}


def test_extract_pages_keeps_the_position_of_what_it_took(positioned_outline_pdf, tmp_path):
    out = str(tmp_path / "extracted.pdf")
    T.extract_pages(positioned_outline_pdf, [2, 4], out)
    assert _destinations_of(out) == {"Exact": "/XYZ 40 600 0", "NoLeft": "/XYZ null 500 null"}


def test_merge_keeps_the_positions_of_both_documents(positioned_outline_pdf, a_pdf, tmp_path):
    out = str(tmp_path / "merged.pdf")
    T.merge([a_pdf, positioned_outline_pdf], out)
    carried = _destinations_of(out)
    assert carried["Exact"] == "/XYZ 40 600 0"
    assert carried["Band"] == "/FitH 200"


def test_a_bookmark_on_a_270_degree_page_does_not_drift_across_repeated_reorders(
    positioned_outline_pdf, tmp_path
):
    """The half of #373 that compounds: ``set_toc`` misplaces a point on a 270° page, and the next
    save reads the misplaced point and misplaces it again. Two rounds, so a drift of one step
    would show even if the first happened to land somewhere plausible.
    """
    doc = fitz.open(positioned_outline_pdf)
    doc[1].set_rotation(270)
    spun = str(tmp_path / "spun.pdf")
    doc.save(spun)
    doc.close()

    first, second = str(tmp_path / "r1.pdf"), str(tmp_path / "r2.pdf")
    T.reorder(spun, [6, 5, 4, 3, 2, 1], first)
    T.reorder(first, [6, 5, 4, 3, 2, 1], second)
    assert _destinations_of(first)["Exact"] == "/XYZ 40 600 0"
    assert _destinations_of(second)["Exact"] == "/XYZ 40 600 0"
