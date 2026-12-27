"""Word-box text selection + clipboard copy (PLAN.md, Viewer — the feature QPdfView lacks).

Selection is built from :func:`klarpdf.model.page_reading.page_words`: the page's words in reading order,
with replacement text (ActualText) in place of what the page draws (M213.5). Mouse-down hit-tests to an
anchor word; drag hit-tests to a cursor word; the selection is the inclusive range between them in reading
order. Selected word boxes are painted as highlight rects; copy joins the words to the clipboard. The
selected text is exactly the preserved OCR layer.

Cross-page selection falls out of the global (page, word) ordering and is supported
best-effort — single-page selection is the thoroughly tested path (PLAN.md flags cross-page in
continuous scroll as a follow-up).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pymupdf as fitz
from PySide6.QtCore import QPointF
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import QGraphicsRectItem

from klarpdf.model.page_parts import Part
from klarpdf.model.page_reading import as_text, page_words
from viewer.blend import MultiplyRectItem
from viewer.tools import ArmedTool

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_reading import PageWord
    from klarpdf.model.tuples import Box
    from viewer.pdf_view import PdfView

_SELECTION = QColor(0, 120, 215, 80)   # translucent selection blue (normal text selection)
# While a drag-over-text tool is armed, the live selection is painted in the tool's *final* colour
# instead of the selection blue — so a highlight reads in its colour and a text-redaction reads
# black from the first drag, and the applied result replaces the selection seamlessly (no
# blue→colour flip, no perceived delay on release). An armed highlight asks the window for the
# *sticky* colour (M76.2 — the constant here previewed the default yellow whatever colour was
# chosen, which then visibly "converted" on release; owner report). Underline/strikeout stay the
# selection blue on purpose: their mark is a thin line, and washing the whole band in opaque red
# would preview something the release does not produce. Black ~ the opaque redaction bar.
#
# The armed *highlight* is not in the table below, because since M84.2 it is not a colour but a
# whole paint recipe — opaque, multiply-blended, matching the committed mark exactly. Keeping its
# fallback here as a fourth QColor would have left two paths for one tool, and the un-wired one
# (this fixture-only case) would still have alpha-blended: pale preview, vivid mark. It lives in
# `_highlight_preview_rgb` with the wired case instead, as raw RGB.
_HIGHLIGHT_FALLBACK = (1.0, 0.86, 0.10)   # Highlight's own default, for when nothing is wired
_REDACT_ARMED = QColor(0, 0, 0, 130)
_ARMED_SELECTION_COLOUR: dict[ArmedTool | None, QColor] = {
    ArmedTool.REDACT_TEXT: _REDACT_ARMED,
}
_DRAG_THRESHOLD = 4.0  # scene units the pointer must move before a drag counts as a selection


def _word_at(words: list[PageWord], x: float, y: float) -> int | None:
    """The word that covers the point. A word drawn at an angle can lie over others, and a drawing with replacement text
    can lie under them. Both can be far larger, and can be clicked beside the others. So the others come first."""
    tilted = drawing = None
    for i, w in enumerate(words):
        for n, (bar, (x0, y0, x1, y1)) in enumerate(w.boxes):
            if x0 <= x <= x1 and y0 <= y <= y1:
                if bar >= 0 and not w.outlines:
                    return i
                if bar < 0:
                    drawing = i if drawing is None else drawing
                elif tilted is None and fitz.Point(x, y) in fitz.Quad(w.outlines[n]):   # its box holds more
                    tilted = i
    return drawing if tilted is None else tilted


def _lines_at(words: list[PageWord], y: float) -> set[int]:
    """The lines that reach over the height ``y``. Not those at an angle: they can reach over half the page."""
    spans: dict[int, tuple[float, float]] = {}
    for w in words:
        for bar, (_x0, y0, _x1, y1) in w.boxes if not w.outlines else ():
            top, bottom = spans.get(bar, (y0, y1))
            spans[bar] = min(top, y0), max(bottom, y1)
    return {bar for bar, (top, bottom) in spans.items() if top <= y <= bottom}


class TextSelection:
    def __init__(self, view: PdfView) -> None:
        self._view = view
        self._words: dict[int, list[PageWord]] = {}   # page_index -> words in reading order
        self._items: list[QGraphicsRectItem] = []
        self._anchor: tuple[int, int] | None = None   # (page_index, word_order_index)
        self._cursor: tuple[int, int] | None = None
        self.active = False
        self._press: QPointF | None = None  # scene point where the press started
        self._pending_anchor: tuple[int, int] | None = None  # nearest word at press, promoted once dragging
        self._moved = False             # has the drag passed the threshold yet?
        self._band: tuple[int, int] | None = None   # page range the painted items cover (M89.6)

    # ---- word data --------------------------------------------------------------

    def _words_for(self, page_index: int) -> list[PageWord]:
        cached = self._words.get(page_index)
        if cached is None:
            ref = self._view._vdoc.ordered[page_index]
            # Only what the page itself prints, so it makes no difference that a mark or a form field was
            # moved or changed since the file was read.
            page = self._view._vdoc.page_of(ref)
            cached = page_words(page, Part("page", page, frame=ref.crop_override))
            self._words[page_index] = cached
        return cached

    def invalidate(self) -> None:
        """Drop the cached per-page word geometry. Called by the view on :meth:`PdfView.reload`
        (after an edit), since a reorder / delete remaps page indices — otherwise selection would hit
        another page's word boxes."""
        self._words.clear()

    def has_word_at(self, scene_pt: QPointF) -> bool:
        """True when a word's box contains the point — the press-point test the combined Redact
        tool resolves its gesture on (M72). Exact containment, never nearest-snap: a press in the
        margin must mean *block*, not the closest line of text."""
        return self._word_containing(scene_pt) is not None

    def _word_containing(self, scene_pt: QPointF) -> tuple[int, int] | None:
        """Exact hit: the word whose box contains the point, else None (no nearest-snap)."""
        page_index, local = self._view.page_and_local_at(scene_pt)
        if page_index is None or local is None:
            return None
        i = _word_at(self._words_for(page_index), local.x(), local.y())
        return None if i is None else (page_index, i)

    def _hit(self, scene_pt: QPointF) -> tuple[int, int] | None:
        page_index, local = self._view.page_and_local_at(scene_pt)
        if page_index is None or local is None:
            return None
        words = self._words_for(page_index)
        if not words:
            return None
        exact = self._word_containing(scene_pt)
        if exact is not None:
            return exact
        lx, ly = local.x(), local.y()
        # No exact hit: snap to the nearest word. Beside a line, past its end or in the space before it, that is a word
        # of the line: a drag along a line must not jump to text above it that happens to be nearer (M216.3). Anywhere
        # else, vertical distance weighs more, so we lock to the correct line before choosing within it. Replacement
        # text of several words is one piece, and can be as wide as the page. It is as near as its nearest end.
        beside = _lines_at(words, ly)
        best_i, best_d = 0, None
        for i, w in enumerate(words):
            for bar, (x0, y0, x1, y1) in w.boxes:
                if beside and bar not in beside:
                    continue
                cx = min(max(lx, x0), x1) if " " in w.text else (x0 + x1) / 2
                cy = (y0 + y1) / 2
                d = 4 * (cy - ly) ** 2 + (cx - lx) ** 2
                if best_d is None or d < best_d:
                    best_i, best_d = i, d
        return (page_index, best_i)

    # ---- mouse-driven lifecycle -------------------------------------------------

    def begin(self, scene_pt: QPointF) -> bool:
        """Handle a left-press. Clears any current selection (a click deselects, like Preview)
        and arms a potential drag. Returns True if it consumed the event."""
        self.clear()  # press always deselects; a drag below rebuilds the selection
        self.active = True
        self._press = scene_pt
        self._pending_anchor = self._hit(scene_pt)  # nearest word, promoted only once dragging
        self._moved = False
        return True

    def update_to(self, scene_pt: QPointF) -> None:
        if not self.active:
            return
        if not self._moved:
            if self._press is None:
                return
            if abs(scene_pt.x() - self._press.x()) + abs(scene_pt.y() - self._press.y()) < _DRAG_THRESHOLD:
                return  # a tiny jitter during a click is not a selection
        hit = self._hit(scene_pt)
        if not self._moved:
            anchor = self._pending_anchor if self._pending_anchor is not None else hit
            if anchor is None:
                return  # drag started off any page and hasn't reached one yet
            self._anchor = anchor
            self._moved = True
        if hit is not None:
            self._cursor = hit
        self.repaint()

    def finish(self) -> None:
        # A press with no qualifying drag leaves anchor/cursor unset → nothing selected.
        self.active = False

    def select_word_at(self, scene_pt: QPointF) -> bool:
        """Double-click: select the whole word under the point (Preview-style). Clicking off
        any word clears the selection. Returns True if it consumed the event."""
        hit = self._word_containing(scene_pt)
        self.clear()
        if hit is None:
            return False
        self._anchor = self._cursor = hit
        self.repaint()
        return True

    def clear(self) -> None:
        self._anchor = self._cursor = None
        self.active = False
        self._press = None
        self._pending_anchor = None
        self._moved = False
        self._clear_items()

    # ---- selection content ------------------------------------------------------

    def select_all(self) -> bool:
        """Select every word in the **whole document** (M89.6). Returns whether anything was
        selected.

        Whole document, not the current page: both Edge and Brave do it that way, and in a viewer
        that scrolls continuously there is no page boundary a reader would recognise as the limit of
        "all". It is nearly free in the model, which has always carried the selection as a
        ``(page_index, word_index)`` anchor/cursor pair spanning pages — this just pins it to the
        two ends.

        The ends are the first and last pages that **have words**, not simply page 0 and page n−1:
        a leading or trailing scanned page has none, and an anchor on a non-existent word index
        would select nothing at all. A document with no text layer anywhere selects nothing and
        does not error — Edge behaves identically, and it is the right answer for an image-only PDF.
        """
        pages = range(len(self._view._vdoc.ordered))
        first = next((p for p in pages if self._words_for(p)), None)
        self.clear()
        if first is None:
            return False
        last = next(p for p in reversed(pages) if self._words_for(p))
        self._anchor = (first, 0)
        self._cursor = (last, len(self._words_for(last)) - 1)
        self.repaint()
        return True

    def selected_words(self, band: tuple[int, int] | None = None) -> list[tuple[int, int, PageWord]]:
        """``(page_index, order_index, word)`` for the inclusive selection.

        ``band`` clips the result to a range of page indices — what :meth:`repaint` passes so that
        painting costs the pages on screen rather than the pages selected (M89.6). Everything that
        asks *what is selected* (copy, the markup verbs) still asks for all of it.
        """
        if self._anchor is None or self._cursor is None:
            return []
        lo, hi = sorted((self._anchor, self._cursor))
        first, last = lo[0], hi[0]
        if band is not None:
            first, last = max(first, band[0]), min(last, band[1])
        out: list[tuple[int, int, PageWord]] = []
        for page_index in range(first, last + 1):
            words = self._words_for(page_index)
            start = lo[1] if page_index == lo[0] else 0
            end = hi[1] if page_index == hi[0] else len(words) - 1
            for i in range(start, end + 1):
                out.append((page_index, i, words[i]))
        return out

    def line_bars(self, band: tuple[int, int] | None = None) -> dict[int, list[Box]]:
        """The selection as one unioned box **per line, per page** — ``{page_index: [box, …]}``,
        each box a ``(x0, y0, x1, y1)`` tuple in page coordinates.

        Words already carry the numbers of the lines they are drawn on, so a selected run on one line is
        a contiguous index range whose boxes union cleanly. A drawing with replacement text, such as a
        signature, is a bar of its own: a drawn capital can be two lines high, and one bar with its line
        would cover the line below. This is not a new shape: it is exactly
        what :meth:`MainWindow._selection_line_bars` has always built before committing a highlight
        or a redaction bar — a continuous strip with no inter-word gaps, which for redaction also
        hides word lengths. Painting the *preview* per word was the odd one out, and coalescing it
        makes what you drag and what you get the same picture.

        ``band`` clips to a page range; see :meth:`selected_words`.
        """
        bars: dict[tuple[int, int], list[float]] = {}
        for page_index, _i, w in self.selected_words(band):
            for number, (x0, y0, x1, y1) in w.boxes:
                bar = bars.get((page_index, number))
                if bar is None:
                    bars[page_index, number] = [x0, y0, x1, y1]
                else:
                    bar[0], bar[1] = min(bar[0], x0), min(bar[1], y0)
                    bar[2], bar[3] = max(bar[2], x1), max(bar[3], y1)
        by_page: dict[int, list[Box]] = {}
        for (page_index, _number), bar in bars.items():
            by_page.setdefault(page_index, []).append((bar[0], bar[1], bar[2], bar[3]))
        return by_page

    def selected_text(self) -> str:
        return as_text((page_index, word) for page_index, _i, word in self.selected_words())

    def copy(self) -> bool:
        """Copy the current selection to the clipboard. Returns False if nothing selected."""
        text = self.selected_text()
        if not text:
            return False
        QGuiApplication.clipboard().setText(text)
        return True

    # ---- highlight painting -----------------------------------------------------

    def _clear_items(self) -> None:
        scene = self._view.scene()
        for item in self._items:
            try:
                if item.scene() is scene:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # already destroyed by scene.clear() during a rebuild
        self._items.clear()

    def _highlight_preview_rgb(self) -> tuple[float, float, float] | None:
        """The sticky highlight colour when a Highlight drag is armed, else ``None``.

        Split out because the answer decides **two** things — the brush *and* the blend mode — and
        a preview that got one without the other is exactly the flip M84.2 exists to prevent.
        """
        if self._view.armed is ArmedTool.HIGHLIGHT:
            return self._view.highlight_preview_color or _HIGHLIGHT_FALLBACK
        return None

    def _armed_brush(self) -> QBrush:
        """The colour the live selection paints in. A plain selection is the selection blue; an
        armed drag-over-text tool previews in its *final* colour so the applied mark replaces it
        seamlessly (no colour flip on release). Highlight reads the sticky colour the window keeps
        on the view (M76.2), so the chosen colour shows from the first drag — the constant here is
        only the default-yellow fallback when no colour has been wired.

        A highlight preview is **opaque**, because it paints through :class:`MultiplyRectItem`
        (M84.2): multiply supplies the translucency, and the alpha 120 this used to carry would
        wash the colour a second time — leaving the preview pale and making the committed mark
        jump vivid on release. The M73 sticky-markup flow shows that preview constantly, so the
        two have to move together."""
        rgb = self._highlight_preview_rgb()
        if rgb is not None:
            return QBrush(QColor.fromRgbF(*rgb))
        return QBrush(_ARMED_SELECTION_COLOUR.get(self._view.armed, _SELECTION))

    def repaint(self) -> None:
        """Rebuild the selection's rects from the logical selection (also called after zoom/rebuild).

        **The model holds the whole selection; the scene holds only what is on screen** (M89.6).
        This used to put one ``QGraphicsRectItem`` in the scene per selected *word*, over every
        selected page — and ``_build_scene`` calls ``scene.clear()`` on every zoom step, which is
        O(items). Measured offscreen (2026-07-27):

        ======================  ==============  ================
        Selected words          Add to scene    ``scene.clear()``
        ======================  ==============  ================
        25,000 (~50 pages)      0.08 s          0.24 s
        100,000 (~200 pages)    0.39 s          2.96 s
        247,500 (~500 pages)    0.91 s          **20.64 s**
        ======================  ==============  ================

        So a document-wide selection followed by one zoom step froze the app for twenty seconds.
        This is a **pre-existing latent bug, not one Ctrl+A introduces** — a drag carried across
        several hundred pages reaches the same state today; M89.6 merely makes it one keystroke.
        Two changes bound it: painting is clipped to :meth:`PdfView.overlay_band`, so the item count
        follows viewport size rather than document length, and each line's run is coalesced into one
        rect (:meth:`line_bars`), which takes roughly another order of magnitude off what remains.
        """
        self._clear_items()
        scene = self._view.scene()
        brush = self._armed_brush()
        # Only a highlight preview multiplies. A plain selection is a *selection indicator*, not a
        # mark — the selection blue must stay source-over, and so must the underline / strikeout
        # bands, whose committed mark is a thin line rather than a fill.
        item_type = QGraphicsRectItem if self._highlight_preview_rgb() is None else MultiplyRectItem
        self._band = self._view.overlay_band()
        for page_index, boxes in self.line_bars(self._band).items():
            page = self._view.page_scene_rect(page_index)
            for box in boxes:
                # A crop can go through a letter, and what it cuts off must not show (M228).
                item = item_type(self._view.scene_rect_for_box(page_index, box).intersected(page))
                item.setBrush(brush)
                item.setPen(QColor(0, 0, 0, 0))
                item.setZValue(10)
                scene.addItem(item)
                self._items.append(item)

    def repaint_for_scroll(self) -> None:
        """Repaint when a scroll has moved the painted band (M89.6).

        Necessary *because* :meth:`repaint` clips: selected text scrolling in from off screen has
        nothing painted over it until the band that owns it is redrawn. Returns immediately when
        nothing is selected or the band has not moved, which is the overwhelmingly common case for a
        scroll event.
        """
        if self._anchor is None or self._cursor is None:
            return
        if self._view.overlay_band() == self._band:
            return
        self.repaint()
