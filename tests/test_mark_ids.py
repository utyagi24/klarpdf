"""Every mark has an ID that does not change (M112.1). Headless, then offscreen GUI.

Each claim below is a way an agent's ID could come to name the wrong mark, or none:

* a mark KlarPDF makes gets an ID, every edit keeps it, and every save route writes it into the
  mark's ``/NM``, where opening the file reads it back;
* a mark saved before M112, which carries only PyMuPDF's position name, gets a computed ID that
  comes out the same on every read, and keeps it once a save writes it;
* another program's mark keeps its own name, or gets a code that holds its colour (#494);
* no save writes into another program's mark that nobody changed;
* a move and an adoption keep another program's mark's ID, in the file the save writes;
* a joined highlight keeps the ID of the oldest mark it replaces (owner, 2026-12-01);
* a copy gets a new ID, and a mark or page that was cut and pasted keeps its own.

The bridge's side is ``tests/test_mcp_mark_ids.py``.
"""

from __future__ import annotations

from dataclasses import replace

import pymupdf as fitz
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import PdfApp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.foreign_annots import (
    ForeignDeletion,
    ForeignMove,
    ForeignRename,
    adopt_annotation,
    find_annotation,
    read_foreign_annotations,
)
from klarpdf.model.mark_ids import mark_id_of, page_mark_ids
from klarpdf.model.page_edits import (
    KLARPDF_AUTHOR,
    Highlight,
    InkStroke,
    Line,
    Shape,
    Strikeout,
    TextBox,
    Underline,
    merge_markup,
    restyle_mark,
    scale_mark,
    translate_mark,
    with_new_ids,
)
from klarpdf.model.virtual_document import PageRef, VirtualDocument
from main_window import MainWindow
from store.settings import Settings

# Three spans on the first line of text, left to right.
LEFT = (72.0, 90.0, 150.0, 104.0)
MIDDLE = (160.0, 90.0, 230.0, 104.0)
RIGHT = (240.0, 90.0, 300.0, 104.0)
GREEN = (0.5, 1.0, 0.5)
EDGE_NAME = "4383abe1-a826-4d4c-8981-23cc2eede812"     # the name Edge gave a highlight in the corpus


def _text_pdf(path: str, pages: int = 1) -> str:
    doc = fitz.open()
    for _ in range(pages):
        page = doc.new_page(width=612, height=792)
        for row, y in enumerate((100, 130, 160)):
            page.insert_text((72, y), f"Line {row} of plain body text, long enough to mark", fontsize=11)
    doc.save(path)
    doc.close()
    return path


def _materialize(vdoc: VirtualDocument, tmp_path, name: str) -> str:
    out = str(tmp_path / name)
    PyMuPDFEngine().materialize(vdoc, out)
    return out


def _names(path: str) -> list[list[str]]:
    """The ``/NM`` of every mark, page by page; ``"null"`` where a mark has none."""
    with fitz.open(path) as doc:
        result = []
        for page in doc.pages():
            result.append([doc.xref_get_key(annot.xref, "NM")[1] for annot in page.annots()])
        return result


def _ids(path: str, page_index: int = 0) -> list[str]:
    """Every mark's ID on one page, ours and other programs', as ``get_annotations`` reads them."""
    with fitz.open(path) as doc:
        page = doc[page_index]
        ids = page_mark_ids(page)
        return [ids[annot.xref] for annot in page.annots()]


def _add_foreign(path: str, rect, *, color=(1.0, 1.0, 0.0), name: str | None = None,
                 kind: str = "highlight") -> None:
    """Add a mark to ``path`` as another program would: another author, and ``name`` or no name."""
    doc = fitz.open(path)
    page = doc[0]
    annot = page.add_highlight_annot(fitz.Rect(rect)) if kind == "highlight" else page.add_rect_annot(fitz.Rect(rect))
    annot.set_colors(stroke=color)
    annot.set_info(title="Reviewer")
    annot.update()
    doc.xref_set_key(annot.xref, "NM", fitz.get_pdf_str(name) if name else "null")
    doc.saveIncr()
    doc.close()


# ---- our own marks --------------------------------------------------------------


