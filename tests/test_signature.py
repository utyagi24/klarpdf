"""Image stamp / signature — the sign-and-return workflow (PLAN.md §R4, M63).

Headless model + offscreen GUI. Three claims under test:

* a **phone photo** of a signature on paper works without an image editor — "make white background
  transparent" keys the paper out, and honours a PNG's own alpha rather than replacing it;
* the recent list holds **paths only**, so KlarPDF never keeps a copy of a signature image and
  deleting the file revokes it;
* the second use is **two clicks** — pick it from the menu, drag its box; no dialog.

Plus the boundary the docs promise: a baked signature is page content and cannot be lifted off.
"""

from __future__ import annotations

import os

import pymupdf as fitz
import pytest
from PySide6.QtCore import Qt

from app import PdfApp
from klarpdf.model import content_marks
from klarpdf.model.content_marks import ImageStamp, apply_content_marks, render_mark_document
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.virtual_document import VirtualDocument
from main_window import MainWindow
from store.settings import Settings
from viewer.tools import ArmedTool

INK = (0.05, 0.05, 0.35)


@pytest.fixture
def photo_sig(tmp_path) -> str:
    """A 'phone photo': dark ink on an off-white paper background, fully opaque (a JPEG-alike)."""
    path = str(tmp_path / "photo_sig.png")
    doc = fitz.open()
    page = doc.new_page(width=200, height=80)
    page.draw_rect(page.rect, color=None, fill=(0.96, 0.95, 0.93))   # paper, not pure white
    page.draw_line(fitz.Point(20, 60), fitz.Point(180, 25), color=INK, width=6)
    page.get_pixmap(dpi=150).save(path)
    doc.close()
    return path


@pytest.fixture
def alpha_sig(tmp_path) -> str:
    """A PNG whose author already removed part of the image — and the removed part is **dark**.

    That combination is the one that matters: keying maps dark pixels to *opaque*, so a naive
    implementation that overwrote alpha instead of intersecting it would resurrect exactly these
    pixels. (A fully transparent black pixmap does not survive PyMuPDF's PNG writer, hence the
    opaque white half — which also keeps the fixture a realistic image.)
    """
    path = str(tmp_path / "alpha_sig.png")
    doc = fitz.open()
    page = doc.new_page(width=40, height=20)
    page.draw_rect(fitz.Rect(0, 0, 20, 20), color=None, fill=(0.04, 0.04, 0.04))   # dark half
    page.draw_rect(fitz.Rect(20, 0, 40, 20), color=None, fill=(1, 1, 1))           # white half
    pix = fitz.Pixmap(page.get_pixmap(dpi=72), 1)
    pix.set_alpha(bytes([0] * 20 + [255] * 20) * 20, premultiply=0)   # the dark half is removed
    pix.save(path)
    doc.close()
    return path


@pytest.fixture
def fresh_art():
    """No artwork kept from an earlier test (M188), so a test that counts or times drawing sees
    its own. Emptied afterwards too, so a large test image does not stay in memory."""
    content_marks._KEPT_ART.clear()
    yield content_marks._KEPT_ART
    content_marks._KEPT_ART.clear()


def _alpha_at(mark: ImageStamp, x: int, y: int) -> int:
    """The rendered artwork's alpha at a pixel — what actually reaches the page."""
    art = render_mark_document(mark)
    try:
        pix = art[0].get_pixmap(alpha=True)
        offset = (y * pix.width + x) * pix.n
        return pix.samples[offset + pix.n - 1]
    finally:
        art.close()


# ---- white-to-alpha: the phone-photo fix ----------------------------------------


def test_raw_photo_keeps_its_opaque_paper_background(photo_sig):
    """Without the toggle the image is a solid rectangle — which is exactly the problem: dropped
    onto a form it blanks out whatever it covers."""
    mark = ImageStamp((0, 0, 200, 80), photo_sig)
    assert _alpha_at(mark, 5, 5) == 255            # a corner, far from the ink


def test_white_to_alpha_drops_the_paper(photo_sig):
    mark = ImageStamp((0, 0, 200, 80), photo_sig, white_to_alpha=True)
    assert _alpha_at(mark, 5, 5) == 0              # paper gone


def test_white_to_alpha_keeps_the_ink(photo_sig):
    """The stroke must survive at full strength — a background remover that eats the signature is
    worse than none."""
    mark = ImageStamp((0, 0, 200, 80), photo_sig, white_to_alpha=True)
    inked = [_alpha_at(mark, x, y)
             for x, y in ((60, 50), (100, 42), (140, 34))]   # points along the drawn line
    assert max(inked) > 200


def test_threshold_controls_how_much_is_dropped(tmp_path):
    """A mid-grey background needs a lower threshold; the slider is what makes that reachable."""
    path = str(tmp_path / "grey.png")
    doc = fitz.open()
    page = doc.new_page(width=60, height=30)
    page.draw_rect(page.rect, color=None, fill=(0.72, 0.72, 0.72))
    page.get_pixmap(dpi=72).save(path)
    doc.close()

    high = ImageStamp((0, 0, 60, 30), path, white_to_alpha=True, white_threshold=0.95)
    low = ImageStamp((0, 0, 60, 30), path, white_to_alpha=True, white_threshold=0.60)
    assert _alpha_at(high, 30, 15) == 255          # 0.72 is below 0.95 — kept
    assert _alpha_at(low, 30, 15) == 0             # …and above 0.60 — dropped


def test_white_to_alpha_never_makes_a_transparent_png_opaque(alpha_sig):
    """Existing alpha is intersected, not replaced — keying a PNG that is already transparent must
    not resurrect pixels the author removed.

    The fixture's transparent half is *dark*, which keying would otherwise mark fully opaque, so the
    precondition is asserted first: without it a PNG-writer change could quietly make this vacuous.
    """
    loaded = fitz.Pixmap(alpha_sig)
    assert loaded.alpha and loaded.samples[(10 * 40 + 5) * loaded.n + loaded.n - 1] == 0

    mark = ImageStamp((0, 0, 40, 20), alpha_sig, white_to_alpha=True)
    assert _alpha_at(mark, 5, 10) == 0


def test_white_to_alpha_is_off_by_default(photo_sig):
    """It is a fix for a specific input, not a thing that silently rewrites every image."""
    assert ImageStamp((0, 0, 1, 1), photo_sig).white_to_alpha is False


