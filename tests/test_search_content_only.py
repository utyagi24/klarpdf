"""Search returns the page's printed content-stream text only (PLAN §Future enhancements →
Direction A). Offscreen GUI.

PyMuPDF's ``search_for`` pulls FreeText annotation text **and** AcroForm field values into its
text layer alongside real body text; Preview and Edge search neither. So search now drops any hit
landing on a FreeText annotation (our text boxes or foreign) or a form-field widget, keeping only
the printed content. This is what resolves the owner-reported trio: a typed text box is never a
hit (live or baked), so a saved-then-reopened box isn't found and a *moved* one no longer matches
its stale baked location.

Markup annotations (highlight / underline / strikeout) add no text and sit *over* real content, so
a hit beneath one stays findable. And a content-only edit (a highlight) no longer blanks the
results list. Nor does a rotation, which moves no hit (#553). A page added, removed or moved, a crop,
or Revert changes the hits, and the find bar searches again.
"""

from __future__ import annotations

import os

import pymupdf as fitz
import pytest

from app import PdfApp
from edit_commands import AddAnnotationCommand, CropPagesCommand, DeleteCommand, RotatePagesCommand
from klarpdf.model.page_edits import Highlight, Redaction
from store.settings import Settings


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def opener(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    qapp.object_clipboard = []
    opened = []

    def _open(path):
        w = qapp.open_document(path)
        w.show()
        qapp.processEvents()
        opened.append(w)
        return w

    yield _open
    for w in opened:
        w.undo_stack.setClean()
        w.close()


def _pdf(tmp_path, name, build) -> str:
    doc = fitz.open()
    build(doc)
    path = str(tmp_path / name)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def overlay_pdf(tmp_path):
    """One page carrying a distinct word in each layer: body (content stream), a FreeText
    annotation (a typed text box), and a filled AcroForm text field."""
    def build(doc):
        p = doc.new_page()
        p.insert_text((72, 100), "alpha bravo charlie", fontsize=14)   # content stream
        a = p.add_freetext_annot(fitz.Rect(72, 300, 320, 340), "delta echo", fontsize=14)
        a.update()
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = "field1"
        w.field_value = "foxtrot"
        w.rect = fitz.Rect(72, 400, 320, 430)
        p.add_widget(w)
    return _pdf(tmp_path, "overlay.pdf", build)


@pytest.fixture
def highlighted_pdf(tmp_path):
    """Body text with a highlight annotation baked over one word."""
    def build(doc):
        p = doc.new_page()
        p.insert_text((72, 100), "golf hotel india", fontsize=14)
        a = p.add_highlight_annot(p.search_for("golf"))
        a.update()
    return _pdf(tmp_path, "highlighted.pdf", build)


@pytest.fixture
def multipage_pdf(tmp_path):
    """Three pages, the same body word on each."""
    def build(doc):
        for _ in range(3):
            doc.new_page().insert_text((72, 100), "alpha", fontsize=14)
    return _pdf(tmp_path, "multi.pdf", build)


# ---- what search excludes ----------------------------------------------------


def test_body_text_is_found(opener, overlay_pdf):
    win = opener(overlay_pdf)
    assert win.view.search.search("alpha") == 1
    assert win.view.search.search("charlie") == 1


def test_text_box_content_is_not_found(opener, overlay_pdf):
    """A FreeText annotation's text — our text boxes and foreign ones alike. This is the trio's
    root: a typed box never becomes a hit, so save+reopen and move-to-another-page both behave."""
    win = opener(overlay_pdf)
    assert win.view.search.search("delta") == 0
    assert win.view.search.search("echo") == 0


def test_form_field_value_is_not_found(opener, overlay_pdf):
    win = opener(overlay_pdf)
    assert win.view.search.search("foxtrot") == 0


def test_highlighted_body_text_stays_findable(opener, highlighted_pdf):
    """A highlight adds no text and sits over real content, so the word under it is still a hit."""
    win = opener(highlighted_pdf)
    assert win.view.search.search("golf") == 1
    assert win.view.search.search("india") == 1


# ---- results survive a content edit and a rotation; other page edits search again ------


def test_a_content_edit_keeps_the_results(opener, multipage_pdf):
    """A highlight (content-only) leaves every hit where it was — the results list must persist,
    not blank (the owner-reported #1)."""
    win = opener(multipage_pdf)
    assert win.view.search.search("alpha") == 3
    ref = win.vdoc.ordered[0]
    page = win.vdoc.sources[ref.source_id][ref.source_page_index]
    rects = tuple(tuple(r) for r in page.search_for("alpha"))
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Highlight(rects=rects)))
    assert win.view.search.position()[1] == 3   # kept, not cleared


def _find(win, query: str) -> None:
    win.find_bar.show_bar()
    win.find_bar._edit.setText(query)