def test_a_new_mark_has_an_id_and_every_edit_keeps_it():
    mark = Highlight((LEFT,))
    assert mark.id and Highlight((LEFT,)).id != mark.id
    assert replace(mark, note="checked").id == mark.id
    shape = Shape("rect", (10.0, 10.0, 50.0, 50.0))
    assert translate_mark(shape, 5, 5).id == shape.id
    assert scale_mark(shape, 2, 2, 0, 0).id == shape.id
    assert restyle_mark(shape, (0.0, 0.0, 1.0), 3.0, None).id == shape.id


def test_the_id_is_not_part_of_a_marks_equality():
    """Two marks with the same values are interchangeable on the page, as before M112, so undo and
    the value fallbacks still find them. The places where the ID must count say so themselves."""
    assert Highlight((LEFT,)) == Highlight((LEFT,))


@pytest.mark.parametrize("route", ["append", "copy", "rebuild"])
def test_every_save_route_writes_the_id_and_opening_reads_it_back(tmp_path, route):
    """The three ways a save writes a file (M114, M116): appending to it, editing a copy of it, and
    rebuilding it from its pages. Each draws our marks afresh or adds them, so each must write."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf"), pages=2))
    marks = (
        Highlight((LEFT,)), Underline((MIDDLE,)), Strikeout((RIGHT,)),
        InkStroke((((100.0, 400.0), (150.0, 420.0)),)), Line((100.0, 500.0), (200.0, 520.0)),
        Shape("rect", (300.0, 300.0, 360.0, 340.0)), TextBox((100.0, 600.0, 220.0, 620.0), "box"),
    )
    for mark in marks:
        vdoc.add_annotation(0, mark)
    if route == "copy":
        vdoc.rotate_pages([1], 90)
    elif route == "rebuild":
        vdoc.move_pages([1], 0)                   # page 2 first, so the file is built again
    assert PyMuPDFEngine().appends(vdoc) is (route == "append")
    out = _materialize(vdoc, tmp_path, "out.pdf")
    page_index = 1 if route == "rebuild" else 0
    expected = [mark.id for mark in marks]
    assert _names(out)[page_index] == expected
    reopened = VirtualDocument.from_path(out)
    assert [mark.id for mark in reopened.page_annotations(page_index)] == expected


def test_an_id_survives_an_edit_and_a_second_save(tmp_path):
    """The reason the ID is written rather than computed (owner, 2026-11-30): a code computed from
    the mark changes with its note, so the agent would have to read the marks again after each edit."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    mark = Highlight((LEFT,))
    vdoc.add_annotation(0, mark)
    again = VirtualDocument.from_path(_materialize(vdoc, tmp_path, "first.pdf"))
    (read,) = again.page_annotations(0)
    again.replace_annotation(0, read, replace(read, note="checked", color=GREEN))
    (final,) = VirtualDocument.from_path(_materialize(again, tmp_path, "second.pdf")).page_annotations(0)
    assert (final.id, final.note) == (mark.id, "checked")


def test_taking_one_marks_text_over_leaves_its_neighbours_ids_alone(tmp_path):
    """The case that ruled out PyMuPDF's names (2026-08-21). Three marks; another colour takes
    MIDDLE's text over; RIGHT's position name moved to the one MIDDLE had, so an edit sent to
    MIDDLE's name changed RIGHT, with no error. Now RIGHT keeps its ID, and the green mark keeps
    MIDDLE's, since it covered MIDDLE completely."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    left, middle, right = Highlight((LEFT,)), Highlight((MIDDLE,)), Highlight((RIGHT,))
    for mark in (left, middle, right):
        vdoc.add_annotation(0, mark)
    again = VirtualDocument.from_path(_materialize(vdoc, tmp_path, "first.pdf"))
    again.set_annotations(0, merge_markup(again.page_annotations(0), [MIDDLE], Highlight, GREEN))
    out = _materialize(again, tmp_path, "second.pdf")
    by_id = {mark.id: mark for mark in VirtualDocument.from_path(out).page_annotations(0)}
    assert set(by_id) == {left.id, middle.id, right.id}
    assert by_id[right.id].rects == ((RIGHT),)
    assert by_id[middle.id].color == GREEN


# ---- marks saved before M112 ----------------------------------------------------


def _pre_m112_file(path: str) -> str:
    """Our marks as a save before M112 wrote them: our author tag, and PyMuPDF's position names."""
    _text_pdf(path)
    doc = fitz.open(path)
    page = doc[0]
    for rect in (LEFT, RIGHT):
        annot = page.add_highlight_annot(fitz.Rect(rect))
        annot.set_colors(stroke=Highlight.color)
        annot.set_info(title=KLARPDF_AUTHOR)
        annot.update()
    doc.saveIncr()
    doc.close()
    return path


