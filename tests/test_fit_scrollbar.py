"""A fit never chases its own scrollbar (PLAN.md §M160, #420). Offscreen GUI.

A fit sized the page from the viewport as it stood. The viewport's width depends on whether a
scrollbar is showing, and whether one shows depends on the page. On a one-page document, in a
window close to the page's own shape, the two chased each other: each fit showed or hid a bar, each
bar resized the viewport and fitted again, and the loop doubled every 250 ms until the window hung.
It was reported as a hang on toggling the sidebar, which produced such a window on a laptop. There
were two ways in, one per fit:

* **Fit Width**: a page too tall without the vertical bar and short enough with it.
* **Fit Page**: rounding left the fitted page 5e-13 px wider than the space it was fitted to. Qt
  counts any excess as overflow, so a page that fitted exactly brought both bars at once.

The fit now sizes the page from the viewport without its scrollbars, so a scrollbar coming or
going cannot change the zoom.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QRectF

from app import PdfApp
from klarpdf.model.virtual_document import VirtualDocument
from viewer.pdf_view import PdfView

#: Events processed after each resize. A view caught in the loop changes its zoom on nearly every
#: pass (measured: 13 changes in 13 passes), and a settled one changes it once at most.
_PASSES = 12


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


def _letter_pdf(path, pages: int) -> str:
    doc = fitz.open()
    for _ in range(pages):
        doc.new_page(width=612, height=792)   # Letter, as reported; new_page's default is A4
    doc.save(path)
    doc.close()
    return str(path)


@pytest.fixture
def one_page(tmp_path) -> str:
    return _letter_pdf(tmp_path / "one.pdf", 1)


def _open(qapp, path, width, height) -> PdfView:
    view = PdfView(VirtualDocument.from_path(path))
    view.resize(width, height)
    view.show()
    qapp.processEvents()
    view.open_at({})
    qapp.processEvents()
    return view


def _resize(qapp, view, width, height) -> int:
    """Resize ``view`` and let the event loop run. Returns how many times the zoom changed."""
    changes: list[float] = []
    view.zoomChanged.connect(changes.append)
    try:
        view.resize(width, height)
        for _ in range(_PASSES):
            qapp.processEvents()
    finally:
        view.zoomChanged.disconnect(changes.append)
    return len(changes)


def _state(view) -> tuple[int, int, float, float, bool, bool]:
    vp, scene = view.viewport().size(), view.sceneRect()
    return (vp.width(), vp.height(), scene.width(), scene.height(),
            view.verticalScrollBar().isVisible(), view.horizontalScrollBar().isVisible())


def test_fit_width_settles_where_the_page_fits_only_beside_its_scrollbar(qapp, one_page):
    """The Fit Width loop. A Letter page fitted 700 px wide is too tall for a view under ~880 px
    and short enough once the bar takes its width, so heights near there were the loop. The sweep
    has to cross that band to mean anything, so the test asks to see it."""
    view = _open(qapp, one_page, 700, 700)
    view.fit_width()
    qapp.processEvents()
    in_the_band = 0
    for height in range(860, 920, 2):
        changes = _resize(qapp, view, 700, height)
        assert changes <= 1, f"the zoom changed {changes} times at 700x{height}"
        vp_w, vp_h, scene_w, scene_h, vbar, hbar = _state(view)
        assert not hbar, f"700x{height}"
        assert scene_w <= vp_w and (vbar or scene_h <= vp_h), f"700x{height}"
        if vbar:
            assert scene_w == pytest.approx(vp_w), f"700x{height}: fitted beside the bar"
        elif vp_w - scene_w >= 1:
            in_the_band += 1   # fitted to leave room for a bar that it then did not need
    assert in_the_band, "the sweep never reached the heights that looped"


def test_fit_page_settles_where_the_window_has_the_pages_shape(qapp, one_page):
    """The Fit Page loop: an 800 px view looped at 624 px wide, where the page fits both ways at
    once. A single page in Fit Page never needs a scrollbar, and it fills the view one way."""
    view = _open(qapp, one_page, 900, 800)
    for width in range(660, 590, -2):
        changes = _resize(qapp, view, width, 800)
        assert changes <= 1, f"the zoom changed {changes} times at {width}x800"
        vp_w, vp_h, scene_w, scene_h, vbar, hbar = _state(view)
        assert not (vbar or hbar), f"{width}x800"
        assert scene_w <= vp_w and scene_h <= vp_h, f"{width}x800"
        assert scene_w == pytest.approx(vp_w) or scene_h == pytest.approx(vp_h), f"{width}x800"


def test_a_fitted_page_is_never_a_hair_wider_than_its_space(qapp, one_page):
    """The rounding behind the Fit Page loop, checked without Qt deciding anything: the scene built
    from a fitted zoom is no bigger than the space, at every size. 410 of these 1,200 widths came
    out 5e-13 px over before the fit stepped the zoom down."""
    view = _open(qapp, one_page, 600, 600)
    sizes = view._page_sizes()
    for size in range(300, 1500):
        zoom = view._fit_zoom_in(size, 10_000, False)
        _placed, scene_w, _h = view._layout(view._scale_at(zoom), sizes)
        assert scene_w <= size, f"Fit Width {scene_w!r} in {size}"
        zoom = view._fit_zoom_in(10_000, size, True)
        _placed, _w, scene_h = view._layout(view._scale_at(zoom), sizes)
        assert scene_h <= size, f"Fit Page {scene_h!r} in {size}"


@pytest.mark.parametrize("fit", ["width", "page"])
def test_a_long_document_still_fits_beside_its_scrollbar(qapp, tmp_path, fit):
    """The ordinary case is unchanged: eight pages are always taller than the view, so the bar is
    always there and the page fits the width beside it, with no horizontal bar."""
    view = _open(qapp, _letter_pdf(tmp_path / "eight.pdf", 8), 700, 700)
    getattr(view, f"fit_{fit}")()
    qapp.processEvents()
    for width in (520, 600, 700, 820):
        assert _resize(qapp, view, width, 700) <= 1
        vp_w, _vp_h, scene_w, _scene_h, vbar, hbar = _state(view)
        assert vbar and not hbar, f"{width}x700"
        assert scene_w <= vp_w, f"{width}x700"
        if fit == "width":
            assert scene_w == pytest.approx(vp_w), f"{width}x700"


# ---- M197, #507: a fit does not change the page it fits ----------------------------------------
#
# The fits size the current page. On a document whose pages change shape, the view a fit left could
# make another page current, and the next resize fitted that page instead. Two fits could each make
# the other page current, and each showed or hid the horizontal scrollbar, which resized the view
# and fitted again. The window stopped responding. Reported on three Letter pages, portrait,
# landscape, portrait, in a tall window with the landscape page at the top.


def _mixed_pdf(path) -> str:
    doc = fitz.open()
    for width, height in ((612, 792), (792, 612), (612, 792)):
        doc.new_page(width=width, height=height)
    doc.save(path)
    doc.close()
    return str(path)


def _largest_on_screen(view) -> int:
    """The page that fills most of the view: the current page before M197, ties aside."""
    shown = view.mapToScene(view.viewport().rect()).boundingRect()
    areas = []
    for page in view._pages:
        part = shown.intersected(QRectF(page["x"], page["y"], page["w"], page["h"]))
        areas.append(part.width() * part.height())
    return max(range(len(areas)), key=areas.__getitem__)


def _resize_guarded(qapp, view, width, height) -> int:
    """:func:`_resize`, but a loop is stopped after a few turns, so a failure does not run on."""
    changes: list[float] = []

    def note(zoom: float) -> None:
        changes.append(zoom)
        if len(changes) > 6:
            view._fit_mode = None   # ends the loop; the count already fails the test

    view.zoomChanged.connect(note)
    try:
        view.resize(width, height)
        for _ in range(_PASSES):
            qapp.processEvents()
    finally:
        view.zoomChanged.disconnect(note)
    return len(changes)


@pytest.mark.parametrize("fit", ["page", "width"])
@pytest.mark.parametrize(("layout", "width", "heights"), [
    ("single", 790, range(1100, 1290, 10)),   # main looped at 790x1130
    ("facing", 1000, range(700, 1010, 20)),   # main looped at 1000x980
])
def test_a_fit_settles_on_pages_that_change_shape(qapp, tmp_path, fit, layout, width, heights):
    """The reader scrolls a fifth of the way into the landscape page, then drags the window's
    bottom edge. Every step settles, and the current page does not change.

    The drag has to reach the windows where another row fills more of the view than the current
    page's row, which is where it looped. On ``main`` before M197, both drags looped at the size
    noted above, and the zoom changed more than 100 times there."""
    view = _open(qapp, _mixed_pdf(tmp_path / "mixed.pdf"), width, heights[0])
    view.set_page_layout(layout)
    getattr(view, f"fit_{fit}")()
    qapp.processEvents()
    view.goto_page(1)
    bar = view.verticalScrollBar()
    bar.setValue(bar.value() + round(0.2 * view._pages[1]["h"]))   # the reader scrolls
    qapp.processEvents()
    reading = view.current_page
    in_the_band = 0
    for height in heights:
        changes = _resize_guarded(qapp, view, width, height)
        assert changes <= 1, f"the zoom changed {changes} times at {width}x{height}"
        assert view.current_page == reading, f"{width}x{height}"
        if view._row_of(_largest_on_screen(view)) != view._row_of(reading):
            in_the_band += 1
    assert in_the_band, "the drag never reached the windows that looped"


def _banner_pdf(path) -> str:
    """Portrait, a short wide page, portrait. Fitted, the short page fills less of the view than
    the portrait page below it."""
    doc = fitz.open()
    for width, height in ((612, 792), (792, 300), (612, 792)):
        doc.new_page(width=width, height=height)
    doc.save(path)
    doc.close()
    return str(path)


@pytest.mark.parametrize("fit", ["page", "width"])
def test_a_fit_button_keeps_the_page_it_fitted(qapp, tmp_path, fit):
    """Clicking Fit Page or Fit Width on the short page fits that page, and it stays current. On
    ``main`` before M197, Fit Width looped here with no resize at all, and Fit Page made the page
    below current and changed the zoom a second time."""
    view = _open(qapp, _banner_pdf(tmp_path / "banner.pdf"), 790, 700)
    view.set_zoom(1.0)
    view.goto_page(1)
    qapp.processEvents()
    assert view.current_page == 1
    changes: list[float] = []

    def note(zoom: float) -> None:
        changes.append(zoom)
        if len(changes) > 6:
            view._fit_mode = None   # ends a loop; the count already fails the test

    view.zoomChanged.connect(note)
    getattr(view, f"fit_{fit}")()
    for _ in range(_PASSES):
        qapp.processEvents()
    assert len(changes) == 1
    assert view.current_page == 1
    assert _largest_on_screen(view) == 2, "the page below no longer fills more of the view"


def test_a_document_reopened_on_a_short_page_opens_on_it(qapp, tmp_path):
    """The page a document is reopened on is the page Fit Page fits, and it stays current. Before
    M197 the page below it became current, and the first resize fitted that page instead."""
    view = PdfView(VirtualDocument.from_path(_banner_pdf(tmp_path / "banner.pdf")))
    changes: list[float] = []
    view.zoomChanged.connect(changes.append)
    view.resize(790, 700)
    view.show()
    qapp.processEvents()
    view.open_at({"page": 1})
    for _ in range(_PASSES):
        qapp.processEvents()
    assert view.current_page == 1
    assert len(changes) == 1


def test_switching_to_two_pages_and_back_keeps_the_page(qapp, tmp_path):
    """With a fit on, switching layout re-fits and goes to the current page. Before M197 the fit's
    own placement chose the current page again, and on a spread of two pages of equal area the
    earlier one won: the reader on page 2 came back to page 1."""
    view = PdfView(VirtualDocument.from_path(_mixed_pdf(tmp_path / "mixed.pdf")))
    view.resize(1000, 1100)
    view.show()
    qapp.processEvents()
    view.open_at({"page": 1})
    qapp.processEvents()
    view.set_page_layout("facing")
    qapp.processEvents()
    assert view.current_page == 1
    view.set_page_layout("single")
    qapp.processEvents()
    assert view.current_page == 1


def test_a_scroll_by_the_reader_ends_the_hold(qapp, tmp_path):
    """The fitted page stays current only until the reader moves. The first scroll makes the page
    that fills most of the view current again, as before M197."""
    view = _open(qapp, _banner_pdf(tmp_path / "banner.pdf"), 790, 700)
    view.set_zoom(1.0)
    view.goto_page(1)
    view.fit_page()
    qapp.processEvents()
    assert view.current_page == 1 and _largest_on_screen(view) == 2
    view.verticalScrollBar().setValue(view.verticalScrollBar().value() + 1)
    qapp.processEvents()
    assert view.current_page == 2
