"""Crop pages (PLAN.md §GUI feature roadmap, M48). Model + offscreen GUI.

``crop_override`` rides the PageRef like ``rotation_override`` (absolute rect in unrotated
content coords, snapshots for undo, follows reorder/copy); materialise applies it last. Crop
**hides** — the content stays in the file (Redact removes). The viewer displays the crop live
(geometry, overlay mapping, clip render); Remove Crop shows the whole page, also when the file
arrived cropped. That the text comes back, and that the marks stay on their words, is checked in
the window: PAGES-17 and FIND-49.
"""

from __future__ import annotations

import os

import pymupdf as fitz
import pytest

from app import PdfApp
from edit_commands import CropPagesCommand, ResetCropCommand
from klarpdf.model.content_marks import Stamp
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.find_text import ReadPage
from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, read_foreign_annotations
from klarpdf.model.page_edits import Highlight, Line, Shape, TextBox
from klarpdf.model.page_parts import PageParts
from klarpdf.model.redaction_marks import Mark, Marking
from klarpdf.model.reports import RedactionSearch
from klarpdf.model.virtual_document import PageRef, VirtualDocument
from store.settings import Settings
from viewer.pdf_view import PdfView
from viewer.redacting import as_edit
from viewer.tools import ArmedTool

# Content pages are 400x600; the crop keeps the top-left area holding "KEEP" and hides "SECRET".
_PAGE_W, _PAGE_H = 400, 600
_CROP = (50.0, 50.0, 350.0, 300.0)


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    for w in list(qapp._windows.values()):
        w.close()
    qapp._windows.clear()
    yield qapp
    for w in list(qapp._windows.values()):
        w.undo_stack.setClean()
        w.close()
    qapp._windows.clear()


def _build_pdf(path, pages=3, precrop=None):
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page(width=_PAGE_W, height=_PAGE_H)
        page.insert_text((60, 100), f"KEEP {i}", fontsize=12)       # inside _CROP
        page.insert_text((60, 500), f"SECRET {i}", fontsize=12)     # outside _CROP
        if precrop:
            page.set_cropbox(fitz.Rect(*precrop))
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.fixture
def pdf(tmp_path):
    return _build_pdf(tmp_path / "crop.pdf")


@pytest.fixture
def vdoc(pdf):
    v = VirtualDocument.from_path(pdf)
    yield v
    v.close()


def _reopen(path):
    return fitz.open(path)


# ---- model ----------------------------------------------------------------------


def test_with_crop_validates_and_rides_positionally(vdoc):
    ref = vdoc.ordered[0]
    assert ref.crop_override is None
    with pytest.raises(ValueError):
        ref.with_crop((10, 10, 10, 200))  # zero width
    # Existing positional construction (cross-window carry) still works, crop last.
    clone = PageRef(ref.source_id, ref.source_page_index, 90, (), _CROP)
    assert clone.crop_override == _CROP and clone.rotation_override == 90


def test_set_crop_clamps_to_the_page(vdoc):
    vdoc.set_crop([0], (-20.0, -20.0, 10_000.0, 10_000.0))
    assert vdoc.ordered[0].crop_override == (0.0, 0.0, float(_PAGE_W), float(_PAGE_H))


def test_crop_command_undo_redo(vdoc):
    cmd = CropPagesCommand(vdoc, [0, 2], _CROP)
    cmd.redo()
    assert vdoc.ordered[0].crop_override == _CROP
    assert vdoc.ordered[1].crop_override is None
    assert vdoc.ordered[2].crop_override == _CROP
    cmd.undo()
    assert all(r.crop_override is None for r in vdoc.ordered)


def test_crop_follows_a_reorder(vdoc):
    vdoc.set_crop([0], _CROP)
    vdoc.move_pages([0], 3)  # cropped page to the end
    assert vdoc.ordered[2].crop_override == _CROP
    assert vdoc.ordered[0].crop_override is None


def test_materialise_applies_the_crop(vdoc, tmp_path):
    out = str(tmp_path / "out.pdf")
    vdoc.set_crop([0], _CROP)
    PyMuPDFEngine().materialize(vdoc, out)
    with _reopen(out) as doc:
        assert (doc[0].rect.width, doc[0].rect.height) == (300.0, 250.0)  # crop dims
        assert "SECRET 0" not in doc[0].get_text()  # hidden from the default (visible) view
        assert doc[1].rect.width == _PAGE_W  # uncropped page untouched