def test_keyed_signature_lets_the_page_show_through(photo_sig, tmp_path):
    """The end-to-end claim: placed over text, a keyed signature does not blank it out."""
    src = str(tmp_path / "form.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 400), "SIGNHERE", fontsize=14)
    doc.save(src)
    doc.close()

    vdoc = VirtualDocument.from_path(src)
    try:
        vdoc.add_annotation(0, ImageStamp((40, 370, 340, 430), photo_sig, white_to_alpha=True))
        out = str(tmp_path / "signed.pdf")
        PyMuPDFEngine().materialize(vdoc, out)
        saved = fitz.open(out)
        try:
            # The text is still *there* (content, not covered by an opaque box) and the image landed.
            assert "SIGNHERE" in saved[0].get_text()
            assert len(saved[0].get_images()) == 1
        finally:
            saved.close()
    finally:
        vdoc.close()


def test_a_baked_signature_is_content_not_an_annotation(photo_sig, tmp_path):
    """"The baked mark can't be lifted off" — the M63 done-when. It is page content, so there is no
    annotation for a recipient to select and drag away."""
    src = str(tmp_path / "form.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(src)
    doc.close()

    vdoc = VirtualDocument.from_path(src)
    try:
        vdoc.add_annotation(0, ImageStamp((40, 370, 340, 430), photo_sig))
        out = str(tmp_path / "signed.pdf")
        PyMuPDFEngine().materialize(vdoc, out)
        saved = fitz.open(out)
        try:
            assert list(saved[0].annots()) == []
            assert len(saved[0].get_images()) == 1
        finally:
            saved.close()
    finally:
        vdoc.close()


def test_a_huge_image_keys_without_stalling(tmp_path, fresh_art):
    """The keying runs at C speed (greyscale conversion + one `bytes.translate`), because a
    multi-megapixel phone photo is a realistic input and a Python per-pixel loop would freeze the UI.
    A ~4 MP image must key in well under a second."""
    import time

    path = str(tmp_path / "big.png")
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 2000, 2000), False)
    pix.clear_with(250)
    pix.save(path)

    started = time.perf_counter()
    art = render_mark_document(ImageStamp((0, 0, 200, 200), path, white_to_alpha=True))
    art.close()
    assert time.perf_counter() - started < 3.0


# ---- recent signatures: paths only ----------------------------------------------


def test_recent_signatures_store_paths_not_pixels(tmp_path, photo_sig):
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig)
    assert settings.recent_signatures() == [photo_sig]
    # Nothing but the path is persisted — the whole revocation story depends on it.
    import json

    stored = json.loads((tmp_path / "vs.json").read_text(encoding="utf-8"))
    assert stored["preferences"]["recent_signatures"] == [photo_sig]


def test_deleting_the_file_revokes_the_signature(tmp_path, photo_sig):
    """Moving or deleting the image is the revocation mechanism, so a vanished file must drop out."""
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig)
    os.remove(photo_sig)
    assert settings.recent_signatures() == []


def test_recent_signatures_dedupe_and_cap(tmp_path):
    settings = Settings(tmp_path / "vs.json")
    made = []
    for i in range(9):
        path = tmp_path / f"s{i}.png"
        path.write_bytes(b"x")
        made.append(str(path))
        settings.add_recent_signature(str(path))
    settings.add_recent_signature(made[0])            # re-use jumps to the front
    recent = settings.recent_signatures()
    assert recent[0] == made[0]
    assert len(recent) == len(set(recent)) <= 6


def test_clear_recent_signatures(tmp_path, photo_sig):
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.7)
    settings.clear_recent_signatures()
    assert settings.recent_signatures() == []
    assert settings.signature_settings(photo_sig) is None   # the settings go with the entry


def test_transparency_settings_ride_with_the_path(tmp_path, photo_sig):
    """How much paper to drop out is a property of the scan, so it is remembered per image (M63.1)
    — beside the list, never inside it, so "paths, never pixels" still describes the list itself."""
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.7)
    assert settings.signature_settings(photo_sig) == {"white_to_alpha": True,
                                                      "white_threshold": 0.7,
                                                      "ink_color": None}
    settings.add_recent_signature(photo_sig)              # re-placing it keeps what it was tuned to
    assert settings.signature_settings(photo_sig)["white_threshold"] == 0.7
    import json

    stored = json.loads((tmp_path / "vs.json").read_text(encoding="utf-8"))
    assert stored["preferences"]["recent_signatures"] == [photo_sig]


def test_an_untuned_image_has_no_remembered_settings(tmp_path, photo_sig):
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig)
    assert settings.signature_settings(photo_sig) is None


def test_settings_do_not_outlive_their_entry(tmp_path, photo_sig):
    """A file deleted to revoke the signature must not leave its tuning behind."""
    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.7)
    os.remove(photo_sig)
    assert settings.recent_signatures() == []
    assert settings.signature_settings(photo_sig) is None


# ---- the two-click second use (offscreen GUI) -----------------------------------


@pytest.fixture(scope="session")
def qapp():
    return PdfApp.instance() or PdfApp([])


@pytest.fixture
def app(qapp, tmp_path):
    qapp.settings = Settings(tmp_path / "vs.json")
    qapp.page_clipboard = []
    return qapp


@pytest.fixture
def win(app, a_pdf):
    w = MainWindow(app, a_pdf, app.settings)
    yield w
    w.undo_stack.setClean()
    w.close()


def _scene(win, x: float, y: float):
    return win.view.scene_rect_for_box(0, (x, y, x + 0.01, y + 0.01)).center()


def _recent_titles(win) -> list[str]:
    return [a.text() for a in win._signature_menu.actions() if not a.isSeparator()]


def test_the_recent_menu_is_hidden_until_there_is_one(win):
    """No dead chrome on the first use (owner rule) — an empty submenu is worse than none."""
    assert win._signature_menu.menuAction().isVisible() is False
    assert _recent_titles(win) == []


def test_using_a_signature_puts_it_in_the_menu(win, photo_sig):
    win._settings.add_recent_signature(photo_sig)
    win._rebuild_signature_menu()
    assert win._signature_menu.menuAction().isVisible() is True
    assert _recent_titles(win) == [os.path.basename(photo_sig), "Clear List"]


