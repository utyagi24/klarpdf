"""Thumbnail sidebar bound to the VirtualDocument's ``ordered[]`` (PLAN.md, Viewer).

In M2 (View mode) it is a jump-to-page strip that also highlights the page currently in view.
In M4 the same panel grows Organize-mode behaviours (drag-reorder, cross-window drag, delete);
keeping it bound to ``ordered[]`` now means both modes read one model.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable

import pymupdf as fitz
from PySide6.QtCore import (
    QByteArray,
    QItemSelectionModel,
    QMimeData,
    QModelIndex,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QIcon,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    QTransform,
    QWheelEvent,
)
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QWidget

from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.redact_page import Area, moved
from klarpdf.model.redacted_copy import areas_on
from klarpdf.model.tuples import Box
from klarpdf.model.virtual_document import IMAGE_EXTENSIONS, VirtualDocument
from viewer.page_shapes import polygon
from viewer.reveal import is_settled

_DRAG_W = 96    # width of the page image carried under the cursor while dragging
_ACCENT = QColor(0, 120, 215)  # drop-marker + count-badge colour
# Thumbnails scale with the sidebar width (Preview-style): the displayed icon width tracks the bar
# between these bounds, and the bar itself is bounded (min/max width) so widening grows the thumbnail
# up to a cap instead of adding dead space. Pages render once at the MAX width and Qt scales the
# pixmap down, so resizing stays sharp and cheap (no re-render).
_THUMB_MIN_W = 110
_THUMB_MAX_W = 240
# The list shows a thumbnail at most 1.4 times as high as the widest one, on a screen of up to 3 pixels to the point.
# So more pixels than this never show. A page 200 inches high and 2 points wide would have 1.7 million (M232).
_THUMB_MAX_H = round(1.4 * _THUMB_MAX_W * 3)
_SIDEBAR_W = 210      # default sidebar width (a comfortable mid-size thumbnail)
_SIDEBAR_CHROME = 36  # scrollbar + frame + the 2*spacing margin, added around the thumbnail width
# Custom drag payload so a drop knows the source document + rows even across windows; the plain
# QListWidget item-move MIME can't cross processes/windows and InternalMove can't leave the view.
_PAGES_MIME = "application/x-klarpdf-pages"

#: What decides which page a row shows and how it is framed: ``(source_id, source_page_index,
#: rotation_override, crop_override, uncropped)`` (:meth:`ThumbnailPanel._page_layout_key`).
_RowKey = tuple[str, int, int | None, Box | None, bool]
# One mouse-wheel detent, in eighths of a degree — Qt's fixed unit for `angleDelta`, not a tuning
# knob. Deliberately a local copy of `viewer.pdf_view._WHEEL_NOTCH` rather than an import: it keeps
# `organize/` from depending on `viewer/` for a platform invariant that cannot drift.
_WHEEL_NOTCH = 120
# Wheel detents to cross one thumbnail (M92.6) — the tuning knob for the sidebar's scroll speed.
# 3 makes a detent a third of a page: continuous like Edge's sidebar (it lands on the two
# intermediate fractions, not only on thumbnail boundaries) while keeping the page the legible unit.
# See `ThumbnailPanel.wheelEvent` for why the step is a fraction of the pitch and not a pixel count.
_NOTCH_PER_THUMB = 3


def _thumb_zoom(wide: float, high: float) -> float:
    """How much smaller a thumbnail is than its page, whose size on the screen this is."""
    return min(_THUMB_MAX_W / max(1.0, wide), _THUMB_MAX_H / max(1.0, high))


def _paint_marks(image: QImage, areas: Iterable[Area], to_image: fitz.Matrix) -> None:
    """Paint what the marks for redaction cover on ``image``, a picture of their page."""
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    for area in areas:
        painter.setBrush(QColor.fromRgbF(*area.fill))
        painter.drawPolygon(polygon(moved(area.outline, to_image), lambda corner: QPointF(*corner)))
    painter.end()


class ThumbnailPanel(QListWidget):
    """Page thumbnails bound to ordered[]: click jumps (View), drag reorders + multi-select
    delete (Organize). Both modes read the one model."""

    pageActivated = Signal(int)
    pagesDropped = Signal(object, object, int)  # (source_key | None, rows, before-index)
    filesDropped = Signal(object, int)          # (list[pdf/image paths], before-index) — from Explorer
    deleteRequested = Signal(object)            # (sorted rows)

    def __init__(self, vdoc: VirtualDocument, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._vdoc = vdoc
        self._syncing = False  # guard against current→highlight→jump feedback loops

        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(_THUMB_MAX_W, round(_THUMB_MAX_W * 1.4)))  # adjusted to the bar on show
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setSpacing(8)
        self.setUniformItemSizes(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Single column; the thumbnails scale with the bar (see _apply_thumb_size), and the bar's
        # width is bounded so widening grows the thumbnail up to a cap rather than leaving dead space.
        self.setMinimumWidth(_THUMB_MIN_W + _SIDEBAR_CHROME)
        self.setMaximumWidth(_THUMB_MAX_W + _SIDEBAR_CHROME)

        # Organize: multi-select + drag-and-drop. DragDrop (not InternalMove) so pages can be
        # dragged across windows too; we carry a custom MIME payload and drive the model via a
        # command + repopulate, so Qt never moves/removes items itself (see startDrag/dropEvent).
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        # Item-view drag events are delivered to the VIEWPORT, not the view widget. setAcceptDrops
        # above (and setDragDropMode) only flag the view, so the viewport silently rejects drops
        # and the cursor stays "blocked" — enable drops on the viewport explicitly.
        self.viewport().setAcceptDrops(True)
        # We paint our own insertion marker (see paintEvent) — clearer than the default hairline,
        # and the built-in one is unreliable for our custom-MIME drag anyway.
        self.setDropIndicatorShown(False)
        self._drop_row: int | None = None  # slot the marker is drawn before, while a drag is over
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # Identity of this panel's document (set by MainWindow); lets a drop distinguish an
        # internal reorder from a cross-window copy. None until assigned.
        self.source_key: str | None = None

        # Lazy thumbnails: items get a cheap placeholder up front and their real page is rasterised
        # only when scrolled into view, so opening a many-page document doesn't render every page.
        self._rendered: set[int] = set()            # rows whose real thumbnail has been rendered
        self._baked: fitz.Document | None = None    # edits-applied render doc, kept open for lazy use
        self._layout_key: list[_RowKey] = []        # which page sits in which row (see _carryable_icons)
        self.verticalScrollBar().valueChanged.connect(self._render_visible_thumbs)

        self.currentRowChanged.connect(self._on_row_changed)
        # A click jumps even when it lands on the row that is already current (M91.4) — see
        # _on_clicked. `clicked` rather than a mouse handler: Qt emits it only for a real left
        # click on one index, so a drag-reorder never counts as one.
        self._row_at_press = -1
        self.clicked.connect(self._on_clicked)
        # Repaint the whole viewport on any selection change so every selection marker (drawn in
        # paintEvent) updates — Qt otherwise only invalidates individual changed item rects.
        self.itemSelectionChanged.connect(self.viewport().update)
        self.populate()

    def selected_rows(self) -> list[int]:
        return sorted(i.row() for i in self.selectedIndexes())

    def _drop_before_index(self, event: QDropEvent) -> int:
        """Translate a drop position into an 'insert before this row' index.

        Thumbnails stack vertically, so the slot is chosen by the drop's *y*: insert before the
        first page whose vertical centre sits below the cursor. A drop in the gap between two
        pages (or above the very first page) then lands exactly there, and a drop below the last
        page appends. The earlier horizontal-midpoint test was unintuitive in a single column —
        it let the cursor's left/right half, not its height, pick the slot.
        """
        y = event.position().toPoint().y()
        for row in range(self.count()):
            if y < self.visualItemRect(self.item(row)).center().y():
                return row
        return self.count()

    def _drag_pixmap(self, rows: list[int]) -> QPixmap:
        """A page image to carry under the cursor: the first grabbed page, with a stacked-page hint
        and an "N" count badge for a multi-page drag, so it's obvious a page is being dragged."""
        self._ensure_rendered(rows[0])  # the dragged thumbnail must be the real page, not a placeholder
        size = QSize(_DRAG_W, int(_DRAG_W * 1.4))
        thumb = self.item(rows[0]).icon().pixmap(size)
        if thumb.isNull():
            thumb = QPixmap(size)
            thumb.fill(QColor("white"))
        n = len(rows)
        offset = 6 if n > 1 else 0  # a single offset page behind hints at a stack
        pad = 2
        canvas = QPixmap(thumb.width() + offset + pad * 2, thumb.height() + offset + pad * 2)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        border = QPen(QColor(110, 110, 110))
        if offset:
            painter.setBrush(QColor(245, 245, 245))
            painter.setPen(border)
            painter.drawRect(QRectF(pad + offset, pad + offset, thumb.width(), thumb.height()))
        painter.drawPixmap(pad, pad, thumb)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(border)
        painter.drawRect(QRectF(pad, pad, thumb.width(), thumb.height()))
        if n > 1:
            d = 18
            bx, by = canvas.width() - d - 1, 1
            badge = QRectF(bx, by, d, d)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_ACCENT)
            painter.drawEllipse(badge)
            painter.setPen(QColor("white"))
            font = QFont()
            font.setBold(True)
            font.setPointSize(9)
            painter.setFont(font)
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(n))
        painter.end()
        return canvas

    def startDrag(self, supported_actions: Qt.DropAction) -> None:
        # Build our own drag carrying (source_key, rows). We never call super().startDrag, so
        # QAbstractItemView never moves/removes items — the model command + repopulate own the
        # result. DragDrop mode + this explicit MIME also let the drop land in another window.
        rows = self.selected_rows()
        if not rows:
            return
        mime = QMimeData()
        payload = json.dumps({"source": self.source_key, "rows": rows}).encode("utf-8")
        mime.setData(_PAGES_MIME, QByteArray(payload))
        drag = QDrag(self)
        drag.setMimeData(mime)
        pixmap = self._drag_pixmap(rows)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(pixmap.width() // 2, 12))  # page hangs just below the cursor
        drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, Qt.DropAction.MoveAction)

    def _dropped_file_paths(self, mime: QMimeData) -> list[str]:
        """Local **PDF or image** files in a drag's URLs (e.g. dragged from Explorer), in URL order,
        else ``[]``. Images (M35) insert as a page just like a dropped PDF (converted at open)."""
        paths = []
        for url in mime.urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                ext = os.path.splitext(path)[1].lower()
                if (ext == ".pdf" or ext in IMAGE_EXTENSIONS) and os.path.isfile(path):
                    paths.append(path)
        return paths

    def _accepts(self, mime: QMimeData) -> bool:
        return mime.hasFormat(_PAGES_MIME) or bool(self._dropped_file_paths(mime))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._accepts(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        # Explicitly accept our payload (internal page drag OR an Explorer .pdf) on every move so
        # the cursor reads "droppable" instead of the blocked icon (the default view logic rejects
        # a non-item-model MIME), and track the slot so paintEvent shows where it will land.
        if self._accepts(event.mimeData()):
            self._set_drop_row(self._drop_before_index(event))
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_drop_row(None)
        super().dragLeaveEvent(event)

    def _set_drop_row(self, row: int | None) -> None:
        if row != self._drop_row:
            self._drop_row = row
            self.viewport().update()  # repaint the insertion marker

    def dropEvent(self, event: QDropEvent) -> None:
        md = event.mimeData()
        before = self._drop_before_index(event)
        self._set_drop_row(None)

        if md.hasFormat(_PAGES_MIME):  # internal page reorder / cross-window page drag
            try:
                payload = json.loads(bytes(md.data(_PAGES_MIME).data()).decode("utf-8"))
                rows = [int(r) for r in payload.get("rows", [])]
            except (ValueError, TypeError, UnicodeDecodeError):
                return
            if rows:
                self.pagesDropped.emit(payload.get("source"), rows, before)
            # The model command + repopulate apply the change; mark the drop a Copy so Qt's own
            # move machinery never removes rows behind our back.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return

        files = self._dropped_file_paths(md)  # PDF(s) / image(s) dragged in from Explorer
        if files:
            self.filesDropped.emit(files, before)
            event.acceptProposedAction()
            return

        super().dropEvent(event)

    # ---- insertion marker -------------------------------------------------------

    def _drop_marker_line(self) -> tuple[int, int, int] | None:
        """``(y, x0, x1)`` for the insertion line at the pending drop slot, or None."""
        if self._drop_row is None or self.count() == 0:
            return None
        gap = self.spacing() // 2
        if self._drop_row >= self.count():
            rect = self.visualItemRect(self.item(self.count() - 1))
            y = rect.bottom() + gap
        else:
            rect = self.visualItemRect(self.item(self._drop_row))
            y = rect.top() - gap
        return y, rect.left(), rect.right()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)  # items first
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_selection_markers(painter)  # clearly mark every selected page
        self._paint_current_marker(painter)  # prominent "you are here" ring (on top of selection)
        self._paint_drop_marker(painter)
        painter.end()

    def _paint_selection_markers(self, painter: QPainter) -> None:
        """A clear accent fill + border around **every** selected page. Qt's default multi-select
        highlight is too faint to tell which pages are in the selection; this makes it obvious. The
        current page is skipped here — its bolder ring (painted on top) keeps it distinct within a
        multi-page selection."""
        current = self.currentRow()
        fill = QColor(_ACCENT)
        fill.setAlpha(60)
        pen = QPen(_ACCENT)
        pen.setWidth(2)
        for index in self.selectedIndexes():
            row = index.row()
            if row == current:
                continue
            rect = self.visualItemRect(self.item(row)).adjusted(1, 1, -1, -1)
            painter.setBrush(fill)
            painter.setPen(pen)
            painter.drawRoundedRect(QRectF(rect), 5, 5)

    def _paint_current_marker(self, painter: QPainter) -> None:
        """A bold accent ring + tinted fill around the current page — the default item-selection
        highlight is too faint to read at a glance in the sidebar."""
        row = self.currentRow()
        if not (0 <= row < self.count()):
            return
        rect = self.visualItemRect(self.item(row)).adjusted(1, 1, -1, -1)
        fill = QColor(_ACCENT)
        fill.setAlpha(38)
        painter.setBrush(fill)
        pen = QPen(_ACCENT)
        pen.setWidth(3)
        painter.setPen(pen)
        painter.drawRoundedRect(QRectF(rect), 5, 5)

    def _paint_drop_marker(self, painter: QPainter) -> None:
        line = self._drop_marker_line()
        if line is None:
            return
        y, x0, x1 = line
        pen = QPen(_ACCENT)
        pen.setWidth(3)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(x0, y, x1, y)
        painter.drawLine(x0, y - 4, x0, y + 4)  # end ticks for visibility
        painter.drawLine(x1, y - 4, x1, y + 4)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            rows = self.selected_rows()
            if rows:
                self.deleteRequested.emit(rows)
                event.accept()
                return
        # `Space` belongs to the **document** (M91.4). Leaving it unaccepted is what lets Qt
        # propagate it up to MainWindow, which pages the view — see MainWindow.keyPressEvent for
        # why the fallback lives there and not on a shortcut. `QAbstractItemView` would otherwise
        # accept it and *select the current row*: invisible on a row a click already selected, and
        # not inert either — that is the selection Delete Pages and Rotate act on.
        #
        # Only `Space`. The other reading keys mean something here: the arrows and PgUp/PgDn move
        # the current thumbnail, Home/End go to the first/last page, and each of those jumps the
        # view through `pageActivated` anyway.
        if event.key() == Qt.Key.Key_Space:
            event.ignore()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Which row was current *before* the press, so :meth:`_on_clicked` can tell a click that
        # moved the current row (already announced by `currentRowChanged`) from one that did not.
        self._row_at_press = self.currentRow()
        super().mousePressEvent(event)

    def _on_clicked(self, index: QModelIndex) -> None:
        """A click on the **already-current** thumbnail still jumps (M91.4).

        `currentRowChanged` fires only when the row *changes*, and the view drags the highlight
        along as the reader scrolls — so by the time a reader scrolls away from page 1 and clicks
        page 1's thumbnail to get back, the row is already 0 and the click did **nothing**. Clicking
        a thumbnail is a "show me this page" gesture; it has to mean that every time. The sibling
        panels already work this way (`OutlinePanel`/`AnnotationsPanel` both jump from `itemClicked`).

        Guarded against the double jump: when the click *did* move the row, `_on_row_changed` has
        emitted already.
        """
        if index.row() >= 0 and index.row() == self._row_at_press:
            self.pageActivated.emit(index.row())

    def _edited_render(self) -> fitz.Document | None:
        """The edits-applied output document (rotation + annotations + form fills baked
        in) when the document has **any** page edit, else ``None`` so clean pages render straight from
        the source — the fast path. Shares the ``render_output`` path that print / save use (M25), so
        a thumbnail shows exactly what a Save would write. The caller owns it and must close it.
        A malformed edit returns ``None`` rather than blanking the sidebar — the source render shows.

        Marks for redaction are not in it. :meth:`_thumbnail` paints them on the picture (M216.3): they lie over
        everything else on the page, and applying them takes more than a second for 400 pages, after every edit.
        """
        # The third term keeps a document on the edits-applied path even after its last model
        # annotation is removed: our marks are still baked into the source bytes, so the fast source
        # render would show a just-deleted highlight / text-box until the next save. render_output
        # strips our baked marks and re-adds only what the model still holds (M31).
        has_edits = (
            bool(self._vdoc.form_values)
            or any(r.annotations or r.crop_override is not None for r in self._vdoc.ordered)
            or self._vdoc.has_baked_klarpdf_annotations()
        )
        if not has_edits:
            return None
        try:
            return PyMuPDFEngine().render_output(self._vdoc.without_redactions())
        except Exception:  # noqa: BLE001 — edits that cannot be applied fall back to the source pages
            return None

    def _thumbnail(self, index: int, baked: fitz.Document | None = None) -> QIcon:
        """Render page ``index`` to a thumbnail icon. ``baked`` is the edits-applied
        :meth:`_edited_render` document to take the (already rotation/edit-baked) page from; ``None``
        renders the raw source page, applying any rotation override via transform (the fast path)."""
        ref = self._vdoc.ordered[index]
        if baked is not None:
            try:
                page = baked[index]  # page i == ordered[i], with rotation + every edit baked in
                zoom = _thumb_zoom(page.rect.width, page.rect.height)
                pm = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format.Format_RGB888).copy()
                _paint_marks(img, areas_on(ref), page.rotation_matrix * fitz.Matrix(zoom, zoom))
                return QIcon(QPixmap.fromImage(img))
            except Exception:  # noqa: BLE001, S110 — fall through to a plain source render
                pass
        page = self._vdoc.page_of(ref)
        # Size by the FINAL displayed width (after any rotation override), not the page's native
        # rotated width: the override is applied as a pixmap rotation below, so a page whose override
        # orientation differs from its baked-in /Rotate — e.g. a page saved rotated then rotated back
        # to portrait — would otherwise be scaled to the wrong width and render narrower than its
        # neighbours. (The baked path above is already correct: render_output bakes /Rotate, so the
        # baked page.rect is the displayed size.)
        final_rot = page.rotation if ref.rotation_override is None else ref.rotation_override
        # CropBox, not MediaBox: it is what get_pixmap renders (equal for the normal page; a
        # pre-cropped source otherwise gets scaled to the wrong width). A crop *override* never
        # reaches this fast path — it counts as an edit, so those pages render from the bake.
        # `page.rect` is the CropBox as displayed, and has the page's own scale in it, as the picture has (M232).
        wide, high = page.rect.width, page.rect.height
        zoom = _thumb_zoom(high, wide) if (final_rot - page.rotation) % 180 else _thumb_zoom(wide, high)
        try:
            pm = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format.Format_RGB888)
            pixmap = QPixmap.fromImage(img.copy())
            if ref.rotation_override is not None:
                extra = (ref.rotation_override - page.rotation) % 360
                if extra:
                    pixmap = pixmap.transformed(QTransform().rotate(extra))
            return QIcon(pixmap)
        except Exception:  # noqa: BLE001 — a page that cannot be drawn gets a blank thumbnail
            return QIcon()

    def _thumb_dims(self, index: int) -> tuple[int, int]:
        """The displayed thumbnail size (w, h) for page ``index`` — from the mediabox + rotation, so
        it matches what :meth:`_thumbnail` renders **without** rasterising. Lets a placeholder reserve
        the right space so the layout doesn't shift when the real thumbnail arrives."""
        ref = self._vdoc.ordered[index]
        page = self._vdoc.page_of(ref)
        final_rot = page.rotation if ref.rotation_override is None else ref.rotation_override
        if ref.crop_override is not None:  # placeholder matches the cropped page's shape (M48)
            x0, y0, x1, y1 = ref.crop_override
            w, h = x1 - x0, y1 - y0
        else:
            w, h = page.cropbox.width, page.cropbox.height
        disp_w, disp_h = (h, w) if final_rot % 180 else (w, h)
        zoom = _thumb_zoom(disp_w, disp_h)
        return max(1, round(zoom * disp_w)), max(1, round(zoom * disp_h))

    def _placeholder_icon(self, index: int) -> QIcon:
        """A cheap blank-page icon at the correct size, shown until the real thumbnail is rendered."""
        w, h = self._thumb_dims(index)
        pm = QPixmap(w, h)
        pm.fill(QColor(0xEC, 0xEC, 0xEC))
        return QIcon(pm)

    def _render_one(self, row: int) -> None:
        self.item(row).setIcon(self._thumbnail(row, self._baked))
        self._rendered.add(row)

    def _ensure_rendered(self, row: int) -> None:
        """Render row ``row``'s real thumbnail now if it's still a placeholder (used by drag)."""
        if 0 <= row < self.count() and row not in self._rendered:
            self._render_one(row)

    def _render_visible_thumbs(self) -> None:
        """Render the real thumbnail for every item currently in (or near) the viewport that is still
        a placeholder. Driven by scroll / resize / show, so only pages the user actually looks at are
        rasterised — opening a 320-page document renders ~a screenful, not all 320."""
        if len(self._rendered) == self.count():
            return
        view_rect = self.viewport().rect()
        if view_rect.isEmpty():
            return  # not laid out yet (e.g. before first show) — render happens on showEvent
        for row in range(self.count()):
            if row not in self._rendered and view_rect.intersects(self.visualItemRect(self.item(row))):
                self._render_one(row)

    def _page_layout_key(self) -> list[_RowKey]:
        """What decides *which* page sits in each row and how it is framed — everything about a
        `PageRef` except its annotations. Two populates with the same key have the same pages in the
        same rows, so a rendered thumbnail still depicts its row's page."""
        return [(ref.source_id, ref.source_page_index, ref.rotation_override, ref.crop_override, ref.uncropped)
                for ref in self._vdoc.ordered]

    def _carryable_icons(self) -> dict[int, QIcon]:
        """Already-rendered icons that :meth:`populate` may reuse as each row's starting image.

        Rendering is lazy — only rows in the viewport are rasterised — but ``populate`` runs on
        **every** edit and used to reset every row to a blank grey placeholder. So a single edit
        blanked the whole sidebar and only the handful of rows on screen came back; anything scrolled
        away stayed an empty rectangle until the user happened to scroll to it. Following the edit
        can itself scroll the list (a watermark applied to all pages ends on the last page), so the
        rows the user was looking at were exactly the ones that went blank.

        Carrying the old icons keeps every row showing its page. A carried icon is *stale in its
        annotations* — the edit is not in it yet — which is why the row is still marked unrendered
        and re-rasterises on sight. A **structural** edit gets no carry: the pages have moved, so
        row N's old image is a different page, and an honest placeholder beats a confident lie.
        """
        key = self._page_layout_key()
        if key != self._layout_key or not self._rendered:
            return {}
        return {row: self.item(row).icon() for row in self._rendered if row < self.count()}

    def _close_baked(self) -> None:
        if self._baked is not None:
            self._baked.close()
            self._baked = None

    def populate(self) -> None:
        """(Re)build the thumbnail list from ``ordered[]``. Items get a placeholder up front and are
        rendered **lazily** when scrolled into view (and reflect the page's current edited state via
        the ``_edited_render`` bake, which is kept open for that lazy rendering). Called after every
        edit (``MainWindow._on_doc_changed``).

        Preserves the current-page marker across the rebuild: ``clear()`` would otherwise reset the
        current row to -1, so an edit (which repopulates) would drop the highlight even though the
        page didn't change. We capture the row first and restore it if it still exists.

        **And preserves the scroll position, which is a second thing entirely** (#288). ``clear()``
        drops the strip to the top, and the ``setCurrentRow`` that restores the marker scrolls the
        *minimum* distance to bring it back — landing it hard against whichever edge it came from.
        That is the same "jammed against the edge" defect :meth:`_reveal_row` was written to fix for
        view-driven scrolling, arriving by a path that did not go through it: Insert Blank Page
        pinned the clicked thumbnail to the bottom and left the new page below the fold. It is not
        specific to inserting — **every** structural edit repopulates, so duplicate, insert-from-file,
        rotate and delete all did it.

        So the offset is restored first and the marker revealed through the shared policy: a row
        still comfortably in view does not move at all (the reader keeps their place), and one that
        is not gets centred rather than shoved against an edge.
        """
        current = self.currentRow()
        offset = self.verticalScrollBar().value()
        carried = self._carryable_icons()
        self._syncing = True
        self.clear()
        self._close_baked()
        self._baked = self._edited_render()  # kept open for lazy rendering; closed on next populate/close
        self._rendered = set()
        for i in range(self._vdoc.page_count):
            item = QListWidgetItem(carried.get(i) or self._placeholder_icon(i), str(i + 1))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.addItem(item)
        self._layout_key = self._page_layout_key()
        # Before the marker, so `setCurrentRow`'s implicit EnsureVisible has the reader's own
        # position to judge against rather than the top of the strip `clear()` left behind.
        self.verticalScrollBar().setValue(offset)
        if 0 <= current < self.count():
            self.setCurrentRow(current)
            self._reveal_row(current)
        self._syncing = False
        self._render_visible_thumbs()  # render whatever is already on screen (nothing if not yet shown)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._apply_thumb_size()
        self._render_visible_thumbs()

    def sizeHint(self) -> QSize:
        # Snug default width on first show (the bare QListWidget hint is much wider). User-resizable
        # within the min/max bounds; the thumbnail scales to fill whatever width is chosen.
        return QSize(_SIDEBAR_W, super().sizeHint().height())

    def _apply_thumb_size(self) -> None:
        """Scale the displayed thumbnail to the current bar width (Preview-style), within the bounds.
        The pixmap is rendered at _THUMB_MAX_W, so this only resizes the icon — no re-render.

        Size off a scrollbar-*invariant* width: ``contentsRect`` is the inner width that includes the
        vertical scrollbar's slot, and we subtract the scrollbar extent whether or not the bar is
        currently shown (``viewport().width()`` excludes it only while visible). This breaks a flicker
        loop — with a narrow bar the icon tracks the width, so were the size to depend on the scrollbar,
        the bar appearing would shrink the icon → content fits → bar hides → icon grows → content
        overflows → bar reappears, oscillating when the window's bottom edge sits right at the last
        thumbnail. (At max width the icon is clamped to _THUMB_MAX_W and never tracked the width, which
        is why widening the bar hid the loop; reserving the slot fixes it at every width.)"""
        sbw = self.verticalScrollBar().sizeHint().width()
        avail = self.contentsRect().width() - sbw - 2 * self.spacing()
        w = max(_THUMB_MIN_W, min(_THUMB_MAX_W, avail))
        if self.iconSize().width() != w:
            self.setIconSize(QSize(w, round(w * 1.4)))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_thumb_size()  # thumbnails grow/shrink with the bar (Preview-style)
        self._render_visible_thumbs()

    # ---- wheel scrolling (M92.6) ------------------------------------------------

    def _row_pitch(self) -> int:
        """Vertical distance from one thumbnail to the next, spacing included.

        Measured **between two laid-out rows** where there are two, so it is the real pitch whatever
        margins the style adds around an item; derived from the icon otherwise. The fallback is only
        ever reached by a document too short to scroll, so it just has to be sane.
        """
        if self.count() > 1:
            pitch = self.visualItemRect(self.item(1)).top() - self.visualItemRect(self.item(0)).top()
            if pitch > 0:
                return pitch
        return self.iconSize().height() + self.spacing()

    def wheelEvent(self, event: QWheelEvent) -> None:
        """One wheel detent rolls the strip a **third of a thumbnail** (M92.6).

        Deliberately not Qt's path, which is ``wheelScrollLines × singleStep``, and which produced
        the defect the owner reported (2026-08-01): *"scrolling on the thumbnails sidebar jumps three
        thumbnails at a time"*. Both factors were wrong for this widget. Qt sets an ``IconMode``
        list's ``singleStep`` to **one whole thumbnail** (measured: 253 px at the default bar width —
        245 px icon + 8 px spacing), and Windows' *lines to scroll at a time* defaults to **3**, so a
        detent asked for three pages at once; Qt then clamps a wheel scroll to ``pageStep``, so what
        the reader actually got was **one whole viewport — 698 px, 2.76 thumbnails — per click**.
        Confirmed from the other end too: setting the Windows slider to 1 changed the app's
        behaviour, which is what identified ``wheelScrollLines`` as one of the two factors.

        Two properties, both owner calls:

        * **Continuous, not stepped.** Edge's sidebar rolls to any offset — *"I can scroll thumbnail
          such that only half or a fraction of it is visible on the top"* — so the step is a fraction
          of a thumbnail rather than a whole one. A page is still the legible unit, hence a third:
          three clicks to the next page, and the two intermediate positions are the fractions.
        * **Independent of the Windows setting**, by owner request. ``wheelScrollLines`` is a
          *lines of text* preference; the sidebar has no text, and inheriting it is what let a
          reasonable "3" mean three whole pages here. The document view still honours it (M92.1),
          where it means what it is for.

        Scaling by the **pitch** rather than a pixel constant keeps a detent at a third of a
        thumbnail at every sidebar width — the thumbnails scale with the bar (:meth:`_apply_thumb_size`),
        so a fixed constant would drift from a third to a half across that range. This is the
        sidebar's analogue of M92.1 scaling the document view's detent by zoom. At the default width
        it lands on **84 px**, within a few pixels of the 87 px the document view moves at Fit Page —
        which is the distance the owner already tuned against Edge, so the two surfaces agree.
        """
        dy = event.angleDelta().y()
        bar = self.verticalScrollBar()
        if dy == 0 or bar.maximum() <= bar.minimum():
            # A horizontal/tilt wheel, or a document too short to scroll — leave it to Qt, which
            # also lets an unusable event propagate to the parent instead of being swallowed here.
            super().wheelEvent(event)
            return
        # Proportional to the raw delta, not quantised to whole detents, so a free-spin or hi-res
        # wheel that reports fractions of a notch moves a matching fraction of the step.
        bar.setValue(bar.value() - round(dy / _WHEEL_NOTCH * self._row_pitch() / _NOTCH_PER_THUMB))
        event.accept()

    def _reveal_row(self, index: int) -> None:
        """Scroll row ``index`` into the strip, centred unless it is already comfortably in it.

        ``scrollToItem``'s default ``EnsureVisible`` hint scrolls the **minimum** distance, so the
        marked thumbnail ended up jammed against the top or the bottom of the sidebar depending on
        which way the reader was going — the same defect the page view had, reported right after it
        (owner, 2026-08-13). ``PositionAtCenter`` alone would over-correct the other way: it scrolls
        *every* time, so simply reading down a page would keep tugging the strip even while the
        current thumbnail was plainly in sight.

        So the shared policy applies here too — leave it alone when it is already well inside the
        strip, centre it otherwise. See :mod:`viewer.reveal`.
        """
        item = self.item(index)
        if item is None:
            return
        rect = self.visualItemRect(item)
        port = self.viewport().rect()
        if is_settled(rect.top(), rect.bottom(), port.top(), port.bottom()):
            return
        self.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)

    def set_current(self, index: int) -> None:
        """Highlight ``index`` without triggering a jump back to the view.

        The selection flag is the whole point (M85). Under ``ExtendedSelection`` the plain
        ``setCurrentRow()`` applies ``SelectCurrent``, which **adds** the new current row to the
        selection — so one click on Slide 1 left two thumbnails marked (the clicked row keeping its
        2 px selection border, the view-driven current row taking the 3 px ring), and every scroll
        quietly grew the selection. A *single*-row selection is just the last click, so move it
        along with the current row; a **multi**-row selection is deliberate staging for a page
        operation (Ctrl-click 3–7, scroll, delete) and must survive scrolling untouched — as must
        an empty one, which is not a selection to carry.
        """
        if 0 <= index < self.count() and index != self.currentRow():
            self._syncing = True
            lone = len(self.selectedIndexes()) == 1
            self.setCurrentRow(index, QItemSelectionModel.SelectionFlag.ClearAndSelect if lone
                               else QItemSelectionModel.SelectionFlag.NoUpdate)
            self._reveal_row(index)
            self._syncing = False

    def mark_open_page(self, index: int) -> None:
        """Mark the page a document **opens** on.

        Without this the sidebar opened with nothing marked at all: the current row starts at -1,
        and opening restores a page the view was already sitting on, so ``currentPageChanged``
        never fires and :meth:`set_current` is never called — the reader had to scroll or click
        before the panel would say where they were. (It looked like it worked on a 16:9 deck only
        because the M85 tracking bug mis-fired the signal on open and marked the *wrong* page.)

        Selects as well as makes current, unlike :meth:`set_current`. That method's careful
        ``NoUpdate`` branch exists to protect a **reader's** staged multi-row selection from being
        disturbed by scrolling; at open there is no such selection to protect — the panel has just
        been populated — and the marker should look exactly like the one a click leaves, which is
        what "the page is not selected" described.
        """
        if 0 <= index < self.count():
            self._syncing = True
            self.setCurrentRow(index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            self._reveal_row(index)
            self._syncing = False

    def _on_row_changed(self, row: int) -> None:
        if not self._syncing and row >= 0:
            self.pageActivated.emit(row)