@pytest.fixture
def arrived(tmp_path):
    """A page that its file crops at odd numbers. Another program left two comments on it, with no name of their own."""
    doc = fitz.open(_build_pdf(tmp_path / "source.pdf", pages=2))
    page = doc[0]
    page.insert_text((60, 200), "KEEP below", fontsize=12)
    page.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(60, 220, 160, 240), "page": 1})
    for word in ("KEEP 0", "below"):
        annot = page.add_highlight_annot(page.search_for(word)[0])
        doc.xref_set_key(annot.xref, "NM", "null")
    page.set_cropbox(fitz.Rect(20.1, 30.3, 349.1, 300.9))
    doc.save(tmp_path / "arrived.pdf")
    vdoc = VirtualDocument.from_path(str(tmp_path / "arrived.pdf"))
    yield vdoc
    vdoc.close()


def test_remove_crop_keeps_what_was_done_to_another_programs_comments(qapp, arrived, tmp_path):
    """A comment with no name is known by its place, among other things, and Remove Crop changes how places are
    measured. The window shows the same as the new file."""
    first, second = read_foreign_annotations(arrived.page_of(arrived.ordered[0]))
    arrived.add_annotation(0, ForeignDeletion(first.id, first.label))
    arrived.add_annotation(0, ForeignMove(second.id, 10, 0, second.label))
    arrived.reset_crop([0])
    PyMuPDFEngine().materialize(arrived, str(tmp_path / "out.pdf"))
    with _reopen(tmp_path / "out.pdf") as doc:
        for page in (doc[0], PdfView(arrived)._deleted_foreign_page(0, arrived.ordered[0])):
            [left] = page.annots()
            assert tuple(left.rect) == pytest.approx(fitz.Rect(second.rect) + (30.1, 30.3, 30.1, 30.3), abs=0.01)


def test_remove_crop_keeps_a_redaction_mark_on_its_own_letters(arrived):
    """The mark knows its letters by their places. MuPDF gives them other last digits on the whole page, and the mark
    must not seem to cover other words."""
    words = ("KEEP 0", "below")
    for word in words:
        [found] = RedactionSearch(arrived, word).on_page(0).marks
        arrived.add_annotation(0, as_edit(found))
    arrived.reset_crop([0])
    ref = arrived.ordered[0]
    marks = [Mark(edit.shapes, own=edit.own) for edit in ref.annotations]
    page = arrived.page_of(ref)
    assert [[word for word in words if page.search_for(word)[0].intersects(edit.rects[0])]
            for edit in ref.annotations] == [["KEEP 0"], ["below"]]
    assert [mark.also_covers for mark in Marking(ReadPage(PageParts(page))).flagged(marks)] == [(), ()]


@pytest.mark.parametrize("change", [lambda v: v.set_crop([0], (10, 20, 200, 230)), lambda v: v.reset_crop([0])])
def test_a_link_keeps_its_place_when_its_page_is_cropped_and_moved(arrived, tmp_path, change):
    change(arrived)
    arrived.move_pages([1], 0)
    PyMuPDFEngine().materialize(arrived, str(tmp_path / "out.pdf"))
    with _reopen(tmp_path / "out.pdf") as doc:
        [link] = doc[1].get_links()
        assert doc.xref_get_key(link["xref"], "Rect")[1] == "[60 360 160 380]"


def test_a_page_shown_whole_is_read_from_the_file_saved_last(arrived, tmp_path):
    """Applying redactions saves the file, and the window then reads that file. Nothing of the file before is used."""
    arrived.reset_crop([0])
    assert "SECRET" in arrived.page_of(arrived.ordered[0]).get_text()
    saved = _build_pdf(tmp_path / "saved.pdf", pages=1, precrop=(50, 50, 350, 300))
    os.replace(saved, tmp_path / "arrived.pdf")
    arrived.reload_from_file(str(tmp_path / "arrived.pdf"))
    arrived.reset_crop([0])
    assert "below" not in arrived.page_of(arrived.ordered[0]).get_text()


def test_crop_composes_with_rotation(vdoc, tmp_path):
    out = str(tmp_path / "out.pdf")
    vdoc.rotate_pages([0], 90)
    vdoc.set_crop([0], _CROP)
    PyMuPDFEngine().materialize(vdoc, out)
    with _reopen(out) as doc:
        # set_cropbox takes unrotated coords; the visible rect swaps with the 90° rotation.
        assert (doc[0].rect.width, doc[0].rect.height) == (250.0, 300.0)
        assert "KEEP 0" in doc[0].get_text()


