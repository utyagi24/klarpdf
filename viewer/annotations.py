"""On-screen annotation preview + the text-box & redaction tools (PLAN.md, M20 / M21).

The rendered page pixmap does not include annotations (they only bake in at materialise), so this
controller paints them as scene overlay items — translucent rects for highlights, a bordered box +
text for text-boxes, opaque fill bars for redactions — the same pattern as ``text_selection`` /
``search``. It also drives the interactive tools, all routed from ``PdfView``:

* **Place text box** (one-shot armed): a click on a page opens an inline editor that **auto-grows in
  width and height** as you type; committing adds a ``TextBox`` (undoable). Placement is clamped to
  the page.
* **Move text box** (SELECT mode): press-drag an existing box to reposition it (clamped to the
  page) — committed as an in-place descriptor swap so it is one undo step.
* **Re-edit text box** (SELECT double-click): reopen the editor on an existing box; emptying it
  removes the box.
* **Redaction** (one-shot armed): a left-drag rubber-bands a rectangle, committed as a
  single-rect ``Redaction``.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pymupdf as fitz
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFocusEvent,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import (
    QAbstractGraphicsShapeItem,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QPlainTextEdit,
)

from klarpdf.model.content_marks import (
    CONTENT_MARK_TYPES,
    ContentMark,
    art_scale,
    art_size,
    drawn_angle,
    placed_at_origin,
    render_mark_document,
)
from klarpdf.model.foreign_annots import ForeignAnnot, ForeignDeletion, ForeignMove, ForeignRename
from klarpdf.model.form_fields import NewField
from klarpdf.model.page_edits import (
    TEXTBOX_PITCH,
    Highlight,
    InkStroke,
    Line,
    Redaction,
    Shape,
    Strikeout,
    TextBox,
    Underline,
    fitted_to_its_lines,
    mark_bounds,
    rects_of,
    restyle_mark,
    scale_mark,
    textbox_height,
    textbox_lines,
    textbox_min_width,
    textbox_origin,
    translate_mark,
)
from klarpdf.model.page_letters import union
from klarpdf.model.picture_size import zoom_within
from klarpdf.model.pymupdf_constants import PDF_ANNOT_TEXT
from klarpdf.model.tuples import Box, Color, Point
from klarpdf.model.upright import turned_box, turned_point
from viewer.blend import MultiplyPixmapItem, MultiplyRectItem
from viewer.edited_page import draw_new_field
from viewer.markup_style import MarkupStyle
from viewer.note_editor import NoteEditor, wash
from viewer.page_shapes import shape_item
from viewer.pixmap_cache import MOST_HELPER_PIXELS, pixmap_bytes
from viewer.resize_handles import ResizeHandles, resized_rect
from viewer.text_format_bar import TextBoxStyle, TextFormatBar, qt_font
from viewer.tips import as_written
from viewer.tools import ArmedTool

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.model.page_edits import Mark, PageEdit, TextMarkup
    from viewer.pdf_view import PdfView

_TEXTBOX_DEFAULT = (200.0, 56.0)  # starting size for a new box, in page points (then auto-grows)
_MIN_BOX_W, _MIN_BOX_H = 40.0, 20.0  # a text box never shrinks below this (page points)
_MIN_REDACT = 3.0                 # ignore a redaction drag smaller than this (a stray click)
_MIN_DRAW = 2.0                   # ignore a draw drag smaller than this (page points)
_HIT_PAD = 3.0                    # grab slack around thin drawn marks (page points)
# Fraction of the page a content mark must span before it stops being a click target (see
# AnnotationOverlay.covers_page). Just under 1 so a watermark laid on the page box still counts
# after floating-point rounding, and so a nearly-full-page mark behaves like a full-page one.
_PAGE_COVER = 0.98

# The on-page note glyph (M90.2), in **logical pixels** rather than page points — deliberately.
# Zoom rebuilds the scene rather than scaling the view (``QGraphicsView.scale()``), so a scene-unit size is
# a constant on-screen size: the badge stays legible at Fit Page on a 300-page report and never
# balloons at 400%. Page-point sizing would have failed the "legible at low zoom" criterion by
# construction.
_NOTE_GLYPH_PX = 15.0
_NOTE_GLYPH_MARGIN = 3.0    # gap between the badge and the page edge it sits against
# Above every mark (the [6, 7) band) and below the transient UI — search hits (9), selection (10),
# live gestures (11+). A note glyph is chrome *about* a mark, so it must never be buried by one.
_NOTE_GLYPH_Z = 8.0
# A **foreign** comment's badge is grey (M90.4), not its host's colour: a ForeignAnnot carries no
# colour to take, and grey is exactly the right signal for a comment that is read-only until the
# mark is adopted. So the badge says whose note it is before it is opened. Public because the
# window's read-only popup washes itself in the same grey — one colour for "not yours (yet)".
FOREIGN_NOTE_GREY = (0.52, 0.52, 0.57)
# Which foreign kinds get a badge: the **text markups**, not the sticky note. A `Text` annotation
# already draws its own note icon into the page pixmap, so a badge beside it would be our chrome
# duplicating the file's.
_FOREIGN_NOTE_KINDS = frozenset({"Highlight", "Underline", "StrikeOut", "Squiggly"})

# The markup / draw style (colour · width · fill) is picked from the shared, sticky
# :class:`~viewer.markup_style.MarkupStyle` (M59.5) — its defaults are the old M58 fixed
# redline-red-at-2pt, so an untouched picker draws exactly as before.

_DRAWN_TYPES = (InkStroke, Line, Shape)

# Everything the object tools (select / marquee / move / resize / z-order / clipboard) act on. The
# R4 content marks (M62) join by being free-placed rects: they hit-test, select, move and resize
# through the same code as a shape, even though they bake into page content rather than staying
# annotations. That reuse **is** M62's "placement mode (drag rect, move, corner-resize until save)"
# — there is no second placement system.
#
# Public because the window's right-click menu must offer exactly these marks the object verbs.
# It used to keep its own hand-written copy of the list, which silently went stale when the content
# marks joined — stamps then selected, moved and copied by keyboard but had no Copy/Cut on the menu.
#
# `NewField` (M69) is here for the same reason and was missed the same way (M69.14): both
# `translate_mark` and `scale_mark` have always handled it, and its `bounding_rect` is documented
# as existing "so the viewer's shared hit-test / outline helpers work on it unchanged" — but it was
# never added here, so a placed field could not be selected, moved, resized or marqueed. A created
# field is a free-placed rect like any other; it is drawn by the form overlay rather than this one,
# which is what let the omission go unnoticed.
OBJECT_TYPES = _DRAWN_TYPES + CONTENT_MARK_TYPES + (NewField,)
#: The same kinds, as a type. Each has `bounding_rect()`.
ObjectMark = InkStroke | Line | Shape | ContentMark | NewField

#: Where the marks of a page lie together (:meth:`AnnotationOverlay._put`): over the tint of the form fields (5). Above:
#: marks for redaction (8.5), search hits (9), text selection (10), the live gesture (11), selection chrome (12–14).
_SHEET_Z = 5.5
# The order of the marks among themselves. Every annotation lives in ``[_ANNOT_Z_BASE, _ANNOT_Z_BASE + 1)``, spread
# by its index in the page's tuple (see :meth:`AnnotationOverlay._annot_z`), so paint order follows
# the model's z-order instead of the mark's type.
_UNSET = object()  # "no band supplied" — distinct from a genuine `None` band (paint everything)
_ANNOT_Z_BASE = 6.0
# A mark for redaction lies over everything else on the page, whatever its place in the page's tuple: a save removes
# all that is under it, a text box or a stamp of the reader's too (M216.3).
_REDACTION_Z = 8.5
# Content marks bake into the page's *content stream*, so they belong below every annotation.
# An `under=True` watermark sits a hair lower still, under the over-content stamps.
_CONTENT_MARK_Z = 5.6
_WATERMARK_Z = 5.4
# How many rasterised content-mark previews to keep. A content mark is the one overlay built by
# rendering a real PDF, so re-rasterising it on every repaint made an edit cost ~98ms *per
# transparent signature* (M69.12) — linear in how many were in view, which is what made dragging
# anything else lag once a few were placed. Bounded, so a document full of distinct marks costs
# memory like a document full of distinct marks and not more. A picture does not depend on
# where its mark sits, so moving a mark keeps it (M188).
_MARK_PIXMAP_CACHE = 48
#: And at most this much memory: each zoom of a watermark over a whole page is a large picture of its own (M232).
_MARK_PIXMAP_BYTES = 256 * 1024 * 1024

# Preview raster resolution for a content mark, in pixels per page point. 2× keeps a stamp crisp at
# 100% zoom without re-rendering on every zoom step; the *saved* mark is vector regardless.
_CONTENT_MARK_SCALE = 2.0


def _shows_nothing(mark: object) -> bool:
    """A shape with neither a border nor a fill (M155): it is in the file, but nothing of it shows."""
    return isinstance(mark, Shape) and mark.color is None and mark.fill_color is None


def _dist_point_segment(px: float, py: float, ax: float, ay: float,
                        bx: float, by: float) -> float:
    """Shortest distance from point ``(px, py)`` to the segment ``(ax, ay)``–``(bx, by)`` (page
    points). The building block for hitting a *thin* mark by its actual geometry rather than its
    bounding box — so a pen loop or a diagonal line is grabbed only near the drawn line, not
    anywhere inside its (possibly huge) box."""
    dx, dy = bx - ax, by - ay
    seg_len2 = dx * dx + dy * dy
    if seg_len2 <= 1e-9:            # degenerate segment (a point)
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / seg_len2
    t = max(0.0, min(1.0, t))      # clamp to the segment (nearest point is an endpoint past the ends)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _line_shaft_path(start: Point, end: Point) -> QPainterPath:
    """The line segment itself, in page points (no arrowheads)."""
    path = QPainterPath()
    path.moveTo(*start)
    path.lineTo(*end)
    return path


def _arrowheads_path(start: Point, end: Point, arrow_start: bool, arrow_end: bool,
                     width: float) -> QPainterPath:
    """The open-arrow head strokes where flagged (empty if none), in page points.

    Kept **separate from the shaft** so the heads can be stroked *solid* even on a dashed line — how
    the saved PDF renders a line ending (PyMuPDF draws an OPEN_ARROW solid regardless of the border
    dash), so drawing the on-screen head dashed was a WYSIWYG mismatch. A dashed chevron also just
    reads as broken. Same head geometry as before, only split out."""
    path = QPainterPath()
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    if length < 1e-6:
        return path
    head = max(6.0, width * 4.0)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    spread = math.radians(25)
    if arrow_end:
        for side in (-spread, spread):
            path.moveTo(*end)
            path.lineTo(end[0] - head * math.cos(angle + side),
                        end[1] - head * math.sin(angle + side))
    if arrow_start:
        back = angle + math.pi
        for side in (-spread, spread):
            path.moveTo(*start)
            path.lineTo(start[0] - head * math.cos(back + side),
                        start[1] - head * math.sin(back + side))
    return path


_MARK_NOUNS = {
    "TextBox": "text box",
    "InkStroke": "ink",
    "Line": "line",
    "Shape": "shape",
    "Stamp": "stamp",
    "ImageStamp": "image",
    "NewField": "form field",
}


def _note_bubble_path(box: QRectF) -> QPainterPath:
    """A speech bubble filling ``box`` — a rounded body over a tail at the bottom-left.

    Drawn as one closed path rather than a rounded rect plus a triangle, so the badge takes a
    single 1px outline all the way round instead of showing the seam where the two would meet.
    Proportions are tuned at :data:`_NOTE_GLYPH_PX`: the body takes the top ~72% and the tail drops
    from just inside the left rounding, which is what still reads as *speech* at 15 px.
    """
    w, h = box.width(), box.height()
    body = QRectF(box.left(), box.top(), w, h * 0.72)
    path = QPainterPath()
    path.addRoundedRect(body, w * 0.22, w * 0.22)
    tail = QPainterPath()
    tail.moveTo(box.left() + w * 0.26, body.bottom() - 1.0)
    tail.lineTo(box.left() + w * 0.26, box.bottom())
    tail.lineTo(box.left() + w * 0.60, body.bottom() - 1.0)
    tail.closeSubpath()
    return path.united(tail).simplified()


def mark_noun(mark: object) -> str:
    """What to call a mark in an undo label. Falls back to the class name so a future descriptor
    gets a serviceable label instead of a KeyError in the middle of a drag."""
    return _MARK_NOUNS.get(type(mark).__name__, type(mark).__name__.lower())


def _move_label(mark: object) -> str:
    return f"Move {mark_noun(mark)}"


class _TextBoxEditor(QPlainTextEdit):
    committed = Signal()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.committed.emit()


class _TextBoxFrame(QGraphicsRectItem):
    """A text box's fill and outline, which cuts its text off where the saved drawing does: at the
    box less half its outline (#435). Lines that cannot fit, because the box has reached the bottom
    of the page, are then cut off in the view as they are in the file, not shown in one and lost in
    the other. The text items stay the box's own children, so only the shape changes."""

    def __init__(self, rect: QRectF, inset: float) -> None:
        super().__init__(rect)
        self._clip = rect.adjusted(inset, inset, -inset, -inset)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemClipsChildrenToShape)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self._clip)
        return path