def test_a_mark_saved_before_m112_gets_the_same_computed_id_on_every_read(tmp_path):
    path = _pre_m112_file(str(tmp_path / "old.pdf"))
    assert _names(path) == [["fitz-A0", "fitz-A1"]]
    first = [mark.id for mark in VirtualDocument.from_path(path).page_annotations(0)]
    assert all(i.startswith("c-") for i in first) and len(set(first)) == 2
    assert [mark.id for mark in VirtualDocument.from_path(path).page_annotations(0)] == first
    assert _ids(path) == first                     # the bridge reads the same IDs the app does


def test_a_mark_saved_before_m112_keeps_its_id_once_a_save_writes_it(tmp_path):
    path = _pre_m112_file(str(tmp_path / "old.pdf"))
    vdoc = VirtualDocument.from_path(path)
    left, right = vdoc.page_annotations(0)
    vdoc.replace_annotation(0, right, replace(right, note="checked"))   # its code would change now
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert _names(out) == [[left.id, right.id]]
    assert [mark.id for mark in VirtualDocument.from_path(out).page_annotations(0)] == [left.id, right.id]


def test_an_appending_save_leaves_a_pre_m112_marks_computed_id_alone(tmp_path):
    """An appending save does not redraw the marks already in the file (M117), so they keep their
    position names. Their computed IDs must still come out the same afterwards."""
    path = _pre_m112_file(str(tmp_path / "old.pdf"))
    vdoc = VirtualDocument.from_path(path)
    before = [mark.id for mark in vdoc.page_annotations(0)]
    added = Underline(((72.0, 120.0, 150.0, 134.0),))
    vdoc.add_annotation(0, added)
    assert PyMuPDFEngine().appends(vdoc)
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert [mark.id for mark in VirtualDocument.from_path(out).page_annotations(0)] == [*before, added.id]


# ---- other programs' marks ------------------------------------------------------


def test_another_programs_name_is_the_marks_id(tmp_path):
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, name=EDGE_NAME)
    assert _ids(path) == [EDGE_NAME]


@pytest.mark.parametrize("name", ["fitz-A0", "mytool-A3"])
def test_a_position_name_from_another_pymupdf_program_counts_as_no_name(tmp_path, name):
    """Another program built on PyMuPDF renumbers its names the way our saves did, and it can
    change the ``fitz`` part. So any name ending in ``-A`` and a number is not used."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, name=name)
    (only,) = _ids(path)
    assert only.startswith("c-")


def test_a_name_two_marks_on_one_page_share_counts_as_no_name(tmp_path):
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, name="same")
    _add_foreign(path, RIGHT, name="same")
    first, second = _ids(path)
    assert first.startswith("c-") and second.startswith("c-") and first != second


def test_identical_marks_are_numbered_by_their_order_on_the_page(tmp_path):
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT)
    _add_foreign(path, LEFT)
    first, second = _ids(path)
    assert first[:-2] == second[:-2] and (first[-2:], second[-2:]) == ("-1", "-2")


def test_marks_that_differ_only_in_colour_have_different_ids_and_a_delete_takes_the_right_one(tmp_path):
    """#494. The old fingerprint held type, box and note, so a yellow and a green highlight over the
    same words shared one. Deleting the green one then deleted the yellow one."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, color=(1.0, 1.0, 0.0))
    _add_foreign(path, LEFT, color=(0.0, 1.0, 0.0))
    vdoc = VirtualDocument.from_path(path)
    ref = vdoc.ordered[0]
    yellow, green = read_foreign_annotations(vdoc.sources[ref.source_id][0])
    assert yellow.id != green.id
    vdoc.add_annotation(0, ForeignDeletion(green.id))
    out = _materialize(vdoc, tmp_path, "out.pdf")
    with fitz.open(out) as doc:
        page = doc[0]
        assert [annot.colors["stroke"] for annot in page.annots()] == [[1.0, 1.0, 0.0]]