def _count_searches(win, monkeypatch) -> list[str]:
    """Every search the controller runs from now on, by its query."""
    searches: list[str] = []
    search = win.view.search.search

    def counted(query, *args, **kwargs):
        searches.append(query)
        return search(query, *args, **kwargs)

    monkeypatch.setattr(win.view.search, "search", counted)
    return searches


def _width_and_height(item) -> tuple[float, float]:
    return item.rect().width(), item.rect().height()


def test_a_rotation_keeps_the_search_and_its_current_hit(opener, multipage_pdf, monkeypatch):
    """#553: after a page edit the bar kept its count, though the search was gone. A rotation
    moves no hit: a hit is its page and its box on the unturned page, and the view turns the box."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "2 of 3"
    width, height = _width_and_height(win.view.search._items[1])
    assert width > height                         # "alpha" runs across the page
    searches = _count_searches(win, monkeypatch)
    win.undo_stack.push(RotatePagesCommand(win.vdoc, [1], 90))
    assert searches == []                         # kept, not searched again
    assert win.view.search.position() == (1, 3)
    assert win.find_bar._label.text() == "2 of 3"
    item = win.view.search._items[1]
    assert win.view.page_scene_rect(1).contains(item.rect())
    width, height = _width_and_height(item)
    assert height > width                         # …and down the turned page
    win.find_bar.find_next()
    assert win.find_bar._label.text() == "3 of 3"


def test_deleting_a_page_searches_again_where_the_reader_is(opener, multipage_pdf, monkeypatch):
    """#553: the bar kept "2 of 3", and Next said "No results". It searches again. The page stays
    where it is, and the current hit is the first on or after the reader's page: the owner's choice
    (2026-12-09)."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar.find_next()
    moved = []
    monkeypatch.setattr(win.view, "ensure_box_visible", lambda *shown: moved.append(shown))
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    current = win.view.current_page
    assert win.view.search.position() == (current, 2)       # one hit a page
    assert win.find_bar._label.text() == f"{current + 1} of 2"
    assert moved == []
    win.undo_stack.undo()
    assert win.view.search.position()[1] == 3


def test_a_crop_searches_again_and_leaves_out_what_it_hides(opener, multipage_pdf):
    """A crop moves no hit, but changes which ones the page shows."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    assert win.find_bar._label.text() == "1 of 3"
    win.undo_stack.push(CropPagesCommand(win.vdoc, [2], (0.0, 200.0, 595.0, 842.0)))   # cuts "alpha"
    assert win.find_bar._label.text() == "1 of 2 · 1 hidden left out"


def test_revert_searches_again_once(opener, multipage_pdf, monkeypatch):
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    assert win.view.search.position()[1] == 2
    monkeypatch.setattr(win, "_confirm_revert", lambda: True)
    searches = _count_searches(win, monkeypatch)
    win.revert()
    assert win.view.search.position()[1] == 3
    assert win.find_bar._label.text().endswith(" of 3")
    assert searches == ["alpha"]


def test_saving_a_redaction_searches_again_once(opener, multipage_pdf, monkeypatch):
    """The save reads the file again. Its pages are the same, and the text under the redaction is
    gone, so only a new search can tell."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    (_page, boxes, _snippet) = win.view.search.hits()[0]
    win.undo_stack.push(AddAnnotationCommand(win.vdoc, 0, Redaction(rects=boxes)))
    assert win.view.search.position()[1] == 3      # a mark moves no page
    monkeypatch.setattr(win, "_confirm_commit", lambda: True)
    searches = _count_searches(win, monkeypatch)
    assert win._write_to(win.path)
    assert win.view.search.position()[1] == 2
    assert searches == ["alpha"]


def test_a_file_changed_on_disk_and_read_again_searches_again(opener, multipage_pdf, monkeypatch):
    """With no edit to undo, reading the file again leaves the history as it was, so nothing but
    the reload itself can start the search."""
    win = opener(multipage_pdf)
    _find(win, "alpha")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "alpha", fontsize=14)
    doc.new_page().insert_text((72, 100), "bravo", fontsize=14)
    doc.save(win.path + ".new")
    doc.close()
    os.replace(win.path + ".new", win.path)
    searches = _count_searches(win, monkeypatch)
    win._reload_external()
    assert searches == ["alpha"]
    assert win.find_bar._label.text() == "1 of 1"


def test_a_closed_bar_does_not_search_after_an_edit(opener, multipage_pdf, monkeypatch):
    win = opener(multipage_pdf)
    _find(win, "alpha")
    win.find_bar.hide_bar()
    searches = _count_searches(win, monkeypatch)
    win.undo_stack.push(DeleteCommand(win.vdoc, [0]))
    monkeypatch.setattr(win, "_confirm_revert", lambda: True)
    win.revert()
    assert searches == []
    assert win.view.search.position() == (-1, 0)
    assert win.view.search._items == []