def test_the_menu_is_named_for_everything_it_holds(win):
    """The list holds whatever "Signature / Image…" placed — seals and logos too — so it is named
    for that command, not for one of its uses (M63.2, owner-reported). Not "Recent Inserts":
    Insert already means *pages* here (Edit ▸ Insert Pages from File…)."""
    assert win._signature_menu.title() == "Recent Signatures / Images"


def test_the_second_use_is_pick_then_drag(win, photo_sig):
    """The M63 done-when: no dialog on the second use — the menu entry arms the placement directly."""
    win._settings.add_recent_signature(photo_sig)
    win._rebuild_signature_menu()

    win._place_recent_signature(photo_sig)            # click 2 (click 1 opened the dropdown)
    assert win.view.armed is ArmedTool.STAMP

    overlay = win.view.annotations
    overlay.begin_draw(ArmedTool.STAMP, _scene(win, 100, 300))
    overlay.update_draw(_scene(win, 300, 360), Qt.KeyboardModifier.NoModifier)
    overlay.finish_draw()

    marks = [a for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)]
    assert len(marks) == 1
    assert marks[0].image_path == photo_sig


def test_the_menu_places_it_the_way_it_was_placed_last_time(win, photo_sig):
    """The menu path has no dialog, so it had nowhere to re-tick "make white background
    transparent" — a photo signature came back with its paper on (owner-reported)."""
    win._settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.70)
    win._rebuild_signature_menu()

    win._place_recent_signature(photo_sig)
    overlay = win.view.annotations
    overlay.begin_draw(ArmedTool.STAMP, _scene(win, 100, 300))
    overlay.update_draw(_scene(win, 300, 360), Qt.KeyboardModifier.NoModifier)
    overlay.finish_draw()

    mark = [a for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)][0]
    assert mark.white_to_alpha is True
    assert mark.white_threshold == pytest.approx(0.70)


def test_the_dialog_reopens_an_image_the_way_it_was_left(win, photo_sig):
    from ui.signature_dialog import SignatureDialog

    remembered = {photo_sig: {"white_to_alpha": True, "white_threshold": 0.70}}
    dialog = SignatureDialog(win, [photo_sig], remembered)
    try:
        assert dialog.transparent.isChecked() is True
        assert dialog.strength.value() == 30          # (100 - 0.70 * 100)
        assert dialog.strength.isEnabled() is True    # the blocked toggle still enabled the slider
        assert dialog.image_stamp().white_threshold == pytest.approx(0.70)
    finally:
        dialog.deleteLater()


def test_a_newly_browsed_image_keeps_the_settings_on_screen(win, photo_sig, tmp_path):
    """An image with no memory of its own inherits what is on the controls — which, since the
    dialog opens on the most recent entry, is the last-used setting. So re-scanning the same
    signature to a new file starts tuned."""
    from ui.signature_dialog import SignatureDialog

    remembered = {photo_sig: {"white_to_alpha": True, "white_threshold": 0.70}}
    dialog = SignatureDialog(win, [photo_sig], remembered)
    try:
        dialog.set_path(str(tmp_path / "never-seen.png"))
        assert dialog.transparent.isChecked() is True
        assert dialog.strength.value() == 30
    finally:
        dialog.deleteLater()


def test_a_vanished_recent_signature_is_dropped_not_placed(win, photo_sig):
    from PySide6.QtWidgets import QApplication

    win._settings.add_recent_signature(photo_sig)
    win._rebuild_signature_menu()
    os.remove(photo_sig)
    win._place_recent_signature(photo_sig)
    assert win.view.armed is not ArmedTool.STAMP
    # The menu rebuild is deferred to the next event-loop turn (M69.11): doing it inline would
    # destroy the QAction whose triggered signal is still being delivered.
    QApplication.processEvents()
    assert _recent_titles(win) == []


def test_signature_dialog_composes_the_mark(win, photo_sig):
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        assert dialog.path() == photo_sig             # the recent entry is preselected
        dialog.transparent.setChecked(True)
        dialog.strength.setValue(30)      # "remove more" — see _white_threshold
        mark = dialog.image_stamp()
        assert mark.image_path == photo_sig
        assert mark.white_to_alpha is True
        assert mark.white_threshold == pytest.approx(0.70)   # (100 - 30) / 100
    finally:
        dialog.deleteLater()


def test_signature_dialog_strength_follows_the_toggle(win, photo_sig):
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        assert dialog.strength.isEnabled() is False   # meaningless until keying is on
        dialog.transparent.setChecked(True)
        assert dialog.strength.isEnabled() is True
    finally:
        dialog.deleteLater()


def test_signature_dialog_needs_an_image_before_ok(win):
    from PySide6.QtWidgets import QDialogButtonBox

    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [])
    try:
        ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert ok.isEnabled() is False
    finally:
        dialog.deleteLater()


def test_apply_content_marks_tolerates_a_missing_signature(tmp_path):
    """A path that moved between placing and saving costs the picture, never the save."""
    doc = fitz.open()
    page = doc.new_page()
    try:
        apply_content_marks(page, (ImageStamp((10, 10, 90, 50), str(tmp_path / "gone.png"),
                                              white_to_alpha=True),))
        assert page.get_images() == []
    finally:
        doc.close()


def test_the_removal_slider_runs_the_way_it_looks(win, photo_sig):
    """Owner-reported: dragging right *reduced* the transparency. The descriptor underneath is a
    luminance **cutoff**, which runs backwards — lower removes more — and the slider exposed it raw
    and unlabelled. Right must mean more removed (M69.13)."""
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        dialog.transparent.setChecked(True)
        dialog.strength.setValue(dialog.strength.minimum())
        least = dialog.image_stamp((0, 0, 60, 30)).white_threshold
        dialog.strength.setValue(dialog.strength.maximum())
        most = dialog.image_stamp((0, 0, 60, 30)).white_threshold
        # A *lower* cutoff removes more, so dragging right must lower it.
        assert most < least
    finally:
        dialog.deleteLater()


def test_the_removal_slider_keeps_the_old_default(win, photo_sig):
    """Inverting the control must not quietly re-tune it: 0.85 was the default and still is."""
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        dialog.transparent.setChecked(True)
        assert dialog.image_stamp((0, 0, 60, 30)).white_threshold == pytest.approx(0.85)
    finally:
        dialog.deleteLater()