def test_deleting_one_of_two_marks_that_differ_in_colour_leaves_the_others_id_alone(tmp_path):
    """The colour is in the code so that such marks are not numbered as twins. Numbered, deleting
    the yellow one would rename the green one, and the agent's next edit to it would fail."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, color=(1.0, 1.0, 0.0))
    _add_foreign(path, LEFT, color=(0.0, 1.0, 0.0))
    yellow, green = _ids(path)
    vdoc = VirtualDocument.from_path(path)
    vdoc.add_annotation(0, ForeignDeletion(yellow))
    assert _ids(_materialize(vdoc, tmp_path, "out.pdf")) == [green]


@pytest.mark.parametrize("route", ["append", "copy", "rebuild"])
def test_no_save_writes_into_another_programs_mark_that_nobody_changed(tmp_path, route):
    """Its computed ID would change if a save gave it a name, and the agent's ID with it."""
    path = _text_pdf(str(tmp_path / "in.pdf"), pages=2)
    _add_foreign(path, LEFT)
    before = _ids(path)
    vdoc = VirtualDocument.from_path(path)
    vdoc.add_annotation(0, Highlight((RIGHT,)))
    if route == "copy":
        vdoc.rotate_pages([1], 90)
    elif route == "rebuild":
        vdoc.move_pages([1], 0)
    out = _materialize(vdoc, tmp_path, "out.pdf")
    page_index = 1 if route == "rebuild" else 0
    assert _names(out)[page_index][0] == "null"
    assert _ids(out, page_index)[0] == before[0]


def test_a_moved_foreign_mark_keeps_its_id_in_the_saved_file(tmp_path):
    """A move changes the mark's box, and the box is part of a computed ID, so the save writes the
    ID into the moved mark (M112, the app's M67 move)."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, (300.0, 300.0, 360.0, 340.0), kind="square")
    (before,) = _ids(path)
    vdoc = VirtualDocument.from_path(path)
    vdoc.add_annotation(0, ForeignMove(before, 30.0, 20.0))
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert _names(out) == [[before]]
    assert _ids(out) == [before]


@pytest.mark.parametrize("name", [EDGE_NAME, None])
def test_an_adopted_mark_keeps_the_id_it_had(tmp_path, name):
    """Adoption makes another program's mark one of ours (M68). An agent that read its ID before
    must still find it after, whether the ID was the program's name or a computed code."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, name=name)
    (before,) = _ids(path)
    vdoc = VirtualDocument.from_path(path)
    ref = vdoc.ordered[0]
    source = vdoc.sources[ref.source_id][0]
    adopted = adopt_annotation(find_annotation(source, before))
    assert adopted is not None and adopted.id == before
    vdoc.add_annotation(0, ForeignDeletion(before))
    vdoc.add_annotation(0, replace(adopted, note="adopted"))
    out = _materialize(vdoc, tmp_path, "out.pdf")
    (mark,) = VirtualDocument.from_path(out).page_annotations(0)      # ours now, read into the model
    assert (mark.id, mark.note) == (before, "adopted")


def test_mark_id_of_one_mark_matches_the_page_reading(tmp_path):
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT)
    _add_foreign(path, LEFT)
    with fitz.open(path) as doc:
        page = doc[0]
        ids = page_mark_ids(page)
        assert [mark_id_of(annot) for annot in page.annots()] == [ids[a.xref] for a in page.annots()]


# ---- copies of other programs' marks (owner, 2026-12-01) -------------------------


def _with_two_foreign_marks(tmp_path) -> str:
    """One page with two marks from another program: one Edge named, one with no name at all."""
    path = _text_pdf(str(tmp_path / "in.pdf"))
    _add_foreign(path, LEFT, name=EDGE_NAME)
    _add_foreign(path, (300.0, 300.0, 360.0, 340.0), kind="square")
    return path