# ---- viewer ---------------------------------------------------------------------


def _win(app, path):
    w = app.open_document(path)
    app.processEvents()
    return w


def test_viewer_geometry_and_mapping_reflect_the_crop(app, pdf):
    win = _win(app, pdf)
    win.undo_stack.push(CropPagesCommand(win.vdoc, [0], _CROP))
    assert win.view._unrotated_size(0) == (300.0, 250.0)
    # A content box round-trips through the scene mapping unchanged (within float noise).
    box = (60.0, 60.0, 120.0, 100.0)
    back = win.view.local_box_from_scene_rect(0, win.view.scene_rect_for_box(0, box))
    assert all(abs(a - b) < 0.01 for a, b in zip(box, back, strict=True))
    # A point outside the crop maps outside the displayed page band.
    outside = win.view.scene_rect_for_box(0, (60.0, 480.0, 120.0, 520.0))
    page_band = win.view._pages[0]
    assert outside.top() > page_band["y"] + page_band["h"]


def test_what_a_crop_cut_off_takes_no_click(app, tmp_path):
    """It is still there, under the grey beside the page. PAGES-23 checks a form field."""
    doc = fitz.open()
    page = doc.new_page(width=_PAGE_W, height=_PAGE_H)
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(20, 20, 80, 40), "uri": "https://example.com/"})
    page.add_rect_annot(fitz.Rect(20, 60, 80, 80))
    doc.save(tmp_path / "marks.pdf")
    view = _win(app, str(tmp_path / "marks.pdf")).view
    vdoc, marks = view._vdoc, view.annotations
    vdoc.add_annotation(0, Shape("ellipse", (20, 100, 80, 120)))
    vdoc.add_annotation(0, TextBox((20, 140, 80, 160), "KEEP"))
    vdoc.add_annotation(0, Highlight(((20, 180, 80, 200),)))
    takes = {30: view.links.openable_uri_at, 70: marks.foreign_annotation_at, 110: marks.drawn_mark_at,
             150: marks.textbox_at, 190: marks.annotation_at}

    def taken():
        return [y for y, at in takes.items() if at(view.scene_point_for(0, (50, y))) is not None]

    assert taken() == list(takes)
    vdoc.set_crop([0], (100, 0, _PAGE_W, _PAGE_H))
    view.reload()
    assert taken() == []


def test_a_mark_that_a_crop_goes_through(app, pdf):
    """Its note has its icon beside the last line of it that shows, and a mark that is cut off has no icon. The head of
    an arrow is cut off with its line. A stamp that is larger than the page, and covers half of it, can be moved. A text
    box that is made wider keeps the lines cut off."""
    view = _win(app, pdf).view
    vdoc, marks = view._vdoc, view.annotations
    vdoc.add_annotation(0, Highlight(((60, 270, 200, 290), (60, 310, 200, 330)), note="shows"))
    vdoc.add_annotation(0, Highlight(((60, 400, 200, 420),), note="cut off"))
    vdoc.add_annotation(0, Line((60, 280), (200, 400), arrow_end=True))
    vdoc.set_crop([0], _CROP)
    view.reload()
    assert len(marks._sheets[0].childItems()) == 5, "three bars, the line and its head"
    [(_page, mark, icon)] = marks._note_glyphs
    assert mark.note == "shows" and view.page_scene_rect(0).contains(icon)
    assert icon.center().y() == pytest.approx(view.scene_point_for(0, (60, 280)).y())

    assert not marks.covers_page(0, Stamp((60, 180, 360, 430), "DRAFT"))
    six = TextBox((60, 250, 90, 340), "one two three four five six", fontsize=12, auto_width=False)
    assert marks._reflow_textbox_rect(six, 32, 0)[3] > _CROP[3]


def test_going_to_a_mark_that_is_cut_off_shows_its_page(app, pdf):
    """Undoing a change of such a mark goes to it. The part of the page that shows is far above it."""
    view = _win(app, pdf).view
    view._vdoc.set_crop([1], (0, 0, _PAGE_W, 60))
    view.reload()
    view.set_zoom(3.0)
    view.ensure_box_visible(1, (60, 560, 200, 580))
    seen = view.mapToScene(view.viewport().rect()).boundingRect()
    assert seen.contains(view.page_scene_rect(1).center())