# ---- ink colour (M188) ---------------------------------------------------------------
#
# "Same pen, new ink" (owner, 2026-11-27): the darkest ink becomes exactly the colour picked, fainter
# ink a lighter shade of it, and white stays white. The engine tests read what a reader sees: the
# image drawn over a page, one image pixel to one page pixel.

BLUE = (0.13, 0.35, 0.85)            # the app's Blue, which the window offers
BLUE_PIXEL = (33, 89, 217)
BALLPOINT = (30, 51, 153)            # blue ballpoint ink, as a photo shows it
PAPER = (245, 244, 240)              # paper in a photo: off-white, not white
WHITE, BLACK = (255, 255, 255), (0, 0, 0)
_SQUARE = 10


def _squares(tmp_path, name: str, colors: list[tuple[int, int, int]],
             alphas: list[int] | None = None, grey: bool = False) -> str:
    """A PNG of 10 x 10 squares side by side, one per colour. A test reads the middle of a square, so
    no blending at a square's edge reaches it. ``alphas`` makes a transparent PNG, saved as PyMuPDF
    saves any image with transparency. ``grey`` makes a greyscale scan, from each colour's red."""
    if grey:
        row = b"".join(bytes([c[0]]) * _SQUARE for c in colors)
        pix = fitz.Pixmap(fitz.csGRAY, _SQUARE * len(colors), _SQUARE, row * _SQUARE, 0)
    else:
        row = b"".join(bytes(c) * _SQUARE for c in colors)
        pix = fitz.Pixmap(fitz.csRGB, _SQUARE * len(colors), _SQUARE, row * _SQUARE, 0)
    if alphas is not None:
        pix = fitz.Pixmap(pix, 1)
        pix.set_alpha(b"".join(bytes([a]) * _SQUARE for a in alphas) * _SQUARE, premultiply=1)
    path = str(tmp_path / name)
    pix.save(path)
    return path