def test_a_copied_page_gives_the_copies_of_another_programs_marks_their_own_ids(tmp_path):
    """The owner's test of #495 found Duplicate Pages copying an Edge text box under Edge's name, so
    two pages had one ID. The copy now gets its own, written when the file is saved; the original
    keeps its name."""
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    before = _ids(vdoc.path)
    (copy,) = vdoc.pages_with_new_ids([vdoc.ordered[0]])
    renames = [m for m in copy.annotations if isinstance(m, ForeignRename)]
    assert [r.mark_id for r in renames] == before
    vdoc.insert_pages(1, [copy])
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert _ids(out, 0) == before
    assert _ids(out, 1) == [r.new_id for r in renames]
    assert _names(out)[1] == [r.new_id for r in renames]


def test_a_page_copied_twice_in_one_go_gets_two_sets_of_ids(tmp_path):
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    first, second = vdoc.pages_with_new_ids([vdoc.ordered[0], vdoc.ordered[0]])
    vdoc.insert_pages(1, [first, second])
    out = _materialize(vdoc, tmp_path, "out.pdf")
    every = _ids(out, 0) + _ids(out, 1) + _ids(out, 2)
    assert len(set(every)) == 6


def test_a_copy_of_a_copy_gets_new_ids_again(tmp_path):
    """The copy carries its rename. Copied again, that rename's ID is taken too, so the second copy
    must replace it rather than keep it."""
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    vdoc.insert_pages(1, vdoc.pages_with_new_ids([vdoc.ordered[0]]))
    vdoc.insert_pages(2, vdoc.pages_with_new_ids([vdoc.ordered[1]]))
    out = _materialize(vdoc, tmp_path, "out.pdf")
    every = _ids(out, 0) + _ids(out, 1) + _ids(out, 2)
    assert len(set(every)) == 6


def test_a_page_cut_and_pasted_back_keeps_another_programs_ids(tmp_path):
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf"), pages=2))
    _add_foreign(vdoc.path, LEFT, name=EDGE_NAME)
    vdoc = VirtualDocument.from_path(vdoc.path)
    page = vdoc.ordered[0]
    vdoc.delete_pages([0])
    (back,) = vdoc.pages_with_new_ids([page])
    assert back.annotations == ()
    vdoc.insert_pages(1, [back])
    assert _ids(_materialize(vdoc, tmp_path, "out.pdf"), 1) == [EDGE_NAME]


def test_a_copied_page_cut_and_pasted_back_keeps_the_ids_it_was_given(tmp_path):
    """The copy's new IDs are its own. Moving the copy by cut and paste must keep them, not hand it
    a third set because the original's IDs are still taken."""
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    vdoc.insert_pages(1, vdoc.pages_with_new_ids([vdoc.ordered[0]]))
    copy = vdoc.ordered[1]
    vdoc.delete_pages([1])
    (back,) = vdoc.pages_with_new_ids([copy])
    assert back.annotations == copy.annotations


def test_a_page_from_a_copy_of_the_file_gets_new_ids_for_marks_already_here(tmp_path):
    """Inserting pages from another file that is a copy of this one brings Edge's names a second
    time. The test is the ID, not where the page came from, so they are caught too."""
    path = _with_two_foreign_marks(tmp_path)
    twin = str(tmp_path / "twin.pdf")
    with open(path, "rb") as src, open(twin, "wb") as dst:
        dst.write(src.read())
    vdoc = VirtualDocument.from_path(path)
    source_id = vdoc.open_source(twin)
    vdoc.append_pages(vdoc.pages_with_new_ids([PageRef(source_id, 0)]))
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert len(set(_ids(out, 0) + _ids(out, 1))) == 4