class AnnotationOverlay:
    def __init__(
        self,
        view: PdfView,
        on_add: Callable[[int, PageEdit], object],
        on_remove: Callable[[int, object], object] | None = None,
        on_replace: Callable[[int, object, PageEdit, str | None], object] | None = None,
        on_select: Callable[[object], object] | None = None,
        on_replace_many: Callable[[int, Sequence[tuple[object, PageEdit]], str], object] | None = None,
        on_remove_many: Callable[[int, Sequence[object], str], object] | None = None,
        on_nudge: Callable[[int, Sequence[tuple[object, PageEdit]], bool, str], object] | None = None,
    ) -> None:
        self._view = view
        self._on_add = on_add               # on_add(page_index, annotation) — pushes Add command
        self._on_remove = on_remove         # on_remove(page_index, annotation)
        self._on_replace = on_replace       # on_replace(page_index, old, new) — move / re-edit
        self._on_select = on_select         # on_select(mark) — an object was click-selected (M59.5)
        # Batch (one-undo-macro) callbacks for group ops (M59.6): restyle / move / delete a group.
        self._on_replace_many = on_replace_many   # on_replace_many(page, [(old, new), …], text)
        self._on_remove_many = on_remove_many     # on_remove_many(page, [mark, …], text)
        # Arrow-key nudge (M78.2): on_nudge(page, [(old, new), …], auto_repeat, text) — a mergeable
        # command, so a held key coalesces to one undo step and each tap stays separate.
        self._on_nudge = on_nudge
        self._items: list[QGraphicsItem] = []
        self._sheets: dict[int, QGraphicsRectItem] = {}   # page_index -> what clips its marks (see _put)
        # Inline editor (placing a new box, or re-editing an existing one) + its formatting bar.
        self._editor: _TextBoxEditor | None = None
        self._editor_page = 0
        self._editor_rect: Box = (0.0, 0.0, 0.0, 0.0)  # in the upright frame of the box being edited
        self._editor_turn = 0  # and that box's turn
        self._editor_auto_width = True      # editor grows width to fit (M78.3); False = fixed + wrap
        self._editor_fixed_w: float | None = None
        self._editing: tuple[int, TextBox] | None = None  # (page_index, existing TextBox) when re-editing, else None
        # The style stamped on the next new box — sticky across boxes (the last-used font/colour/etc.
        # carries forward), and loaded from a box when it's re-edited. Edited via the format bar.
        self._style = TextBoxStyle()
        self._format_bar: TextFormatBar | None = None
        # Suspends the editor's focus-out commit while a modal colour picker is up (the dialog steals
        # focus, which would otherwise commit + close the box before the colour is applied).
        self._suppress_commit = False
        # Live redaction rubber-band: a scene rect item dragged out over a page.
        self._redact_band: QGraphicsRectItem | None = None
        self._redact_page = 0
        self._redact_anchor: QPointF | None = None   # the scene point where the drag started
        # The shared, sticky markup / draw style (M59.5): colour · width · fill, stamped onto the
        # next drawn mark. Edited via the toolbar's Line Styling / Colors / Opacity buttons (M78.6,
        # split from the former single style button) — the last-used style carries forward, like the
        # text-box style.
        self._markup_style = MarkupStyle()
        # The content mark (M62) a composed stamp / signature dialog has armed, waiting for the
        # placement drag to give it a rect. Cleared once placed, so a second drag needs a second
        # trip through the dialog — the same one-shot contract as every other armed tool.
        self.pending_content_mark: ContentMark | None = None
        # Pages whose content marks are currently painted. A content mark is the one overlay that is
        # *rasterised* rather than built from cheap Qt items, so it is painted lazily by viewport
        # band (see _paint_visible_content); this tracks which pages have already been done.
        self._content_pages: set[int] = set()
        # Rasterised content-mark artwork, keyed by (mark, on-screen width). The descriptors are
        # frozen dataclasses, so a moved or restyled mark is a *different* key and can never collide
        # with the stale image of its previous self — the cache needs no explicit invalidation.
        self._mark_pixmaps: OrderedDict[tuple[Hashable, int], QPixmap] = OrderedDict()
        # The form field (M69) a properties dialog has composed, waiting for its box.
        self.pending_field: NewField | None = None
        # The foreign annotation being dragged (M67), as (page_index, ForeignAnnot). It
        # reuses the move ghost/delta machinery but is not an editable object, so it never
        # enters `_selection`.
        self._foreign_move: tuple[int, ForeignAnnot] | None = None
        # In-progress draw gesture (M58): the armed draw tool, its page, the anchor + live end
        # point (page points), captured pen points, and the preview path item.
        self._draw_tool: ArmedTool | None = None
        self._draw_page = 0
        self._draw_anchor: tuple[float, float] | None = None
        self._draw_end: tuple[float, float] | None = None
        self._draw_points: list[Point] = []
        self._draw_item: QGraphicsPathItem | None = None
        # A line's live-preview arrowheads, drawn solid on a separate item so a dashed shaft doesn't
        # dash them (matches the baked ending — the committed mark does the same split).
        self._draw_arrow_item: QGraphicsPathItem | None = None
        # The object selection (M59 single → M59.6 group): a list of (page_index, mark), all on one
        # page — what restyle / move / Delete act on — plus one dashed outline item per mark.
        self._selection: list[tuple[int, Mark]] = []
        self._selection_items: list[QGraphicsRectItem] = []  # the dashed outlines, parallel to _selection
        self._editor_fontsize = 11.0        # the box font the editor mirrors (WYSIWYG sizing)
        # Live object move (M58 single → M59.6 group): the page, the grab anchor (unrotated page
        # coords), the grabbed mark, one entry per moved mark, and the shared group-clamped delta.
        self._move_page = 0
        self._move_anchor_local: QPointF | None = None  # grab point, unrotated page coords (rotation-safe)
        self._move_grabbed: Mark | None = None  # the mark actually under the press (for a no-drag click)
        self._move_marks: list[Mark] = []   # the marks moved; empty while a foreign annotation is dragged
        self._move_items: list[tuple[Box, QGraphicsRectItem]] = []   # [(start bounds, ghost), …]
        self._move_delta: Point = (0.0, 0.0)
        self._move_refused: str | None = None   # why it does not move, when a mark for redaction is on it (M216.8)
        # Live marquee (M59.6 Objects mode): a rubber-band rect, its page, anchor, and whether Ctrl
        # extends the current group.
        self._marquee_item: QGraphicsRectItem | None = None
        self._marquee_page = 0
        self._marquee_anchor: QPointF | None = None
        self._marquee_add = False
        # Resize (M59.7): the handles around the selection, plus the in-flight drag — which handle,
        # the grab anchor, the marks being resized, the original + live bounds, and a ghost preview.
        # ``_resize_line`` is set when a lone Line is being re-aimed by an endpoint instead.
        self._handles = ResizeHandles(view)
        self._resize_handle: str | None = None
        self._resize_page = 0
        self._resize_anchor_local: QPointF | None = None
        self._resize_marks: list[Mark] = []
        self._resize_orig: Box = (0.0, 0.0, 0.0, 0.0)
        self._resize_rect: Box = (0.0, 0.0, 0.0, 0.0)
        self._resize_line: tuple[Line, str] | None = None  # (Line, moved_end) while dragging a line endpoint
        self._resize_textbox: TextBox | None = None  # the TextBox while dragging its width handle (M78.3)
        self._resize_ghost: QGraphicsRectItem | QGraphicsLineItem | None = None
        # The note popup (M90.1). Owned here so it rides the same zoom/scroll reposition hook as
        # the text-box editor — a note is a *field of an HUS mark*, so its editor belongs with the
        # marks rather than as a fourth overlay on the view.
        self.notes = NoteEditor(view)
        # Where each on-page note glyph landed (M90.2), as (page_index, mark, scene box). Recorded
        # at paint rather than re-derived at hit-test, so the badge you click is provably the badge
        # you can see — the placement clamps to the page, and a second derivation could disagree.
        self._note_glyphs: list[tuple[int, object, QRectF]] = []

    # ---- preview painting -------------------------------------------------------

    def _clear_items(self) -> None:
        scene = self._view.scene()
        for item in (*self._items, *self._sheets.values()):
            try:
                if item.scene() is scene:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # already dropped by scene.clear() during a rebuild
        self._items.clear()
        self._sheets.clear()
        self._note_glyphs.clear()   # the badges are among _items; their hit boxes go with them

    def _put(self, page_index: int, item: QGraphicsItem) -> None:
        """Put a mark on its page. What a crop cuts off does not show: it would lie on the next page, or on the grey
        around the pages (M228). So the marks of a page are on a sheet as large as the page, which clips them."""
        sheet = self._sheets.get(page_index)
        if sheet is None:
            # To whole pixels, as the picture of the page is: else its last column would show beside a filled mark.
            sheet = QGraphicsRectItem(QRectF(self._view.page_scene_rect(page_index).toAlignedRect()))
            sheet.setPen(QPen(Qt.PenStyle.NoPen))
            sheet.setFlag(QGraphicsItem.GraphicsItemFlag.ItemClipsChildrenToShape)
            sheet.setZValue(_SHEET_Z)
            self._view.scene().addItem(sheet)
            self._sheets[page_index] = sheet
        item.setParentItem(sheet)
        self._items.append(item)

    @staticmethod
    def _annot_z(index: int, count: int) -> float:
        """The z for the annotation at ``index`` of a page's tuple, among the marks of its page (M59.11).

        The tuple order **is** the z-order (M59.8) — later entries paint on top, in the saved PDF
        and so on screen too — so the preview must derive z from the position, not from the mark's
        *type*. It used to be a fixed band per type (highlight 6, drawn/text-box 7, text-box text
        8), which meant a filled shape could never cover a text box's text no matter where the
        z-order verbs put it: the fill was hidden (tie at 7, insertion order) but the text showed
        straight through. It also made Bring to Front / Send to Back visually inert between a text
        box and any other mark, while the hit-test — which *does* walk the tuple — disagreed.

        Search hits, text selection, the live gesture and the selection chrome are transient UI, and lie above
        every mark regardless of order: the marks are together on one sheet (:meth:`_put`).
        """
        return _ANNOT_Z_BASE + index / (count + 1)

    def _content_band_contains(self, page_index: int, band: Any = _UNSET) -> bool:
        """Whether ``page_index`` is close enough to the viewport to be worth rasterising a content
        mark for. Shares the view's own prefetch band, so marks appear with the page they sit on.

        ``band`` is passed in by callers that test more than one page (M87.3): deriving it costs a
        viewport-to-scene map and a search of the page list, and doing that *per page* is what made
        a repaint O(document length) — 318 band lookups per pass on a 320-page document.
        """
        if band is _UNSET:
            band = self._view.content_band()
        return band is None or band[0] <= page_index <= band[1]

    def _paint_visible_content(self) -> None:
        """Paint content marks for pages that have scrolled into the band since the last pass.

        **Why this mark type alone is lazy.** Every other overlay is a handful of cheap Qt items, but
        a content mark is rasterised through the real PDF generator — a throwaway document, a font
        embed and a pixmap each. Painting them document-wide made an edit cost O(marks in document)
        instead of O(marks on screen): a 320-page document watermarked on every page spent ~8.5s
        re-rendering 320 marks after *every* edit, to show about two of them. The page pixmaps were
        already lazy for exactly this reason; the overlay simply had not caught up.

        Incremental rather than a full :meth:`repaint`, because repaint drops the object selection —
        scrolling must not deselect what the user is working on.
        """
        scene = self._view.scene()
        vdoc = self._view._vdoc
        # Walk the band, not the document (M87.3). The old loop asked every page in the file
        # whether it was in the band, re-deriving the band each time — so the "lazy" pass that
        # exists to avoid O(document) work was itself O(document) before it painted anything.
        band = self._view.content_band()
        pages = range(vdoc.page_count) if band is None else range(band[0], band[1] + 1)
        for page_index in pages:
            if page_index in self._content_pages:
                continue
            annotations = vdoc.ordered[page_index].annotations
            for index, annot in enumerate(annotations):
                if isinstance(annot, CONTENT_MARK_TYPES):
                    self._paint_content_mark(scene, page_index, annot)
                elif isinstance(annot, NewField):
                    self._paint_new_field(page_index, annot, self._annot_z(index, len(annotations)))
            self._paint_foreign_notes(scene, page_index)
            self._content_pages.add(page_index)

    def _paint_foreign_notes(self, scene: QGraphicsScene, page_index: int) -> None:
        """Badge every commented foreign text markup on ``page_index`` (M90.4).

        **Lazy for the same reason content marks are**, and gated by the same page set: finding
        them means reading the page's annotation dictionaries through
        :meth:`foreign_annotations`, which is real per-page work — doing it document-wide on every
        edit is precisely the O(document) trap M87.3 and M78.8 were spent closing. A reviewed
        200-page PDF is exactly the file this would have been measured on, and exactly the file it
        would have been slowest on.
        """
        for annot in self.foreign_annotations(page_index):
            if annot.contents and annot.kind_name in _FOREIGN_NOTE_KINDS:
                self._paint_foreign_note_glyph(scene, page_index, annot)

    def repaint(self) -> None:
        """Redraw every page's annotations from the model (also after zoom / scene rebuild)."""
        self._clear_items()
        self._view.lock.message.hide()
        self._content_pages = set()
        # A structural change / scene rebuild orphans the selection (its items died with the
        # scene, and the marks themselves may be gone) — selection never survives a repaint.
        self._selection = []
        self._selection_items = []
        self._handles.hide()
        scene = self._view.scene()
        vdoc = self._view._vdoc
        band = self._view.content_band()   # derived once, not once per page (M87.3)
        for page_index in range(vdoc.page_count):
            annotations = vdoc.ordered[page_index].annotations
            count = len(annotations)
            for index, annot in enumerate(annotations):
                z = self._annot_z(index, count)
                if isinstance(annot, Highlight):
                    # Multiply, at full alpha (M84.1) — see viewer/blend.py. This used to be
                    # `setAlpha(110)`, plain source-over, which washed yellow from (255, 219, 26)
                    # to (255, 240, 156) and turned the black text under it olive (110, 95, 11):
                    # a highlighter that *reduced* legibility. The saved file was never wrong —
                    # PyMuPDF bakes highlights with /BM /Multiply — so the same passage looked
                    # more vivid reopened in Edge than it did in the app that drew it.
                    brush = QBrush(QColor.fromRgbF(*annot.color))
                    for box in annot.rects:
                        item = MultiplyRectItem(self._view.scene_rect_for_box(page_index, box))
                        item.setBrush(brush)
                        item.setPen(QColor(0, 0, 0, 0))
                        item.setZValue(z)
                        self._put(page_index, item)
                elif isinstance(annot, (Underline, Strikeout)):
                    self._paint_text_line(scene, page_index, annot, z)
                elif isinstance(annot, _DRAWN_TYPES):
                    self._paint_drawn(scene, page_index, annot, z)
                elif isinstance(annot, (*CONTENT_MARK_TYPES, NewField)):
                    # Deferred unless the page is near the viewport — see _paint_visible_content
                    # for why these mark types cannot afford to be painted document-wide.
                    if self._content_band_contains(page_index, band):
                        if isinstance(annot, NewField):
                            self._paint_new_field(page_index, annot, z)
                        else:
                            self._paint_content_mark(scene, page_index, annot)
                        self._content_pages.add(page_index)
                elif isinstance(annot, TextBox):
                    self._paint_textbox(scene, page_index, annot, z)
                elif isinstance(annot, Redaction):
                    self._paint_redaction(scene, page_index, annot)
                # A note is a field of its host, not a mark of its own, so it is painted *after*
                # the host rather than as another branch of this dispatch (M90.2).
                if isinstance(annot, (Highlight, Underline, Strikeout)) and annot.note:
                    self._paint_note_glyph(scene, page_index, annot)
            # Another tool's comments on this page (M90.4) — band-gated like the content marks
            # above, and tracked by the same page set, because finding them reads the page's
            # annotation dictionaries.
            if self._content_band_contains(page_index, band):
                self._paint_foreign_notes(scene, page_index)
                self._content_pages.add(page_index)

    def _paint_note_glyph(self, scene: QGraphicsScene, page_index: int, annot: TextMarkup) -> None:
        """A small speech bubble marking a noted mark (M90.2) — without one a note is invisible
        until the exact mark is right-clicked, which is no affordance at all.

        **It sits in the page's right margin**, on the line the mark ends on, rather than at the
        end of the marked run. At the end of the run it would cover whatever text *follows* the
        highlight — a badge over "jum" of "jumps" is still page text obscured — and the alternative
        of straddling the mark's own corner obscures the very passage it annotates. The margin is
        empty by construction on a text page, keeps the badge on the mark's own line, and is where
        a reader looks for a remark. A mark that runs *into* the margin pushes the badge just past
        its end instead, still clamped inside the page, so a full-bleed page shows it over content
        rather than floating in the gutter.

        It is **opaque, in its host's washed colour, with dark ink, and it does not re-tint with
        the app theme** — a deliberate departure from the milestone's wording. It sits on the
        *page*, not on chrome: a page is white under every theme, and Night Reading Mode inverts
        the page render rather than theming it. A palette-tinted glyph would turn light in dark
        mode and vanish on a yellow highlight. The wash is the same
        :func:`~viewer.note_editor.wash` the popup uses, so badge and editor read as one thing.
        """
        self._note_badge(scene, page_index, annot.rects, annot.color, annot.note, annot)

    def _paint_foreign_note_glyph(self, scene: QGraphicsScene, page_index: int, annot: ForeignAnnot) -> None:
        """The same badge for **another tool's** comment (M90.4), in grey.

        A foreign markup's ``/Contents`` *is* a note on that passage — what Acrobat, Preview and
        Edge write — and until M90.4 it was reachable only by right-clicking the exact mark, the
        very invisibility M90.2 exists to cure. It is grey rather than the host's colour for two
        reasons that agree: a :class:`ForeignAnnot` carries no colour to take, and grey is the
        signal that this note is **read-only** until the mark is adopted (M68).
        """
        self._note_badge(scene, page_index, (annot.rect,), FOREIGN_NOTE_GREY,
                         annot.contents, annot)

    def _note_badge(
        self,
        scene: QGraphicsScene,
        page_index: int,
        bars: Sequence[Sequence[float]],
        color: tuple[float, float, float],
        note: str,
        target: object,
    ) -> None:
        """Place one badge for ``note`` against the last of ``bars`` that shows, and record its hit box. A mark that a
        crop cut off has none."""
        page = self._view.page_scene_rect(page_index)
        shown = [r for r in bars if self._view.scene_rect_for_box(page_index, r).intersects(page)]
        if not shown:
            return
        anchor = max(shown, key=lambda r: (r[3], r[2]))          # last bar: lowest, then rightmost
        bar = self._view.scene_rect_for_box(page_index, anchor)
        size = _NOTE_GLYPH_PX
        x = min(max(page.right() - _NOTE_GLYPH_MARGIN - size, bar.right() + _NOTE_GLYPH_MARGIN),
                page.right() - size)
        y = min(page.bottom() - size, max(page.top(), bar.center().y() - size / 2.0))
        box = self._free_note_slot(page_index, QRectF(x, y, size, size), page)
        item = QGraphicsPathItem(_note_bubble_path(box))
        # A stronger wash than the popup's: 15 px of colour needs more of it to register than a
        # 240 px panel does, and nothing is typed on top of the badge.
        item.setBrush(QBrush(wash(color, 0.62)))
        item.setPen(QPen(QColor(25, 25, 25), 1.2))
        item.setZValue(_NOTE_GLYPH_Z)
        item.setToolTip(as_written(note))   # hover reads the note without opening anything
        scene.addItem(item)
        self._items.append(item)
        self._note_glyphs.append((page_index, target, box))

    def _free_note_slot(self, page_index: int, box: QRectF, page: QRectF) -> QRectF:
        """``box`` shifted left until it clears the badges already placed on this page.

        **The app deliberately allows layered HUS** — M59.10 scopes merging *per type*, so a
        highlight and an underline on the same words are independent marks, and owner rule 5 gives
        each its **own** note. Their badges therefore anchor to the same line and, without this,
        landed on exactly the same pixel: the second one painted hid the first completely and won
        every click, so a note the user had written was invisible and unreachable on the page. It
        reappeared only when its neighbour was deleted, which is how it was reported.

        **Left, not down.** The badge's vertical position is what says *which line* the remark is
        about; pushing it down would park it against another line's text and claim the wrong
        passage. Sliding along the margin keeps the anchor honest and reads as what it is — two
        remarks on this line. If a line carries so many notes that the fan reaches the page edge,
        the remainder are allowed to overlap rather than march off the page: at that density some
        overlap is unavoidable in any layout, and the sidebar lists them all regardless.
        """
        step = _NOTE_GLYPH_PX + _NOTE_GLYPH_MARGIN
        taken = [placed for index, _mark, placed in self._note_glyphs if index == page_index]
        while any(box.intersects(placed) for placed in taken) and box.left() - step >= page.left():
            box.moveLeft(box.left() - step)
        return box

    def note_glyph_at(self, scene_pt: QPointF) -> tuple[int, object] | None:
        """The ``(page_index, mark)`` whose note glyph contains ``scene_pt``, else ``None``.

        Walked **last-painted first** so the topmost badge wins where two overlap, matching every
        other hit-test here. A slack margin is deliberately absent: the badge is already sized in
        screen pixels, so it is the same easy target at every zoom.
        """
        for page_index, annot, box in reversed(self._note_glyphs):
            if box.contains(scene_pt):
                return page_index, annot
        return None

    def _paint_text_line(self, scene: QGraphicsScene, page_index: int, annot: Underline | Strikeout, z: float) -> None:
        """Underline / strikeout preview (M56): an opaque thin bar per line rect — along the
        bottom for an underline, through the vertical middle for a strikeout — matching where
        MuPDF draws the baked annotation, so the preview is WYSIWYG with the saved page."""
        colour = QColor.fromRgbF(*annot.color)
        for box in annot.rects:
            x0, y0, x1, y1 = box
            thickness = max(0.9, (y1 - y0) * 0.06)  # ~MuPDF's stroke share of the line height
            if isinstance(annot, Underline):
                bar = (x0, y1 - thickness, x1, y1)
            else:
                mid = (y0 + y1) / 2.0
                bar = (x0, mid - thickness / 2.0, x1, mid + thickness / 2.0)
            item = QGraphicsRectItem(self._view.scene_rect_for_box(page_index, bar))
            item.setBrush(QBrush(colour))
            item.setPen(QColor(0, 0, 0, 0))
            item.setZValue(z)
            self._put(page_index, item)

    def _drawn_pen(self, color: Color, width: float, dashed: bool = False) -> QPen:
        pen = QPen(QColor.fromRgbF(*color), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if dashed:
            # Dash units are multiples of the pen width, so the on/off ratio matches the baked
            # PDF pattern (model._dash_array, in points) at any width. FlatCap on the dashed pen
            # keeps the gaps open — round caps would balloon each dash and swallow a thin gap.
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setDashPattern([3.0, 2.0])
        return pen

    def _paint_drawn(self, scene: QGraphicsScene, page_index: int, annot: InkStroke | Line | Shape, z: float) -> None:
        """Ink / line / shape preview (M58): authored in unrotated page points and pushed through
        the page transform (like text boxes), so the marks zoom and rotate with the page. The pen
        width is in page points — the transform scales it, matching the baked stroke."""
        transform = self._view.page_transform(page_index)
        if annot.color is None:                       # a shape with no border (M155)
            pen = QPen(Qt.PenStyle.NoPen)
        else:
            pen = self._drawn_pen(annot.color, annot.width, getattr(annot, "dashed", False))
        item: QAbstractGraphicsShapeItem
        if isinstance(annot, Shape):
            x0, y0, x1, y1 = annot.rect
            item_cls = QGraphicsRectItem if annot.kind == "rect" else QGraphicsEllipseItem
            item = item_cls(QRectF(x0, y0, x1 - x0, y1 - y0))
            item.setBrush(QColor.fromRgbF(*annot.fill_color) if annot.fill_color is not None
                          else QBrush(Qt.BrushStyle.NoBrush))
        else:
            if isinstance(annot, Line):
                path = _line_shaft_path(annot.start, annot.end)
            else:
                path = QPainterPath()
                for pts in annot.paths:
                    path.moveTo(*pts[0])
                    for point in pts[1:]:
                        path.lineTo(*point)
            item = QGraphicsPathItem(path)
        item.setPen(pen)
        item.setOpacity(annot.opacity)   # whole-item alpha — the same semantics as PDF's /CA
        item.setTransform(transform)
        item.setZValue(z)
        self._put(page_index, item)
        # A line's arrowheads are stroked SOLID even when the shaft is dashed — matching how the
        # saved PDF renders the ending — as a separate item on top (a dashed chevron reads broken).
        if isinstance(annot, Line):
            heads = _arrowheads_path(annot.start, annot.end, annot.arrow_start, annot.arrow_end,
                                     annot.width)
            if not heads.isEmpty():
                head_item = QGraphicsPathItem(heads)
                head_item.setPen(self._drawn_pen(annot.color, annot.width, dashed=False))
                head_item.setOpacity(annot.opacity)
                head_item.setTransform(transform)
                head_item.setZValue(z)
                self._put(page_index, head_item)

    def _paint_content_mark(self, scene: QGraphicsScene, page_index: int, annot: ContentMark) -> None:
        """Stamp / signature / watermark preview (M62): the mark's own artwork, rasterised.

        Rendered through the **same generator that bakes at save**
        (:func:`~model.content_marks.render_mark_document`), so what is dragged around on screen is
        the artwork that lands in the file — including the rotation, which is applied here as a
        scene transform about the rect's centre rather than being re-derived.

        The one honest gap: an ``under=True`` watermark bakes *beneath* the page content, and Qt
        cannot paint beneath the page's own pixmap. It is drawn with **multiply** composition
        instead, so the page's dark text darkens through it exactly as it does in the saved file —
        visually equivalent for the translucent marks a watermark actually is.
        """
        rect = self._view.scene_rect_for_box(page_index, mark_bounds(annot))
        if rect.isEmpty():
            return
        pixmap = self._content_mark_pixmap(annot)
        if pixmap is None or pixmap.width() < 1:
            return
        item = MultiplyPixmapItem(pixmap) if annot.under else QGraphicsPixmapItem(pixmap)
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        # As wide as the save draws it. A turned mark is smaller than its box, so that it fits into it (`art_scale`).
        item.setScale(art_size(annot)[0] * art_scale(annot) * self._view.scene_scale / pixmap.width())
        # Qt applies scale *and* rotation about the transform origin, leaving that one point fixed
        # at `pos + origin` — so putting the origin at the artwork's centre and positioning by the
        # centre is what keeps a rotated mark concentric with its rect, as the baked one is.
        item.setTransformOriginPoint(pixmap.width() / 2.0, pixmap.height() / 2.0)
        # Negated: Qt's setRotation is clockwise-positive in a y-down scene, while `drawn_angle`
        # is counter-clockwise-positive (the maths convention, M69.9). The page's own turn is clockwise.
        item.setRotation(self._view.page_turn(page_index) - drawn_angle(annot))
        item.setPos(rect.center().x() - pixmap.width() / 2.0,
                    rect.center().y() - pixmap.height() / 2.0)
        item.setZValue(_WATERMARK_Z if annot.under else _CONTENT_MARK_Z)
        self._put(page_index, item)

    def _paint_new_field(self, page_index: int, field: NewField, z: float) -> None:
        """What a field that is not in the file yet holds, as the save will draw it (#721). The picture of the page
        cannot have it, and the tint under it only says that it can be filled in."""
        x0, y0, x1, y1 = field.rect
        answer = self._view._vdoc.field_value(field.name)
        size = (0.0, 0.0, round(x1 - x0, 6), round(y1 - y0, 6))
        placed = replace(field, rect=size)
        pixmap = self._pixmap_of((placed, repr(answer)), size, lambda: draw_new_field(placed, answer))
        if pixmap is None:
            return
        item = QGraphicsPixmapItem(pixmap)
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        item.setTransform(QTransform.fromScale((x1 - x0) / pixmap.width(), (y1 - y0) / pixmap.height())
                          * QTransform.fromTranslate(x0, y0) * self._view.page_transform(page_index))
        item.setZValue(z)
        self._put(page_index, item)

    def _content_mark_pixmap(self, annot: ContentMark) -> QPixmap | None:
        """Rasterise ``annot``'s artwork through the **same generator that bakes at save**."""
        # Without its position (M188): a moved mark keeps the picture it had, and is placed by
        # the caller from its own rect.
        placed = placed_at_origin(annot)
        return self._pixmap_of(placed, placed.rect, lambda: render_mark_document(annot))

    def _pixmap_of(self, what: Hashable, size: Box, draw: Callable[[], fitz.Document]) -> QPixmap | None:
        """The picture of the page that ``draw`` makes, kept for the next time under ``what``.

        Resolution only — the placement maths lives in the caller. Returns None if the artwork could
        not be built: a stamp is never worth crashing the view over, and the mark stays in the model
        and still bakes at save.
        """
        art_rect = fitz.Rect(size)
        scale = _CONTENT_MARK_SCALE * max(self._view.scene_scale, 0.1)
        scale = zoom_within(art_rect, scale, MOST_HELPER_PIXELS)
        key = (what, round(scale * art_rect.width))
        hit = self._mark_pixmaps.get(key)
        if hit is not None:
            self._mark_pixmaps.move_to_end(key)      # LRU: keep what is actually on screen
            return hit
        try:
            art = draw()
        except Exception:  # noqa: BLE001 — a mark that cannot be drawn is left off the screen
            return None
        try:
            pix = art[0].get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=True)
            image = QImage(pix.samples, pix.width, pix.height, pix.stride,
                           QImage.Format.Format_RGBA8888)
            pixmap = QPixmap.fromImage(image.copy())  # copy: the pixmap outlives pix.samples
        except Exception:  # noqa: BLE001 — as above
            return None
        finally:
            art.close()
        self._mark_pixmaps[key] = pixmap
        kept = self._mark_pixmaps
        while len(kept) > _MARK_PIXMAP_CACHE or (
                len(kept) > 1 and sum(map(pixmap_bytes, kept.values())) > _MARK_PIXMAP_BYTES):
            kept.popitem(last=False)
        return pixmap

    def _paint_redaction(self, scene: QGraphicsScene, page_index: int, annot: Redaction) -> None:
        # Each shape is what a save paints. A thin red line shows that the mark is not applied yet, and can be undone.
        for shape in annot.shapes:
            # Only the part on the page. A match can run on past the edge of the page, or of a crop.
            item = shape_item(self._view, page_index, shape)
            if item is None:
                continue
            item.setBrush(QBrush(QColor.fromRgbF(*annot.fill)))
            item.setPen(QPen(QColor(200, 0, 0), 1))
            item.setZValue(_REDACTION_Z)
            scene.addItem(item)
            self._items.append(item)

    def _shown_rect(self, page_index: int, bounds: Box) -> QRectF:
        """The part of ``bounds`` on the page, in page points."""
        x0, y0, x1, y1 = self._view.clamp_to_page(page_index, bounds)
        return QRectF(x0, y0, x1 - x0, y1 - y0)

    def _room_for(self, page_index: int, bounds: Box, turn: int = 0) -> Box:
        """Where a mark can be: on the part of the page that shows, and where it is now. A crop can leave part of a mark
        outside the page. A change to the mark must not cut that part off, or make the mark jump (M228). With ``turn``,
        ``bounds`` and the answer are in the mark's upright frame (:mod:`~klarpdf.model.upright`)."""
        return union((turned_box(self._view.page_box(page_index), turn), bounds))

    def _reflow_textbox_rect(self, box: TextBox, width_pt: float, page_index: int) -> Box:
        """The rect a text box takes at a fixed ``width_pt`` (M78.3 width handle): left + top pinned,
        width set, height grown to fit the wrapped text — both clamped to the page. All as the box reads upright."""
        upright = turned_box(box.rect, box.turn)
        _left, _top, right, bottom = self._room_for(page_index, upright, box.turn)
        x0, y0 = upright[0], upright[1]
        # Never narrower than the box's widest character (#435): a word breaks, a character cannot.
        width_pt = max(_MIN_BOX_W, textbox_min_width(box), min(width_pt, right - x0))
        lines = textbox_lines(replace(box, rect=(x0, y0, x0 + width_pt, y0), turn=0, auto_width=False))
        height = min(bottom - y0, max(_MIN_BOX_H,
                                      textbox_height(len(lines), box.fontsize, box.border_width)))
        return turned_box((x0, y0, x0 + width_pt, y0 + height), -box.turn)

    def _paint_textbox(self, scene: QGraphicsScene, page_index: int, annot: TextBox, z: float) -> None:
        # Author both the box and its text in the box's **upright frame**, in page points. Then turn them back to the
        # page, and apply the page's transform so they rotate *with* it (zoom + per-page rotation in one matrix).
        # WYSIWYG: the box shows exactly the fill + outline that bake at save — and nothing when
        # neither is set (just the text, still hit-testable by its rect). The font uses pixelSize ==
        # fontsize (page points); the transform's zoom scales it to the rendered/saved on-screen size.
        x0, y0, x1, y1 = turned_box(annot.rect, annot.turn)
        transform = QTransform().rotate(-annot.turn) * self._view.page_transform(page_index)
        box = _TextBoxFrame(QRectF(x0, y0, x1 - x0, y1 - y0), annot.border_width / 2)
        box.setTransform(transform)
        box.setBrush(QColor.fromRgbF(*annot.fill_color) if annot.fill_color is not None
                     else QBrush(Qt.BrushStyle.NoBrush))
        box.setPen(QPen(QColor(0, 0, 0), annot.border_width) if annot.border_width > 0
                   else QPen(Qt.PenStyle.NoPen))
        box.setZValue(z)
        self._put(page_index, box)
        # The lines and where they start come from the layout a save draws by, so the text is where
        # the file has it (#427). The view adds no layout of its own: it used to, by Qt's metrics,
        # and the two disagreed. An item draws its baseline its font's ascent below its top (measured
        # on Windows to 0.05 pt), so it is placed that far above the baseline.
        font = qt_font(annot.fontname, annot.fontsize)
        fm = QFontMetricsF(font)
        lines = textbox_lines(annot)
        left, baseline = textbox_origin(annot, len(lines))
        first = baseline - fm.ascent()
        pitch = TEXTBOX_PITCH * annot.fontsize
        brush = QColor.fromRgbF(*annot.color)
        # **One item per line, with each line's indent paid as an x offset** (M91.1).
        # `QGraphicsSimpleTextItem` *reserves* leading whitespace in its bounding rect but paints
        # the glyphs flush left — measured at 24 pt, `"    hello"` reserves 288 px against
        # `"hello"`'s 160 px, and both ink their first column at x = 2. So a single item for the
        # whole text put the indent on the **right**, as slack, and the overlay disagreed with both
        # edit mode and the saved file, which bakes `(    hello) Tj` faithfully. Stripping the
        # indent off the string and re-applying it as an advance puts the ink where the PDF has it.
        for row, line in enumerate(lines):
            body = line.lstrip()
            if not body:
                continue                            # a blank line paints nothing; it still spaces
            text = QGraphicsSimpleTextItem(body)
            text.setFont(font)
            text.setBrush(brush)
            # The text is a **child** of the box, not a sibling on its own z band (M59.11): a child
            # paints directly above its parent and nowhere else, so the text can never float above
            # a mark that covers the box. Child coordinates are the parent's local space — page
            # points — so it inherits the page transform (zoom/rotation, and the font's pixelSize
            # scaling) and needs only its offset here.
            text.setParentItem(box)
            indent = fm.horizontalAdvance(line[: len(line) - len(body)])
            text.setPos(left + indent, first + row * pitch)

    # ---- hit-testing ------------------------------------------------------------

    # ---- foreign annotations (M66) ----------------------------------------------
    #
    # Annotations other tools wrote. They are already painted in the page's own pixmap, so there is
    # nothing to draw here — the overlay's job is to *find* one under the cursor and outline it, so
    # a verb has an unambiguous target. Marks already deleted (pending, undoable) are excluded, since
    # the render has dropped them and an outline around nothing is worse than no outline.

    def foreign_annotations(self, page_index: int) -> tuple[ForeignAnnot, ...]:
        """Live foreign annotations on ``page_index``, as the user currently sees them.

        Pending deletions are dropped and pending **moves are applied to the reported rect** (M67):
        the descriptors live in the model while the annotations themselves stay put in the read-only
        source, so an un-translated rect would leave the hit-test and the selection outline behind at
        the original position while the render showed the mark somewhere else.

        The ``id`` deliberately stays the one the *source* page yields — it is the identity every
        descriptor is keyed on, and it must not drift as the mark moves.
        """
        from dataclasses import replace

        from klarpdf.model.foreign_annots import ForeignDeletion, ForeignMove, read_foreign_annotations

        vdoc = self._view._vdoc
        ref = vdoc.ordered[page_index]
        page = vdoc.page_of(ref)
        deleted = {a.mark_id for a in ref.annotations if isinstance(a, ForeignDeletion)}
        moved = {a.mark_id: a for a in ref.annotations if isinstance(a, ForeignMove)}
        live = []
        for annot in read_foreign_annotations(page):
            if annot.id in deleted:
                continue
            shift = moved.get(annot.id)
            if shift is None:
                live.append(annot)
                continue
            x0, y0, x1, y1 = annot.rect
            live.append(replace(annot, rect=(x0 + shift.dx, y0 + shift.dy, x1 + shift.dx, y1 + shift.dy)))
        return tuple(live)

    def foreign_annotation_at(
        self, scene_pt: QPointF, *, free_placed_only: bool = False,
    ) -> tuple[int, ForeignAnnot] | None:
        """The ``(page_index, ForeignAnnot)`` under ``scene_pt``, topmost first, else None.

        Deliberately consulted *after* our own marks everywhere it is used: an editable mark the user
        just placed should win over a foreign one it happens to sit on.

        ``free_placed_only`` skips text markup (M82) — the *drag* callers pass it, so a highlight is
        transparent to a press. Filtering inside the loop rather than at the result matters: a
        sticky note lying under an Edge highlight is still the mark the press meant.

        A mark that does not show on screen is never under the pointer (M213.3). Acrobat keeps hidden ones on
        top of a note, and a click or a drag took hold of those instead.

        A reply in the same place as the mark that it answers has no icon of its own to be seen. The pointer is then on
        that mark, and not on the reply (#607).
        """
        from klarpdf.model.foreign_annots import is_free_placed

        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        marks = {annot.id: annot for annot in self.foreign_annotations(page_index)
                 if annot.on_screen and (is_free_placed(annot) or not free_placed_only)}
        for annot in reversed(marks.values()):
            x0, y0, x1, y1 = annot.rect
            if (x0 - _HIT_PAD <= local.x() <= x1 + _HIT_PAD
                    and y0 - _HIT_PAD <= local.y() <= y1 + _HIT_PAD):
                hit, answers = annot, dict(self._view._vdoc.replies_on(self._view._vdoc.ordered[page_index]))
                while (answered := marks.get(answers.pop(hit.id, ""))) is not None and answered.rect == hit.rect:
                    hit = answered
                return page_index, hit
        return None

    def with_replies_here(self, page_index: int, annot: ForeignAnnot) -> list[ForeignAnnot]:
        """Another program's mark, and the replies to it in the same place, which move with it (#607). A reply that lies
        elsewhere has an icon of its own, and stays there. One that does not show moves too."""
        answers = self._view._vdoc.replies_on(self._view._vdoc.ordered[page_index])
        here = {one.id: one for one in self.foreign_annotations(page_index) if one.rect == annot.rect}
        thread = [annot]
        for mark in thread:   # which grows meanwhile, by the replies to each
            thread += [one for reply, answered in answers.items() if answered == mark.id
                       and (one := here.get(reply)) is not None and one not in thread]
        return thread

    def sticky_note_at(self, scene_pt: QPointF) -> tuple[int, ForeignAnnot] | None:
        """The ``(page_index, ForeignAnnot)`` of another program's sticky note whose icon is at ``scene_pt``."""
        hit = self.foreign_annotation_at(scene_pt, free_placed_only=True)
        return hit if hit is not None and hit[1].kind == PDF_ANNOT_TEXT else None

    def begin_foreign_move(self, scene_pt: QPointF) -> bool:
        """Press on a **free-placed** foreign annotation → start dragging it (M67). True if it
        grabbed one.

        Tried only *after* our own marks, so an editable mark always wins a shared spot. The drag
        previews as a dashed ghost box, the same affordance our own marks use — the annotation
        itself keeps rendering in place until the move commits, because its appearance lives in the
        page pixmap and is exactly what must not be re-rendered.

        **Text markup is not a drag target** (M82). It is not merely that moving a highlight marks
        nothing: this runs in the SELECT-mode press path *before* text selection, so without the
        gate, dragging across an Edge- or Acrobat-highlighted passage dragged the highlight instead
        of selecting the words — the reader could not select the very text a reviewer had marked for
        their attention. :meth:`covers_page` exists because a grabbable full-page watermark caused
        the same symptom for our own marks; this is that lesson generalised.
        """
        hit = self.foreign_annotation_at(scene_pt, free_placed_only=True)
        if hit is None:
            return False
        page_index, mark = hit
        self._foreign_move = (page_index, mark)
        self._move_refused = self._view.lock.why_fixed(page_index, (mark,))
        self._move_page = page_index
        self._move_anchor_local = self._view.local_point_on_page(page_index, scene_pt)
        self._move_delta = (0.0, 0.0)
        ghost = QGraphicsRectItem(self._shown_rect(page_index, mark.rect))
        ghost.setTransform(self._view.page_transform(page_index))
        ghost.setBrush(QColor(0, 120, 215, 40))
        ghost.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        ghost.setZValue(12)
        self._view.scene().addItem(ghost)
        self._move_items = [(mark.rect, ghost)]
        return True

    @property
    def moving_foreign(self) -> bool:
        return self._foreign_move is not None

    def finish_foreign_move(self) -> tuple[int, ForeignAnnot, float, float] | None:
        """Commit the drag as a ``(page_index, mark, dx, dy)`` for MainWindow to push, or None."""
        if self._foreign_move is None:
            return None
        page_index, mark = self._foreign_move
        self._foreign_move = None
        items, self._move_items = self._move_items, []
        scene = self._view.scene()
        for _b, ghost in items:
            if ghost.scene() is scene:
                scene.removeItem(ghost)
        dx, dy = self._move_delta
        self._move_anchor_local = None
        if not dx and not dy:
            self.outline_foreign(page_index, mark)   # a click, not a drag → just select it
            return None
        return (page_index, mark, dx, dy)

    def outline_foreign(self, page_index: int, annot: ForeignAnnot) -> None:
        """Draw the selection outline around a foreign annotation (cleared on the next repaint)."""
        self._clear_selection_items()
        self._handles.hide()
        self._selection = []                 # not an editable object — no handles, no group verbs
        self._selection_items.append(self._outline_for(page_index, annot))

    def annotation_at(self, scene_pt: QPointF) -> tuple[int, Mark] | None:
        """The ``(page_index, annotation)`` whose painted area contains ``scene_pt``, else None.
        Topmost (most recently added) wins, and a mark for redaction lies over all the others. Uses the
        rotation-aware scene mapping, so it works on rotated pages too.

        Geometry comes from :func:`~model.page_edits.rects_of` (M83.2), which answers ``()`` for the
        non-geometric bookkeeping descriptors that share this tuple — so they are skipped by
        iterating zero times rather than by this site remembering to guard. It used to read
        ``annot.rects if hasattr(annot, "rects") else annot.rect``, which raised ``AttributeError``
        on a ``ForeignDeletion``; Qt swallows exceptions from a Python override of one of its
        virtuals, so the app survived and the **context menu silently never appeared** for the rest
        of the session (M83.1). This is the only caller of this hit-test, and it *is* the menu.

        The three records are skipped by name as well. That changes nothing when the code runs,
        since ``rects_of`` answers ``()`` for them. It is there so the return type can say a hit is a
        mark (M174).
        """
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        annotations = self._view._vdoc.ordered[page_index].annotations
        point = fitz.Point(local.x(), local.y())
        for annot in reversed(annotations):
            if isinstance(annot, Redaction) and any(point in fitz.Quad(shape) for shape in annot.shapes):
                return page_index, annot
        for annot in reversed(annotations):
            if isinstance(annot, (ForeignDeletion, ForeignMove, ForeignRename, Redaction)):
                continue
            # A pen stroke / line is hit by its actual geometry (not its box), so a loop drawn
            # around other marks no longer swallows every click inside it (M59.6 follow-up).
            if isinstance(annot, OBJECT_TYPES):
                if self._drawn_hit(annot, local.x(), local.y()):
                    return page_index, annot
                continue
            for box in rects_of(annot):
                if self._view.scene_rect_for_box(page_index, box).contains(scene_pt):
                    return page_index, annot
        return None

    def textbox_at(self, scene_pt: QPointF) -> tuple[int, TextBox] | None:
        """The ``(page_index, TextBox)`` under ``scene_pt`` (topmost), else None — for move / hover /
        re-edit. Only text boxes are interactive this way; highlights & redactions use right-click."""
        # In page points, mapped once: the hover cursor asks on every mouse move (M175), and placing
        # a box on the screen reads the page from the file twice per box.
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        x, y = local.x(), local.y()
        for annot in reversed(self._view._vdoc.ordered[page_index].annotations):
            if isinstance(annot, TextBox):
                x0, y0, x1, y1 = annot.rect
                if min(x0, x1) <= x <= max(x0, x1) and min(y0, y1) <= y <= max(y0, y1):
                    return page_index, annot
        return None

    def remove(self, page_index: int, annotation: object) -> None:
        if self._on_remove is not None:
            self._on_remove(page_index, annotation)

    def _replace(self, page_index: int, old: object, new: PageEdit, text: str | None = None) -> None:
        if self._on_replace is not None:
            self._on_replace(page_index, old, new, text)

    def _replace_many(self, page_index: int, pairs: Sequence[tuple[object, PageEdit]], text: str) -> None:
        if self._on_replace_many is not None:
            self._on_replace_many(page_index, pairs, text)

    def _remove_many(self, page_index: int, marks: Sequence[object], text: str) -> None:
        if self._on_remove_many is not None:
            self._on_remove_many(page_index, marks, text)

    def _nudge(self, page_index: int, pairs: Sequence[tuple[object, PageEdit]], auto_repeat: bool, text: str) -> None:
        if self._on_nudge is not None:
            self._on_nudge(page_index, pairs, auto_repeat, text)

    # ---- text-box tool: place (new) / re-edit (existing) ------------------------

    def place_textbox(self, scene_pt: QPointF) -> bool:
        """One-shot place: open an inline editor for a *new* box at ``scene_pt``. Returns True if it
        consumed the click — i.e. the point was on a page **and inside its bounds** (a click in the
        page margin is rejected, so boxes can't land off-page)."""
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return False  # clicked in the horizontal/vertical margin beside the page
        page_index, local = at
        turn = self._view.page_turn(page_index)  # so that it reads upright on the page as it shows (M238)
        x, y = turned_point((local.x(), local.y()), turn)
        left, top, right, bottom = turned_box(self._view.page_box(page_index), turn)
        w, h = _TEXTBOX_DEFAULT
        # Keep the whole default box on the page (shift the origin in from an edge if needed).
        x0 = min(x, max(left, right - _MIN_BOX_W))
        y0 = min(y, max(top, bottom - _MIN_BOX_H))
        self._editing = None
        self._open_editor(page_index, (x0, y0, min(x0 + w, right), min(y0 + h, bottom)), text="", turn=turn)
        return True

    def edit_textbox_at(self, scene_pt: QPointF) -> bool:
        """Double-click: reopen the editor on the text box under ``scene_pt`` (pre-filled). Returns
        True if it consumed the event."""
        hit = self.textbox_at(scene_pt)
        if hit is None:
            return False
        page_index, box = hit
        if self._view.lock.refuses(page_index, (box,)):
            return True
        self._editing = (page_index, box)
        self._open_editor(page_index, turned_box(box.rect, box.turn), text=box.text,
                          style=TextBoxStyle.from_textbox(box), auto_width=box.auto_width, turn=box.turn)
        if self._editor is not None:
            self._editor.selectAll()
        return True

    def _open_editor(self, page_index: int, rect: Box, text: str,
                     style: TextBoxStyle | None = None, auto_width: bool = True, turn: int = 0) -> None:
        """Open the editor on a box with this ``turn``. ``rect`` is in the box's upright frame, in which the editor
        does all of its layout."""
        self._close_editor()
        if style is not None:           # re-edit loads the box's style; a new box keeps the sticky one
            self._style = style
        self._editor_page = page_index
        self._editor_rect, self._editor_turn = rect, turn
        self._editor_fontsize = self._style.fontsize
        # M78.3: a fixed-width box wraps in the editor at its own width (height only auto-grows); an
        # auto-width box grows in both dimensions. Capture the width so the reflow stays put.
        self._editor_auto_width = auto_width
        self._editor_fixed_w = (rect[2] - rect[0]) if not auto_width else None
        editor = _TextBoxEditor(self._view.viewport())
        editor.setPlaceholderText("Note…")
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if text:
            editor.setPlainText(text)
        editor.committed.connect(self._on_editor_focus_out)
        editor.textChanged.connect(self.reposition_editor)
        self._editor = editor
        self._apply_editor_style()
        bar = self._ensure_format_bar()
        bar.set_style(self._style)
        bar.show()
        self.reposition_editor()  # size to initial content; place the editor + bar
        editor.show()
        editor.setFocus()

    def reposition_editor(self) -> None:
        """Size + place the open editor: auto-grow its box (both dimensions) to fit the text,
        clamped to the page, and lay the widget over that rect at the current zoom.

        The editor's font is set to the box font at the current zoom (``pixelSize = fontsize *
        zoom``) so the editor is WYSIWYG with the rendered box — and the measurement matches what's
        drawn, so text no longer spills past the box edge. Measured with ``QFontMetricsF`` (the
        ``QPlainTextDocumentLayout`` reports height in *line* units / ``idealWidth`` as 0, so it
        can't size the box). The box maps to ``rect * zoom`` view pixels, so pixels ÷ zoom gives
        the page-point size. Called on text change and after any zoom / scroll.

        It also drives the **note popup** (M90.1), which the view knows nothing about: this is the
        one hook the view already calls on every zoom and scroll, so hanging the note editor off it
        is what keeps the two inline editors from needing two different ways to stay put."""
        self.notes.reposition()
        editor = self._editor
        if editor is None:
            return
        z = self._view.scene_scale   # scene units per point, not the bare zoom (M88.1)
        font = qt_font(self._style.fontname, self._editor_fontsize * z)  # family + zoomed size
        editor.setFont(font)
        _left, _top, right, bottom = self._room_for(self._editor_page, self._editor_rect, self._editor_turn)
        x0, y0 = self._editor_rect[0], self._editor_rect[1]
        avail_w = max(_MIN_BOX_W, right - x0)
        avail_h = max(_MIN_BOX_H, bottom - y0)
        fm = QFontMetricsF(font)
        pad = 2 * editor.document().documentMargin() + 2 * editor.frameWidth() + fm.averageCharWidth() + 4
        # The widget needs this much height for its own frame and margin. The box does not: its
        # height comes from its lines alone, so it is the same at every zoom (#427).
        v_pad = 2 * editor.document().documentMargin() + 2 * editor.frameWidth()
        line_h = fm.lineSpacing()
        raw = editor.toPlainText()
        lines = raw.split("\n") or [""]
        longest_px = max((fm.horizontalAdvance(ln) for ln in lines), default=0.0)
        avail_px = avail_w * z - pad
        fixed_w = self._editor_fixed_w      # set exactly when the box is not auto-width
        if fixed_w is not None:
            # Fixed-width box (M78.3): wrap at the box's own width; only the height grows.
            editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            w_pt = min(fixed_w, avail_w)
            visual_lines = len(textbox_lines(self._textbox((x0, y0, x0 + w_pt, y0), raw, self._style,
                                                           auto_width=False)))
        elif avail_px > 0 and longest_px > avail_px:
            # Longer than the page allows → wrap to the page edge; height absorbs the extra lines.
            editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            w_pt = avail_w
            visual_lines = sum(max(1, math.ceil(fm.horizontalAdvance(ln) / avail_px)) for ln in lines)
        else:
            editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            w_pt = max(_MIN_BOX_W, (longest_px + pad) / z)
            visual_lines = len(lines)
        h_pt = min(avail_h, max(_MIN_BOX_H, textbox_height(visual_lines, self._editor_fontsize,
                                                           self._style.border_width)))
        self._editor_rect = (x0, y0, x0 + min(w_pt, avail_w), y0 + h_pt)
        scene_rect = self._view.scene_rect_for_box(self._editor_page, turned_box(self._editor_rect, -self._editor_turn))
        # The editor is always upright. Over a box that is not, it is as wide and as high as the box would be upright.
        upright = self._editor_turn == self._view.page_turn(self._editor_page)
        if not upright:
            scene_rect.setSize(QSizeF(min(w_pt, avail_w) * z, h_pt * z))
        bottom_right = self._view.mapFromScene(scene_rect.bottomRight())
        # The editor's first line sits where the box will put it (#427), so the text does not move
        # when the edit commits. Its frame and margin come before the text, so the widget reaches
        # past the box by that chrome, less the layout's own gap, on both sides so that it wraps
        # where the box does. The corner is rounded to a pixel once, at the end: rounding the box's
        # corner and the offset separately missed by more than a pixel at 175% (CI, Linux).
        left, baseline = textbox_origin(self._textbox(self._editor_rect, raw, self._style),
                                        visual_lines)
        chrome = editor.frameWidth() + editor.document().documentMargin()
        dx = chrome - (left - x0) * z
        dy = chrome + fm.ascent() - (baseline - y0) * z
        corner = self._view.viewportTransform().map(scene_rect.topLeft())
        top_left = QPoint(round(corner.x() - dx), round(corner.y() - dy))
        lowest = max(bottom_right.y(), top_left.y() + math.ceil(visual_lines * line_h + v_pad))
        geom = QRect(top_left, QPoint(bottom_right.x() + round(dx), lowest))
        if not upright:  # it can then reach past the box, so keep it in the window
            room = self._view.viewport().rect()
            geom.moveTo(max(0, min(geom.x(), room.right() - geom.width())),
                        max(0, min(geom.y(), room.bottom() - geom.height())))
        editor.setGeometry(geom)
        self._position_format_bar(geom)

    def _on_editor_focus_out(self) -> None:
        """The editor lost focus → maybe commit. **Deferred one event-loop tick** on purpose: when
        focus moves to a formatting-bar menu, the focus-out fires *before* the menu's ``aboutToShow``
        (and before a colour dialog opens), so the suppress flags / active-popup state aren't set
        yet. Waiting a tick lets them settle, so :meth:`_commit_textbox` correctly skips a commit that
        is really just the user reaching for the toolbar. The captured editor guards against the
        session having been replaced in the meantime."""
        editor = self._editor
        QTimer.singleShot(0, lambda: self._commit_textbox() if self._editor is editor else None)

    def finish_typing(self) -> None:
        """Finish the text box or the note that is still being typed, before the document is written (M241)."""
        self._commit_textbox(also_from_bar=True)
        self.notes.finish_typing()

    def _commit_textbox(self, *, also_from_bar: bool = False) -> TextBox | None:
        """Close the editor and commit what it holds. Returns the box now on the page, or ``None``
        if there is none, which is also the answer when the commit was held back. ``also_from_bar``: do not hold
        it back while the reader uses the formatting bar. The pointer can lie there when they press Ctrl+S."""
        if self._editor is None or not also_from_bar and (self._suppress_commit or self._bar_is_interacting()):
            return None
        raw = self._editor.toPlainText()
        text = raw.strip()  # only to decide empty-vs-not; the box keeps the verbatim text
        page_index, rect, turn, style = self._editor_page, self._editor_rect, self._editor_turn, self._style
        auto_width = self._editor_auto_width       # preserved across a re-edit (M78.3)
        editing, self._editing = self._editing, None
        self._close_editor()
        if editing is not None:
            _, old = editing
            if not text:
                self.remove(page_index, old)  # emptied (only whitespace) → delete the box
                return None
            # Re-commit only when the text or the style changed, which is also what grows the rect.
            # A re-open that touches nothing leaves the box exactly as it was: opening the editor
            # measures a box afresh, and that alone must not resize it, or move its text. The text
            # is stored verbatim — leading/trailing spaces and newlines are preserved.
            if raw != old.text or style != TextBoxStyle.from_textbox(old):
                # Built afresh from the editor, so it takes the old box's ID (M112): an edit keeps it.
                new = self._fitted(page_index, replace(self._textbox(rect, raw, style, auto_width), id=old.id), turn)
                self._replace(page_index, old, new, text="Edit text box")
                return new
            return old
        if text:
            new = self._fitted(page_index, self._textbox(rect, raw, style, auto_width), turn)
            self._on_add(page_index, new)
            return new
        return None

    def _fitted(self, page_index: int, box: TextBox, turn: int = 0) -> TextBox:
        """``box`` as it will save, so that the view shows the lines the file will (#434). It comes as the editor laid
        it out, in the upright frame, and goes onto the page with its ``turn``.

        Any box is given room for its lines, as one read from a file is (#430, #435). An auto-width
        box that would have to pass the page's right edge to hold them is committed at the edge as
        a fixed-width box instead, wrapped there as the editor showed it, and as tall as its lines.
        Kept as an auto-width box, it was one line in the view and wrapped in the file."""
        _left, _top, right, bottom = room = self._room_for(page_index, box.rect, turn)
        fitted = fitted_to_its_lines(box, room)
        if box.auto_width and fitted.rect[2] > right:
            x0, y0 = box.rect[0], box.rect[1]
            fixed = fitted_to_its_lines(replace(box, rect=(x0, y0, right, y0), auto_width=False), room)
            height = max(_MIN_BOX_H, textbox_height(len(textbox_lines(fixed)), box.fontsize,
                                                     box.border_width))
            fitted = replace(fixed, rect=(x0, y0, fixed.rect[2], min(bottom, y0 + height)))
        return replace(fitted, rect=turned_box(fitted.rect, -turn), turn=turn)

    def commit_before_press(self) -> None:
        """Commit an open editor before a press on the page is acted on (#431).

        The editor's own focus-out commits one tick after the press, which is too late: by then the
        press has started a drag, and the commit replaces the box that drag holds and rebuilds the
        scene under it. So a press commits first, and then acts on the page as it stands.

        The rebuild clears the selection, so it is put back, or a handle the reader could see would
        be gone from under the press. The box being edited is swapped for what replaced it."""
        if self._editor is None:
            return
        kept = list(self._selection)
        old = self._editing[1] if self._editing is not None else None
        new = self._commit_textbox()
        if self._editor is None and kept:
            self._set_selection([(page, new if mark is old else mark) for page, mark in kept
                                 if new is not None or mark is not old])

    @staticmethod
    def _textbox(rect: Box, text: str, style: TextBoxStyle, auto_width: bool = True) -> TextBox:
        """Build a :class:`TextBox` from a geometry + text + the current :class:`TextBoxStyle`."""
        return TextBox(rect, text, fontsize=style.fontsize, color=style.color,
                       fontname=style.fontname, fill_color=style.fill_color,
                       border_width=style.border_width, auto_width=auto_width)

    # ---- formatting bar ---------------------------------------------------------

    @property
    def current_style(self) -> TextBoxStyle:
        return self._style

    @property
    def current_markup_style(self) -> MarkupStyle:
        """The sticky colour · width · fill the markup / draw tools stamp on the next mark (M59.5)."""
        return self._markup_style

    def set_markup_style(self, style: MarkupStyle) -> None:
        """Set the sticky markup / draw style (from the toolbar's Line Styling / Colors / Opacity
        buttons, M78.6)."""
        self._markup_style = style

    def _ensure_format_bar(self) -> TextFormatBar:
        if self._format_bar is None:
            self._format_bar = TextFormatBar(
                self._view.viewport(), before_modal=self._begin_modal, after_modal=self._end_modal
            )
            self._format_bar.styleChanged.connect(self._on_style_changed)
        return self._format_bar

    def _on_style_changed(self, style: TextBoxStyle) -> None:
        """The bar changed a style control while editing → restyle + re-size the live editor."""
        self._style = style
        self._editor_fontsize = style.fontsize
        self._apply_editor_style()
        self.reposition_editor()
        # Clicking a focus-less bar control (notably the Outline / Fill toggles, which have no menu /
        # dialog to hand focus back) drops the editor's keyboard focus — restore it so a later click
        # on the page fires the editor's focus-out and commits + closes the bar.
        if self._editor is not None:
            self._editor.setFocus()

    def _apply_editor_style(self) -> None:
        """Paint the live editor in the current colour / fill / outline (WYSIWYG). Font family +
        size are applied in :meth:`reposition_editor` (they drive the auto-grow measurement)."""
        editor = self._editor
        if editor is None:
            return
        fg = QColor.fromRgbF(*self._style.color).name()
        # No-fill still gets a near-opaque editor background so typing stays legible over the page;
        # it does not bake (the committed box has no fill).
        bg = (QColor.fromRgbF(*self._style.fill_color).name()
              if self._style.fill_color is not None else "rgba(255,255,255,235)")
        outline = "1px solid black" if self._style.border_width > 0 else "1px solid rgba(120,120,120,160)"
        editor.setStyleSheet(f"QPlainTextEdit {{ color:{fg}; background:{bg}; border:{outline}; }}")

    def _position_format_bar(self, editor_geom: QRect) -> None:
        """Float the bar just above the editor (or below, if the box hugs the viewport's top edge),
        kept within the viewport horizontally."""
        bar = self._format_bar
        if bar is None or not bar.isVisible():
            return
        bar.adjustSize()
        y = editor_geom.top() - bar.height() - 2
        if y < 0:
            y = editor_geom.bottom() + 2
        x = max(0, min(editor_geom.left(), self._view.viewport().width() - bar.width()))
        bar.move(x, y)

    def _begin_modal(self) -> None:
        self._suppress_commit = True   # a colour dialog / menu will steal focus — don't commit on it

    def _end_modal(self) -> None:
        self._suppress_commit = False
        if self._editor is not None:
            self._editor.setFocus()    # hand focus back so a later click-away still commits

    def _bar_is_interacting(self) -> bool:
        """True while the format bar is mid-interaction — a font/size menu pop-up or a colour dialog
        is open, focus sits in the bar, or the pointer is pressing a bar control. The editor's
        focus-out must not commit the box then, or the style edit lands on the *next* box instead of
        this one."""
        from PySide6.QtWidgets import QApplication

        if QApplication.activePopupWidget() is not None or self._waits_for_an_answer():
            return True
        bar = self._format_bar
        if bar is None or not bar.isVisible():
            return False
        focus = QApplication.focusWidget()
        if focus is not None and (focus is bar or bar.isAncestorOf(focus)):
            return True
        return self._pointer_over_bar()

    def _waits_for_an_answer(self) -> bool:
        """Whether a window is open that locks this document. The one with what Sanitize found locks only its own."""
        from PySide6.QtWidgets import QApplication

        window = QApplication.activeModalWidget()
        return window is not None and (window.windowModality() == Qt.WindowModality.ApplicationModal
                                       or window.parentWidget() is self._view.window())

    def _pointer_over_bar(self) -> bool:
        """True when the mouse pointer is over the format bar. The colour / fill / outline buttons are
        focus-less and open their dialog only on *release*, so on press the editor's focus-out fires
        with no pop-up or modal up yet and ``suppress`` not set — the one reliable tell at that instant
        is that the pointer is sitting on the bar."""
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QApplication

        bar = self._format_bar
        if bar is None or not bar.isVisible():
            return False
        widget = QApplication.widgetAt(QCursor.pos())
        return widget is not None and (widget is bar or bar.isAncestorOf(widget))

    def _close_editor(self) -> None:
        if self._editor is not None:
            editor, self._editor = self._editor, None
            editor.hide()
            editor.deleteLater()
        if self._format_bar is not None:
            self._format_bar.hide()
        self._suppress_commit = False

    # ---- text-box tool: move (drag an existing box) -----------------------------

    @property
    def editing(self) -> bool:
        """True while the inline text-box editor is open (placing or re-editing a box)."""
        return self._editor is not None

    @property
    def moving(self) -> bool:
        return bool(self._move_items)

    def drawn_mark_at(self, scene_pt: QPointF) -> tuple[int, ObjectMark] | None:
        """The ``(page_index, drawn mark)`` under ``scene_pt`` (topmost), else None — the
        move/select hit test. Pen strokes and lines hit by their **actual geometry** (proximity to
        the drawn line); shapes by their (padded) box, so a filled or hollow box stays clickable in
        its interior. This is what lets you reach a mark tucked inside a pen loop."""
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        for annot in reversed(self._view._vdoc.ordered[page_index].annotations):
            if self.covers_page(page_index, annot):
                continue          # a page-blanketing mark is not grabbable — see covers_page
            if isinstance(annot, OBJECT_TYPES) and self._drawn_hit(annot, local.x(), local.y()):
                return page_index, annot
        return None

    def covers_page(self, page_index: int, mark: object) -> bool:
        """Whether ``mark`` blankets page ``page_index`` — the full-page watermark case.

        Such a mark is **not an interaction target**. A click target that covers every point of the
        page is a click target for nothing else: with it grabbable, every press anywhere on the page
        started a move of the watermark, so **text selection stopped working entirely** (the armed
        markup tools still worked, because they route through the text-drag path before this one).
        Nor is there anything to gain — a mark already covering the whole page has nowhere to be
        dragged to and no size to be resized to.

        Keyed on the geometry, not on ``under``: an over-content mark stretched across the page
        swallows clicks exactly the same way. It stays reachable by right-click, which is where its
        Remove verb lives.
        """
        if not isinstance(mark, CONTENT_MARK_TYPES):
            return False
        left, top, right, bottom = self._view.page_box(page_index)
        x0, y0, x1, y1 = mark_bounds(mark)
        return (min(x1, right) - max(x0, left) >= (right - left) * _PAGE_COVER
                and min(y1, bottom) - max(y0, top) >= (bottom - top) * _PAGE_COVER)

    def _hit_tol(self, mark: object) -> float:
        """Click tolerance in page points for a thin mark: half the stroke width plus a fixed
        on-screen slack (converted to page points via the view scale), so the grab band feels the
        same ~6 px at any zoom and a thicker stroke is correspondingly easier to hit.

        Divides by :attr:`~viewer.pdf_view.PdfView.scene_scale`, not ``zoom`` — the slack is 6 *scene
        units*, and after M88.1 those differ by the 1.333 DPI factor."""
        return getattr(mark, "width", 2.0) / 2.0 + 6.0 / max(self._view.scene_scale, 0.05)

    def _drawn_hit(self, mark: ObjectMark, lx: float, ly: float) -> bool:
        """Whether the unrotated page point ``(lx, ly)`` hits ``mark``. Pen/line → near the drawn
        line; shape → inside its padded bounding box (interior stays clickable)."""
        if isinstance(mark, Line):
            return _dist_point_segment(lx, ly, mark.start[0], mark.start[1],
                                       mark.end[0], mark.end[1]) <= self._hit_tol(mark)
        if isinstance(mark, InkStroke):
            tol = self._hit_tol(mark)
            for path in mark.paths:
                if len(path) == 1:                      # a lone dot
                    if math.hypot(lx - path[0][0], ly - path[0][1]) <= tol:
                        return True
                for i in range(len(path) - 1):
                    if _dist_point_segment(lx, ly, path[i][0], path[i][1],
                                           path[i + 1][0], path[i + 1][1]) <= tol:
                        return True
            return False
        x0, y0, x1, y1 = mark.bounding_rect()           # a box: padded (interior clickable)
        return (x0 - _HIT_PAD <= lx <= x1 + _HIT_PAD) and (y0 - _HIT_PAD <= ly <= y1 + _HIT_PAD)

    # ---- object selection (M59 single → M59.6 group) ----------------------------
    #
    # A selection is a list of (page_index, mark), all on one page (a "drawing" is per-page). It is
    # what restyle / move / Delete act on. Built by a click (one), a marquee (a rubber-band box), or
    # Ctrl+click (toggle a member). Each selected mark carries a dashed outline.

    @property
    def selected_objects(self) -> list[tuple[int, Mark]]:
        """Every selected ``(page_index, mark)`` (M59.6 group); empty when nothing is selected."""
        return list(self._selection)

    @property
    def selected_object(self) -> tuple[int, Mark] | None:
        """The single selected ``(page_index, mark)`` when exactly one is selected, else None — the
        single-object seam (clipboard copy/cut, style-load) that predates the group (M59)."""
        return self._selection[0] if len(self._selection) == 1 else None

    def _outline_for(self, page_index: int, mark: object) -> QGraphicsRectItem:
        outline = QGraphicsRectItem(self._shown_rect(page_index, mark_bounds(mark)).adjusted(
            -_HIT_PAD, -_HIT_PAD, _HIT_PAD, _HIT_PAD))
        outline.setTransform(self._view.page_transform(page_index))
        outline.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        outline.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        outline.setZValue(12)
        self._view.scene().addItem(outline)
        return outline

    def _clear_selection_items(self) -> None:
        scene = self._view.scene()
        for item in self._selection_items:
            if item.scene() is scene:
                scene.removeItem(item)
        self._selection_items = []

    def _set_selection(self, entries: Iterable[tuple[int, Mark]]) -> None:
        """Replace the selection with ``entries`` (``[(page_index, mark), …]``, all one page) and
        draw an outline per mark. Notifies the picker (style-load) only for a lone selection — a
        group keeps the picker as-is, and a change on it sets only that one setting on every member
        (M154; before, the picker's whole style was applied, #392)."""
        self._clear_selection_items()
        self._selection = list(entries)
        for page_index, mark in self._selection:
            self._selection_items.append(self._outline_for(page_index, mark))
        self._refresh_handles()
        if self._on_select is not None:
            self._on_select(self._selection[0][1] if len(self._selection) == 1 else None)

    def selection_bounds(self) -> Box:
        """The union bounds of the selection, in unrotated page points."""
        boxes = [mark_bounds(mark) for _p, mark in self._selection]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def _refresh_handles(self) -> None:
        """Put resize handles on the selection (M59.7): a lone **line** gets endpoint handles (its
        box is degenerate when axis-aligned, and you re-aim a line by its ends); a lone **text box**
        gets a single **right-edge** handle (M78.3: drag it to set the wrap width, left side pinned;
        height auto-fits, so a top/corner handle would fight the font-driven sizing); everything
        else, including any group, gets the eight-handle box around the selection's bounds. What a mark
        for redaction touches cannot change its size, so it gets none (M216.8)."""
        self._handles.hide()
        if not self._selection:
            return
        page_index = self._selection[0][0]
        marks = [mark for _p, mark in self._selection]
        if self._view.lock.why_fixed(page_index, marks) is not None:
            return
        if len(marks) == 1:
            if isinstance(marks[0], Line):
                self._handles.show_points(page_index, {"p0": marks[0].start, "p1": marks[0].end})
                return
            if isinstance(marks[0], TextBox):
                _x0, y0, x1, y1 = turned_box(marks[0].rect, marks[0].turn)
                self._handles.show_points(page_index, {"e": turned_point((x1, (y0 + y1) / 2.0), -marks[0].turn)})
                return
        self._handles.show_box(page_index, self.selection_bounds())

    def handle_at(self, scene_pt: QPointF) -> str | None:
        """The resize handle under ``scene_pt``, else None — checked before move / marquee."""
        return self._handles.handle_at(scene_pt)

    def select_object(self, page_index: int, mark: Mark) -> None:
        """Select a single free-placed mark, replacing any prior selection."""
        self._set_selection([(page_index, mark)])

    def select_objects(self, page_index: int, marks: Iterable[Mark]) -> None:
        """Select several marks on one page — how a group op restores its selection after the
        edit's reload cleared it (M59.8 reorder)."""
        self._set_selection([(page_index, mark) for mark in marks])

    def toggle_object(self, page_index: int, mark: Mark) -> None:
        """Ctrl+click: add/remove ``mark`` from the group (M59.6). One page per group — a mark on a
        different page starts a fresh selection."""
        if self._selection and self._selection[0][0] != page_index:
            self.select_object(page_index, mark)
            return
        entries = list(self._selection)
        entry = (page_index, mark)
        if entry in entries:
            entries.remove(entry)
        else:
            entries.append(entry)
        self._set_selection(entries)

    def select_in_rect(self, page_index: int, rect: Box, add: bool = False) -> None:
        """Marquee (M59.6): select every free-placed mark on ``page_index`` whose (padded) bounds
        intersect ``rect`` (unrotated page points). ``add`` unions with the current same-page
        group; a thin/degenerate mark is padded so it can still be caught."""
        box = QRectF(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]).normalized()
        hits: list[tuple[int, Mark]] = []
        for mark in self._view._vdoc.ordered[page_index].annotations:
            if not isinstance(mark, (TextBox, *OBJECT_TYPES)):
                continue
            if self.covers_page(page_index, mark):
                continue          # else every marquee, however small, would catch the watermark
            mx0, my0, mx1, my1 = mark_bounds(mark)
            padded = QRectF(mx0 - _HIT_PAD, my0 - _HIT_PAD,
                            (mx1 - mx0) + 2 * _HIT_PAD, (my1 - my0) + 2 * _HIT_PAD)
            if box.intersects(padded):
                hits.append((page_index, mark))
        if add and self._selection and self._selection[0][0] == page_index:
            entries = list(self._selection)
            for hit in hits:
                if hit not in entries:
                    entries.append(hit)
            self._set_selection(entries)
        else:
            self._set_selection(hits)

    def clear_object_selection(self) -> None:
        self._clear_selection_items()
        self._handles.hide()
        self._selection = []

    def remove_selected_objects(self) -> bool:
        """Delete every selected mark (undoable; one macro for a group). True if anything went."""
        if not self._selection:
            return False
        page_index = self._selection[0][0]
        marks = [mark for _p, mark in self._selection]
        self.clear_object_selection()
        if len(marks) == 1:
            self.remove(page_index, marks[0])                 # single: the plain "Remove shape" undo
        else:
            self._remove_many(page_index, marks, f"Delete {len(marks)} objects")
        return True

    def restyle_selected_objects(self, **changes: Any) -> bool:  # any of MarkupStyle's fields
        """Set ``changes`` (:class:`~viewer.markup_style.MarkupStyle` fields, e.g. ``opacity=0.5``)
        on every selected drawn mark in place — the "same strategy as text markup" the owner asked
        for, now for a group: one picker change restyles the whole selection (one undo step).
        Text boxes and stamps (their own controls) and marks that already match are skipped.
        Returns True if anything changed.

        **Each mark keeps every setting not in** ``changes`` (M154, #392). It starts from its own
        style, not the buttons': a group's members can each differ from what the buttons show, and
        applying the buttons' whole style gave every member the same border, fill and width.

        **A change never leaves a shape with neither border nor fill** (M155, owner). The Colors
        menu greys out the choice for the style it shows, but a group's members can differ from
        it, so a shape the change would hide keeps what it has. One that arrived hidden in the
        file still takes other changes.

        The replace reloads the view, which clears the selection, so capture it first and re-select
        the updated marks afterwards (keeping unchanged members selected too)."""
        if not self._selection:
            return False
        selection = list(self._selection)
        page_index = selection[0][0]
        pairs = []
        for _p, mark in selection:
            own = MarkupStyle.from_mark(mark)
            if own is None:
                continue
            style = replace(own, **changes)
            new = restyle_mark(mark, style.color if style.border else None, style.width,
                               style.fill_color, style.opacity, style.line_ends, style.dashed)
            if _shows_nothing(new) and not _shows_nothing(mark):
                continue
            if new is not None and new != mark:
                pairs.append((mark, new))
        if not pairs or self._view.lock.refuses(page_index, [mark for mark, _new in pairs]):
            return False
        if len(pairs) == 1:
            self._replace(page_index, pairs[0][0], pairs[0][1],
                          text=f"Restyle {type(pairs[0][0]).__name__.lower()}")
        else:
            self._replace_many(page_index, pairs, f"Restyle {len(pairs)} objects")
        new_by_old = dict(pairs)
        self._set_selection([(page_index, new_by_old.get(mark, mark)) for _p, mark in selection])
        return True

    def begin_move(self, scene_pt: QPointF) -> bool:
        """Press on a text box **or a drawn mark** → start a move (M58 single; M59.6 group). If the
        grabbed mark is part of a live multi-selection on this page, the whole group moves together;
        otherwise just this mark. Returns True if it grabbed something."""
        hit = self.textbox_at(scene_pt) or self.drawn_mark_at(scene_pt)
        if hit is None:
            return False
        page_index, mark = hit
        if len(self._selection) > 1 and (page_index, mark) in self._selection:
            move_marks = [m for _p, m in self._selection]      # drag the whole group
        else:
            move_marks = [mark]
        self._move_refused = self._view.lock.why_fixed(page_index, move_marks)
        self._move_page = page_index
        self._move_grabbed = mark
        # Grab point in the page's own (unrotated) coords, so the delta is in the same frame as the
        # rects — on a rotated page a raw scene delta would swap axes. Ghosts ride the page transform.
        self._move_anchor_local = self._view.local_point_on_page(page_index, scene_pt)
        self._move_delta = (0.0, 0.0)
        self._move_marks = move_marks
        self._move_items = []
        for m in move_marks:
            bounds = mark_bounds(m)
            ghost = QGraphicsRectItem(self._shown_rect(page_index, bounds))
            ghost.setTransform(self._view.page_transform(page_index))
            ghost.setBrush(QColor(0, 120, 215, 40))
            ghost.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
            ghost.setZValue(12)
            self._view.scene().addItem(ghost)
            self._move_items.append((bounds, ghost))
        return True

    def update_move(self, scene_pt: QPointF) -> None:
        anchor = self._move_anchor_local
        if not self._move_items or anchor is None:
            return
        if self._move_refused is not None:   # the drag stays a click, which selects
            moving = [self._foreign_move[1]] if self._foreign_move is not None else self._move_marks
            self._view.lock.tell(self._move_refused, self._move_page, moving)
            return
        local = self._view.local_point_on_page(self._move_page, scene_pt)
        dx = local.x() - anchor.x()
        dy = local.y() - anchor.y()
        # Clamp the whole group by its union bounds — one shared delta keeps the group's shape, and
        # no member leaves the page.
        dx, dy = self._kept_on_page(self._move_page, union(b for b, _g in self._move_items), dx, dy)
        self._move_delta = (dx, dy)
        for (x0, y0, x1, y1), ghost in self._move_items:
            ghost.setRect(self._shown_rect(self._move_page, (x0 + dx, y0 + dy, x1 + dx, y1 + dy)))

    def _kept_on_page(self, page_index: int, bounds: Box, dx: float, dy: float) -> Point:
        """``dx`` and ``dy`` for a move of what is in ``bounds``, less what would take it off the page."""
        left, top, right, bottom = self._room_for(page_index, bounds)
        return (min(max(dx, left - bounds[0]), right - bounds[2]), min(max(dy, top - bounds[1]), bottom - bounds[3]))

    def finish_move(self) -> None:
        if not self._move_items:
            return
        items, self._move_items = self._move_items, []
        scene = self._view.scene()
        for _b, ghost in items:
            if ghost.scene() is scene:
                scene.removeItem(ghost)
        page_index, grabbed = self._move_page, self._move_grabbed
        dx, dy = self._move_delta
        self._move_anchor_local = self._move_grabbed = None
        marks, self._move_marks = self._move_marks, []
        if dx or dy:
            if len(marks) == 1:
                label = _move_label(marks[0])
                # Build the moved descriptor ONCE and reuse it for both the model edit and the
                # re-selection: `replace_annotation` matches by *identity*, so handing the
                # selection a second, equal-but-distinct copy would leave it pointing at something
                # the page doesn't contain — and the next edit on it would silently do nothing.
                moved = translate_mark(marks[0], dx, dy)
                self._replace(page_index, marks[0], moved, text=label)
                self._set_selection([(page_index, moved)])
            else:
                pairs = [(m, translate_mark(m, dx, dy)) for m in marks]
                self._replace_many(page_index, pairs, f"Move {len(marks)} objects")
                self._set_selection([(page_index, new) for _old, new in pairs])
        else:
            # A plain click, no drag → select just the grabbed mark (collapses a group to it).
            if grabbed is not None:     # set with `_move_items`, in begin_move
                self.select_object(page_index, grabbed)

    # ---- arrow-key nudge (M78.2): shift the object selection a step at a time ------

    def nudge_selection(self, dx: float, dy: float, auto_repeat: bool = False) -> bool:
        """Move the whole object selection by ``(dx, dy)`` page points (arrow keys: 1 pt, Shift =
        10 pt), clamped to the page — a group shifts as one, keeping its arrangement. The undo step
        is *mergeable*: a held key's auto-repeat coalesces into one step (``auto_repeat=True``), each
        discrete tap is its own. Returns True if it moved, or if the reader was told why it cannot (M216.8)."""
        if not self._selection:
            return False
        page_index = self._selection[0][0]
        marks = [m for _p, m in self._selection]
        if self._view.lock.refuses(page_index, marks):
            return True
        # A step that would leave the group flush stays put.
        dx, dy = self._kept_on_page(page_index, self.selection_bounds(), dx, dy)
        if dx == 0 and dy == 0:
            return False
        pairs = [(m, translate_mark(m, dx, dy)) for m in marks]
        label = _move_label(marks[0]) if len(marks) == 1 else f"Move {len(marks)} objects"
        self._nudge(page_index, pairs, auto_repeat, label)
        self._set_selection([(page_index, new) for _old, new in pairs])
        return True

    # ---- marquee (M59.6 Objects mode: drag a box to select the marks inside) -----

    @property
    def marqueeing(self) -> bool:
        return self._marquee_item is not None

    def begin_marquee(self, scene_pt: QPointF, add: bool = False) -> bool:
        """Objects-mode press on empty page → start a selection rubber-band. Returns True if the
        point was on a page."""
        page_index, _ = self._view.page_and_local_at(scene_pt)
        if page_index is None:
            return False
        self._marquee_page = page_index
        self._marquee_anchor = scene_pt
        self._marquee_add = add
        band = QGraphicsRectItem(QRectF(scene_pt, scene_pt))
        band.setBrush(QBrush(QColor(0, 120, 215, 40)))
        band.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        band.setZValue(13)
        self._view.scene().addItem(band)
        self._marquee_item = band
        return True

    def update_marquee(self, scene_pt: QPointF) -> None:
        if self._marquee_item is not None and self._marquee_anchor is not None:
            self._marquee_item.setRect(QRectF(self._marquee_anchor, scene_pt).normalized())

    def finish_marquee(self) -> None:
        """Commit the rubber-band: select the marks it covers. A near-zero drag is a plain click on
        empty space → clear the selection (unless Ctrl, which signals additive intent)."""
        if self._marquee_item is None:
            return
        band, self._marquee_item = self._marquee_item, None
        scene_rect = band.rect().normalized()
        self._view.scene().removeItem(band)
        add, self._marquee_anchor = self._marquee_add, None
        if scene_rect.width() < _MIN_DRAW and scene_rect.height() < _MIN_DRAW:
            if not add:
                self.clear_object_selection()
            return
        box = self._view.local_box_from_scene_rect(self._marquee_page, scene_rect)
        self.select_in_rect(self._marquee_page, box, add=add)

    # ---- resize (M59.7): drag a handle to scale the selection --------------------

    @property
    def resizing(self) -> bool:
        """True while a resize-handle drag is in progress."""
        return self._resize_handle is not None

    def begin_resize(self, handle: str, scene_pt: QPointF) -> bool:
        """Press on a resize handle → start the drag, with a dashed ghost of the result. A lone
        line's ``p0``/``p1`` handles re-aim that endpoint; a lone text box's ``e`` handle sets its
        wrap width (M78.3); every other handle scales the selection's bounding box. Returns True if
        it took the press."""
        if not self._selection:
            return False
        page_index = self._selection[0][0]
        marks = [mark for _p, mark in self._selection]
        self._resize_handle = handle
        self._resize_page = page_index
        self._resize_anchor_local = self._view.local_point_on_page(page_index, scene_pt)
        self._resize_marks = marks
        self._resize_line = None
        self._resize_textbox = None
        ghost: QGraphicsRectItem | QGraphicsLineItem
        if len(marks) == 1 and isinstance(marks[0], TextBox):
            box = marks[0]
            self._resize_textbox = box
            # The width handle only ever moves the right edge; height comes from the reflow. Seed the
            # live rect with the reflow at the current width so the ghost previews the wrapped shape.
            x0, _y0, x1, _y1 = turned_box(box.rect, box.turn)
            self._resize_rect = self._reflow_textbox_rect(box, x1 - x0, page_index)
            ghost = QGraphicsRectItem(self._shown_rect(page_index, self._resize_rect))
            ghost.setBrush(QColor(0, 120, 215, 40))
            ghost.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        elif handle in ("p0", "p1") and len(marks) == 1 and isinstance(marks[0], Line):
            line = marks[0]
            self._resize_line = (line, handle)
            # For a line the live geometry is the segment itself, kept as (sx, sy, ex, ey).
            self._resize_rect = (line.start[0], line.start[1], line.end[0], line.end[1])
            ghost = QGraphicsLineItem(*self._resize_rect)
            ghost.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        else:
            self._resize_orig = self._resize_rect = self.selection_bounds()
            ghost = QGraphicsRectItem(self._shown_rect(page_index, self._resize_rect))
            ghost.setBrush(QColor(0, 120, 215, 40))
            ghost.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        ghost.setTransform(self._view.page_transform(page_index))
        ghost.setZValue(12)
        self._view.scene().addItem(ghost)
        self._resize_ghost = ghost
        return True

    def update_resize(self, scene_pt: QPointF, modifiers: Qt.KeyboardModifier | None = None) -> None:
        """Track the drag: Shift keeps a corner drag proportional. The result is clamped to the
        page, so a resize never pushes a mark off it."""
        anchor, ghost = self._resize_anchor_local, self._resize_ghost
        if self._resize_handle is None or anchor is None:
            return
        if modifiers is None:
            modifiers = QGuiApplication.keyboardModifiers()
        page_index = self._resize_page
        local = self._view.local_point_on_page(page_index, scene_pt)
        left, top, right, bottom = self._room_for(page_index, self.selection_bounds())
        x = min(max(left, local.x()), right)
        y = min(max(top, local.y()), bottom)
        if self._resize_textbox is not None:
            # Width tracks the cursor's x, as the box reads upright (left edge pinned); the reflow sets the height. The
            # ghost previews the wrapped box live, so the text is seen refolding as the edge is dragged.
            box = self._resize_textbox
            width = turned_point((x, y), box.turn)[0] - turned_box(box.rect, box.turn)[0]
            self._resize_rect = self._reflow_textbox_rect(box, width, page_index)
            if isinstance(ghost, QGraphicsRectItem):
                ghost.setRect(self._shown_rect(page_index, self._resize_rect))
            return
        if self._resize_line is not None:
            line, which = self._resize_line
            self._resize_rect = ((x, y, line.end[0], line.end[1]) if which == "p0"
                                 else (line.start[0], line.start[1], x, y))
            if isinstance(ghost, QGraphicsLineItem):
                ghost.setLine(*self._resize_rect)
            return
        dx = x - anchor.x()
        dy = y - anchor.y()
        rect = resized_rect(self._resize_orig, self._resize_handle, dx, dy,
                            keep_aspect=bool(modifiers & Qt.KeyboardModifier.ShiftModifier))
        cx0, cy0 = min(max(left, rect[0]), right), min(max(top, rect[1]), bottom)
        cx1, cy1 = min(max(left, rect[2]), right), min(max(top, rect[3]), bottom)
        self._resize_rect = (min(cx0, cx1), min(cy0, cy1), max(cx0, cx1), max(cy0, cy1))
        if isinstance(ghost, QGraphicsRectItem):
            ghost.setRect(self._shown_rect(page_index, self._resize_rect))

    def finish_resize(self) -> None:
        """Commit the resize (undoable; one macro for a group). Every member is scaled by the same
        factors about the original bounds' top-left, then shifted to the new one — so a group keeps
        its internal arrangement. Text boxes ride along repositioned but unstretched."""
        if self._resize_handle is None:
            return
        self._drop_resize_ghost()
        page_index, marks = self._resize_page, self._resize_marks
        orig, rect = self._resize_orig, self._resize_rect
        line_state, self._resize_line = self._resize_line, None
        box_state, self._resize_textbox = self._resize_textbox, None
        self._resize_handle = None
        self._resize_marks = []
        self._resize_anchor_local = None
        if box_state is not None:
            # A text box's width was dragged (M78.3): commit the reflowed rect and pin auto_width off
            # so the rect width stays authoritative (the text keeps wrapping at it, here and on save).
            new = replace(box_state, rect=rect, auto_width=False, origin=None)
            if new == box_state:
                return self._refresh_handles()
            self._replace(page_index, box_state, new, text="Resize text box")
            self._set_selection([(page_index, new)])
            return
        if line_state is not None:
            line, _which = line_state
            line_after = replace(line, start=(rect[0], rect[1]), end=(rect[2], rect[3]))
            if line_after == line:
                return self._refresh_handles()
            self._replace(page_index, line, line_after, text="Resize line")
            self._set_selection([(page_index, line_after)])
            return
        ow, oh = orig[2] - orig[0], orig[3] - orig[1]
        if ow <= 0 or oh <= 0:
            return self._refresh_handles()
        sx, sy = (rect[2] - rect[0]) / ow, (rect[3] - rect[1]) / oh
        pairs = []
        for mark in marks:
            scaled = scale_mark(mark, sx, sy, orig[0], orig[1])
            if scaled is None:
                continue
            moved = translate_mark(scaled, rect[0] - orig[0], rect[1] - orig[1])
            if moved != mark:
                pairs.append((mark, moved))
        if not pairs:
            return self._refresh_handles()
        if len(pairs) == 1:
            self._replace(page_index, pairs[0][0], pairs[0][1],
                          text=f"Resize {mark_noun(pairs[0][0])}")
        else:
            self._replace_many(page_index, pairs, f"Resize {len(pairs)} objects")
        new_by_old = dict(pairs)
        self._set_selection([(page_index, new_by_old.get(mark, mark)) for mark in marks])

    def cancel_resize(self) -> None:
        """Drop an in-progress resize without committing (Esc mid-drag)."""
        if self._resize_handle is None:
            return
        self._drop_resize_ghost()
        self._resize_handle = None
        self._resize_line = None
        self._resize_textbox = None
        self._resize_marks = []
        self._resize_anchor_local = None
        self._refresh_handles()

    def _drop_resize_ghost(self) -> None:
        ghost, self._resize_ghost = self._resize_ghost, None
        if ghost is not None and ghost.scene() is self._view.scene():
            self._view.scene().removeItem(ghost)

    def cancel_drags(self) -> None:
        """End any drag in flight and apply nothing, because the scene is about to be rebuilt (#431).

        A drag keeps an item in the scene, and ``scene.clear()`` destroys it, so every mouse event
        after that raised on a dead object. Keeping the drag going is not an answer: a zoom moves
        the scene points it holds, and an edit can replace the mark. Called while the items are
        still alive, so they are simply taken out."""
        self.cancel_draw()
        self.cancel_resize()
        scene = self._view.scene()
        ghosts = [ghost for _b, ghost in self._move_items]
        for item in (*ghosts, self._marquee_item, self._redact_band):
            if item is not None:
                scene.removeItem(item)
        self._move_items, self._move_marks = [], []
        self._foreign_move = self._move_anchor_local = self._move_grabbed = None
        self._marquee_item = self._marquee_anchor = None
        self._redact_band = self._redact_anchor = None

    # ---- redaction tool (rubber-band drag) --------------------------------------

    @property
    def redacting(self) -> bool:
        """True while a redaction rubber-band drag is in progress."""
        return self._redact_band is not None

    def begin_redaction(self, scene_pt: QPointF) -> bool:
        """Armed-redact press: start a rubber-band on the page under ``scene_pt``. Returns True if
        it consumed the press (i.e. the point was on a page)."""
        page_index, _ = self._view.page_and_local_at(scene_pt)
        if page_index is None:
            return False
        self._redact_page = page_index
        self._redact_anchor = scene_pt
        band = QGraphicsRectItem(QRectF(scene_pt, scene_pt))
        band.setBrush(QBrush(QColor(0, 0, 0, 150)))
        band.setPen(QPen(QColor(200, 0, 0), 1, Qt.PenStyle.DashLine))
        band.setZValue(10)
        self._view.scene().addItem(band)
        self._redact_band = band
        return True

    def update_redaction(self, scene_pt: QPointF) -> None:
        """Resize the live rubber-band as the drag moves."""
        if self._redact_band is not None and self._redact_anchor is not None:
            self._redact_band.setRect(QRectF(self._redact_anchor, scene_pt).normalized())

    def finish_redaction(self) -> bool:
        """Commit the rubber-band as a single-rect :class:`Redaction` (undoable). A too-small drag
        is dropped, and gives ``False``."""
        if self._redact_band is None:
            return False
        band, self._redact_band = self._redact_band, None
        scene_rect = band.rect().normalized()
        self._view.scene().removeItem(band)
        self._redact_anchor = None
        if scene_rect.width() < _MIN_REDACT or scene_rect.height() < _MIN_REDACT:
            return False  # stray click / accidental nudge — nothing marked
        box = self._view.local_box_from_scene_rect(self._redact_page, scene_rect)
        if box[2] - box[0] < 1.0 or box[3] - box[1] < 1.0:
            return False
        self._on_add(self._redact_page, Redaction((box,)))
        return True

    # ---- draw tools (M58): pen path capture + line/arrow/rect/ellipse gestures --

    @property
    def drawing(self) -> bool:
        """True while a draw press-drag gesture is in progress."""
        return self._draw_item is not None

    def begin_draw(self, tool: ArmedTool, scene_pt: QPointF) -> bool:
        """Armed draw-tool press: start the gesture on the page under ``scene_pt``. Returns True
        if it consumed the press (point on a page, inside its bounds); off-page presses leave the
        tool armed, like the other one-shots."""
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return False
        page_index, local = at
        self._draw_tool = tool
        self._draw_page = page_index
        self._draw_anchor = self._draw_end = (local.x(), local.y())
        self._draw_points = [self._draw_anchor]
        item = QGraphicsPathItem()
        if tool.places_content or tool.places_field:
            # A field's (or signature's) live gesture is the *box*, drawn as a neutral dashed outline
            # — the artwork appears on commit. Re-rendering it on every mouse-move would cost a PDF
            # render per pixel of drag to preview something the user is still sizing.
            #
            # A **click-placed** text stamp (M69.7) draws no band at all: its size is already fixed,
            # so a rubber band would advertise a box the stamp is not going to take. Nothing to show
            # between press and release when the press was the whole gesture.
            if self._click_placed(tool):
                item.setPen(QPen(Qt.PenStyle.NoPen))
            else:
                item.setPen(QPen(QColor(0, 120, 215), 1, Qt.PenStyle.DashLine))
        else:
            style = self._markup_style
            is_shape = tool in (ArmedTool.RECT, ArmedTool.ELLIPSE)
            border = style.shape_border() if is_shape else style.color
            item.setPen(self._drawn_pen(border, style.width, style.dashed) if border is not None
                        else QPen(Qt.PenStyle.NoPen))
            # A shape's drag shows its fill too (M155): for a shape with no border, the fill is
            # all there is to see.
            if is_shape and style.fill_color is not None:
                item.setBrush(QColor.fromRgbF(*style.fill_color))
            item.setOpacity(style.opacity)   # the live gesture previews its opacity too
        item.setTransform(self._view.page_transform(page_index))
        item.setZValue(11)
        self._view.scene().addItem(item)
        self._draw_item = item
        # A line previews its arrowheads on a second, always-solid item (M74 WYSIWYG): the shaft item
        # above may be dashed, but the ending bakes solid, so the preview must too.
        self._draw_arrow_item = None
        if tool is ArmedTool.LINE:
            arrow = QGraphicsPathItem()
            arrow.setPen(self._drawn_pen(self._markup_style.color, self._markup_style.width,
                                         dashed=False))
            arrow.setOpacity(self._markup_style.opacity)
            arrow.setTransform(self._view.page_transform(page_index))
            arrow.setZValue(11)
            self._view.scene().addItem(arrow)
            self._draw_arrow_item = arrow
        return True

    def update_draw(self, scene_pt: QPointF, modifiers: Qt.KeyboardModifier | None = None) -> None:
        """Extend the gesture: the pen appends a point, the others track the end point —
        Shift-constrained (square / circle / 45° line) when held. ``modifiers`` defaults to the
        live keyboard state; tests pass them explicitly."""
        if self._draw_item is None:
            return
        if modifiers is None:
            modifiers = QGuiApplication.keyboardModifiers()
        local = self._view.local_point_on_page(self._draw_page, scene_pt)
        left, top, right, bottom = self._view.page_box(self._draw_page)
        x = min(max(left, local.x()), right)  # clamp: a mark never leaves its page
        y = min(max(top, local.y()), bottom)
        if self._draw_tool is ArmedTool.PEN:
            last = self._draw_points[-1]
            if math.hypot(x - last[0], y - last[1]) >= 0.7:  # thin the samples a touch
                self._draw_points.append((x, y))
        else:
            end = (x, y)
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                end = self._constrained_end(x, y)
            self._draw_end = end
        self._draw_item.setPath(self._gesture_path())
        if self._draw_arrow_item is not None:
            self._draw_arrow_item.setPath(self._gesture_arrowheads_path())

    def _constrained_end(self, x: float, y: float) -> Point:
        """The Shift constraint: lines/arrows snap to 45° steps; rect/ellipse drags square up."""
        if self._draw_anchor is None:  # no gesture in progress: nothing to constrain against
            return (x, y)
        ax, ay = self._draw_anchor
        dx, dy = x - ax, y - ay
        if self._draw_tool is ArmedTool.LINE:
            length = math.hypot(dx, dy)
            if length < 1e-6:
                return (x, y)
            step = math.radians(45)
            angle = round(math.atan2(dy, dx) / step) * step
            return (ax + length * math.cos(angle), ay + length * math.sin(angle))
        side = max(abs(dx), abs(dy))
        return (ax + math.copysign(side, dx or 1.0), ay + math.copysign(side, dy or 1.0))

    def _gesture_path(self) -> QPainterPath:
        """The live preview path in page points — the same geometry the commit will bake."""
        tool = self._draw_tool
        anchor, end = self._draw_anchor, self._draw_end
        path = QPainterPath()
        if tool is ArmedTool.PEN:
            path.moveTo(*self._draw_points[0])
            for point in self._draw_points[1:]:
                path.lineTo(*point)
        elif anchor is None or end is None:
            pass                            # no gesture in progress: an empty path
        elif tool is ArmedTool.LINE:
            # Just the shaft — the arrowheads ride the separate always-solid item (M74 WYSIWYG),
            # so a dashed line's shaft dashes but its ending stays solid, exactly as it bakes.
            path = _line_shaft_path(anchor, end)
        else:
            x0, y0 = anchor
            x1, y1 = end
            rect = QRectF(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            if tool is ArmedTool.ELLIPSE:
                path.addEllipse(rect)
            else:
                path.addRect(rect)          # RECT and the STAMP placement box
        return path

    def _gesture_arrowheads_path(self) -> QPainterPath:
        """The live line's arrowheads (M74) — drawn on the separate always-solid item, so they
        never dash with the shaft. The ends come from the sticky style, like colour and width."""
        start_head, end_head = self._markup_style.line_ends
        if self._draw_anchor is None or self._draw_end is None:  # no gesture in progress
            return QPainterPath()
        return _arrowheads_path(self._draw_anchor, self._draw_end, start_head, end_head,
                                self._markup_style.width)

    def _click_placed(self, tool: ArmedTool) -> bool:
        """Whether ``tool``'s armed mark is placed by a click rather than sized by a drag — true for
        a text stamp carrying its own point size (M69.7), false for a signature or a form field,
        which still get their size from the box you drag."""
        from klarpdf.model.content_marks import Stamp

        pending = self.pending_content_mark
        return (tool.places_content and isinstance(pending, Stamp) and bool(pending.fontsize))

    def _placed_mark(
        self, page_index: int, pending: ContentMark | NewField, anchor: tuple[float, float], end: tuple[float, float],
    ) -> ContentMark | NewField | None:
        """``pending`` positioned by the placement gesture, or ``None`` to drop the gesture.

        Two gestures, chosen by the mark itself rather than by a mode the user has to pick:

        * **Auto-fit** (a stamp at ``fontsize=0``, an image, a form field) — drag the box, the
          artwork fills it. A drag too small in both axes is a stray click and is dropped.
        * **Pinned size** (a stamp with an explicit point size) — the box comes from the text via
          :func:`~model.content_marks.placement_size`, so it *hugs the letters* and a plain click
          drops a correctly-sized stamp. Dragging still works and simply says where the centre goes:
          with the size already decided, a dragged rectangle can only disagree with it, and the size
          the user typed is the one they meant.

        A pinned mark is **fitted to the page first** and then clamped into it, so a size too large
        for the paper comes back as the largest that fits rather than as a box hanging off the edge
        that cannot be centred. The fitted size is written back onto the descriptor, so the object
        the user then selects and resizes is honestly labelled with the size it is actually drawn at.
        """
        from dataclasses import replace

        from klarpdf.model.content_marks import Stamp, placement_size, size_for_page

        pending = replace(pending, turn=self._view.page_turn(page_index))  # upright on the page as it shows (M238)
        if isinstance(pending, Stamp) and pending.fontsize:
            left, top, right, bottom = self._view.page_box(page_index)
            pending = replace(pending, fontsize=size_for_page(pending, right - left, bottom - top))
            width, height = placement_size(pending)
            # Centred on where the press landed, **not** on the middle of any drag. The gesture is a
            # click (M69.7): the size is already decided, so a drag has nothing left to say, and
            # honouring its midpoint would slide the stamp away from the spot the user pointed at.
            x0 = min(max(left, anchor[0] - width / 2.0), max(left, right - width))
            y0 = min(max(top, anchor[1] - height / 2.0), max(top, bottom - height))
            return replace(pending, rect=(x0, y0, x0 + width, y0 + height))
        if abs(end[0] - anchor[0]) < _MIN_DRAW and abs(end[1] - anchor[1]) < _MIN_DRAW:
            return None
        return replace(pending, rect=(min(anchor[0], end[0]), min(anchor[1], end[1]),
                                      max(anchor[0], end[0]), max(anchor[1], end[1])))

    def finish_draw(self) -> bool:
        """Commit the gesture as its descriptor (undoable). A drag smaller than ``_MIN_DRAW`` in
        both axes is dropped as a stray click — unless the mark carries its own size, in which case
        the click *is* the gesture (see :meth:`_placed_mark`). Gives ``False`` when it drew nothing."""
        if self._draw_item is None:
            return False
        item, self._draw_item = self._draw_item, None
        self._view.scene().removeItem(item)
        arrow, self._draw_arrow_item = self._draw_arrow_item, None
        if arrow is not None and arrow.scene() is self._view.scene():
            self._view.scene().removeItem(arrow)
        tool, page_index = self._draw_tool, self._draw_page
        anchor, end, points = self._draw_anchor, self._draw_end, self._draw_points
        self._draw_tool = self._draw_anchor = self._draw_end = None
        self._draw_points = []
        if tool is None or anchor is None or end is None:  # set together with the item, in begin_draw
            return False
        # Stamp the sticky colour · width (+ shape fill) onto the committed mark (M59.5).
        style = self._markup_style
        if tool is ArmedTool.PEN:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            if len(points) < 2 or (max(xs) - min(xs) < _MIN_DRAW and max(ys) - min(ys) < _MIN_DRAW):
                return False
            self._on_add(page_index, InkStroke((tuple(points),), color=style.color,
                                               width=style.width, opacity=style.opacity,
                                               dashed=style.dashed))
            return True
        dx, dy = abs(end[0] - anchor[0]), abs(end[1] - anchor[1])
        if tool.places_content or tool.places_field:
            pending = (self.pending_content_mark if tool.places_content
                       else self.pending_field)
            if pending is None:
                return False
            placed = self._placed_mark(page_index, pending, anchor, end)
            if placed is None:
                return False
            self._on_add(page_index, placed)
            if tool.places_content:
                self.pending_content_mark = None
            else:
                self.pending_field = None
            # Select what was just placed, so its handles are up and it can be moved or resized
            # straight away (M69.15). Paste has done this since M59.7 for exactly this reason;
            # placement never did — so a freshly drawn form field landed with nothing selected, and
            # the next click on it went to the *form* overlay to be filled, which to the user who
            # had just drawn it looked like the field could not be selected at all. **After**
            # `_on_add`, not before: the add reloads the view, which clears any selection.
            self.select_objects(page_index, [placed])
            return True
        if dx < _MIN_DRAW and dy < _MIN_DRAW:
            return False
        if tool is ArmedTool.LINE:
            # Ends are style (M74): the sticky picker choice stamps onto the committed line the
            # same way colour and width do — including both-ended, which no tool could draw before.
            self._on_add(page_index, Line(anchor, end, color=style.color, width=style.width,
                                          arrow_start=style.line_ends[0],
                                          arrow_end=style.line_ends[1],
                                          opacity=style.opacity, dashed=style.dashed))
        else:
            rect = (min(anchor[0], end[0]), min(anchor[1], end[1]),
                    max(anchor[0], end[0]), max(anchor[1], end[1]))
            kind = "rect" if tool is ArmedTool.RECT else "ellipse"
            self._on_add(page_index, Shape(kind, rect, color=style.shape_border(),
                                           width=style.width, fill_color=style.fill_color,
                                           opacity=style.opacity, dashed=style.dashed))
        return True

    def cancel_draw(self) -> None:
        """Drop an in-progress gesture without committing (Esc / disarm mid-drag)."""
        if self._draw_item is None:
            return
        item, self._draw_item = self._draw_item, None
        if item.scene() is self._view.scene():
            self._view.scene().removeItem(item)
        arrow, self._draw_arrow_item = self._draw_arrow_item, None
        if arrow is not None and arrow.scene() is self._view.scene():
            self._view.scene().removeItem(arrow)
        self._draw_tool = self._draw_anchor = self._draw_end = None
        self._draw_points = []