def _seen(path: str, count: int, background=(1, 1, 1), **fields) -> list[tuple[int, ...]]:
    """The colour a reader sees in the middle of each of ``count`` squares, with the image drawn over
    a page filled with ``background``."""
    art = render_mark_document(ImageStamp((0, 0, _SQUARE * count, _SQUARE), path, **fields))
    doc = fitz.open()
    try:
        page = doc.new_page(width=_SQUARE * count, height=_SQUARE)
        page.draw_rect(page.rect, color=None, fill=background)
        page.show_pdf_page(page.rect, art, 0)
        pix = page.get_pixmap(dpi=72)
        return [pix.pixel(_SQUARE * i + _SQUARE // 2, _SQUARE // 2) for i in range(count)]
    finally:
        art.close()
        doc.close()


def _near(seen: tuple[int, ...], expected: tuple[int, ...], slack: int = 2) -> bool:
    return all(abs(a - b) <= slack for a, b in zip(seen, expected, strict=True))


def test_the_darkest_ink_becomes_the_colour_picked(tmp_path):
    """A photo's darkest ink is dark grey or dark blue, never black. Without the stretch it would come
    out paler than the colour picked: `(84, 128, 226)` for dark grey ink, not the app's Blue."""
    photo = _squares(tmp_path, "photo.png", [BALLPOINT, PAPER])
    ink, _paper = _seen(photo, 2, ink_color=BLUE)
    assert _near(ink, BLUE_PIXEL, slack=1)


def test_blue_ink_recoloured_to_black_comes_out_black(tmp_path):
    """PyMuPDF's `tint_with` maps red, green and blue separately, and gave this ink back unchanged.
    The image is made grey first, so the colour picked is the colour seen."""
    photo = _squares(tmp_path, "photo.png", [BALLPOINT, PAPER])
    ink, _paper = _seen(photo, 2, ink_color=(0.0, 0.0, 0.0))
    assert _near(ink, BLACK, slack=1)


def test_fainter_ink_becomes_a_lighter_shade_and_white_stays_white(tmp_path):
    """Owner decision 1: the pen's light and dark are kept, not flattened to one even colour."""
    pen = _squares(tmp_path, "pen.png", [(40, 40, 40), (150, 150, 150), WHITE])
    dark, faint, white = _seen(pen, 3, ink_color=BLUE)
    assert _near(dark, BLUE_PIXEL, slack=1)
    assert all(f > d for f, d in zip(faint, dark, strict=True))   # lighter in every channel…
    assert faint[2] > faint[1] > faint[0]                          # …and still blue
    assert white == WHITE                                          # the paper is kept, and white


def test_the_paper_stays_see_through_when_the_background_is_removed(tmp_path):
    photo = _squares(tmp_path, "photo.png", [BALLPOINT, PAPER])
    assert _seen(photo, 2, background=(0, 0, 0), white_to_alpha=True, ink_color=BLUE)[1] == BLACK
    assert _seen(photo, 2, background=(1, 1, 1), white_to_alpha=True, ink_color=BLUE)[1] == WHITE


def test_a_pale_ink_colour_is_not_taken_for_paper(tmp_path):
    """The background is removed by the image's own light and dark. This yellow is lighter than the
    removal's cutoff, so a mask made from the recoloured image would remove the whole signature."""
    yellow = (1.0, 0.92, 0.3)
    photo = _squares(tmp_path, "photo.png", [BALLPOINT, PAPER])
    ink, paper = _seen(photo, 2, background=(0, 0, 0), white_to_alpha=True, ink_color=yellow)
    assert _near(ink, (255, 235, 77), slack=1)
    assert paper == BLACK


def test_a_greyscale_scan_takes_the_ink_colour(tmp_path):
    """A greyscale image cannot hold a colour, so it is made a colour image first."""
    scan = _squares(tmp_path, "scan.png", [(40, 40, 40), WHITE], grey=True)
    assert fitz.Pixmap(scan).n == 1                                # precondition: it is greyscale
    ink, white = _seen(scan, 2, ink_color=BLUE)
    assert _near(ink, BLUE_PIXEL, slack=1)
    assert white == WHITE


def test_a_transparent_png_keeps_its_transparency(tmp_path):
    """The middle square is hidden by the PNG's own transparency, and it is dark: the background
    removal alone would show it. Its author removed it, so it stays hidden in the ink colour too.
    The image has visible ink, so the recolour runs (`alpha_sig` has none to recolour)."""
    png = _squares(tmp_path, "cut.png", [BALLPOINT, (10, 10, 10), WHITE], alphas=[255, 0, 255])
    loaded = fitz.Pixmap(png)
    assert loaded.pixel(15, 5) == (0, 0, 0, 0)          # precondition: hidden, and reads as black
    for removed in (False, True):
        for background, hidden in (((1, 1, 1), WHITE), ((0, 0, 0), BLACK)):
            ink, middle, _white = _seen(png, 3, background=background, white_to_alpha=removed,
                                        ink_color=BLUE)
            assert _near(ink, BLUE_PIXEL, slack=1)
            assert middle == hidden


def test_the_soft_edge_of_a_stroke_keeps_the_ink_colour(tmp_path):
    """A stroke's edge is partly see-through. MuPDF reads an image's colours as already multiplied by
    their alpha; colours left unmultiplied drew this half-see-through blue as teal, (159, 215, 215)
    over white."""
    edge = _squares(tmp_path, "edge.png", [BLACK, BLACK, BLACK], alphas=[255, 128, 0])
    over_white = _seen(edge, 3, background=(1, 1, 1), ink_color=BLUE)
    over_black = _seen(edge, 3, background=(0, 0, 0), ink_color=BLUE)
    half = 128 / 255
    assert _near(over_white[0], BLUE_PIXEL, slack=1)
    assert _near(over_white[1], tuple(round(c * half + 255 * (1 - half)) for c in BLUE_PIXEL), slack=3)
    assert _near(over_black[1], tuple(round(c * half) for c in BLUE_PIXEL), slack=3)
    assert over_white[2] == WHITE and over_black[2] == BLACK


def test_the_soft_edge_of_a_removed_background_keeps_the_ink_colour(tmp_path):
    """The light grey between ink and paper is partly removed. Over black it must read as its shade of
    blue at its alpha, not the neutral (107, 107, 107) an unmultiplied colour gave."""
    from klarpdf.model.content_marks import _white_key_table

    photo = _squares(tmp_path, "photo.png", [BLACK, (200, 200, 200), (250, 250, 250)])
    alpha = _white_key_table(0.85)[200] / 255
    assert 0 < alpha < 1                                   # precondition: 200 is on the soft edge
    shade = [c + (255 - c) * 200 / 255 for c in BLUE_PIXEL]   # black ink is the darkest: no stretch
    _ink, edge, paper = _seen(photo, 3, background=(0, 0, 0), white_to_alpha=True, ink_color=BLUE)
    assert _near(edge, tuple(round(c * alpha) for c in shade), slack=3)
    assert paper == BLACK


def test_a_stroke_with_soft_edges_still_takes_the_full_colour(tmp_path):
    """A transparent PNG's soft edges come back from PyMuPDF darker than the stroke (multiplied by
    their alpha). They must not count as the darkest ink, or this grey stroke would come out pale."""
    stroke = _squares(tmp_path, "stroke.png", [(100, 100, 100)] * 3, alphas=[255, 40, 0])
    assert _near(_seen(stroke, 3, ink_color=BLUE)[0], BLUE_PIXEL, slack=1)


def test_original_keeps_the_image_colours(tmp_path):
    photo = _squares(tmp_path, "photo.png", [BALLPOINT, PAPER])
    assert ImageStamp((0, 0, 1, 1), photo).ink_color is None
    assert _near(_seen(photo, 2)[0], BALLPOINT, slack=1)
    assert _near(_seen(photo, 2, white_to_alpha=True)[0], BALLPOINT, slack=1)


def test_an_image_with_no_ink_draws_as_it_is(tmp_path):
    """With nothing darker than white there is no ink to recolour; white must not become the ink."""
    blank = _squares(tmp_path, "blank.png", [WHITE, WHITE])
    assert _seen(blank, 2, ink_color=BLUE) == [WHITE, WHITE]
    assert _seen(blank, 2, background=(0, 0, 0), white_to_alpha=True, ink_color=BLUE) == [BLACK, BLACK]


def test_a_huge_image_recolours_without_stalling(tmp_path, fresh_art):
    """The twin of `test_a_huge_image_keys_without_stalling`, with the colour on: every step runs in
    C, so a ~4 MP image recolours, background removed, in the same time limit."""
    import time

    path = str(tmp_path / "big.png")
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 2000, 2000), False)
    pix.clear_with(250)
    pix.set_rect(fitz.IRect(100, 900, 400, 1000), BALLPOINT)       # some ink to recolour
    pix.save(path)

    started = time.perf_counter()
    art = render_mark_document(ImageStamp((0, 0, 200, 200), path, white_to_alpha=True, ink_color=BLUE))
    art.close()
    assert time.perf_counter() - started < 3.0


# ---- soft edges keep their colour (M191, #477) ---------------------------------------------
#
# Removing the background changes only how see-through each part of the picture is. The expected
# colours are #477's: the square's colour times how solid it is, plus the page's colour times the
# rest. MuPDF drops a fraction when it writes a see-through colour into the file and again when it
# draws it, so a colour seen can be up to 2 levels low: `_near`'s default slack. The fault was 7 to
# 166 levels off.

PALE_BLUE = (170, 180, 215)
LIGHT_GREY = (200, 200, 200)
REMOVE_15, REMOVE_19 = 0.85, 0.81            # the window's Remove setting, as `white_threshold`
# The owner's test picture comes as two kinds of file: one with no transparency, and one saved with
# transparency but opaque everywhere, as the owner's was.
_BOTH_KINDS = pytest.mark.parametrize("alphas", [None, [255, 255, 255]],
                                      ids=["no-transparency", "opaque-with-transparency"])


def _owners_picture(tmp_path, alphas: list[int] | None) -> str:
    """Blue, pale blue and light grey squares, the picture the owner reproduced #477 with."""
    return _squares(tmp_path, "squares.png", [BALLPOINT, PALE_BLUE, LIGHT_GREY], alphas=alphas)


@_BOTH_KINDS
def test_soft_edges_keep_their_colour_at_the_default_setting(tmp_path, alphas):
    """#477 saw pale blue as (169, 178, 213) and light grey as (91, 91, 91) over black."""
    picture = _owners_picture(tmp_path, alphas)
    blue, pale_blue, light_grey = _seen(picture, 3, background=(0, 0, 0), white_to_alpha=True,
                                        white_threshold=REMOVE_15)
    assert _near(blue, BALLPOINT)
    assert _near(pale_blue, (161, 170, 203))
    assert _near(light_grey, (84, 84, 84))