def test_pages_that_share_one_mark_share_its_id(tmp_path):
    """A file can list one mark on two pages (#509). Here it also has another mark with the same name on page 3, as in a
    file assembled from copies. That one is not the same mark, so it gets an ID of its own."""
    path = _text_pdf(str(tmp_path / "shared.pdf"), pages=3)
    _add_foreign(path, LEFT, name=EDGE_NAME)
    with fitz.open(path) as doc:
        first, third = doc[0], doc[2]
        [shared] = [annot.xref for annot in first.annots()]
        doc.xref_set_key(doc.page_xref(1), "Annots", f"[{shared} 0 R]")
        other = third.add_highlight_annot(fitz.Rect(LEFT))
        doc.xref_set_key(other.xref, "NM", fitz.get_pdf_str(EDGE_NAME))
        doc.saveIncr()
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    vdoc.append_pages(vdoc.pages_with_new_ids(vdoc.source_pages(vdoc.open_source(path))))
    vdoc.append_pages(vdoc.pages_with_new_ids([vdoc.ordered[2]]))
    vdoc.append_pages(vdoc.pages_with_new_ids([vdoc.ordered[1], vdoc.ordered[4]]))   # one of each ID, so two new ones
    out = _materialize(vdoc, tmp_path, "out.pdf")
    one, two, three, copied, *pasted = [_ids(out, page)[0] for page in range(1, 7)]
    assert one == two == EDGE_NAME
    assert len({one, three, copied, *pasted}) == 5


def test_a_moved_copy_of_another_programs_mark_is_saved_under_the_copys_id(tmp_path):
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    (copy,) = vdoc.pages_with_new_ids([vdoc.ordered[0]])
    square = next(r for r in copy.annotations if isinstance(r, ForeignRename) and r.mark_id != EDGE_NAME)
    vdoc.insert_pages(1, [copy])
    vdoc.add_annotation(1, ForeignMove(square.mark_id, 20.0, 10.0))
    assert _ids(_materialize(vdoc, tmp_path, "out.pdf"), 1)[1] == square.new_id


def test_a_deleted_mark_on_the_original_frees_nothing_it_does_not_own(tmp_path):
    """A mark pending deletion is not in the document, so a copy made from that page has no copy
    of it either: the deletion rides the copied page too."""
    vdoc = VirtualDocument.from_path(_with_two_foreign_marks(tmp_path))
    vdoc.add_annotation(0, ForeignDeletion(EDGE_NAME))
    (copy,) = vdoc.pages_with_new_ids([vdoc.ordered[0]])
    assert EDGE_NAME not in [r.mark_id for r in copy.annotations if isinstance(r, ForeignRename)]
    vdoc.insert_pages(1, [copy])
    out = _materialize(vdoc, tmp_path, "out.pdf")
    assert EDGE_NAME not in _ids(out, 0) + _ids(out, 1)
    assert len(set(_ids(out, 0) + _ids(out, 1))) == 2


# ---- joining highlights (owner, 2026-12-01) -------------------------------------


def test_a_joined_highlight_keeps_the_oldest_marks_id():
    left, right = Highlight((LEFT,)), Highlight((RIGHT,))
    span = [(LEFT[0], LEFT[1], RIGHT[2], LEFT[3])]
    (joined,) = merge_markup((left, right), span, Highlight, Highlight.color)
    assert joined.id == left.id
    (joined,) = merge_markup((right, left), span, Highlight, Highlight.color)
    assert joined.id == right.id                   # the first in the page's order, not on the page


def test_a_highlight_covered_completely_in_another_colour_keeps_its_id():
    middle = Highlight((MIDDLE,), note="keep me")
    (recoloured,) = merge_markup((middle,), [MIDDLE], Highlight, GREEN)
    assert (recoloured.id, recoloured.color, recoloured.note) == (middle.id, GREEN, "keep me")


def test_a_partial_cut_keeps_the_old_id_and_the_new_mark_gets_a_new_one():
    left = Highlight((LEFT,))
    half = (110.0, LEFT[1], LEFT[2], LEFT[3])
    rest, new = merge_markup((left,), [half], Highlight, GREEN)
    assert rest.id == left.id and new.id != left.id and new.color == GREEN


# ---- copies, and the value comparisons in VirtualDocument --------------------------


def test_with_new_ids_renames_only_what_is_taken():
    a, b = Highlight((LEFT,)), Highlight((RIGHT,))
    taken = {a.id}
    copied_a, kept_b, second_a = with_new_ids((a, b, a), taken)
    assert copied_a.id != a.id and kept_b.id == b.id
    assert second_a.id not in (a.id, copied_a.id)              # two copies at once differ too
    assert copied_a == a                                        # a copy otherwise identical