def test_viewer_renders_the_cropped_pixmap(app, pdf):
    """The pixmap covers the crop, not the whole page.

    Sized in **device pixels per point** (``device_scale``) rather than against the raw 300x250 pt
    crop: since M88 a point is no longer one pixel at 100% — it is ``logicalDpi/72`` logical pixels
    times the screen's DPR — so a literal 300 here would pin the old identity rather than the
    property under test, and would re-break on any DPR but 1.0.
    """
    win = _win(app, pdf)
    win.undo_stack.push(CropPagesCommand(win.vdoc, [0], _CROP))
    win.view.set_zoom(1.0)  # explicit zoom: the sticky fit re-fits on resize, timing-dependent
    pixmap = win.view._render_pixmap(0)
    ds = win.view.device_scale
    assert abs(pixmap.width() - 300 * ds) <= 1 and abs(pixmap.height() - 250 * ds) <= 1


def test_crop_drag_asks_scope_and_pushes_one_undo_step(app, pdf, monkeypatch):
    win = _win(app, pdf)
    monkeypatch.setattr(win, "_ask_crop_scope", lambda page_index: [0, 1, 2])  # "All Pages"
    win.view.arm(ArmedTool.CROP)
    rect = win.view.scene_rect_for_box(0, _CROP)
    assert win.view.begin_crop_drag(rect.topLeft()) is True
    win.view.update_crop_drag(rect.bottomRight())
    win.view.finish_crop_drag()
    # The scene→content round-trip carries float noise; half a point is far below visibility.
    assert all(
        r.crop_override is not None
        and all(abs(a - b) < 0.5 for a, b in zip(r.crop_override, _CROP, strict=True))
        for r in win.vdoc.ordered
    )
    win.undo_stack.undo()  # one step reverts the whole scope
    assert all(r.crop_override is None for r in win.vdoc.ordered)


def test_tiny_crop_drag_is_discarded(app, pdf, monkeypatch):
    win = _win(app, pdf)
    asked = []
    monkeypatch.setattr(win, "_ask_crop_scope", lambda page_index: asked.append(page_index) or [0])
    win.view.arm(ArmedTool.CROP)
    pt = win.view.scene_rect_for_box(0, _CROP).topLeft()
    win.view.begin_crop_drag(pt)
    win.view.finish_crop_drag()  # no drag distance
    assert asked == [] and win.vdoc.ordered[0].crop_override is None


def test_escape_cancels_a_crop_drag(app, pdf):
    win = _win(app, pdf)
    win.view.arm(ArmedTool.CROP)
    win.view.begin_crop_drag(win.view.scene_rect_for_box(0, _CROP).center())
    assert win.view.cropping is True
    win.view.disarm()
    assert win.view.cropping is False and win.view.armed is None


def test_remove_crop_action(app, pdf):
    win = _win(app, pdf)
    win.undo_stack.push(CropPagesCommand(win.vdoc, [0], _CROP))
    win.thumbs.setCurrentRow(0)
    win._remove_crop()
    assert win.vdoc.ordered[0].crop_override is None
    assert win.undo_stack.undoText() == "Remove crop"


def test_one_copy_of_a_page_is_drawn_whole_and_the_other_cropped(app, arrived, tmp_path):
    """A page with our marks is drawn from a copy of the file without them. Both copies of the page have that file."""
    arrived.add_annotation(0, Highlight(((60, 60, 90, 80),)))
    PyMuPDFEngine().materialize(arrived, str(tmp_path / "ours.pdf"))
    win = _win(app, str(tmp_path / "ours.pdf"))
    win._duplicate_pages([0])
    win.undo_stack.push(ResetCropCommand(win.vdoc, [1]))
    whole, cropped = (win.view._render_source_page(win.vdoc.ordered[n]).rect.height for n in (1, 0))
    assert (whole, round(cropped, 1)) == (600, 270.6)


def test_cropped_page_thumbnail_uses_the_bake(app, pdf):
    win = _win(app, pdf)
    win.undo_stack.push(CropPagesCommand(win.vdoc, [0], _CROP))
    baked = win.thumbs._edited_render()
    assert baked is not None  # crop counts as an edit → thumbnails show the cropped page
    assert (baked[0].rect.width, baked[0].rect.height) == (300.0, 250.0)
    baked.close()


def test_copy_paste_carries_the_crop(app, pdf, tmp_path):
    win = _win(app, pdf)
    win.undo_stack.push(CropPagesCommand(win.vdoc, [0], _CROP))
    win.thumbs.setCurrentRow(0)
    win._copy_pages([0])
    other = _win(app, _build_pdf(tmp_path / "other.pdf", pages=1))
    other._paste_pages(1)
    assert other.vdoc.ordered[1].crop_override == _CROP