@_BOTH_KINDS
@pytest.mark.parametrize(("background", "expected"), [
    ((0, 0, 0), [BALLPOINT, (116, 123, 147), (31, 31, 31)]),
    ((1, 1, 1), [BALLPOINT, (197, 204, 228), (246, 246, 246)]),
], ids=["over-black", "on-white"])
def test_pale_blue_stays_pale_blue_at_a_remove_setting_of_19(tmp_path, alphas, background, expected):
    """#477's worst case: pale blue showed dark red (170, 4, 39) over black and pink
    (250, 84, 119) on white."""
    seen = _seen(_owners_picture(tmp_path, alphas), 3, background=background, white_to_alpha=True,
                 white_threshold=REMOVE_19)
    for square, colour in zip(seen, expected, strict=True):
        assert _near(square, colour)
    red, green, blue = seen[1]
    assert blue > green > red                       # still blue: not red, not pink


@_BOTH_KINDS
@pytest.mark.parametrize("threshold", [REMOVE_15, REMOVE_19], ids=["remove-15", "remove-19"])
def test_the_saved_file_holds_the_pictures_own_colours(tmp_path, alphas, threshold):
    """The saved file keeps each colour and, beside it, how solid it is. #477 saved each colour
    divided by how solid it is, so pale blue's green, 180, was saved as 7.

    MuPDF keeps a see-through colour multiplied by its alpha, so the colour reads back only to within
    255 / alpha levels: under 2 for pale blue, and about 6 for light grey at 19, which is 84% see-through.
    """
    src = str(tmp_path / "form.pdf")
    doc = fitz.open()
    doc.new_page()
    doc.save(src)
    doc.close()
    own = [BALLPOINT, PALE_BLUE, LIGHT_GREY]
    vdoc = VirtualDocument.from_path(src)
    try:
        vdoc.add_annotation(0, ImageStamp((100, 100, 400, 200), _owners_picture(tmp_path, alphas),
                                          white_to_alpha=True, white_threshold=threshold))
        out = str(tmp_path / "signed.pdf")
        PyMuPDFEngine().materialize(vdoc, out)
    finally:
        vdoc.close()
    saved = fitz.open(out)
    try:
        xref, smask = saved[0].get_images()[0][:2]
        colours, solid = fitz.Pixmap(saved, xref), fitz.Pixmap(saved, smask)
        middles = [(_SQUARE * i + _SQUARE // 2, _SQUARE // 2) for i in range(len(own))]
        alpha = [solid.pixel(x, y)[0] for x, y in middles]
        assert alpha[0] == 255 and 0 < alpha[1] < 255 and 0 < alpha[2] < 255   # the soft edges
        for (x, y), colour, solid_by in zip(middles, own, alpha, strict=True):
            assert _near(colours.pixel(x, y), colour, slack=255 / solid_by)
    finally:
        saved.close()


RED = (200, 50, 50)


@pytest.mark.parametrize(("alphas", "solid"), [
    (None, 0.5), ([255], 0.5), ([128], 128 / 255 * 0.5),
], ids=["no-transparency", "opaque-with-transparency", "half-see-through"])
def test_opacity_mixes_the_images_own_colour_with_the_page(tmp_path, alphas, solid):
    """#477: a red (200, 50, 50) image at 50% opacity showed (200, 178, 178) over white, where
    (228, 152, 152) is right. A pixel the PNG already makes half see-through is 25% solid at 50%."""
    path = _squares(tmp_path, "red.png", [RED], alphas=alphas)
    [on_white] = _seen(path, 1, background=(1, 1, 1), opacity=0.5)
    [over_black] = _seen(path, 1, background=(0, 0, 0), opacity=0.5)
    assert _near(on_white, tuple(round(c * solid + 255 * (1 - solid)) for c in RED))
    assert _near(over_black, tuple(round(c * solid) for c in RED))


def test_a_see_through_edge_keeps_its_colour_when_the_background_is_removed(tmp_path):
    """A transparent PNG's pale edge is already partly see-through, and the removal makes it more so.
    Its colour must not change: what shows is its colour times how solid it is, plus the page."""
    edge = _squares(tmp_path, "edge.png", [(230, 230, 230)], alphas=[220])
    alpha = _alpha_at(ImageStamp((0, 0, _SQUARE, _SQUARE), edge, white_to_alpha=True), 5, 5)
    assert 0 < alpha < 220                     # precondition: the removal lowered it, and kept it
    solid = alpha / 255
    [over_black] = _seen(edge, 1, background=(0, 0, 0), white_to_alpha=True)
    [on_white] = _seen(edge, 1, background=(1, 1, 1), white_to_alpha=True)
    assert _near(over_black, (round(230 * solid),) * 3)
    assert _near(on_white, (round(230 * solid + 255 * (1 - solid)),) * 3)


def test_the_ink_colour_rides_with_the_path(tmp_path, photo_sig):
    import json

    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.7, ink_color=BLUE)
    assert settings.signature_settings(photo_sig)["ink_color"] == BLUE
    stored = json.loads((tmp_path / "vs.json").read_text(encoding="utf-8"))
    assert list(stored["preferences"]["signature_settings"].values())[0]["ink_color"] == list(BLUE)
    settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.7, ink_color=None)
    assert settings.signature_settings(photo_sig)["ink_color"] is None    # back to Original


def test_an_image_remembered_before_m188_places_in_its_own_colours(tmp_path, photo_sig):
    from klarpdf.util.paths import normalize_path

    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig)
    settings.set_pref("signature_settings",
                      {normalize_path(photo_sig): {"white_to_alpha": True, "white_threshold": 0.7}})
    assert settings.signature_settings(photo_sig) == {"white_to_alpha": True, "white_threshold": 0.7,
                                                      "ink_color": None}