def test_replacing_one_of_two_equal_marks_picks_the_one_with_that_id(tmp_path):
    """The value fallback in ``replace_annotation`` used to take the first equal mark. Of two equal
    marks only one has the ID an agent holds, so that is the one it must change."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    first = Highlight((LEFT,))
    second = replace(first, id="second")
    vdoc.add_annotation(0, first)
    vdoc.add_annotation(0, second)
    stale = replace(second)                        # equal to both, the same object as neither
    vdoc.replace_annotation(0, stale, replace(second, note="this one"))
    assert [(mark.id, mark.note) for mark in vdoc.page_annotations(0)] == [(first.id, ""), ("second", "this one")]


def test_a_mark_given_a_new_id_is_written_with_it(tmp_path):
    """An appending save leaves the file's copy of a mark in place. A mark whose values are the same
    but whose ID is not is a different mark, so the save must not count it as already there."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    vdoc.add_annotation(0, Highlight((LEFT,)))
    again = VirtualDocument.from_path(_materialize(vdoc, tmp_path, "first.pdf"))
    (mark,) = again.page_annotations(0)
    again.set_annotations(0, (replace(mark, id="renamed"),))
    assert not PyMuPDFEngine().appends(again)
    assert _names(_materialize(again, tmp_path, "second.pdf")) == [["renamed"]]


def test_an_appending_save_does_not_take_an_equal_copy_for_the_mark_in_the_file(tmp_path):
    """An appending save leaves the marks the file already has in place, while the page starts with
    them (M117). A copy with the same values put in front of the original only looks like that
    start: taken for it, the save would append the original again, and the file would hold one ID
    twice and lose the copy's."""
    vdoc = VirtualDocument.from_path(_text_pdf(str(tmp_path / "in.pdf")))
    vdoc.add_annotation(0, Highlight((LEFT,)))
    again = VirtualDocument.from_path(_materialize(vdoc, tmp_path, "first.pdf"))
    (mark,) = again.page_annotations(0)
    again.set_annotations(0, (replace(mark, id="copy"), mark))
    assert PyMuPDFEngine().appends(again)
    assert _names(_materialize(again, tmp_path, "second.pdf")) == [["copy", mark.id]]


# ---- the app ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def win(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    qapp.object_clipboard = []
    w = MainWindow(qapp, _text_pdf(str(tmp_path / "doc.pdf"), pages=2), qapp.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def test_a_pasted_copy_gets_a_new_id_and_a_cut_mark_keeps_its_own(win):
    shape = Shape("rect", (100.0, 300.0, 180.0, 360.0))
    win.vdoc.add_annotation(0, shape)
    win._copy_object((0, shape))
    win._paste_object()
    original, copy = win.vdoc.page_annotations(0)
    assert original.id == shape.id and copy.id != shape.id
    win._cut_object((0, copy))
    win._paste_object()
    _, pasted = win.vdoc.page_annotations(0)
    assert pasted.id == copy.id                    # cut and paste is a move


def test_duplicated_pages_give_their_marks_new_ids(win):
    mark = Highlight((LEFT,))
    win.vdoc.add_annotation(0, mark)
    win._duplicate_pages([0])
    (original,), (copy,) = win.vdoc.page_annotations(0), win.vdoc.page_annotations(1)
    assert original.id == mark.id and copy.id != mark.id


def test_copied_pages_get_new_ids_and_cut_pages_keep_theirs(win):
    mark = Highlight((LEFT,))
    win.vdoc.add_annotation(0, mark)
    win._copy_pages([0])
    win._paste_pages(2)
    assert win.vdoc.page_annotations(2)[0].id != mark.id
    win._cut_pages([0])
    win._paste_pages(0)
    assert win.vdoc.page_annotations(0)[0].id == mark.id


def test_duplicating_a_page_gives_another_programs_marks_on_the_copy_new_ids(win, tmp_path):
    """The case the owner's hand test of #495 found: an Edge text box on a duplicated page."""
    path = _text_pdf(str(tmp_path / "foreign.pdf"))
    _add_foreign(path, LEFT, name=EDGE_NAME)
    other = MainWindow(win._app, path, win._app.settings)
    try:
        other._duplicate_pages([0])
        out = _materialize(other.vdoc, tmp_path, "out.pdf")
        (original,), (copy,) = _ids(out, 0), _ids(out, 1)
        assert original == EDGE_NAME and copy != EDGE_NAME
    finally:
        other.undo_stack.setClean()
        other.close()


def test_adopting_the_copy_of_a_foreign_mark_takes_the_copys_id(win, tmp_path):
    """And a reply to it stays, and answers the adopted mark (M239.3)."""
    path = _text_pdf(str(tmp_path / "foreign.pdf"))
    _add_foreign(path, LEFT, name=EDGE_NAME)
    with fitz.open(path) as doc:
        page = doc[0]
        [mark] = [annot.xref for annot in page.annots()]
        reply = page.add_text_annot((400, 400), "Agreed.").xref
        doc.xref_set_key(reply, "IRT", f"{mark} 0 R")
        doc.xref_set_key(reply, "NM", "(reply)")
        doc.saveIncr()
    other = MainWindow(win._app, path, win._app.settings)
    try:
        other._duplicate_pages([0])
        (rename, of_reply) = [m for m in other.vdoc.page_annotations(1) if isinstance(m, ForeignRename)]
        (foreign, _reply) = other.view.annotations.foreign_annotations(1)
        assert other._adopt_foreign_annotation(1, foreign)
        (adopted,) = [m for m in other.vdoc.page_annotations(1) if isinstance(m, Highlight)]
        assert adopted.id == rename.new_id
        out = _materialize(other.vdoc, tmp_path, "out.pdf")
        assert (_ids(out, 0), _ids(out, 1)) == ([EDGE_NAME, "reply"], [of_reply.new_id, rename.new_id])
        with fitz.open(out) as doc:
            [reply, mark] = [xref for xref, kind, _name in doc[1].annot_xrefs() if kind != fitz.PDF_ANNOT_POPUP]
            assert doc.xref_get_key(reply, "IRT") == ("xref", f"{mark} 0 R")
    finally:
        other.undo_stack.setClean()
        other.close()


def test_the_app_adopts_a_foreign_mark_with_the_id_it_had(win, tmp_path):
    """Double-clicking another program's mark adopts it (M68). It must carry the same ID the bridge
    reports for it, so an agent and a person can work on one file in turns."""
    path = _text_pdf(str(tmp_path / "foreign.pdf"))
    _add_foreign(path, LEFT, name=EDGE_NAME)
    other = MainWindow(win._app, path, win._app.settings)
    try:
        (foreign,) = other.view.annotations.foreign_annotations(0)
        assert foreign.id == EDGE_NAME
        assert other._adopt_foreign_annotation(0, foreign)
        adopted = [m for m in other.vdoc.page_annotations(0) if isinstance(m, Highlight)]
        assert [m.id for m in adopted] == [EDGE_NAME]
    finally:
        other.undo_stack.setClean()
        other.close()


def test_editing_a_text_boxs_text_keeps_its_id(qapp, tmp_path):
    """The editor builds the box afresh from what it holds, so the new box must take the old ID."""
    qapp.settings = Settings(tmp_path / "vs.json")
    w = MainWindow(qapp, _text_pdf(str(tmp_path / "doc.pdf")), qapp.settings)
    w.show()
    QTest.qWaitForWindowExposed(w)
    w.activateWindow()
    QApplication.processEvents()
    try:
        box = TextBox((100.0, 300.0, 200.0, 320.0), "Before")
        w.vdoc.add_annotation(0, box)
        w.view.reload()
        overlay = w.view.annotations
        x0, y0, _x1, y1 = box.rect
        middle = (y0 + y1) / 2
        inside = w.view.scene_rect_for_box(0, (x0 + 2, middle, x0 + 2.01, middle + 0.01)).center()
        assert overlay.edit_textbox_at(inside)
        QApplication.processEvents()
        overlay._editor.setPlainText("After, and longer")
        w.view.setFocus()                          # the editor's own focus-out commits
        QApplication.processEvents()
        (edited,) = w.vdoc.page_annotations(0)
        assert (edited.text, edited.id) == ("After, and longer", box.id)
    finally:
        w.undo_stack.setClean()
        w.close()