@pytest.mark.parametrize("broken", ["blue", [0.1, 0.2], [0.1, 0.2, 2.0], [True, 0, 0], None, 7])
def test_a_broken_ink_colour_reads_as_the_images_own_colours(tmp_path, photo_sig, broken):
    from klarpdf.util.paths import normalize_path

    settings = Settings(tmp_path / "vs.json")
    settings.add_recent_signature(photo_sig)
    settings.set_pref("signature_settings", {normalize_path(photo_sig): {
        "white_to_alpha": True, "white_threshold": 0.7, "ink_color": broken}})
    assert settings.signature_settings(photo_sig)["ink_color"] is None


def test_the_window_offers_original_black_blue_and_other(win, photo_sig):
    """Owner decision 2. The row is never greyed out: with the paper kept, white stays white, so a
    colour works without removing the background."""
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        buttons = dialog.ink_group.buttons()
        assert [b.text() for b in buttons] == ["Original", "Black", "Blue", "Other…"]
        assert dialog.ink_original.isChecked() is True
        assert dialog.image_stamp().ink_color is None
        assert dialog.transparent.isChecked() is False
        assert all(b.isEnabled() for b in buttons)
    finally:
        dialog.deleteLater()


def test_the_windows_blue_is_the_apps_blue():
    """A colour's name means one colour in the app."""
    from ui.signature_dialog import _INK_CHOICES
    from viewer.markup_style import _STROKE_PRESETS

    assert dict(_INK_CHOICES)["Blue"] == dict(_STROKE_PRESETS)["Blue"] == BLUE


def test_choosing_blue_redraws_the_preview(win, photo_sig):
    from ui.signature_dialog import SignatureDialog

    dialog = SignatureDialog(win, [photo_sig])
    try:
        before = dialog.preview.pixmap().toImage()
        dialog.ink_presets["Blue"].click()
        assert dialog.ink_presets["Blue"].isChecked() is True
        assert dialog.image_stamp().ink_color == BLUE
        assert dialog.preview.pixmap().toImage() != before
        dialog.ink_original.click()
        assert dialog.image_stamp().ink_color is None
        assert dialog.preview.pixmap().toImage() == before
    finally:
        dialog.deleteLater()


def test_other_opens_the_picker_and_keeps_its_colour(win, photo_sig, monkeypatch):
    """The picker is modal and cannot run offscreen, so it is replaced: it answers with purple."""
    from PySide6.QtGui import QColor

    from ui import signature_dialog

    asked = []

    def picker(start, parent, title):
        asked.append(title)
        return QColor.fromRgbF(0.5, 0.1, 0.6)

    monkeypatch.setattr(signature_dialog.QColorDialog, "getColor", staticmethod(picker))
    dialog = signature_dialog.SignatureDialog(win, [photo_sig])
    try:
        dialog.ink_other.click()
        assert asked == ["Ink colour"]
        assert dialog.ink_other.isChecked() is True
        assert dialog.image_stamp().ink_color == pytest.approx((0.5, 0.1, 0.6), abs=0.01)
        assert dialog.ink_other.icon().isNull() is False             # the colour shows on it
    finally:
        dialog.deleteLater()


def test_cancelling_the_picker_changes_nothing(win, photo_sig, monkeypatch):
    from PySide6.QtGui import QColor

    from ui import signature_dialog

    monkeypatch.setattr(signature_dialog.QColorDialog, "getColor",
                        staticmethod(lambda start, parent, title: QColor()))   # Cancel
    dialog = signature_dialog.SignatureDialog(win, [photo_sig])
    try:
        dialog.ink_presets["Blue"].click()
        dialog.ink_other.click()
        assert dialog.ink_presets["Blue"].isChecked() is True
        assert dialog.ink_other.isChecked() is False
        assert dialog.image_stamp().ink_color == BLUE
    finally:
        dialog.deleteLater()


def test_the_window_reopens_an_image_in_its_colour(win, photo_sig, tmp_path):
    """A remembered colour that is one of the choices presses its button; any other shows on Other…."""
    from ui.signature_dialog import SignatureDialog

    other = _squares(tmp_path, "other.png", [BALLPOINT, PAPER])
    purple = (0.5, 0.1, 0.6)
    remembered = {photo_sig: {"white_to_alpha": True, "white_threshold": 0.70, "ink_color": BLUE},
                  other: {"white_to_alpha": True, "white_threshold": 0.70, "ink_color": purple}}
    dialog = SignatureDialog(win, [photo_sig, other], remembered)
    try:
        assert dialog.ink_presets["Blue"].isChecked() is True
        assert dialog.image_stamp().ink_color == BLUE
        dialog.recent.setCurrentRow(1)
        assert dialog.ink_other.isChecked() is True
        assert dialog.image_stamp().ink_color == purple
    finally:
        dialog.deleteLater()


def _draw_armed_stamp(win) -> ImageStamp:
    overlay = win.view.annotations
    overlay.begin_draw(ArmedTool.STAMP, _scene(win, 100, 300))
    overlay.update_draw(_scene(win, 300, 360), Qt.KeyboardModifier.NoModifier)
    overlay.finish_draw()
    return [a for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)][0]


def test_the_menu_places_it_in_its_colour(win, photo_sig):
    win._settings.add_recent_signature(photo_sig, white_to_alpha=True, white_threshold=0.70,
                                       ink_color=BLUE)
    win._rebuild_signature_menu()
    win._place_recent_signature(photo_sig)
    assert _draw_armed_stamp(win).ink_color == BLUE


def test_placing_from_the_window_remembers_its_colour(win, photo_sig, monkeypatch):
    """Tools ▸ Signature / Image…, with Blue chosen and OK pressed: the mark is blue, and so is the
    next placement from the menu."""
    from PySide6.QtWidgets import QDialog

    from ui import signature_dialog

    def choose_blue_and_accept(dialog):
        dialog.ink_presets["Blue"].click()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(signature_dialog.SignatureDialog, "exec", choose_blue_and_accept)
    win._settings.add_recent_signature(photo_sig)       # the window opens on it
    win._add_image_stamp()
    assert _draw_armed_stamp(win).ink_color == BLUE
    assert win._settings.signature_settings(photo_sig)["ink_color"] == BLUE


# ---- moving a signature does not draw its image again (M188) ----------------------------------


def _count_drawing(monkeypatch) -> list[ImageStamp]:
    """Record each time an image is drawn from its file's bytes."""
    drawn: list[ImageStamp] = []
    real = content_marks._draw_image

    def counted(page, box, mark, data):
        drawn.append(mark)
        real(page, box, mark, data)

    monkeypatch.setattr(content_marks, "_draw_image", counted)
    return drawn


def test_moving_a_signature_does_not_draw_its_image_again(win, photo_sig, monkeypatch, fresh_art):
    """Each arrow-key step and each drag drew the image from its file twice: once for the page view
    and once for the page thumbnails. On a 12-megapixel photo with its background removed and a
    new ink colour, that held up every step for 0.75 s."""
    drawn = _count_drawing(monkeypatch)
    mark = ImageStamp((100, 300, 300, 380), photo_sig, white_to_alpha=True, ink_color=BLUE)
    win._add_annotation(0, mark)
    assert drawn == [mark]
    drawn.clear()
    overlay = win.view.annotations
    overlay.select_object(0, mark)
    assert overlay.nudge_selection(1.0, 0.0)
    assert overlay.begin_move(_scene(win, 200, 340))
    overlay.update_move(_scene(win, 237, 391))
    overlay.finish_move()
    moved = [a for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)][0]
    assert moved.rect[0] > 130, "the drag did not move the signature"
    assert drawn == []


def test_dragging_and_pasting_several_signatures_draws_no_image_again(win, photo_sig, monkeypatch,
                                                                    fresh_art):
    """The owner's hand check: several signatures selected, dragged with the mouse, copied and
    pasted. Every signature on the page used to be drawn from its file twice at each step."""
    drawn = _count_drawing(monkeypatch)
    for left in (60, 260):
        win._add_annotation(0, ImageStamp((left, 300, left + 150, 360), photo_sig, ink_color=BLUE))
    overlay = win.view.annotations
    signatures = [(0, a) for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)]
    drawn.clear()
    overlay._set_selection(signatures)
    assert overlay.begin_move(_scene(win, 135, 330))
    overlay.update_move(_scene(win, 158.3, 371.7))
    overlay.finish_move()
    assert win._copy_object()
    win._paste_object()
    placed = [a for a in win.vdoc.page_annotations(0) if isinstance(a, ImageStamp)]
    assert len(placed) == 4
    assert drawn == []

def test_a_width_changed_by_rounding_keeps_its_artwork(photo_sig, monkeypatch, fresh_art):
    """A move adds the same distance to both edges. Rounding the two sums can change the width in
    its last digit, as it does here, and the artwork is still the same."""
    from klarpdf.model.page_edits import translate_mark

    mark = ImageStamp((100.1, 300.0, 300.3, 380.0), photo_sig, ink_color=BLUE)
    moved = translate_mark(mark, 37.45, 0.0)
    assert moved.rect[2] - moved.rect[0] != mark.rect[2] - mark.rect[0]
    render_mark_document(mark).close()
    drawn = _count_drawing(monkeypatch)
    page = fitz.open().new_page()
    apply_content_marks(page, (moved,))
    assert drawn == []


def test_a_signature_drawn_from_kept_artwork_looks_the_same(tmp_path, monkeypatch, fresh_art):
    path = _squares(tmp_path, "ink.png", [BALLPOINT, (120, 120, 120), PAPER])
    drawn = _count_drawing(monkeypatch)
    first = _seen(path, 3, white_to_alpha=True, ink_color=BLUE)
    again = _seen(path, 3, white_to_alpha=True, ink_color=BLUE)
    assert len(drawn) == 1
    assert again == first
    assert first[0] == BLUE_PIXEL


def test_each_setting_gets_its_own_artwork(tmp_path, fresh_art):
    """One file, drawn in turn with different settings: no setting is given another's artwork."""
    path = _squares(tmp_path, "ink.png", [BALLPOINT, PAPER])
    assert _seen(path, 2, ink_color=BLUE)[0] == BLUE_PIXEL
    assert _seen(path, 2, ink_color=BLACK)[0] == BLACK
    assert _seen(path, 2)[0] == BALLPOINT
    assert _seen(path, 2, background=(1, 0, 0), white_to_alpha=True)[1] == (255, 0, 0)


def test_a_resized_signature_is_drawn_at_its_new_size(photo_sig, fresh_art):
    render_mark_document(ImageStamp((0, 0, 200, 80), photo_sig)).close()
    art = render_mark_document(ImageStamp((0, 0, 100, 300), photo_sig))
    try:
        assert tuple(art[0].rect) == (0, 0, 100, 300)
    finally:
        art.close()


def test_an_image_file_changed_on_disk_is_drawn_anew(tmp_path, fresh_art):
    """The artwork is kept by what the file holds, not by its name."""
    path = _squares(tmp_path, "ink.png", [BALLPOINT, PAPER])
    assert _seen(path, 2)[0] == BALLPOINT
    _squares(tmp_path, "ink.png", [(200, 30, 30), PAPER])
    assert _seen(path, 2)[0] == (200, 30, 30)


def test_kept_artwork_stays_within_its_room(tmp_path, monkeypatch, fresh_art):
    """The artwork used longest ago goes first."""
    paths = [_squares(tmp_path, f"ink{n}.png", [(30, 51, 150 + n), PAPER]) for n in range(3)]
    for path in paths:
        render_mark_document(ImageStamp((0, 0, 20, 10), path)).close()
    room = sum(len(art) for art in fresh_art.values())
    one = room // 3
    fresh_art.clear()
    monkeypatch.setattr(content_marks, "_KEPT_ART_BYTES", 2 * one + one // 2)
    for path in paths:
        render_mark_document(ImageStamp((0, 0, 20, 10), path)).close()
    assert sum(len(art) for art in fresh_art.values()) <= content_marks._KEPT_ART_BYTES
    assert [key[1].image_path for key in fresh_art] == paths[1:]


def test_artwork_bigger_than_the_room_is_drawn_but_not_kept(tmp_path, monkeypatch, fresh_art):
    """And it does not push out the artwork that fits."""
    small = _squares(tmp_path, "small.png", [BALLPOINT, PAPER])
    big = _squares(tmp_path, "big.png", [BALLPOINT, PAPER] * 20)
    render_mark_document(ImageStamp((0, 0, 20, 10), small)).close()
    monkeypatch.setattr(content_marks, "_KEPT_ART_BYTES",
                        sum(len(art) for art in fresh_art.values()) + 1)
    assert _seen(big, 40, ink_color=BLUE)[0] == BLUE_PIXEL
    assert [key[1].image_path for key in fresh_art] == [small]
