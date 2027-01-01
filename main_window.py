"""MainWindow — one window per document (PLAN.md, Critical files).

Owns the :class:`~model.virtual_document.VirtualDocument`, the :class:`PdfView`, the thumbnail
panel, and (M4) the ``QUndoStack`` that drives every page edit. All edits go through
:mod:`edit_commands` so undo/redo and the unsaved mark come for free; a structural change
refreshes the view + thumbnails and clears stale selection/search overlays. Save materialises the
edit list losslessly (:class:`~model.edit_engine.PyMuPDFEngine`) with an atomic temp+replace;
closing a document with unsaved changes prompts Save / Discard / Cancel.

Cross-window move/copy is two independent commands on two stacks (delete in the source, insert in
the target) — a documented limitation: undoing the paste in the target does not restore the page
in the source.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, TypedDict, TypeVar, cast

import pymupdf as fitz
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QCursor,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
    QUndoStack,
    QWindowStateChangeEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from edit_commands import (
    AddAnnotationCommand,
    AddMarksCommand,
    CropPagesCommand,
    DeleteCommand,
    InsertCommand,
    MovePagesCommand,
    NudgeCommand,
    RemoveAnnotationCommand,
    RemoveMarksCommand,
    ReplaceAnnotationCommand,
    ResetCropCommand,
    RotatePagesCommand,
    SetAnnotationsCommand,
    SetEncryptionCommand,
    SetFieldValueCommand,
    SetMetadataCommand,
)
from klarpdf.model.content_marks import ImageStamp, is_content_mark
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.flattened_copy import NotClean
from klarpdf.model.foreign_annots import ForeignDeletion
from klarpdf.model.form_fields import FIELD_KINDS, kind_label
from klarpdf.model.page_edits import (
    Highlight,
    Redaction,
    Strikeout,
    TextBox,
    TextMarkup,
    Underline,
    mark_bounds,
    marks_over,
    merge_markup,
    remove_markup,
    reorder_marks,
    resolve_note_host,
    translate_mark,
    turned_mark,
    with_new_ids,
)
from klarpdf.model.page_letters import union
from klarpdf.model.picture_size import most_dpi
from klarpdf.model.pymupdf_constants import PDF_ANNOT_TEXT
from klarpdf.model.redacted_copy import NotRedacted
from klarpdf.model.sanitized_copy import StillThere
from klarpdf.model.upright import turned_box, turned_point
from klarpdf.model.virtual_document import (
    IMAGE_EXTENSIONS,
    PageRef,
    PasswordProvider,
    PasswordRequired,
    VirtualDocument,
)
from klarpdf.util.atomic import atomic_replace, new_file_beside
from klarpdf.util.paths import normalize_path
from organize.thumbnail_panel import ThumbnailPanel
from store.file_watch import FileWatcher
from store.settings import Settings
from ui import icons
from ui.asking import ask, choose, dialog_of, name_to_open, name_to_save, number, say, start, starts, tell
from ui.password_question import unlocked
from ui.redact_panel import RedactPanel
from ui.sanitize_panel import SanitizePanel
from viewer.annotations import (
    FOREIGN_NOTE_GREY,
    OBJECT_TYPES,
    AnnotationOverlay,
    mark_noun,
)
from viewer.edited_page import marks_not_applied
from viewer.form_fill import FormFiller
from viewer.links import LinkNavigator, openable_uri
from viewer.markup_style import (
    HIGHLIGHT_COLORS,
    TEXT_LINE_COLORS,
    ColorsButton,
    LineStylingButton,
    MarkupStyle,
    OpacityButton,
    SwatchRowAction,
)
from viewer.page_widget import PageWidget
from viewer.pdf_view import PdfView
from viewer.redact_marks import Made
from viewer.redacting import MarksToApply, ToFlatten, busy, marks_in, marks_on_selection
from viewer.search import FindBar, SearchController, SearchResultsPanel
from viewer.text_selection import TextSelection
from viewer.tools import REDACT_TOOLS, ArmedTool, InteractionMode
from viewer.zoom_widget import ZoomWidget

if TYPE_CHECKING:  # imported where they are built, so a document that needs neither never loads them
    from app import PdfApp
    from klarpdf.model.content_marks import ContentMark
    from klarpdf.model.foreign_annots import ForeignAnnot
    from klarpdf.model.page_edits import Mark, PageEdit
    from klarpdf.model.tuples import Box, Color, Point
    from organize.annotations_panel import AnnotationsPanel
    from organize.outline_panel import OutlinePanel
    from ui.mark_dialog import MarkDialog
    from viewer.redact_finds import Place
    from viewer.redacting import Done

#: Whatever an export's writer returns; `_export_pdf` hands it back beside the path.
_Written = TypeVar("_Written")
_M = TypeVar("_M", bound="Mark")


def _why_not_written(why: Exception, path: str) -> str:
    """Why the file ``path`` could not be written, in words for the reader. The error itself names a temporary file,
    which the reader never chose."""
    folder = os.path.dirname(os.path.abspath(path))
    if not isinstance(why, OSError):
        return str(why) or type(why).__name__
    if not os.path.isdir(folder):
        return f"The folder {folder} is no longer there."
    if isinstance(why, PermissionError):
        if why.filename2:   # two names: the new file was complete, and could not take the place of the old one
            return "The file with that name cannot be replaced. It may be open in another program, or be read-only."
        return f"KlarPDF is not allowed to write in the folder {folder}.\n\nSave it in another folder."
    return f"{why.strerror or why}."


class _ChromeState(TypedDict):
    """What a chrome-free reading mode puts back on the way out (M78): which bars were up, the
    window state, and the zoom or fit a slideshow's Fit Page replaced."""

    maximized: bool
    menubar: bool
    toolbar: bool
    markup: bool
    sidebar: bool
    findbar: bool
    redact: bool
    sanitize: bool
    results: bool
    zoom: float
    fit: str | None
    slideshow: bool

# Preference key for the sticky mark style. Style only — never the page range, whose stale value
# would silently re-scope the next mark to a whole document (see ui.mark_dialog).
_MARK_STYLE_PREF = "mark_style"

#: The smallest window we allow, content size in device-independent pixels (M149, #358).
#:
#: The window had **no minimum of its own** — only whatever its layout needed, measured at
#: **70 × 124** with the sidebar closed and 222 × 124 with it open, leaving a 54 × 68 page area at a
#: 3.3% Fit Width. Who stopped the drag was then the window manager's business, and they disagree:
#: Windows keeps a window at least as wide as its own caption buttons, so the edge stays grabbable,
#: while WSLg's compositor does not — the window shrinks to a bar with its resize edge under the
#: title bar, and cannot be dragged back out. This is the portable answer, so it is a size on the
#: window and not OS-specific code (CLAUDE.md §Keep OS-specific code quarantined).
#:
#: **400 × 300 is not a new opinion** — it is the floor ``_open_geometry`` has always clamped the
#: *opening* window to, now single-sourced from here so the two cannot drift. It leaves a 168 × 244
#: page beside an open sidebar (Fit Width 18%), and it is deliberately the narrowest of the sizes
#: considered (560 × 400 is where the reading bar stops overflowing into its ``>>`` chevron, 640 × 480
#: is comfortable): a minimum takes window sizes away from the reader on *both* platforms, and the
#: owner's call was to forbid only the sizes that are unusable rather than the ones that are merely
#: cramped.
MIN_WINDOW_SIZE = (400, 300)

#: How long a window that *arrived* smaller than :data:`MIN_WINDOW_SIZE` is left alone before being
#: pushed back up (M149, #358).
#:
#: Qt's minimum is a constraint on **Qt's own** resizes plus a hint handed to the window system —
#: measured under WSLg, ``QWindow.minimumSize()`` really is 400 x 300 and Qt really does send
#: ``xdg_toplevel.set_min_size``. Windows honours the hint, so the drag simply stops and none of
#: this runs. WSLg's compositor ignores it: the resize arrives as a configure, Qt applies it, and
#: the widget follows its window down to a bar. So the floor has to be enforced where the size
#: lands, not only where it is asked for.
#:
#: **Deferred rather than immediate**, and restarted by each resize, for two reasons. A resize
#: inside a resize handler is the trap CLAUDE.md §Gotchas names for scene rebuilds — do not act
#: inside the callback — and, more concretely, a compositor that insisted on its own size would
#: turn an immediate snap-back into a spin. With a debounce the worst case is a slow visible
#: oscillation instead of a hang, and the common case is that a drag runs freely and the window
#: settles back the moment the pointer stops. 120 ms is short enough to read as a wall.
_MIN_SIZE_SNAP_MS = 120

# Press/hover feedback + spacing between functional groups, shared by both toolbars (M71).
# Translucent grey reads on both light and dark themes, so this needs no per-theme rebuild. The
# separator gains margin so grouped buttons sit close while groups are clearly divided.
# The dropdown arrow on a menu-carrying button (M59.13). Qt places it differently per popup
# mode: **MenuButtonPopup** (the Markup ▾ / Draw ▾ split buttons) draws a *raised sub-panel*
# on the right with the arrow centred in it, which crowds the icon; **InstantPopup** (the
# pen-&-shapes style swatch) tucks a small indicator into the **bottom-right corner**, over
# the swatch. Same toolbar, two different arrow positions — and both cramped. These rules
# give every menu button the same treatment: reserve room on the right (so the arrow never
# touches the icon), drop the sub-panel frame, and pin the arrow to the **vertical centre**
# whichever mode drew it. popupMode 1 = MenuButtonPopup, 2 = InstantPopup.
_TOOLBAR_STYLE = (
    "QToolBar { spacing: 1px; padding: 2px; }"
    "QToolButton { border: 1px solid transparent; border-radius: 4px; padding: 3px; }"
    "QToolButton:hover { background-color: rgba(128, 128, 128, 46); }"
    "QToolButton:pressed { background-color: rgba(128, 128, 128, 100); }"
    "QToolButton:checked { background-color: rgba(128, 128, 128, 72); }"
    'QToolButton[popupMode="1"], QToolButton[popupMode="2"] { padding-right: 16px; }'
    "QToolButton::menu-button { border: none; background: transparent; width: 14px; }"
    "QToolButton::menu-arrow, QToolButton::menu-indicator {"
    " subcontrol-origin: padding; subcontrol-position: center right; right: 4px; }"
    "QToolBar::separator { width: 1px; margin: 5px 8px;"
    " background-color: rgba(128, 128, 128, 90); }"
)


class MainWindow(QMainWindow):
    def __init__(self, app: PdfApp, path: str, settings: Settings,
                 password_provider: PasswordProvider | None = None) -> None:
        super().__init__()
        # The window's own floor (#358), set before any child exists that could resize it. Two
        # halves, because one of the two window systems we run on ignores the first: the constraint
        # Qt holds and hands on, and a snap-back for a size that gets through anyway.
        self.setMinimumSize(*MIN_WINDOW_SIZE)
        self._min_size_timer = QTimer(self)   # parented: cancelled when the window is destroyed
        self._min_size_timer.setSingleShot(True)
        self._min_size_timer.timeout.connect(self._snap_to_minimum_size)
        self._app = app
        self._settings = settings
        self.path = path
        self._initialized = False
        self._edited_page: int | None = None  # the page the in-flight edit lands on (M59.9)
        # Text-markup colours (M59.9), curated + separate from the pen/shapes stroke picker:
        # highlight keeps its own (a translucent wash); underline and strikeout each keep their own
        # opaque proofing-line colour (independent since M78.5 — they shared one through M76). Sticky
        # for the session, like the other last-used styles.
        self._highlight_color = HIGHLIGHT_COLORS[0][1]
        self._underline_color = TEXT_LINE_COLORS[0][1]
        self._strike_color = TEXT_LINE_COLORS[0][1]

        # from_path raises PasswordRequired for a file that needs a password and gets none. Then there is
        # no window, and PdfApp.open_document asks for the password and tries again (M240.4).
        self.vdoc = VirtualDocument.from_path(path, password_provider)
        self.view = PdfView(self.vdoc)
        self.undo_stack = QUndoStack(self)

        # An armed Highlight previews the sticky colour, not a fixed yellow (M76.2) — seed it so
        # the very first drag, before any colour menu is touched, is already the right colour.
        self.view.highlight_preview_color = self._highlight_color
        # Text selection + search overlays live on the view (M3); form-fill overlay (M14).
        self._text_selection = self.view.selection = TextSelection(self.view)
        self._search = self.view.search = SearchController(self.view)
        self._form_filler = self.view.form = FormFiller(self.view, self._set_field_value)
        # Click a link: an internal one jumps (M33), a web one opens (M149).
        self._link_nav = self.view.links = LinkNavigator(self.view)
        self.view.externalLinkClicked.connect(self._open_external_link)
        self._overlay = self.view.annotations = AnnotationOverlay(
            self.view, self._add_annotation, self._remove_annotation, self._replace_annotation,
            self._on_object_selected, self._replace_annotations_batch, self._remove_annotations_batch,
            self._nudge_annotations,
        )
        # PdfView built its scene in __init__ (before this overlay existed), and the first show's
        # fit/restore can early-return without a rebuild — so paint any annotations the document was
        # opened with (round-tripped from a prior save, M31) now that the overlay is wired.
        self._overlay.repaint()
        self.view.armedChanged.connect(self._on_armed_changed)
        self.view.applyTextTool.connect(self._apply_text_tool)
        self.view.cropDragged.connect(self._on_crop_dragged)
        self.view.foreignMoved.connect(self._move_foreign_annotation)
        self.view.foreignAdopt.connect(self._adopt_foreign_annotation)
        self.view.noteGlyphClicked.connect(self._note_mark)   # click the badge → edit its note (M90.2)
        self._search.on_current = self._show_found_note
        self.find_bar = FindBar(self.view)  # hidden until Ctrl+F
        # Doc-wide search hit list (M47): a band under the find bar, hidden until List All.
        self.search_results = SearchResultsPanel(self.view)
        self.find_bar.set_results_panel(self.search_results)

        # Central column: find bar (+ results list) above the view. (A QToolBar host collapses to
        # zero height while the bar is hidden and won't re-expand on show(), so use a real layout.)
        central = QWidget()
        col = QVBoxLayout(central)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.find_bar)
        col.addWidget(self.search_results)
        col.addWidget(self.view, 1)
        self.setCentralWidget(central)

        self.thumbs = ThumbnailPanel(self.vdoc)
        self.thumbs.source_key = normalize_path(path)  # identity for cross-window drag/drop
        self.outline: OutlinePanel | None = None  # exists only while the document has an outline (M45)
        # AnnotationsPanel (M77) — exists only while the document has marks (same owner rule).
        self.annotations_panel: AnnotationsPanel | None = None
        # Per-source-page "does it carry foreign annotations at all?" — scanned once, because the
        # in-memory sources are immutable in-session (foreign edits are descriptors on the refs).
        # Keyed by (source_id, source_page_index); cleared on _reset_to_file (fresh bytes).
        self._foreign_presence: dict[tuple[str, int], bool] = {}
        # Chrome remembered while a chrome-free reading mode is up (M78); None = ordinary window.
        self._chrome_state: _ChromeState | None = None
        self._applied: Done | None = None   # what the last save did, if it applied marks for redaction
        self._elsewhere = False   # the last save wrote nothing, because the reader wants another name for the file
        self._may_go = False   # KlarPDF has asked what it had to ask, so the window can close
        self.pages_dock = QDockWidget("Sidebar", self)
        # Closable (hide/show via View ▸ Sidebar) but NOT floatable or movable — it must stay
        # docked, never tear off into a separate window the user can lose (the inherited M2 bug).
        self.pages_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.pages_dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        # **No title bar** (M79.1, owner): an empty widget replaces it. A strip reading "Sidebar"
        # over a panel that is plainly the sidebar is a label for the obvious, and its ✕ was a
        # third way to do what the toolbar button and View ▸ Sidebar already do — one that leaves
        # no lit button behind to say how to get it back. The title survives for screen readers.
        _no_title_bar = QWidget(self.pages_dock)
        _no_title_bar.setFixedHeight(0)   # an empty widget still claims a strip; this one cannot
        self.pages_dock.setTitleBarWidget(_no_title_bar)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.pages_dock)
        self.redact_panel = RedactPanel(self.view, self)
        self.redact_panel.marksWanted.connect(self._add_marks)
        self.redact_panel.marksRefused.connect(self._remove_marks)
        self.redact_panel.saveWanted.connect(lambda: start(self._apply_and_save_as()))
        self.redact_panel.sanitizeWanted.connect(self._export_sanitized_pdf)
        self.view.to_redact = self.redact_panel.finds
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.redact_panel)
        self.sanitize_panel = SanitizePanel(self.view, self)
        self.sanitize_panel.saveWanted.connect(self._write_sanitized)
        self.sanitize_panel.closed.connect(self._on_sanitize_closed)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.sanitize_panel)
        self._back_to_redact = False   # Sanitize took the place of Find and Redact
        # Which optional tabs the reader has asked for (M79.1) — the sidebar button's ▾ menu writes
        # it; the menu itself is built in _build_actions, which runs after this first mount.
        self._sidebar_tab_actions: dict[str, QAction] = {}
        # Whether *this window* is carrying the Annotations tab (M79.3): set when it mounts, cleared
        # when the reader puts it away. Distinct from the stored ask, which is app-wide — that
        # difference is the whole point, since a preference carried in from another document is not
        # a request for a tab on this one.
        self._annotations_tab_shown = False
        self._mount_sidebar()
        # Hidden by default (a clean, fast, flicker-free open — no thumbnails rendered until the
        # sidebar is shown); the choice is remembered app-wide, so once you open it to organise pages
        # it stays open on the next launch. Toggle via View ▸ Sidebar.
        self.pages_dock.setVisible(bool(self._settings.get_pref("sidebar_visible", False)))

        self.view.currentPageChanged.connect(self.thumbs.set_current)
        self.thumbs.pageActivated.connect(self.view.goto_page)
        self.thumbs.pagesDropped.connect(self._on_pages_dropped)
        self.thumbs.filesDropped.connect(self._on_files_dropped)
        self.thumbs.deleteRequested.connect(self._delete_rows)
        self.thumbs.customContextMenuRequested.connect(self._page_context_menu)

        # Any edit (push/undo/redo) refreshes the surfaces; clean state drives the title's *.
        # Bound methods (not lambdas) so Qt auto-disconnects when the window is destroyed.
        self._undo_index = 0   # the history's position when _on_doc_changed last ran (M203)
        self.undo_stack.indexChanged.connect(self._on_doc_changed)
        self.undo_stack.cleanChanged.connect(self._on_clean_changed)

        # M24: warn when the open file is changed on disk by another program, or by an export. Watches self.path;
        # the prompt / Reload policy lives in the handlers below.
        self._watcher = FileWatcher(self)
        self._watcher.watch(self.path)
        self._watcher.changedOnDisk.connect(self._check_external_change)

        self._build_actions()
        # Right-click menus by hit state (M46) — set after _build_actions: the bare-page menu
        # routes the QActions built there.
        self.view.context_menu_provider = self._view_context_menu
        self.setWindowTitle(f"{os.path.basename(path)} — KlarPDF[*]")
        self.setWindowIcon(icons.app_icon())
        self._place_window()  # final size + position *before* show() → no post-show resize jump

    # ---- sidebar (Pages + optional Outline, M45) --------------------------------

    def _sidebar_tabs_wanted(self) -> set[str]:
        """The optional tabs the reader has switched on, remembered app-wide (M79.1).

        **Pages only by default** (owner): the sidebar is the page organiser first, and a tab bar
        that appears by itself on some documents and not others makes the panel a different shape
        each time you open it. Outline and Annotations are now asked for — from the sidebar
        button's ▾ menu — and the choice sticks across documents and launches, so a reader who
        works with outlines gets them everywhere and one who doesn't never sees a tab bar."""
        return set(self._settings.get_pref("sidebar_tabs", []) or [])

    def _mount_sidebar(self) -> None:
        """(Re)build the dock's contents for the current document: a Pages | Outline | Annotations
        tab switcher carrying exactly the tabs that are **wanted and apply** — Outline when it is
        switched on and the document has an outline (M45), Annotations when it is switched on and
        the document has marks to list (M77) — else the bare Pages panel, no tab and no tab bar
        (owner rule: inapplicable chrome is invisible, not greyed out). Re-run by ``_reset_to_file``
        (Revert / redaction commit / external reload), where the freshly-read file may have gained
        or lost either, and by the ▾ menu itself. ``_on_doc_changed`` re-runs it only to take a
        mounted Annotations tab away once its list is empty, or to bring it back on the undo — never
        to introduce one (M79.3): chrome arrives when the reader asks for it, not while they are
        marking up a page."""
        before = self.outline
        if self.outline is not None:
            self.view.currentPageChanged.disconnect(self.outline.set_current)
            self.outline = None
        self.annotations_panel = None  # dies with the retired container below
        old = self.pages_dock.widget()  # None at construction
        # The open tab, read before the Pages panel moves to the new tabs below: without it, the old ones open another.
        previous = old.tabText(old.currentIndex()) if isinstance(old, QTabWidget) else None
        wanted = self._sidebar_tabs_wanted()
        extra: list[tuple[QWidget, str]] = []  # (widget, tab label) beyond Pages
        if "outline" in wanted and self.vdoc.has_outline():
            from organize.outline_panel import OutlinePanel  # lazy — TOC-less docs never pay it

            self.outline = OutlinePanel(self.vdoc)
            if before is not None:
                self.outline.collapse_as(before)
            self.outline.entryActivated.connect(self.view.goto_destination)
            self.view.currentPageChanged.connect(self.outline.set_current)
            self.outline.set_current(self.view.current_page)
            extra.append((self.outline, "Outline"))
        if "annotations" in wanted and self._doc_has_listed_marks():
            from organize.annotations_panel import AnnotationsPanel  # lazy — clean docs never pay it

            self.annotations_panel = AnnotationsPanel(
                self.vdoc, self._overlay.foreign_annotations)
            self.annotations_panel.markActivated.connect(self._goto_mark)
            self.annotations_panel.noteRequested.connect(self._note_from_sidebar)
            self._annotations_tab_shown = True   # this window is carrying it now
            extra.append((self.annotations_panel, "Annotations"))
        if extra:
            tabs = QTabWidget()
            tabs.setDocumentMode(True)  # flat sidebar-style tab bar, no page frame
            tabs.addTab(self.thumbs, "Pages")  # reparents thumbs out of any retired container
            for widget, label in extra:
                tabs.addTab(widget, label)
            # The dock's resize bounds come from its content widget, and a QTabWidget does not
            # inherit its children's constraints — without this the sidebar becomes freely
            # resizable the moment the switcher mounts (dead space beside the capped thumbnails).
            # Mirror the Pages panel's bounds: one surface, one set of limits, either document kind.
            tabs.setMinimumWidth(self.thumbs.minimumWidth())
            tabs.setMaximumWidth(self.thumbs.maximumWidth())
            # A reload keeps the active tab — matched by label, since the tab *set* can differ
            # (e.g. the Annotations tab just appeared or vanished).
            labels = [tabs.tabText(i) for i in range(tabs.count())]
            if previous in labels:
                tabs.setCurrentIndex(labels.index(previous))
            self.pages_dock.setWidget(tabs)
        else:
            self.pages_dock.setWidget(self.thumbs)
        # QDockWidget.setWidget does not show a widget added while the dock is visible (Qt docs) —
        # relevant on a re-mount; at construction the dock isn't visible yet and this is a no-op.
        self.pages_dock.widget().show()
        if old is not None and old is not self.pages_dock.widget() and old is not self.thumbs:
            old.deleteLater()  # retired tab container (thumbs was already reparented out of it)
        self._sync_sidebar_tab_menu()

    def _toggle_sidebar_tab(self, key: str, on: bool) -> None:
        """Switch an optional sidebar tab on/off (M79.1) — remembered app-wide, then re-mount.

        Switching one on also opens the sidebar: asking for a tab is asking to see it, and the
        alternative is a menu item that appears to do nothing while the panel is hidden. (Same move
        as arming a markup tool while the markup bar is down — see :meth:`_on_armed_changed`.)"""
        wanted = self._sidebar_tabs_wanted()
        if on:
            wanted.add(key)
        else:
            wanted.discard(key)
            if key == "annotations":
                self._annotations_tab_shown = False   # put away by hand: it stays away
        self._settings.set_pref("sidebar_tabs", sorted(wanted))
        self._mount_sidebar()
        if on and not self.pages_dock.isVisible():
            self.pages_dock.setVisible(True)
            self._settings.set_pref("sidebar_visible", True)

    def _sync_sidebar_tab_menu(self) -> None:
        """Offer only the tabs this document could show, and no ▾ at all when it could show none.

        A tick that produces nothing is worse than an absent entry: the reader is left unsure
        whether the tab is off or the document simply has no outline. Called from every mount, so
        it follows a reload, an edit that adds the first mark, and the ▾ menu's own toggles.

        Dropping the menu is not enough to drop the ▾: ``MenuButtonPopup`` draws the split section
        from the *popup mode*, not from whether a menu exists, so a menu-less split button keeps a
        14 px arrow that swallows clicks and does nothing (M79.2). The mode has to go with it.

        Each tick mirrors **what the sidebar is actually showing**, not the stored ask (M79.3). The
        two part company the moment a mark appears mid-session: the entry becomes offerable, the tab
        deliberately does not mount, and a tick drawn from the remembered preference would then sit
        checked over a tab that isn't there — one click away from doing the opposite of what it
        says. The preference still decides what mounts at *open*; the menu reports the present."""
        if not self._sidebar_tab_actions:
            return                       # the first mount runs before _build_actions
        applicable = {"outline": self.vdoc.has_outline(),
                      "annotations": self._doc_has_listed_marks()}
        showing = {"outline": self.outline is not None,
                   "annotations": self.annotations_panel is not None}
        for key, action in self._sidebar_tab_actions.items():
            action.setVisible(applicable[key])   # a mounted tab always applies, so it stays listed
            if action.isChecked() is not showing[key]:
                blocked = action.blockSignals(True)   # reporting the state, not choosing it
                action.setChecked(showing[key])
                action.blockSignals(blocked)
        offer = any(applicable.values())
        if (self._sidebar_button.menu() is not None) is not offer:
            self._flip_sidebar_arrow(offer)

    def _flip_sidebar_arrow(self, offer: bool) -> None:
        """Show or hide the ▾ on the sidebar button — the popup *mode*, not just the menu (M79.2).

        ``MenuButtonPopup`` draws the split section from the mode alone, so dropping the menu left a
        14 px arrow that opened nothing — the mode has to go with it. Getting the *width* to follow
        then takes both lines below, because two caches sit between the mode and the button's
        geometry and neither notices ``setPopupMode`` (a bare property write — no invalidation, no
        re-layout): QStyleSheetStyle holds the rule that sizes ``::menu-button`` (`_TOOLBAR_STYLE`)
        until the widget is re-polished, and QToolButton holds its own sizeHint until a menu is
        attached or detached. A re-polish alone still measures with the stale hint; a menu swap alone
        measures against the stale rule. Both, in this order, and the button re-measures at once —
        otherwise an arrow returning mid-session (the first highlight on a clean document) is drawn
        squeezed over the icon. Called only on a real change, so the menu is never swapped under an
        open popup."""
        button = self._sidebar_button
        button.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup if offer
            else QToolButton.ToolButtonPopupMode.DelayedPopup  # a plain button: no arrow, no split
        )
        button.style().unpolish(button)      # drop the cached ::menu-button rule…
        button.style().polish(button)
        # …then the cached sizeHint measured against it. Qt takes None; PySide6's types leave it out.
        button.setMenu(None)  # type: ignore[arg-type]  # see above
        if offer:
            button.setMenu(self._sidebar_tab_menu)

    def _doc_has_listed_marks(self) -> bool:
        """Whether any page carries a mark the Annotations tab would **list** — a text markup of
        ours or a live foreign one (M77, narrowed by M77.1). The panel owns that definition, so
        the tab cannot exist over a list that would be empty (a document of pen strokes has marks
        but nothing to review). Cheap on the common paths: our marks short-circuit on the first ref
        carrying one; the per-source-page foreign presence scan runs once ever (sources are
        immutable in-session), and the live check (which honours pending deletions) runs only for
        pages that have foreign marks."""
        from klarpdf.model.foreign_annots import read_foreign_annotations
        from organize.annotations_panel import is_listed, is_listed_foreign

        for page_index, ref in enumerate(self.vdoc.ordered):
            if any(is_listed(a) for a in ref.annotations):
                return True
            key = (ref.source_id, ref.source_page_index)
            if key not in self._foreign_presence:
                page = self.vdoc.page_of(ref)
                self._foreign_presence[key] = bool(read_foreign_annotations(page))
            if self._foreign_presence[key] and any(
                    is_listed_foreign(a) for a in self._overlay.foreign_annotations(page_index)):
                return True
        return False

    def _goto_mark(self, page_index: int, mark: object, bounds: Box) -> None:
        """An Annotations-tab row was clicked (M77): jump to the mark and select it — the M47
        click-to-jump pattern. Free-placed marks get the real object selection (handles and all);
        a foreign mark gets its outline; a text-anchored mark or a page-wide watermark just
        scrolls into view (neither has an object selection to give)."""
        from klarpdf.model.foreign_annots import ForeignAnnot

        self.view.ensure_box_visible(page_index, bounds)
        self.view.set_current_page(page_index)
        if self._overlay is None:
            return
        if isinstance(mark, ForeignAnnot):
            self._overlay.outline_foreign(page_index, mark)
        elif (isinstance(mark, (TextBox,) + OBJECT_TYPES)
              and not self._overlay.covers_page(page_index, mark)):
            self._overlay.select_object(page_index, mark)

    # ---- actions / menus --------------------------------------------------------

    def _build_actions(self) -> None:
        # Two toolbars (M71, the Preview-inspired split): the **reading bar** is what the app at
        # rest shows — sidebar, save, zoom, rotate, find — and the **markup bar** below
        # it carries the whole annotate/draw/redact kit, summoned by the reading bar's Markup
        # toggle. Both icon-only (each QAction's text becomes the button tooltip, so the labels
        # stay discoverable on hover and in the menus) and one shared style, so the kit reads as
        # part of the same surface when it is up.
        bar = self._main_toolbar = self.addToolBar("Main")
        self.addToolBarBreak()
        self.markup_bar = QToolBar("Markup")
        self.addToolBar(self.markup_bar)
        for b in (bar, self.markup_bar):
            b.setMovable(False)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            b.setIconSize(QSize(20, 20))
            b.setStyleSheet(_TOOLBAR_STYLE)
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")
        edit_menu = menu.addMenu("&Edit")
        view_menu = menu.addMenu("&View")
        # Tools — the tranche's one budgeted top-level menu (PLAN.md §GUI feature roadmap, UI
        # budget; owner call during the R1 review): interaction *modes* live here — the cursor
        # changes and a gesture follows — while Edit holds one-shot document operations and View
        # holds what never touches the file. R3's Markup/Draw and R4's Stamp land here too.
        tools_menu = menu.addMenu("&Tools")

        def act(
            text: str,
            slot: Callable[..., object],
            shortcut: QKeySequence | QKeySequence.StandardKey | str | None = None,
            icon: str | None = None,
            to_menu: QMenu | None = None,
            extra_shortcuts: Iterable[str] = (),
        ) -> QAction:
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(shortcut if isinstance(shortcut, QKeySequence) else QKeySequence(shortcut))
                # Aliases keep the *first* sequence as the action's advertised accelerator (that is
                # what the menu row shows) and add the rest as equally live bindings.
                if extra_shortcuts:
                    a.setShortcuts(a.shortcuts() + [QKeySequence(s) for s in extra_shortcuts])
            if icon:
                a.setIcon(icons.icon(icon))
                a.setProperty("iconName", icon)  # so _retint_icons can re-tint on theme change
            a.triggered.connect(slot)
            if to_menu is not None:
                to_menu.addAction(a)
            return a

        # File. Open and Print live here only (M71): the toolbar at rest is a reading surface, and
        # both verbs keep their standard shortcuts + menu rows.
        act("Open…", self._open_dialog, QKeySequence.StandardKey.Open, icon="open", to_menu=file_menu)
        # Rebuilt each time it opens (aboutToShow), so it reflects MRU changes from other windows.
        self._recent_menu = file_menu.addMenu("Open &Recent")
        self._recent_menu.aboutToShow.connect(self._populate_recent_menu)
        a_save = act("Save", self.save, QKeySequence.StandardKey.Save, icon="save", to_menu=file_menu)
        act("Save As…", self.save_as, QKeySequence.StandardKey.SaveAs, to_menu=file_menu)
        # Export → a *derived* copy that never touches the working document. Flatten locks the
        # marks into content; Selected Pages (M51) extracts a page subset through the ordinary
        # materialise path (that one stays editable — a Save-like artifact); Image rasterises.
        export_menu = file_menu.addMenu("&Export")
        act("Flattened PDF…", self._export_flattened_pdf, to_menu=export_menu)
        act("Sanitized PDF…", self._export_sanitized_pdf, to_menu=export_menu)
        act("Selected Pages as PDF…", self._export_selected_pages, to_menu=export_menu)
        act("Reduced Size PDF…", self._export_reduced_pdf, to_menu=export_menu)
        act("Image…", self._export_images, to_menu=export_menu)
        # Revert: discard all edits and reload from disk. Enabled only while there are unsaved
        # changes (a clean doc has nothing to revert) — toggled in _on_clean_changed.
        self._a_revert = act("Revert to Saved", self.revert, to_menu=file_menu)
        self._a_revert.setEnabled(False)
        file_menu.addSeparator()
        # Properties (M53): view / edit / remove-all over the document metadata — one dialog,
        # menu + dialog only (one-shot command, stays off the toolbar). Ctrl+D as in Acrobat.
        act("Properties…", self._show_properties, "Ctrl+D", to_menu=file_menu)
        # Password protection (M54): Set / Change / Remove the AES-256 save password. Same
        # placement logic — a document-level dialog beside Properties, never on the toolbar.
        act("Password Protection…", self._password_protection, to_menu=file_menu)
        act("Print…", self._print, QKeySequence.StandardKey.Print, icon="print", to_menu=file_menu)
        file_menu.addSeparator()
        act("Close", self.close, QKeySequence.StandardKey.Close, to_menu=file_menu)

        # Undo/Redo: QUndoStack supplies labelled actions ("Undo Move 2 pages") for free.
        undo = self.undo_stack.createUndoAction(self, "&Undo")
        undo.setShortcut(QKeySequence.StandardKey.Undo)
        undo.setIcon(icons.icon("undo"))
        undo.setProperty("iconName", "undo")
        redo = self.undo_stack.createRedoAction(self, "&Redo")
        redo.setShortcut(QKeySequence.StandardKey.Redo)
        redo.setIcon(icons.icon("redo"))
        redo.setProperty("iconName", "redo")
        for action, step in ((undo, self.undo_stack.undo), (redo, self.undo_stack.redo)):
            action.triggered.disconnect()   # Qt's own step leaves open what is still being typed
            action.triggered.connect(lambda _checked, step=step: self._undo_or_redo(step))
            edit_menu.addAction(action)
        edit_menu.addSeparator()
        # Page ops act on the thumbnail selection. No accelerators here: Ctrl+C is text Copy and
        # Delete is handled inside the panel; since M71 the menus + the sidebar context menu are
        # the paths (the page-op buttons left the toolbar, with no replacement strip — owner call).
        # The lambdas are needed. `triggered` passes a `checked` flag, and these methods would take it
        # as their first argument: Paste Pages would get `before_index=False`, which counts as 0, and
        # paste before page 1 every time (M170).
        act("Cut Pages", lambda: self._cut_pages(),  # noqa: PLW0108 — keeps triggered's flag out
            icon="cut", to_menu=edit_menu)
        act("Copy Pages", lambda: self._copy_pages(),  # noqa: PLW0108 — keeps triggered's flag out
            icon="copy", to_menu=edit_menu)
        act("Paste Pages", lambda: self._paste_pages(),  # noqa: PLW0108 — keeps triggered's flag out
            icon="paste", to_menu=edit_menu)
        act("Delete Pages", lambda: self._delete_rows(self.thumbs.selected_rows()), icon="delete", to_menu=edit_menu)
        # Rotate sits with the other page operations (owner call, R1 review): it is a real,
        # undoable, *saved* edit on the selected/current page — its old View placement read as a
        # view-only spin that wouldn't touch the file. There is no view-only rotation (M169 removed it).
        a_rotl = self._a_rotl = act("Rotate Left", lambda: self._rotate_pages(-90), "Ctrl+L", icon="rotate-left",
                                    to_menu=edit_menu)
        # Rotate Right stays a real, menu-reachable page op (Edit + sidebar right-click), but the
        # reading bar carries only the left button now — see the reading_groups note (M71/Preview).
        self._a_rotr = act("Rotate Right", lambda: self._rotate_pages(90), "Ctrl+R", icon="rotate-right",
                           to_menu=edit_menu)
        act("Insert Pages from File…", self._insert_from_file, icon="insert", to_menu=edit_menu)
        # M51: a fresh empty page / copies of the selection — both plain PageRef inserts on the
        # undo stack, grouped with the other page operations. Menu-only (one-shot commands stay
        # off the toolbar — PLAN.md §GUI feature roadmap, UI budget).
        act("Insert Blank Page", self._insert_blank_page, to_menu=edit_menu)
        act("Duplicate Pages", lambda: self._duplicate_pages(),  # noqa: PLW0108 — as Cut Pages
            to_menu=edit_menu)
        edit_menu.addSeparator()
        # Focus-routed clipboard (M59): one Ctrl+C/X/V dispatcher decides text vs pages vs object
        # by focus + state (see _edit_copy/_edit_cut/_edit_paste). The menu's Copy is the router
        # too, so the shortcut shown beside it is the one that actually fires. Cut/Paste have no
        # menu row of their own (pages keep their explicit entries; object cut/paste live on the
        # context menus) — window-level actions carry their shortcuts.
        self._a_copy_text = act("Copy", self._edit_copy, QKeySequence.StandardKey.Copy, to_menu=edit_menu)
        a_cut_sc = act("Cut", self._edit_cut, QKeySequence.StandardKey.Cut)
        a_paste_sc = act("Paste", self._edit_paste, QKeySequence.StandardKey.Paste)
        self.addAction(a_cut_sc)   # not in a menu — added to the window so the shortcut is live
        self.addAction(a_paste_sc)
        act("Find…", self._show_find, QKeySequence.StandardKey.Find, icon="find", to_menu=edit_menu)
        act("Find Next", self.find_bar.find_next, QKeySequence.StandardKey.FindNext, to_menu=edit_menu)
        act("Find Previous", self.find_bar.find_prev, QKeySequence.StandardKey.FindPrevious, to_menu=edit_menu)
        # The toolbar's Find slot is a *toggle*, not a plain launcher — its two neighbours (the sidebar
        # button and the Markup toggle) both light while their chrome is up, and Find was the one
        # summon-chrome button on the reading bar that stayed dark with its bar open, so a second click
        # looked dead. This is a separate action from the Edit-menu "Find…" on purpose: Ctrl+F while the
        # bar is open must stay refocus-and-select-all (see FindBar.show_bar), never toggle it shut, so
        # the shortcut stays on the launcher and only the toolbar face carries the check. State is
        # mirrored from the bar itself (visibilityChanged), which covers every close path — ✕, Esc, a
        # document change, the fullscreen chrome restore — not just this button's own click.
        a_find_toggle = self._a_find_toggle = act("Find", self._toggle_find, icon="find")
        a_find_toggle.setCheckable(True)
        a_find_toggle.setToolTip("Find (Ctrl+F)")
        self.find_bar.visibilityChanged.connect(self._on_find_visibility)

        # View
        a_zout = act("Zoom Out", self.view.zoom_out, QKeySequence.StandardKey.ZoomOut, icon="zoom-out",
                     to_menu=view_menu)
        # Qt's StandardKey.ZoomIn resolves to `Ctrl++` — and on a US layout `+` *is* Shift+`=`, so
        # that sequence physically demands Ctrl+Shift+=, and plain Ctrl+= matched nothing. Zoom Out
        # needed no alias: `Ctrl+-` is an unshifted key, which is why Zoom Out worked and Zoom In
        # appeared dead (owner-reported). Every browser binds bare Ctrl+= for exactly this reason.
        a_zin = act("Zoom In", self.view.zoom_in, QKeySequence.StandardKey.ZoomIn, icon="zoom-in",
                    to_menu=view_menu, extra_shortcuts=("Ctrl+=",))
        # Live magnification indicator + preset/typed zoom (1.0 == 100%).
        self.zoom_widget = ZoomWidget(self.view)
        # Live reading position + typed jump — `10 of 320` (M91.3). Built here, beside the zoom
        # indicator it is modelled on: both are live readouts of the view, bound the same way.
        self.page_widget = PageWidget(self.view)
        # self._a_* refs: these actions are also routed into the view's context menu (M46) — the
        # same QAction objects, so labels/shortcuts/enabled-state stay single-sourced.
        self._a_actual = act("Actual Size", self.view.actual_size, "Ctrl+0", to_menu=view_menu)  # reset to 100%
        a_fitw = self._a_fitw = act("Fit Width", self.view.fit_width, "Ctrl+1", icon="fit-width", to_menu=view_menu)
        a_fitp = self._a_fitp = act("Fit Page", self.view.fit_page, "Ctrl+2", icon="fit-page", to_menu=view_menu)
        view_menu.addSeparator()
        # Jump to an absolute page (M45). Menu + dialog only — one-shot commands stay off the
        # toolbar (PLAN.md §GUI feature roadmap, UI budget).
        self._a_goto = act("Go to &Page…", self._goto_page_dialog, "Ctrl+G", to_menu=view_menu)
        view_menu.addSeparator()

        # Tools — persistent interaction mode first: Select (default — text/forms/move) vs Grab
        # (hand-pan). Mutually exclusive; the checked toolbar button shows the active tool.
        mode_group = QActionGroup(self)
        mode_group.setExclusive(True)
        a_select = act("Select", lambda: self.view.set_mode(InteractionMode.SELECT), icon="select")
        a_grab = act("Grab", lambda: self.view.set_mode(InteractionMode.GRAB), icon="grab")
        # Objects mode (M59.6): drag a box to select drawn marks, Ctrl+click to add/remove one, drag
        # a member to move the whole group — a colour/width/fill change then restyles the group.
        a_objects = act("Objects", lambda: self.view.set_mode(InteractionMode.OBJECT), icon="objects")
        a_objects.setToolTip("Objects — drag a box to select drawn marks; Ctrl-click adds/removes; "
                             "drag to move the group; the style picker restyles it")
        for a in (a_select, a_grab, a_objects):
            a.setCheckable(True)
            mode_group.addAction(a)
        a_select.setChecked(True)
        self._a_select = a_select
        self._a_objects = a_objects
        # Armed annotate/redact tools: click to arm (button lights), then the gesture. Checkable
        # only to reflect the armed state — NOT in the mode group. The repeat-use markup quartet
        # (Highlight / Underline / Strike Out / Pen) **stays armed across gestures** (M73 —
        # Preview's behaviour: mark passage after passage on one arm; exits are the lit button ·
        # Esc · arming any other tool); everything else fires once then reverts to Select.
        # (The Tools menu is assembled explicitly further down — grouped to mirror the markup
        # toolbar — so these are created without `to_menu`; only their order in `tools_groups` sets
        # where they land.)
        a_textbox = act("Add Text Box", lambda: self._arm_tool(ArmedTool.TEXTBOX), icon="textbox")
        a_textbox.setToolTip("Add Text Box — click a spot, then type (drag to move, double-click to edit)")
        a_highlight = act("Highlight", lambda: self._arm_tool(ArmedTool.HIGHLIGHT), "Ctrl+H", icon="highlight")
        a_highlight.setToolTip("Highlight — drag over text, passage after passage (Esc or click again to stop)")
        # Underline / strikeout (M56): the same drag-over-text gesture and line-bar path as
        # Highlight; the three markup verbs share one toolbar slot (the Markup ▾ split-button).
        a_underline = act("Underline", lambda: self._arm_tool(ArmedTool.UNDERLINE), "Ctrl+U", icon="underline")
        a_underline.setToolTip("Underline — drag over text, passage after passage (Esc or click again to stop)")
        a_strikeout = act("Strike Out", lambda: self._arm_tool(ArmedTool.STRIKEOUT), icon="strikeout")
        a_strikeout.setToolTip("Strike Out — drag over text, passage after passage (Esc or click again to stop)")
        # Note (M90.1): a text-markup verb, so it rides the Markup ▾ dropdown rather than taking a
        # toolbar slot of its own (§Design budgets holds the bar at ~10). One-shot, not sticky like
        # the HUS trio above — writing a note is a deliberate single act, not a sweep you repeat.
        a_note = act("Note", lambda: self._arm_tool(ArmedTool.NOTE), icon="note")
        a_note.setToolTip("Note — drag over text to write a note on the markup there "
                          "(plain text gets a highlight to hold it)")
        # Draw tools (M58): pen path capture + line/rect/ellipse press-drag-release (Shift
        # constrains: square / circle / 45° line). Pen is sticky (M73); the shapes stay one-shot.
        a_pen = act("Pen", lambda: self._arm_tool(ArmedTool.PEN), icon="pen")
        a_pen.setToolTip("Pen — draw freehand, stroke after stroke (Esc or click again to stop)")
        # No Arrow tool since M74: arrowheads are *line style* (Preview's model) — none / start /
        # end / both live on the style picker, so one Line tool draws every variant and a selected
        # line's ends restyle in place like its colour.
        a_line = act("Line", lambda: self._arm_tool(ArmedTool.LINE), icon="line")
        a_line.setToolTip("Line — drag from start to end (Shift snaps to 45°); "
                          "arrowheads come from the style picker")
        a_rect = act("Rectangle", lambda: self._arm_tool(ArmedTool.RECT), icon="rect")
        a_rect.setToolTip("Rectangle — drag a box (Shift for a square)")
        a_ellipse = act("Ellipse", lambda: self._arm_tool(ArmedTool.ELLIPSE), icon="ellipse")
        a_ellipse.setToolTip("Ellipse — drag a box (Shift for a circle)")
        # The concrete redact tools. They are **no longer Tools-menu verbs of their own** (owner call
        # while reviewing the menu regroup): the menu offers the single gesture-detecting Redact below,
        # the same one the markup bar shows. The tools stay, they're just not surfaced as separate
        # entries — the combined Redact resolves to one of them at press, the view's context menu
        # applies REDACT_TEXT to a selection, and both still light the Redact slot while armed
        # (_on_armed_changed / _armed_actions). Ctrl+Shift+R moved off Redact Text onto that Redact.
        a_redact_text = act("Redact Text", lambda: self._arm_tool(ArmedTool.REDACT_TEXT), icon="redact-text")
        a_redact_text.setToolTip("Redact Text — drag over text to permanently remove it at save")
        a_redact_block = act("Redact Block", lambda: self._arm_tool(ArmedTool.REDACT_REGION), icon="redact")
        a_redact_block.setToolTip("Redact Block — drag a box to permanently remove its contents at save")
        # The one Redact verb the UI exposes (M72): a single gesture-detecting tool — the press point
        # decides text-flow vs block, so the everyday path needs no choice up front. The **same
        # QAction** rides both the markup bar and the Tools menu (icon + behaviour identical by
        # construction), and it carries Ctrl+Shift+R.
        a_redact = self._a_redact = act("Redact", self._arm_redact, "Ctrl+Shift+R", icon="redact")
        a_redact.setToolTip("Redact — drag over text to remove the text, drag elsewhere to "
                            "remove a block; permanent at save")
        # Search & redact (M64): the one redaction verb that is not a gesture, so it is a dialog —
        # find every occurrence, review the hits, mark the ones you meant. No toolbar slot: it is a
        # one-shot command, and §Design budgets keeps the toolbar to modes.
        a_redact_find = act("Find and Redact…", self._find_and_redact)
        a_redact_find.setToolTip("Find and Redact — redact every occurrence of a word or phrase")
        # Text marks + signature (M62, merged at M69.3). Both are the one R4 content-draw engine
        # (M61), and a stamp and a watermark are now **one** entry: they were never two features —
        # a watermark is a Stamp with `under=True`, and the only real difference (drag it somewhere
        # vs cover whole pages) is a control inside the dialog. They share one toolbar slot via the
        # Stamp ▾ split-button.
        a_stamp = act("Stamp / Watermark…", self._add_mark, icon="stamp")
        a_stamp.setToolTip("Compose a text mark — drag it where you want it, or cover whole pages")
        a_signature = act("Signature / Image…", self._add_image_stamp, icon="signature")
        a_signature.setToolTip("Signature — place a scanned signature, seal or logo")
        self._stamp_actions = (a_stamp, a_signature)
        # Form fields (M69): compose, then drag the box — M62's placement gesture again. Menu-only;
        # creating a field is a one-shot command, and §Design budgets keeps the toolbar to modes.
        # Radio groups are deliberately absent (owner, 2026-07-18) — see PLAN.md §Future enhancements.
        field_menu = QMenu("Add Form Field", self)  # placed in tools_groups below, not appended here
        for kind in FIELD_KINDS:
            field_menu.addAction(
                f"{kind_label(kind)}…", lambda _checked=False, k=kind: self._add_form_field(k)
            )
        # Crop (M48): menu-only (no free toolbar slot needed for a one-shot); same armed pattern.
        a_crop = act("Crop Pages", lambda: self._arm_tool(ArmedTool.CROP))
        a_crop.setToolTip("Crop Pages — drag the area to keep; the rest is hidden, not removed")
        a_remove_crop = act("Remove Crop", self._remove_crop)
        # Tools menu, assembled to mirror the markup toolbar's grouping (see `markup_groups` below):
        # modes · draw · text markup · content marks, then the menu-only one-shots. The toolbar folds
        # stamp + redact into one slot-group under its ~10-slot budget (§Design budgets); the menu has
        # no such budget, so it keeps the toolbar's *sequence* but splits "add a mark" (stamps) from
        # "remove content permanently" (redact) — opposite intents that shouldn't sit undivided. Form
        # fields and Crop have no toolbar home and trail as the menu-only tail they already were.
        tools_groups: tuple[list[QAction | QMenu], ...] = (
            [a_select, a_grab, a_objects],                    # modes  (toolbar group 1)
            [a_pen, a_line, a_rect, a_ellipse],               # draw   (toolbar group 2, minus style)
            [a_textbox, a_highlight, a_underline, a_strikeout, a_note],  # text markup (toolbar group 3)
            [a_stamp, a_signature],                           # stamps (toolbar group 4, first half)
            [a_redact, a_redact_find],                        # redact (toolbar group 4, second half)
            [field_menu],                                     # menu-only
            [a_crop, a_remove_crop],                          # menu-only
        )
        for gi, group in enumerate(tools_groups):
            if gi:
                tools_menu.addSeparator()
            for item in group:
                if isinstance(item, QMenu):
                    tools_menu.addMenu(item)
                else:
                    tools_menu.addAction(item)
        # Object z-order (M59.8). Window-level actions so the shortcuts work wherever focus is,
        # but deliberately *not* in a menubar menu: they only ever apply to a selected object, so a
        # permanent menu group would sit greyed out most of the time. They surface in the view's
        # right-click menu on an object — where the object is — carrying their shortcut hints.
        self._a_z_actions = {}
        for key, label, keys in (
            ("front", "Bring to Front", "Ctrl+Shift+]"),
            ("forward", "Bring Forward", "Ctrl+]"),
            ("backward", "Send Backward", "Ctrl+["),
            ("back", "Send to Back", "Ctrl+Shift+["),
        ):
            a = act(label, lambda _checked=False, k=key: self._reorder_objects(k), keys)
            self.addAction(a)          # register on the window so the shortcut fires
            self._a_z_actions[key] = a
        # The page range a composed stamp is waiting to be applied across (M62); None = just
        # the page it is dropped on.
        self._pending_stamp_pages: list[int] | None = None
        self._armed_actions = {
            ArmedTool.TEXTBOX: a_textbox,
            ArmedTool.HIGHLIGHT: a_highlight,
            ArmedTool.UNDERLINE: a_underline,
            ArmedTool.STRIKEOUT: a_strikeout,
            ArmedTool.NOTE: a_note,
            ArmedTool.PEN: a_pen,
            ArmedTool.LINE: a_line,
            ArmedTool.RECT: a_rect,
            ArmedTool.ELLIPSE: a_ellipse,
            ArmedTool.REDACT_TEXT: a_redact_text,
            ArmedTool.REDACT_REGION: a_redact_block,
            ArmedTool.REDACT: a_redact,
            ArmedTool.CROP: a_crop,
            # STAMP arms only *after* its dialog composes a mark, so the menu entry above opens the
            # dialog rather than arming; this entry is what lights the button while placing.
            ArmedTool.STAMP: a_stamp,
        }
        for a in self._armed_actions.values():
            a.setCheckable(True)

        def split_button(actions: Sequence[QAction]) -> QToolButton:
            """A grouped split-button (PLAN.md §Design budgets — they keep the toolbar at ~10
            slots): the face is the sticky last-used tool, the arrow opens the group. The same
            QActions as the Tools menu, so shortcuts / checked-state stay single-sourced."""
            button = QToolButton()
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            menu = QMenu(button)
            for a in actions:
                menu.addAction(a)
            button.setMenu(menu)
            button.setDefaultAction(actions[0])
            # Sticky last-used face — but only for the *tools*. QMenu.triggered also fires for
            # sub-menu entries, so without this guard picking a colour from the Markup ▾ palettes
            # (M59.9) would make "Yellow" the button's tool.
            menu.triggered.connect(
                lambda chosen: button.setDefaultAction(chosen) if chosen in actions else None
            )
            return button

        # Markup ▾ (M56): highlight / underline / strikeout, joined by Note (M90.1). Draw ▾ (M58):
        # the draw tools.
        self._markup_button = split_button((a_highlight, a_underline, a_strikeout, a_note))
        # The text-markup colours live here (M59.9), with the verbs they colour — not on the
        # pen/shapes style button, and not in a new toolbar slot. Since M78.5 each verb has its own
        # **arming swatch row**: clicking a colour both sets that verb's colour *and* arms the verb
        # (applying at once to a live text selection), collapsing the old pick-then-click into one
        # click. So the rows now close the menu on pick (they used to stay open for the second
        # click). Underline and Strike Out gained independent colours here too.
        #
        # Layout: each swatch row sits **directly under its verb action** (Highlight action →
        # Highlight swatches → Underline action → …), with no title on the row — the action above
        # already names it. Grouping the colour with its verb (and dropping the duplicate label) is
        # the owner's call after testing: the old "three verbs, then three titled rows" repeated
        # each verb name twice and split it from its colours.
        markup_menu = self._markup_button.menu()
        self._highlight_color_row = SwatchRowAction(
            markup_menu, "Highlight", HIGHLIGHT_COLORS, self._highlight_color,
            close_on_pick=True, include_remove=False, show_title=False)
        self._highlight_color_row.picked.connect(self._pick_highlight_color)
        markup_menu.insertAction(a_underline, self._highlight_color_row)
        self._underline_color_row = SwatchRowAction(
            markup_menu, "Underline", TEXT_LINE_COLORS, self._underline_color,
            close_on_pick=True, include_remove=False, show_title=False)
        self._underline_color_row.picked.connect(self._pick_underline_color)
        markup_menu.insertAction(a_strikeout, self._underline_color_row)
        self._strike_color_row = SwatchRowAction(
            markup_menu, "Strike Out", TEXT_LINE_COLORS, self._strike_color,
            close_on_pick=True, include_remove=False, show_title=False)
        self._strike_color_row.picked.connect(self._pick_strike_color)
        markup_menu.insertAction(a_note, self._strike_color_row)
        # Note carries **no swatch row of its own**: a note takes its host's colour (owner rule 3),
        # so there is no fourth colour to choose — offering one would be chrome for a setting that
        # cannot apply. It sits last, after its own divider.
        # A divider between each verb group, so it reads unambiguously which swatches belong to
        # which verb (owner call): …Highlight swatches | ─── | Underline action…
        markup_menu.insertSeparator(a_underline)
        markup_menu.insertSeparator(a_strikeout)
        markup_menu.insertSeparator(a_note)
        self._draw_button = split_button((a_pen, a_line, a_rect, a_ellipse))
        # Stamp ▾ (M62): the text mark · signature in one slot, the slot §Design budgets reserved
        # for R4. Each opens its dialog rather than arming directly — the mark has to be composed
        # before there is anything to place.
        self._stamp_button = split_button(self._stamp_actions)
        # Recent Signatures / Images (M63) hangs off the same dropdown: re-placing last week's
        # signature is the common case, and going through the dialog again to pick the same file is
        # the friction the "two clicks on the second use" target is about. Hidden until there is one.
        # The label echoes the command that fills it — "Signature / Image…" — because the list holds
        # whatever that command placed, seals and logos included, and a list named for only one of
        # them reads as a filter (owner-reported). "Recent Inserts" was the alternative and is worse
        # here: Insert already means *pages* in this app (Edit ▸ Insert Pages from File…).
        self._signature_menu = self._stamp_button.menu().addMenu("Recent Signatures / Images")
        self._rebuild_signature_menu()
        # Markup style (M59.5, split into three buttons in M78.6): the shared colour · width · fill ·
        # opacity the underline / strikeout + draw tools stamp on the next mark, now across Line
        # Styling · Colors · Opacity. All three drive one MarkupStyle — each emits the full style and
        # the window broadcasts it back to every button, so they stay in sync (see
        # _on_markup_style_changed). Seeds the overlay's sticky style and tracks it thereafter (the
        # overlay is the single source of truth, created above).
        self._line_style_button = LineStylingButton()
        self._colors_button = ColorsButton()
        self._opacity_button = OpacityButton()
        self._markup_style_buttons = (self._line_style_button, self._colors_button,
                                       self._opacity_button)
        self._overlay.set_markup_style(self._colors_button.chosen_style())
        for style_button in self._markup_style_buttons:
            style_button.styleChanged.connect(self._on_markup_style_changed)
        # Night reading mode (M49): view-only page inversion, independent of the OS theme the
        # chrome follows. Remembered app-wide, like the sidebar choice; the file, print, export,
        # and thumbnails stay daylight — only what the eyes read at night inverts.
        self._a_night = act("Night Reading Mode", self._toggle_night_mode, to_menu=view_menu)
        self._a_night.setCheckable(True)
        if bool(self._settings.get_pref("night_mode", False)):
            self._a_night.setChecked(True)
            self.view.set_night_mode(True)  # pre-show: nothing rendered yet, so no flash
        # Smooth scrolling (M92.2): ease a wheel detent over 200 ms instead of jumping it.
        # **On by default, and a real toggle rather than a formality** — the glide costs ~200 ms of
        # arrival latency, and a reader who spins the wheel to *hunt* through a document rather than
        # read down it can legitimately prefer the jump. Off restores M92.1 exactly.
        self._a_smooth_scroll = act("Smooth Scrolling", self._toggle_smooth_scrolling,
                                    to_menu=view_menu)
        self._a_smooth_scroll.setCheckable(True)
        smooth = bool(self._settings.get_pref("smooth_scrolling", True))
        self._a_smooth_scroll.setChecked(smooth)
        self.view.smooth_scrolling = smooth
        view_menu.addSeparator()
        # View modes (M78) — the reading modes Preview offers, all view-only (the M49 principle:
        # file, print and export untouched). Full Screen strips the chrome; Slideshow adds
        # one-page-per-screen stepping at Fit Page; Two-Page lays facing pages in the ordinary
        # window. Esc leaves the chrome-free modes (MainWindow.keyPressEvent).
        self._a_fullscreen = act("Full Screen", self._toggle_fullscreen, "F11", to_menu=view_menu)
        self._a_fullscreen.setCheckable(True)
        self._a_slideshow = act("Slideshow", self._start_slideshow, "F5", to_menu=view_menu)
        self._a_slideshow.setToolTip(
            "Slideshow — one page per screen; click or arrow keys advance, Esc exits")
        self._a_twopage = act("Two-Page View", self._toggle_two_page, to_menu=view_menu)
        self._a_twopage.setCheckable(True)
        # A menu action's shortcut is only live while the menu's parent — the menu bar — is
        # *visible*, and these two modes hide it. Adding them to the window as well gives the
        # shortcut a second, always-visible home, so F11 gets you back out of full screen the same
        # way it got you in (Esc was the only way out before), and F5 still starts a slideshow.
        for a in (self._a_fullscreen, self._a_slideshow):
            self.addAction(a)
        view_menu.addSeparator()
        # Checkable show/hide for the sidebar — menu item + a dedicated toolbar button (its
        # checked state mirrors the panel's visibility, with the :checked toolbar styling).
        # "Sidebar", not "Pages Sidebar": since M45 the dock can also hold the Outline tab, and one
        # stable label that is right for both document kinds beats a per-document rename.
        pages_toggle = self.pages_dock.toggleViewAction()
        pages_toggle.setText("&Sidebar")
        pages_toggle.setIcon(icons.icon("sidebar"))
        pages_toggle.setToolTip("Show/Hide the sidebar")
        pages_toggle.setProperty("iconName", "sidebar")  # re-tinted on theme change
        # Remember the user's show/hide choice app-wide (triggered fires only on an explicit toggle,
        # not the programmatic setVisible above), so it persists to the next launch / new windows.
        pages_toggle.triggered.connect(
            lambda checked: self._settings.set_pref("sidebar_visible", checked)
        )
        view_menu.addAction(pages_toggle)
        # …with a ▾ for the optional tabs (M79.1). The face still shows/hides the sidebar; the arrow
        # picks what it holds. Only tabs this document could actually show are listed — the menu is
        # rebuilt on every mount and dropped entirely when neither applies, so the arrow itself is
        # the signal that there is something to choose (the no-dead-chrome rule, one level up).
        self._sidebar_button = QToolButton()
        # Born a plain button; _flip_sidebar_arrow owns the popup mode from here and adds the split
        # section the moment the open document has a tab to offer.
        self._sidebar_button.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
        self._sidebar_button.setDefaultAction(pages_toggle)
        self._sidebar_tab_menu = QMenu(self._sidebar_button)
        for key, label in (("outline", "Outline"), ("annotations", "Annotations")):
            # Named for the tab it produces, not for the fact that it is one: the entry sits under
            # the sidebar button with a tick beside it, so "Tab" was our vocabulary, not a reader's.
            a = QAction(label, self)
            a.setCheckable(True)
            a.toggled.connect(lambda on, k=key: self._toggle_sidebar_tab(k, on))
            self._sidebar_tab_menu.addAction(a)
            self._sidebar_tab_actions[key] = a
        self._sync_sidebar_tab_menu()
        # The Markup toggle (M71) — the one button that summons the markup kit. Same contract as
        # the sidebar: checked state mirrors the bar's visibility, an explicit toggle is remembered
        # app-wide (triggered fires only on user action, not the programmatic setVisible below).
        markup_toggle = self.markup_bar.toggleViewAction()
        markup_toggle.setText("&Markup Toolbar")
        markup_toggle.setIcon(icons.icon("markup"))
        markup_toggle.setProperty("iconName", "markup")  # re-tinted on theme change
        markup_toggle.setToolTip("Show/Hide the markup tools")
        markup_toggle.setShortcut("Ctrl+Shift+M")
        markup_toggle.triggered.connect(
            lambda checked: self._settings.set_pref("markup_bar_visible", checked)
        )
        view_menu.addAction(markup_toggle)
        # Hidden at rest unless the user left it up (the R6 revision of the resting-state budget:
        # the app at rest is a viewer; the kit is chrome you summon). Arming a kit tool from the
        # Tools menu while the bar is hidden summons it too — see _on_armed_changed.
        self.markup_bar.setVisible(bool(self._settings.get_pref("markup_bar_visible", False)))
        self.markup_bar.visibilityChanged.connect(self._on_markup_bar_visibility)

        # Help — an AGPL release owes the user the licence and the corresponding source (G4).
        # Deliberately not on the toolbar: discoverable where users look for it, not in the way.
        help_menu = menu.addMenu("&Help")
        act("About KlarPDF", self._show_about, icon="about", to_menu=help_menu)
        act("Open-Source Licenses", self._show_licenses, to_menu=help_menu)
        help_menu.addSeparator()
        act("View Source", self._open_source_url, to_menu=help_menu)
        # Donate (G6) — last, and deliberately in the same group as View Source: the separator splits
        # "opens a dialog" from "hands a URL to your browser", which is the distinction that actually
        # matters to the user. Menu-only, like the rest of Help — asking for money should be findable,
        # never in the way of the work. Voluntary: no feature is gated on it.
        act("Donate…", self._open_donate_url, icon="donate", to_menu=help_menu)

        # Toolbars: built explicitly (order independent of menu wiring), grouped functionally with
        # separators. The **reading bar** holds what reading a document needs — sidebar · save ·
        # zoom/fit · rotate · the Markup toggle · find; the **markup bar** holds the kit the toggle
        # summons — modes · the annotate/draw/stamp tools · redact. Everything M71 removed
        # (Open/Print, the page-op buttons) — plus, following Preview's own toolbar, **undo/redo**
        # and the **second rotate direction** — stays reachable through the menus and context menus
        # (PLAN.md §R6, M71 — menus are the complete catalog). Those two removals answer a real
        # legibility problem: four mirrored curved-arrow glyphs (undo/redo + rotate L/R) read as two
        # near-identical pairs at toolbar size; dropping undo/redo (universal Ctrl+Z/Y, Edit-menu)
        # and the redundant Rotate Right (Ctrl+R, Edit ▸ Rotate Right, sidebar right-click) leaves
        # rotate-left as the bar's only curved arrow. Open's return beside Save is a one-line review
        # call at the M71 pass.
        #
        # The page counter (M91.3) takes its own group **between the fit buttons and rotate** (owner
        # placement, 2026-07-30), making the reading bar **11 slots** against §Design budgets'
        # "modes-only, ~10". Owner call: taken. A live indicator is not a mode; the bar already
        # carries one, so this is the established pattern rather than a new kind of thing; and the
        # field *replaces* the Ctrl+G dialog trip for the common case instead of adding a verb.
        # Space was never the constraint — the bar uses 436 px of an 1100 px window — the budget was.
        reading_groups: tuple[list[QAction | QWidget], ...] = (
            [self._sidebar_button],
            [a_save],
            [a_zout, self.zoom_widget, a_zin, a_fitw, a_fitp],
            [self.page_widget],
            [a_rotl],
            [markup_toggle],
            [a_find_toggle],
        )
        # Grouped so related tools sit together (owner call): the modes; then Draw with the three
        # style buttons that feed it (Line Styling · Colors · Opacity all restyle what Draw stamps —
        # M78.6); then the text/markup pair (Text Box · Markup ▾); then the content marks
        # (Stamp · Redact). Separators divide the four groups.
        markup_groups: tuple[list[QAction | QWidget], ...] = (
            [a_select, a_grab, a_objects],
            [self._draw_button, self._line_style_button, self._colors_button, self._opacity_button],
            [a_textbox, self._markup_button],
            [self._stamp_button, a_redact],  # Redact: one slot, both gestures (M72)
        )
        for target, groups in ((bar, reading_groups), (self.markup_bar, markup_groups)):
            for gi, bar_group in enumerate(groups):
                if gi:
                    target.addSeparator()
                for entry in bar_group:
                    if isinstance(entry, QAction):
                        target.addAction(entry)
                    else:
                        target.addWidget(entry)  # e.g. the zoom % combo

    def _retint_icons(self) -> None:
        """Re-fetch every action's icon so it matches the current theme's text colour."""
        for a in self.findChildren(QAction):
            name = a.property("iconName")
            if name:
                a.setIcon(icons.icon(name))

    def changeEvent(self, event: QEvent) -> None:
        # A runtime OS light/dark switch reaches a window as a PaletteChange (its *effective* palette
        # changed) — the application also broadcasts ApplicationPaletteChange. Either way, re-tint the
        # toolbar glyphs so they don't vanish against the new background. (Qt delivers PaletteChange,
        # not ApplicationPaletteChange, to changeEvent, so the latter alone never fired — M29.)
        if event.type() in (QEvent.Type.ApplicationPaletteChange, QEvent.Type.PaletteChange):
            icons.refresh_for_theme()
            self._retint_icons()
            # The Line Styling + Opacity faces are drawn in the theme's text colour (M78.6), so
            # re-sync them to redraw against the new palette (set_style doesn't re-emit).
            for style_button in getattr(self, "_markup_style_buttons", ()):
                style_button.set_style(style_button.chosen_style())
        elif event.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                # Returning to this window is when we surface an external change noticed in the
                # background (and re-check, since a watcher event can be missed on some filesystems).
                self._check_external_change_soon()
            else:
                # Losing focus releases the scrollback but not the pixels still on screen (M87.2 —
                # see PdfView.release_pixmaps for why the visible band survives).
                self.view.release_pixmaps(keep_visible=True)
        elif event.type() == QEvent.Type.WindowStateChange:
            # Minimised there is nothing to look at, so the visible band goes too — the full
            # ~40 MB/window drop M87.2 is sized around. Restoring re-renders it.
            if self.isMinimized():
                self.view.release_pixmaps(keep_visible=False)
            elif cast(QWindowStateChangeEvent, event).oldState() & Qt.WindowState.WindowMinimized:
                self.view.restore_pixmaps()
        super().changeEvent(event)

    @starts
    async def _open_dialog(self) -> None:
        path = await name_to_open(self, "Open PDF", "PDF files (*.pdf)")
        if path:
            self._app.open_document(path, self)

    def _populate_recent_menu(self) -> None:
        """(Re)build the Open Recent submenu from the shared MRU list."""
        self._recent_menu.clear()
        recents = self._settings.recent_files()
        if not recents:
            empty = self._recent_menu.addAction("(No recent documents)")
            empty.setEnabled(False)
            return
        for i, path in enumerate(recents):
            label = os.path.basename(path)
            text = f"&{i + 1}  {label}" if i < 9 else label  # 1–9 get keyboard accelerators
            action = self._recent_menu.addAction(text)
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, p=path: self._app.open_document(p, self))
        self._recent_menu.addSeparator()
        self._recent_menu.addAction("Clear Recent", self._settings.clear_recent)

    # --- Help (G4) -------------------------------------------------------------------------
    # Imported lazily: the About/Licenses dialogs read the bundled licence texts off disk, and no
    # window should pay that on open. Mirrors the lazy `viewer.printing` import below.

    @starts
    async def _show_about(self) -> None:
        from ui.about import AboutDialog

        await ask(AboutDialog(self))

    @starts
    async def _show_licenses(self) -> None:
        from ui.about import LicensesDialog

        await ask(LicensesDialog(self))

    def _open_source_url(self) -> None:
        """Open the repo in the system browser. User-initiated; the app opens no socket itself."""
        from ui.about import SOURCE_URL, _open_url

        _open_url(SOURCE_URL)

    def _open_external_link(self, uri: str, *, address_shown: bool = False) -> None:
        """Ask about a web link the reader chose *in the document*, and then hand it to the system browser (M149, #333;
        the question is M236, #505). ``address_shown``: the reader chose Open Link in a menu that shows the address, so
        nothing is asked. An address with a mistake in it still gets its message.

        Same policy as View Source and Donate…, and the same one function: the browser is handed a
        URL only because the reader chose it, so the app still opens no socket of its own. Those two
        go to a page of KlarPDF's own, so nothing is asked there. Which URIs get this far is
        ``viewer.links.OPENABLE_SCHEMES``' decision, made before the click — a ``file:`` or
        ``javascript:`` link never reaches here.
        """
        start(self._ask_and_open(uri, address_shown=address_shown))

    async def _ask_and_open(self, uri: str, *, address_shown: bool) -> None:
        from ui.about import _open_url
        from ui.link_question import may_open

        if (address_shown and QUrl(uri).isValid()) or await may_open(self, uri):
            _open_url(uri)

    def _open_donate_url(self) -> None:
        """Open the sponsors page in the system browser (G6). Same policy as View Source: the browser
        is handed a URL only because the user clicked, so the offline / no-telemetry guarantee holds."""
        from ui.about import DONATE_URL, _open_url

        _open_url(DONATE_URL)

    @starts
    async def _print(self) -> None:
        from viewer.printing import CannotPrint, PrintWindow, render_to_printer

        if await self._marks_come_first():
            return
        other = self._app.window_that_asks(PrintWindow)
        if other is not None:
            tell(self, "Print", f"The window for printing is open in “{os.path.basename(other.path)}”. Only one can be "
                                "open at a time.\n\nPrint or cancel there first.")
            return
        self._finish_typing()
        window = PrintWindow(self.vdoc, self)
        prints = await ask(window)
        self.activateWindow()   # Windows brings another document to the front after this one
        if prints:
            try:
                render_to_printer(window.to_print_on, self.vdoc, self.view.current_page)
            except CannotPrint as why:
                tell(self, "Print", str(why), QMessageBox.Icon.Warning)

    def _copy_selection(self) -> None:
        self._text_selection.copy()

    # ---- focus-routed clipboard (M59): text vs pages vs object -------------------

    def _focused_text_editor(self) -> QLineEdit | QPlainTextEdit | None:
        """The focused inline text-input widget, if any — a form-fill editor or the text-box
        editor. Their own clipboard must win, or Ctrl+V while typing would paste an *object*."""
        focus = QApplication.focusWidget()
        return focus if isinstance(focus, (QLineEdit, QPlainTextEdit)) else None

    def _edit_copy(self) -> None:
        """Ctrl+C, routed: an inline editor's own copy → the Pages sidebar's selection (when the
        sidebar has focus) → the live text selection → the selected object."""
        editor = self._focused_text_editor()
        if editor is not None:
            editor.copy()
        elif self.thumbs.hasFocus():
            self._copy_pages()
        elif self._text_selection is not None and self._text_selection.selected_words():
            self._copy_selection()
        else:
            self._copy_object()

    def _edit_cut(self) -> None:
        """Ctrl+X, routed like copy. Page text can't be cut (it isn't ours to remove without a
        redaction), so with neither sidebar focus nor a selected object this is a no-op."""
        editor = self._focused_text_editor()
        if editor is not None:
            editor.cut()
        elif self.thumbs.hasFocus():
            self._cut_pages()
        else:
            self._cut_object()

    def _edit_paste(self) -> None:
        """Ctrl+V, routed: inline editor → pages (sidebar focus) → the object clipboard."""
        editor = self._focused_text_editor()
        if editor is not None:
            editor.paste()
        elif self.thumbs.hasFocus():
            self._paste_pages()
        elif self._app.object_clipboard:
            self._paste_object()

    def _clipboard_target(self, hit: tuple[int, Mark] | None = None) -> tuple[int, list[Mark]] | None:
        """The ``(page_index, [marks])`` the object-clipboard verbs act on, else ``None`` (M59.12).

        A **group** copies and cuts as a unit: if ``hit`` is part of the current multi-selection —
        or no hit was given (the keyboard path) — the whole selection is the target, mirroring how
        move / restyle / Delete already treat a group. A hit *outside* the selection targets just
        that mark, which is what right-clicking an unselected mark means. A selection is always on
        one page (M59.6), so a single page index covers the set.
        """
        selected = self._overlay.selected_objects if self._overlay else []
        if hit is not None and not any(mark is hit[1] for _p, mark in selected):
            return hit[0], [hit[1]]
        if not selected:
            return None
        return selected[0][0], [mark for _p, mark in selected]

    @staticmethod
    def _object_label(verb: str, count: int) -> str:
        """"Copy Object" / "Copy 3 Objects" — the menu never claims to act on more than it will."""
        return f"{verb} Object" if count == 1 else f"{verb} {count} Objects"

    def _copy_object(self, hit: tuple[int, Mark] | None = None) -> bool:
        """Copy free-placed marks — the given ``(page, mark)`` hit, or the whole selected group —
        onto the app-wide object clipboard. Any text boxes among them also land on the system
        clipboard as plain text (joined, in selection order). Returns True if anything was copied."""
        target = self._clipboard_target(hit)
        if target is None:
            return False
        page_index, marks = target
        self._app.object_clipboard = list(marks)
        self._app.objects_from = self._page_as_seen(page_index)
        texts = [mark.text for mark in marks if isinstance(mark, TextBox)]
        if texts:
            QGuiApplication.clipboard().setText("\n".join(texts))  # text/plain rides along
        return True

    def _cut_object(self, hit: tuple[int, Mark] | None = None) -> None:
        """Cut = copy + undoable remove, the whole group in **one** undo step (M59.12)."""
        target = self._clipboard_target(hit)
        if target is None or not self._copy_object(hit):
            return
        page_index, marks = target
        self._overlay.clear_object_selection()
        self._remove_annotations_batch(page_index, marks, self._object_label("Cut", len(marks)))

    def _paste_object(self, page_index: int | None = None, at_point: Point | None = None) -> None:
        """Paste the object clipboard as **one** undoable step: at ``at_point`` (page coords — the
        context menu's click spot, centred there), else onto the current page with a small offset
        from the original position.

        A group pastes as a group (M59.12): the offset/centring/clamping is computed once from the
        set's **union bounds** and the same delta is applied to every mark, so the arrangement is
        preserved exactly — the same bounding-box principle as the M59.7 group resize. Clamping the
        union (not each mark) is what stops a group from collapsing onto itself near a page edge.
        """
        marks = self._app.object_clipboard
        if not marks or self.vdoc.page_count == 0:
            return
        page = self.view.current_page if page_index is None else page_index
        if self._app.objects_from is not None:
            marks = self._as_seen_on(page, marks, self._app.objects_from)
        x0, y0, x1, y1 = union([mark_bounds(mark) for mark in marks])
        if at_point is not None:
            to = at_point[0] - (x1 - x0) / 2.0, at_point[1] - (y1 - y0) / 2.0  # centred on the click
        else:
            right, down = turned_point((12.0, 12.0), -self.view.page_turn(page))  # the classic paste offset
            to = x0 + right, y0 + down
        dx, dy = self._step_onto(page, marks, to)      # one delta for the set → arrangement kept
        # A copy gets a new ID where the original is still in the document (M112); a mark that was
        # cut keeps its own, since a cut and paste is a move.
        pasted = list(with_new_ids((translate_mark(mark, dx, dy) for mark in marks),
                                   self.vdoc.mark_ids()))
        self._note_edit_on(page)
        if len(pasted) == 1:
            self.undo_stack.push(AddAnnotationCommand(self.vdoc, page, pasted[0]))
        else:
            self.undo_stack.beginMacro(self._object_label("Paste", len(pasted)))
            for mark in pasted:
                self.undo_stack.push(AddAnnotationCommand(self.vdoc, page, mark))
            self.undo_stack.endMacro()
        # Select what was just pasted, so it is immediately ready to restyle / move / delete — and
        # so its resize handles are up (M59.7). Without this the first drag on a pasted mark lands
        # on its body and *moves* it instead of resizing, which only *looks* like a broken resize.
        # After the push, not before: the add reloads the view, which clears any selection.
        if self._overlay is not None:
            self._overlay.select_objects(page, pasted)

    def _show_find(self) -> None:
        self.find_bar.show_bar()

    def _toggle_find(self, checked: bool) -> None:
        """Toolbar Find button (checkable): show or hide the find bar. The check state is authored
        by :meth:`_on_find_visibility` from the bar's own signal, so this only ever runs on a real
        click — hence acting on ``checked`` is safe (no risk of fighting a programmatic sync)."""
        if checked:
            self.find_bar.show_bar()
        else:
            self.find_bar.hide_bar()

    def _on_find_visibility(self, visible: bool) -> None:
        """Keep the toolbar Find toggle lit exactly while the bar is up, whoever moved it (✕, Esc,
        a document change, fullscreen restore). Reporting the state, not choosing it — so block the
        button's own signal, as the sidebar-tab sync does, to avoid a show/hide feedback loop.

        The find bar and Find and Redact both put shapes over the pages, so opening the bar closes the panel."""
        if visible:
            self._back_to_redact = False
            if self.redact_panel.isVisible():
                self.redact_panel.close()
        if self._a_find_toggle.isChecked() != visible:
            blocked = self._a_find_toggle.blockSignals(True)
            self._a_find_toggle.setChecked(visible)
            self._a_find_toggle.blockSignals(blocked)

    def _toggle_night_mode(self, checked: bool) -> None:
        """View ▸ Night Reading Mode (M49): invert the page pixels, view-only; remembered."""
        self.view.set_night_mode(checked)
        self._settings.set_pref("night_mode", checked)

    def _toggle_smooth_scrolling(self, checked: bool) -> None:
        """View ▸ Smooth Scrolling (M92.2): ease a wheel detent rather than jump it; remembered
        app-wide, like Night Reading Mode. Off is exactly M92.1 — same distance, no animation."""
        self.view.smooth_scrolling = checked
        self._settings.set_pref("smooth_scrolling", checked)

    # ---- view modes (M78) — Full Screen · Slideshow · Two-Page, all view-only ----

    def _toggle_two_page(self, checked: bool) -> None:
        """View ▸ Two-Page View: facing pages (1|2, 3|4 …) in the ordinary window. A pure
        re-layout — session-only, like rotation, and nothing touches the file."""
        self.view.set_page_layout("facing" if checked else "single")

    def _toggle_fullscreen(self, checked: bool) -> None:
        """View ▸ Full Screen (F11): chrome-free reading — the window fills the screen and the
        menu bar, toolbars, sidebar and find bar step aside until F11/Esc brings them back.

        F11 is a plain toggle of *chrome-free reading*, whichever mode is up: pressed during a
        slideshow it leaves that too, rather than checking a box over a mode already running."""
        if checked and self._chrome_state is None:
            self._enter_chromeless(slideshow=False)
        else:
            self._exit_chromeless()
            self._a_fullscreen.setChecked(False)

    def _start_slideshow(self) -> None:
        """View ▸ Slideshow (F5): one page per screen at Fit Page — click / arrows advance, Esc
        exits. Chrome-free like Full Screen, plus the view narrows to whole-page stepping; the
        prior zoom / fit comes back on exit.

        F5 during a slideshow is a **no-op** — leaving and re-entering only blinked the screen and
        landed you back where you started. From Full Screen it switches the projection on in place,
        for the same reason: the chrome is already down, so there is nothing to tear down."""
        state = self._chrome_state
        if state is not None:
            if state["slideshow"]:
                return
            # The remembered zoom/fit is the reader's from before Full Screen — exactly what the
            # slideshow's forced Fit Page must restore on the way out, so it carries over as is.
            state["slideshow"] = True
            self._a_fullscreen.setChecked(False)
            self.view.slideshow = True
            self.view.fit_page()
            self.view.setFocus()
            return
        self._enter_chromeless(slideshow=True)

    def _enter_chromeless(self, slideshow: bool) -> None:
        """Enter a chrome-free reading mode (M78), remembering exactly what to put back: which
        chrome was up, the window state, and — for the slideshow's forced Fit Page — the zoom/fit
        to restore. Programmatic hides only; the sidebar / markup-bar remembered *preferences*
        are written by explicit user toggles alone, so reading full-screen never rewrites them."""
        if self._chrome_state is not None:
            return
        self.view.disarm()
        self._chrome_state = {
            "maximized": self.isMaximized(),
            "menubar": self.menuBar().isVisible(),
            "toolbar": self._main_toolbar.isVisible(),
            "markup": self.markup_bar.isVisible(),
            "sidebar": self.pages_dock.isVisible(),
            "findbar": self.find_bar.isVisible(),
            "redact": self.redact_panel.isVisible(),
            "sanitize": self.sanitize_panel.isVisible(),
            "results": self.search_results.isVisible(),
            "zoom": self.view.zoom,
            "fit": self.view._fit_mode,
            "slideshow": slideshow,
        }
        for widget in (self.menuBar(), self._main_toolbar, self.markup_bar,
                       self.pages_dock, self.find_bar, self.search_results, self.redact_panel,
                       self.sanitize_panel):
            widget.hide()
        self.showFullScreen()
        if slideshow:
            self.view.slideshow = True
            self.view.fit_page()  # one page per screen; re-fits on the resize automatically
        else:
            self._a_fullscreen.setChecked(True)
        self.view.setFocus()  # the arrow/Esc keys must land on the view, not dead chrome

    def _exit_chromeless(self) -> None:
        """Leave Full Screen / Slideshow: restore the remembered chrome, window state and (after
        a slideshow's forced fit) the zoom exactly as they were."""
        state, self._chrome_state = self._chrome_state, None
        if state is None:
            return
        self.view.slideshow = False
        self.menuBar().setVisible(state["menubar"])
        self._main_toolbar.setVisible(state["toolbar"])
        self.markup_bar.setVisible(state["markup"])
        self.pages_dock.setVisible(state["sidebar"])
        self.find_bar.setVisible(state["findbar"])
        self.redact_panel.setVisible(state["redact"])
        self.sanitize_panel.setVisible(state["sanitize"])
        self.search_results.setVisible(state["results"])
        if state["maximized"]:
            self.showMaximized()
        else:
            self.showNormal()
        self._a_fullscreen.setChecked(False)
        if state["slideshow"]:
            # Put the zoom back the way the reader had it before the forced Fit Page.
            if state["fit"] == "width":
                self.view.fit_width()
            elif state["fit"] == "page":
                self.view.fit_page()
            else:
                self.view.set_zoom(state["zoom"])

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Esc leaves the chrome-free reading modes (M78). Reached via the view's key chain —
        # PdfView leaves Esc unconsumed when nothing is armed/selected, so it bubbles here.
        if event.key() == Qt.Key.Key_Escape and self._chrome_state is not None:
            self._exit_chromeless()
            event.accept()
            return
        # **A paging key nothing else claimed belongs to the document** (M91.4). Qt delivers a key
        # to the focused widget and propagates it up the parent chain only while it stays
        # *unaccepted*, so with focus in the sidebar `Space` never reached the view at all — and
        # `QAbstractItemView` accepts it, quietly adding the current thumbnail to the very selection
        # Delete Pages and Rotate act on. So the panels hand it over (see ThumbnailPanel.
        # keyPressEvent) and it lands here, one step below the window: the reader's eyes are on the
        # page whatever the focus ring says, which is how Preview, Acrobat and Edge read it too.
        #
        # This is the fallback M89.2 deliberately refused to make a **QAction shortcut** — and the
        # distinction is the whole point. A shortcut fires *before* the focused widget sees the key,
        # so `Space` would be stolen from the inline text-box and form-field editors; this runs only
        # after every widget in the chain has declined it, so an editor still types its space.
        if self.view.reading_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_properties(self) -> None:
        """File ▸ Properties… (M53): one dialog, three verbs — view (fields + provenance + file
        facts), edit (title/author/subject/keywords), remove all. The dialog stages; anything it
        staged becomes one undoable command here, so a metadata edit is an ordinary document edit
        (unsaved mark, undo/redo, written to **both stores** at the next save)."""
        from ui.properties_dialog import PropertiesDialog

        async def edit() -> None:
            dialog = PropertiesDialog(self.vdoc, self)
            if await ask(dialog) and (override := dialog.staged_override()) is not None:
                self.undo_stack.push(SetMetadataCommand(self.vdoc, override))

        start(edit())

    @starts
    async def _password_protection(self) -> None:
        """File ▸ Password Protection… (M54, M202.2): add, change or remove the opening password,
        and set the limits, each on its own. The dialog owns the type-twice + unrecoverable warning
        and requires the current password to change or remove it; whatever it stages becomes one
        undoable command (the password is only ever written into the saved file itself). A window
        accepted with nothing changed stages nothing, so the save keeps the file's lock."""
        from ui.encrypt_dialog import PasswordDialog

        dialog = PasswordDialog(self.vdoc, self)
        if not await ask(dialog):
            return
        staged = dialog.staged()
        if staged is not None:
            self.undo_stack.push(SetEncryptionCommand(self.vdoc, staged))

    @starts
    async def _goto_page_dialog(self) -> None:
        """View ▸ Go to Page… (Ctrl+G, M45): jump straight to an absolute page number."""
        count = self.vdoc.page_count
        page = await number(self, "Go to Page", f"Page (1–{count}):", self.view.current_page + 1, 1, count)
        if page is not None:
            self.view.goto_page(page - 1)

    # ---- page edits (all via the undo stack) ------------------------------------

    def _note_edit_on(self, index: int) -> None:
        """Remember which page an edit is about to land on. Set *before* pushing the command —
        ``_on_doc_changed`` runs synchronously inside the push."""
        self._edited_page = index

    def _pages_moved(self, index: int) -> tuple[PageRef, ...]:
        """The pages the edit just done, undone or redone moved, when it was a move; none for any
        other edit. The view keeps the reader on their page unless the edit moved that page itself
        (M203). One step back or forward names the command; a jump of several, as clearing the
        history makes, names none."""
        last, self._undo_index = self._undo_index, index
        if index == last + 1:
            command = self.undo_stack.command(index - 1)
        elif index == last - 1:
            command = self.undo_stack.command(index)
        else:
            return ()
        return command.moved if isinstance(command, MovePagesCommand) else ()

    def _on_doc_changed(self, index: int) -> None:
        self._text_selection.clear()
        # A content-only edit (annotation, form fill) and a rotation leave every search hit (keyed
        # by page index + its box on the unturned page) where it was, so the search survives and
        # the results panel keeps its rows: a highlight must not blank the list, and reload's
        # _build_scene has already repainted the kept hits, turned with their page. The find bar reads
        # again only the pages whose marks or fields changed, since it searches those too (M213.3).
        # A page added, removed or moved, or a crop, changes the hits, so the find bar searches again,
        # and the count follows (#553). The view stays on the page the reader was on (M203).
        self.view.reload(self._pages_moved(index))
        self.find_bar.refresh_after_edit()
        self.redact_panel.document_changed()
        self.sanitize_panel.document_changed()
        # The counter's *total* is pushed from here rather than signalled: there is no
        # `pageCountChanged`, and insert / delete / undo change the count without moving the current
        # page, so binding it to `currentPageChanged` would leave "of 320" on screen after deleting
        # ten pages. The current-page half needs nothing — the view emits it (M91.3).
        self.page_widget.show_count()
        self.thumbs.populate()
        # Follow the edit: marking up a page that isn't the one under the viewport centre should
        # move the sidebar highlight onto it, without scrolling. Consumed once, so an undo/redo
        # (which records nothing) leaves the current page where the reader put it.
        #
        # **After `populate()`, not before** (#288). This travels to the sidebar as
        # `currentPageChanged` → `ThumbnailPanel.set_current`, which range-checks the row against the
        # strip's *current* count — so on an edit that adds a page at the end, the row did not exist
        # yet and the marker silently stayed where it was. Rebuild the strip, then place the marker
        # on it; `set_current` also reveals properly, which `populate`'s own restore does not
        # second-guess because the row it restores is the one it captured.
        if self._edited_page is not None:
            self.view.set_current_page(self._edited_page)
            self._edited_page = None
        if self.outline is not None:
            self.outline.populate()  # live remapped_toc: the tree shows what a Save would write
        # The Annotations tab (M77) tracks edits and undo live — in its rows always, and in its own
        # existence only for a window that is already carrying it (M79.3, two owner calls). Marking
        # up a page must not push a tab into the sidebar under the reader's hands: a *new* mark only
        # makes the ▾ entry offerable, and taking it up is the reader's move. But once the tab is
        # up, deleting the last mark through it must not leave an empty panel behind, and undoing
        # that deletion must bring the panel back with the mark. So the existence rule is the same
        # one M77 had — asked for and something to list — with "asked for" read from *this window*
        # rather than from the app-wide preference, which is precisely where it used to go wrong:
        # a preference carried in from another document is not a request for a tab on this one.
        wants_panel = (self._annotations_tab_shown
                       and "annotations" in self._sidebar_tabs_wanted()   # …a sibling window can
                       and self._doc_has_listed_marks())                  #    have turned it off
        if (self.annotations_panel is not None) != wants_panel:
            self._mount_sidebar()          # re-syncs the ▾ menu on the way through
        else:
            if self.annotations_panel is not None:
                self.annotations_panel.populate()
            self._sync_sidebar_tab_menu()

    def _on_clean_changed(self, clean: bool) -> None:
        self.setWindowModified(not clean)
        self._a_revert.setEnabled(not clean)

    def _undo_or_redo(self, step: Callable[[], None]) -> None:
        """Undo takes back what was just typed. Redo then has nothing left to do, as after any new change."""
        self._finish_typing()
        step()

    def _insertion_index(self) -> int:
        """Where Paste / Insert land: after the last selected page, else at the end."""
        rows = self.thumbs.selected_rows()
        return rows[-1] + 1 if rows else self.vdoc.page_count

    def _reorder(self, rows: Sequence[int], before_index: int) -> None:
        self.undo_stack.push(MovePagesCommand(self.vdoc, rows, before_index))

    def _on_pages_dropped(self, source_key: str | None, rows: Sequence[int], before_index: int) -> None:
        """A drag dropped onto this window's Pages panel.

        Same document → reorder (move). Another window → copy those pages in (a cross-window
        *move* would need two undo stacks like cut/paste, so drag defaults to copy and leaves the
        source intact). Refs splice in losslessly; the object-level copy happens at save.
        """
        rows = sorted({int(r) for r in rows})
        if not rows:
            return
        if source_key == normalize_path(self.path):
            self._reorder(rows, before_index)
            return
        src = self._app.window_for_key(source_key) if source_key else None
        if src is None or src is self:
            return
        refs = []
        protected: list[str] = []
        for i in rows:
            if 0 <= i < src.vdoc.page_count:
                ref = src.vdoc.ordered[i]
                self.vdoc.register_source(ref.source_id, src.vdoc.sources[ref.source_id])
                if src.vdoc.source_needs_password(ref.source_id):
                    protected.append(ref.source_id)
                # Carry the page's unsaved per-page edits with it (annotations, redactions,
                # rotation, crop) — what's on the page travels to the destination. A carried
                # redaction is the safe default: otherwise a redacted page could be dragged out and
                # saved un-redacted (a leak). Form-field fills are document-level and stay behind.
                refs.append(ref)
        if refs:
            self.undo_stack.push(InsertCommand(self.vdoc, before_index, refs, text="Drag pages in"))
            self._say_pages_lose_their_password(protected)

    def _rotate_pages(self, delta: int) -> None:
        """Rotate the selected pages — or the current page if none are selected — by ``delta``."""
        rows = self.thumbs.selected_rows() or [self.view.current_page]
        rows = [r for r in rows if 0 <= r < self.vdoc.page_count]
        if rows:
            self.undo_stack.push(RotatePagesCommand(self.vdoc, rows, delta))

    def _set_field_value(self, name: str, value: object) -> None:
        """Fill an AcroForm field (from the inline editor) as an undoable command."""
        self.undo_stack.push(SetFieldValueCommand(self.vdoc, name, value))

    def _arm_tool(self, tool: ArmedTool) -> None:
        """Toolbar: arm an annotate/redact tool, or disarm it if already armed (toggle — one of
        the sticky quartet's three exits, M73).

        A drag-over-text tool clicked while a text selection is **live** applies to that selection
        immediately instead of arming (Preview-style, and identical to the context menu's
        Highlight/Redact Selection) — otherwise "select, then click Highlight" would leave the
        selection untouched and silently wait for a second drag, while the context menu acted at
        once (owner call on the M46 review). With no selection the arm-then-drag flow is unchanged.
        """
        if self.view.armed is tool:
            self.view.disarm()
            return
        self._apply_or_arm(tool)

    def _apply_or_arm(self, tool: ArmedTool) -> None:
        """Apply a drag-over-text tool to a **live** selection immediately (Preview-style, one undo
        step), else arm it for the next drag. The non-toggling core of :meth:`_arm_tool`, shared with
        the M78.5 colour-pick rows — which must *arm* the verb, never toggle it off."""
        if tool.drags_text and self._text_selection is not None and self._text_selection.selected_words():
            self._apply_text_tool(tool)  # clears the selection as it applies — one undo step
            return
        self.view.arm(tool)
        self._a_select.setChecked(True)  # arming forces the SELECT base mode

    def _arm_redact(self) -> None:
        """The markup bar's one Redact slot (M72). Clicked while *any* redact tool is armed —
        combined or a menu-armed explicit one — it disarms (the button lights for all three, so a
        click on the lit button must always mean off). A live text selection applies the text-flow
        redaction immediately, exactly as clicking Tools ▸ Redact Text would (the M46 owner call).
        Otherwise it arms the combined tool and the press point picks the gesture."""
        if self.view.armed in REDACT_TOOLS:
            self.view.disarm()
            return
        if self._text_selection is not None and self._text_selection.selected_words():
            self._apply_text_tool(ArmedTool.REDACT_TEXT)
            return
        self.view.arm(ArmedTool.REDACT)
        self._a_select.setChecked(True)

    # ---- text marks + signatures (M62; the M61 content-draw engine) -------------
    #
    # Two shapes of flow over one engine, and the difference is only where the mark goes:
    #   * a stamp / signature is *placed* — compose it, then drag the box it lands in;
    #   * a watermark covers whole pages — compose it and it applies at once, no drag.

    def _arm_content_mark(self, mark: ContentMark, pages: Iterable[int] | None = None) -> None:
        """Hand a composed content mark to the placement gesture (M62).

        ``pages`` (more than one) makes the next placement apply to that whole range — the drag
        still happens on one page, because you have to point at *something* to say how big.
        """
        self._pending_stamp_pages = list(pages) if pages else None
        self._overlay.pending_content_mark = mark
        self.view.arm(ArmedTool.STAMP)
        self._a_select.setChecked(True)

    @starts
    async def _add_mark(self) -> None:
        """Tools ▸ Stamp / Watermark… — compose one text mark, placed either way (M69.3).

        **One entry point, because they were never two features**: a watermark is a
        :class:`~model.content_marks.Stamp` with ``under=True``, and the only structural difference
        is how it is placed — dragged onto a spot, or applied full-page across a range. The dialog
        surfaces exactly that as its Place control, so this method just routes on it.

        The composed **style** is sticky across sessions (text, colour, size, angle, opacity, frame,
        behind-content): a mark is configured once and applied for months, so retyping it every
        launch is the kind of friction that sends people back to whatever they used before. The page
        range is deliberately *not* remembered — see :mod:`ui.mark_dialog`.
        """
        from klarpdf.util.page_range import PageRangeError
        from ui.mark_dialog import MarkDialog

        dialog = MarkDialog(self, self.vdoc.page_count, self.view.current_page)
        dialog.restore(self._settings.get_pref(_MARK_STYLE_PREF, {}))
        if not await ask(dialog):
            return
        try:
            pages = dialog.selected_pages()
        except PageRangeError as why:
            tell(self, "Pages", str(why), QMessageBox.Icon.Warning)
            return
        self._settings.set_pref(_MARK_STYLE_PREF, dialog.style_state())
        if dialog.covers_page:
            self._apply_page_mark(dialog, pages)
        else:
            self._arm_content_mark(dialog.mark(), pages)

    def _apply_page_mark(self, dialog: MarkDialog, pages: list[int]) -> None:
        """Apply a whole-page mark across ``pages`` as one undo step — the watermark flow.

        Each page gets the mark sized to **its own** page box, so a document mixing page sizes is
        marked correctly rather than inheriting the current page's rect.
        """
        if not pages:
            return
        # **Follow the edit only when the edit is somewhere** (M69.5). `_note_edit_on` exists to move
        # the current page onto the page a mark landed on, which is right for a mark that landed on
        # *a* page. A range mark did not land anywhere in particular, so there is no page to follow —
        # and following one yanks the reader (and the sidebar's current row) off the page they were
        # reading to the start or the end of the document for no reason they can see. Marking every
        # page changes nothing about where the reader is, so nothing should move.
        if len(pages) == 1:
            self._note_edit_on(pages[0])
        self.undo_stack.beginMacro(f"Add mark to {len(pages)} pages")
        for page_index in pages:
            mark = replace(dialog.mark(self.view.page_box(page_index)), turn=self.view.page_turn(page_index))
            self.undo_stack.push(AddAnnotationCommand(self.vdoc, page_index, mark))
        self.undo_stack.endMacro()

    @starts
    async def _add_image_stamp(self) -> None:
        """Tools ▸ Signature / Image… — choose + tune the image, then arm the placement drag (M63).

        Only the **path** is remembered, never the pixels: a signature is the most sensitive thing
        this app touches, and a convenience copy would be one the user did not ask for and cannot
        find to delete. Moving or deleting the file revokes it. The transparency settings it was
        placed with ride alongside the path (M63.1), so the dialog reopens on that image the way it
        was left instead of asking again for the one value you have to look at to judge.
        """
        from ui.signature_dialog import SignatureDialog

        recent = self._settings.recent_signatures()
        remembered = {path: self._settings.signature_settings(path) for path in recent}
        dialog = SignatureDialog(self, recent, remembered)
        path = dialog.path() if await ask(dialog) else None
        if not path:
            return
        stamp = dialog.image_stamp()
        self._settings.add_recent_signature(path,
                                            white_to_alpha=stamp.white_to_alpha,
                                            white_threshold=stamp.white_threshold,
                                            ink_color=stamp.ink_color)
        self._rebuild_signature_menu()
        self._arm_content_mark(stamp)

    def _rebuild_signature_menu(self) -> None:
        """Refresh the Stamp ▾ ▸ Recent Signatures / Images submenu from the store.

        This is what makes the *second* use two clicks — pick the signature, drag its box — with no
        dialog in the way. Hidden entirely when there is nothing to list (owner rule: no dead
        chrome), so a first-time user never sees an empty submenu.
        """
        menu = self._signature_menu
        menu.clear()
        recent = self._settings.recent_signatures()
        menu.menuAction().setVisible(bool(recent))
        for path in recent:
            action = menu.addAction(os.path.basename(path))
            action.setToolTip(path)
            action.triggered.connect(lambda _checked=False, p=path: self._place_recent_signature(p))
        if recent:
            menu.addSeparator()
            menu.addAction("Clear List", self._clear_recent_signatures)

    def _rebuild_signature_menu_later(self) -> None:
        """Rebuild the Recent Signatures / Images submenu **after** the current signal finishes.

        :meth:`_rebuild_signature_menu` calls ``menu.clear()``, which destroys the submenu's
        ``QAction`` objects. Calling it from one of those actions' own ``triggered`` handlers
        therefore deletes the action that is still mid-emission — undefined behaviour that crashed
        the app on Windows and surfaces as "Internal C++ object already deleted" under PySide
        (owner-reported: picking a recent signature from the dropdown). Deferring by a zero-delay
        timer lets the signal unwind first, so the action is destroyed when nothing is using it.
        """
        QTimer.singleShot(0, self._rebuild_signature_menu)

    def _place_recent_signature(self, path: str) -> None:
        """Arm a previously used signature straight from the menu — no dialog (M63).

        With no dialog there is nowhere to re-tick "make white background transparent", so a photo
        signature came back with its paper on: the settings it was placed with are remembered per
        image (M63.1) and applied here, which is what makes this path *the same placement as last
        time* rather than a bare re-open of the file."""
        if not os.path.exists(path):
            # It vanished; drop it rather than fail mysteriously. Deferred — see the helper: we are
            # inside the triggered handler of the very action the rebuild would destroy.
            self._rebuild_signature_menu_later()
            return
        # signature_settings returns the ImageStamp keywords themselves, or nothing at all — an
        # image placed before M63.1 (or never tuned) falls through to the descriptor's own defaults.
        remembered = self._settings.signature_settings(path)
        self._settings.add_recent_signature(path)
        self._rebuild_signature_menu_later()
        rect = (0.0, 0.0, 1.0, 1.0)
        self._arm_content_mark(ImageStamp(rect=rect, image_path=path) if remembered is None
                               else ImageStamp(rect=rect, image_path=path, **remembered))

    def _clear_recent_signatures(self) -> None:
        # Same hazard: "Clear List" lives in the menu the rebuild empties.
        self._settings.clear_recent_signatures()
        self._rebuild_signature_menu_later()

    def _add_form_field(self, kind: str) -> None:
        """Tools ▸ Add Form Field ▸ … — compose the field, then drag its box (M69).

        The result is an ordinary AcroForm field at save, so filling, printing and flattening work
        on it by construction rather than by anything written here.
        """
        start(self._ask_for_a_field(kind))

    async def _ask_for_a_field(self, kind: str) -> None:
        from klarpdf.model.page_edits import read_form_fields
        from ui.field_dialog import FieldDialog

        existing = {field.name for field in read_form_fields(self.vdoc)}
        dialog = FieldDialog(self, kind, existing)
        if not await ask(dialog):
            return
        self._overlay.pending_field = dialog.field()
        self.view.arm(ArmedTool.FIELD)
        self._a_select.setChecked(True)

    def _find_and_redact(self) -> None:
        """Tools ▸ Find and Redact…: open its panel, or go to it."""
        start(self._to_find_and_redact())

    async def _to_find_and_redact(self) -> bool:
        """The find bar and the panel each put shapes over the pages, so only one of them is open at a time. ``False``
        when Sanitize stays, to go on writing its file."""
        if self.sanitize_panel.isVisible() and not await self.sanitize_panel.leave():
            return False
        self._back_to_redact = False
        if self.find_bar.isVisible():
            self.find_bar.hide_bar()
        self.redact_panel.open()
        return True

    async def _marks_come_first(self) -> bool:
        """True while the document has marks for redaction, the reader's own or another program's. Nothing is exported
        or printed then (M218.5, ``export-while-marks-wait`` in ``docs/redaction-scope.md``). This says so, and offers
        to show them. Each export and Print ask this before anything else."""
        from ui.redaction_question import marks_come_first

        marks = marks_not_applied(self.view)
        if marks and await marks_come_first(self, marks) and await self._to_find_and_redact():
            self.redact_panel.show_marks()
        return bool(marks)

    def _add_marks(self, marks: dict[int, list[Redaction]]) -> None:
        """Put these marks for redaction on the pages, as one step to undo."""
        count = sum(map(len, marks.values()))
        with busy():
            self.undo_stack.push(AddMarksCommand(self.vdoc, marks, f"Redact {count} match{'' if count == 1 else 'es'}"))

    def _remove_marks(self, places: list[Place]) -> None:
        """Take these marks for redaction off the pages, as one step to undo."""
        marks: dict[int, list[Redaction | ForeignDeletion]] = defaultdict(list)
        for place in places:
            assert place.page is not None and isinstance(place.found, Made)
            mark = place.found.mark
            marks[place.page].append(mark if isinstance(mark, Redaction) else ForeignDeletion(mark, "Redaction Mark"))
        with busy():
            self.undo_stack.push(RemoveMarksCommand(
                self.vdoc, marks, f"Remove {len(places)} redaction{'' if len(places) == 1 else 's'}"))

    # Armed tools whose lit button lives on the markup bar (M71) — every one-shot except CROP
    # (menu-only since M48; its state shows as the drag band) and FIELD (dialog-then-drag, menu-
    # only). For these the bar is summoned on arm and an armed one is disarmed when the bar hides.
    _MARKUP_BAR_TOOLS = frozenset(ArmedTool) - {ArmedTool.CROP, ArmedTool.FIELD}

    def _on_armed_changed(self, tool: ArmedTool | None) -> None:
        """Light the matching tool button while it's armed (None → all off). Arming a kit tool
        while the markup bar is hidden (a Tools-menu / shortcut arm) **summons the bar** (M71):
        the armed state must be visible on the lit button, and asking for a markup tool is asking
        for the markup kit. Programmatic show — deliberately not persisted (the remembered choice
        is only ever the user's explicit toggle)."""
        for armed_tool, action in self._armed_actions.items():
            action.setChecked(armed_tool is tool)
        # The markup bar's one Redact button (M72) lights for the whole redact family: the
        # combined slot resolves to a concrete tool at press, and a menu-armed explicit verb is
        # still "redact is armed" — the slot is where that state must be visible.
        self._a_redact.setChecked(tool in REDACT_TOOLS)
        if tool in self._MARKUP_BAR_TOOLS and not self.markup_bar.isVisible():
            self.markup_bar.show()

    def _on_markup_bar_visibility(self, visible: bool) -> None:
        """Hiding the markup bar disarms a kit tool whose lit button just vanished (M71) — an
        invisible armed state is a trap (the next drag would mark the page). CROP stays armed: its
        arming lives in the Tools menu and its feedback is the crosshair + band, not a bar button."""
        if not visible and self.view.armed in self._MARKUP_BAR_TOOLS:
            self.view.disarm()

    def _apply_text_tool(self, tool: ArmedTool) -> None:
        """A drag-over-text armed tool was released on a selection → apply it (one undo)."""
        handler = {
            ArmedTool.HIGHLIGHT: self._highlight_selection,
            ArmedTool.UNDERLINE: self._underline_selection,
            ArmedTool.STRIKEOUT: self._strikeout_selection,
            ArmedTool.REDACT_TEXT: self._redact_selection,
            ArmedTool.NOTE: self._note_selection,
        }.get(tool)
        if handler is not None:
            handler()

    def _add_annotation(self, index: int, annotation: PageEdit) -> None:
        """Add an annotation to a page (from the text-box / redact tools) as an undoable command.

        A stamp placed while a **page range** is pending (M62's "initials on every page") lands on
        every page in the range instead — the placement drag happened on one page, but the range is
        what the user asked for. One macro, so the whole application is a single undo step.
        """
        pages, self._pending_stamp_pages = self._pending_stamp_pages, None
        if pages and is_content_mark(annotation) and len(pages) > 1:
            self._apply_to_pages(annotation, index, pages)
            return
        self._note_edit_on(index)
        self.undo_stack.push(AddAnnotationCommand(self.vdoc, index, annotation))

    def _apply_to_pages(self, mark: ContentMark, placed_on: int, pages: Iterable[int]) -> None:
        """Add one content mark, placed on the page ``placed_on``, to each of ``pages`` as a single undo step (M62).

        The same descriptor object on every page that is turned as that one: it is a frozen value, and the
        placement rect is in page points, so a stamp lands in the same spot on each — which is what "initials on every
        page" means. Pages of differing size keep the rect, not a proportion; the mark is clamped by
        nothing here because the user placed it on a real page and pages in one document rarely
        differ. A page turned in another way gets the mark in the same spot as it shows, and there it is kept on the
        page, because such a page often is as wide as the other is high (M238). The range itself is the UI's, never
        model state (PLAN.md §R4, M61).
        """
        pages = [p for p in pages if 0 <= p < self.vdoc.page_count]
        if not pages:
            return
        self.undo_stack.beginMacro(f"Add {mark_noun(mark)} to {len(pages)} pages")
        for page_index in pages:
            self._note_edit_on(page_index)
            there = mark
            if self.view.page_turn(page_index) != self.view.page_turn(placed_on):
                [there] = self._as_seen_on(page_index, [mark], self._page_as_seen(placed_on))
                there = translate_mark(there, *self._step_onto(page_index, [there]))
            self.undo_stack.push(AddAnnotationCommand(self.vdoc, page_index, there))
        self.undo_stack.endMacro()

    def _page_as_seen(self, page_index: int) -> tuple[int, Box]:
        """How far a page shows turned, and the part of it that shows, as :meth:`_as_seen_on` needs them."""
        return self.view.page_turn(page_index), self.view.page_box(page_index)

    def _as_seen_on(self, page_index: int, marks: Sequence[_M], source: tuple[int, Box]) -> list[_M]:
        """``marks`` from a page that is ``source``, for a page turned in another way, so that they look the same there
        (M238). They are as far from its top left corner as they were from the other page's, as both pages show."""
        (was, old), (now, new) = source, self._page_as_seen(page_index)
        if was == now:
            return list(marks)
        (x0, y0, *_), (x1, y1, *_) = turned_box(old, was), turned_box(new, now)
        step = turned_point((x1 - x0, y1 - y0), -now)
        return [translate_mark(turned_mark(mark, now - was), *step) for mark in marks]

    def _step_onto(self, page_index: int, marks: Sequence[Mark], to: Point | None = None) -> tuple[float, float]:
        """How far to move ``marks``, as one group, to have their top left corner at ``to``, or where they are. It keeps
        them on the page."""
        x0, y0, x1, y1 = union([mark_bounds(mark) for mark in marks])
        left, top, right, bottom = self.view.page_box(page_index)
        x, y = to or (x0, y0)
        return (min(max(left, x), max(left, right - (x1 - x0))) - x0,
                min(max(top, y), max(top, bottom - (y1 - y0))) - y0)

    def _remove_annotation(self, index: int, annotation: object) -> None:
        """Remove an annotation (from the right-click menu) as an undoable command."""
        self._note_edit_on(index)
        self.undo_stack.push(RemoveAnnotationCommand(self.vdoc, index, annotation))

    def _replace_annotation(self, index: int, old: object, new: PageEdit, text: str | None = None) -> None:
        """Swap an annotation for an updated one (moving / re-editing a text box) — one undo step."""
        self._note_edit_on(index)
        self.undo_stack.push(ReplaceAnnotationCommand(self.vdoc, index, old, new, text))

    def _replace_annotations_batch(self, index: int, pairs: Sequence[tuple[object, PageEdit]], text: str) -> None:
        """Swap several annotations on a page as **one** undo step (M59.6 group restyle / move)."""
        self._note_edit_on(index)
        self.undo_stack.beginMacro(text)
        for old, new in pairs:
            self.undo_stack.push(ReplaceAnnotationCommand(self.vdoc, index, old, new))
        self.undo_stack.endMacro()

    def _remove_annotations_batch(self, index: int, marks: Sequence[object], text: str) -> None:
        """Remove several annotations on a page as **one** undo step (M59.6 group delete)."""
        self._note_edit_on(index)
        self.undo_stack.beginMacro(text)
        for mark in marks:
            self.undo_stack.push(RemoveAnnotationCommand(self.vdoc, index, mark))
        self.undo_stack.endMacro()

    def _nudge_annotations(
        self, index: int, pairs: Sequence[tuple[object, PageEdit]], auto_repeat: bool, text: str,
    ) -> None:
        """Arrow-key nudge of an object selection (M78.2): a mergeable command, so a held key's
        auto-repeat sweep is one undo step while each discrete tap is its own."""
        self._note_edit_on(index)
        self.undo_stack.push(NudgeCommand(self.vdoc, index, pairs, auto_repeat, text))

    def _selection_line_bars(self) -> dict[int, list[Box]]:
        """Group the current text selection's word boxes into one unioned bar **per line, per page**.

        A continuous strip (no inter-word gaps) is the natural look for a highlighter and, for
        redaction, hides word boundaries/lengths (a de-anonymisation leak). Shared by highlight and
        redaction so both behave identically; a mid-paragraph start/end covers exactly the selected
        span across the wrapped lines. Returns ``{page_index: [line_rect, …]}`` (empty if nothing
        selected).

        The grouping itself now lives on the selection as
        :meth:`~viewer.text_selection.TextSelection.line_bars`, because since M89.6 the *preview*
        paints the same bars — one implementation is what keeps what you drag and what you get the
        same picture.
        """
        if self._text_selection is None:
            return {}
        return self._text_selection.line_bars()

    def _apply_markup(self, mark_type: type[TextMarkup], color: Color, label: str) -> None:
        """Paint the current text selection with a markup mark, **merging** with what is already
        there (M59.10) instead of stacking a second descriptor on top: same colour folds in, a
        different colour takes over the span it covers. See :func:`merge_markup` for the rules.

        One :class:`SetAnnotationsCommand` per touched page inside one macro — so a pass that
        absorbs, trims and adds across a multi-page selection is a single undo step."""
        by_page = self._selection_line_bars()
        if not by_page:
            return
        self._text_selection.clear()  # so the mark shows, not the blue selection over it
        updates = []
        for page_index, rects in by_page.items():
            current = self.vdoc.ordered[page_index].annotations
            merged = merge_markup(current, tuple(rects), mark_type, color)
            if merged != current:
                updates.append((page_index, merged))
        if not updates:
            return                   # re-marking an identical span in the same colour: nothing to do
        self._note_edit_on(min(page_index for page_index, _ in updates))
        self.undo_stack.beginMacro(label)
        for page_index, merged in updates:
            self.undo_stack.push(SetAnnotationsCommand(self.vdoc, page_index, merged, label))
        self.undo_stack.endMacro()

    def _paint_markup_layer(
        self,
        page_index: int,
        rects: Sequence[Sequence[float]],
        mark_type: type[TextMarkup],
        color: tuple[float, float, float],
        label: str,
    ) -> None:
        """Paint ``rects`` as ``mark_type`` in ``color`` through the M59.10 merge (M76: the
        context menu's recolour / add-layer verbs) — trim/absorb, never stacking; one
        ``SetAnnotationsCommand`` = one undo step; an identical repaint is a no-op."""
        current = self.vdoc.ordered[page_index].annotations
        merged = merge_markup(current, tuple(rects), mark_type, color)
        if merged == current:
            return
        self._note_edit_on(page_index)
        self.undo_stack.push(SetAnnotationsCommand(self.vdoc, page_index, merged, label))

    def _erase_markup_layer(
        self, page_index: int, rects: Sequence[Sequence[float]], mark_type: type[TextMarkup], label: str,
    ) -> None:
        """Erase ``mark_type`` over ``rects`` (M76: the context menu's remove-layer verbs) — the
        merge's removal half: covered marks trim by exactly the span, full coverage drops them.
        One command = one undo step; nothing overlapping = no-op."""
        current = self.vdoc.ordered[page_index].annotations
        remaining = remove_markup(current, tuple(rects), mark_type)
        if remaining == current:
            return
        self._note_edit_on(page_index)
        self.undo_stack.push(SetAnnotationsCommand(self.vdoc, page_index, remaining, label))

    def _markup_layer_menu(self, menu: QMenu, page_index: int, annot: TextMarkup) -> None:
        """The right-clicked-text-markup menu, Preview's layout (M76, reshaped to swatch rows at
        the owner's M78 test pass — M76.1): one section per layer — a header over a **horizontal
        row of colour dots** ending in the slashed remove dot — scoped to the clicked mark's
        words. A colour recolours the existing layer in place (merge: trim/absorb, never
        stacking) or lays that layer on; the slashed dot removes it; the ring marks each layer's
        current state. One undo step per dot. The rows are the *complete* change set for marked
        text, so the menu ends here — the old trailing "Remove <noun>" duplicated the remove dot
        under a second wording and is gone (owner report)."""
        rects = annot.rects
        current = self.vdoc.ordered[page_index].annotations
        sections: tuple[tuple[str, type[TextMarkup], tuple[tuple[str, Color], ...], str], ...] = (
            ("Highlight", Highlight, HIGHLIGHT_COLORS, "highlight"),
            ("Underline", Underline, TEXT_LINE_COLORS, "underline"),
            ("Strike Out", Strikeout, TEXT_LINE_COLORS, "strikeout"),
        )
        for index, (title, mark_type, palette, noun) in enumerate(sections):
            if index:
                menu.addSeparator()
            existing = marks_over(current, rects, mark_type)
            row = SwatchRowAction(menu, title, palette,
                                  existing[0].color if existing else None)
            row.picked.connect(
                lambda value, t=mark_type, n=noun, ex=bool(existing):
                self._on_layer_picked(page_index, rects, t, n, ex, value))
            menu.addAction(row)

    def _note_menu_entries(self, menu: QMenu, page_index: int, annot: TextMarkup) -> None:
        """Add / Edit / Remove Note under the M76 swatch rows (M90.1).

        The swatch rows above change *which layers* are on the words; a note is about the mark
        itself, so it sits below them behind a divider rather than among them. **Add** and **Edit**
        are the same verb under the label that tells you which one this is — the one thing a menu
        can say that an on-page glyph cannot — and Remove appears only when there is a note to
        remove (inapplicable chrome is invisible, not greyed out).
        """
        menu.addSeparator()
        menu.addAction("Edit Note…" if annot.note else "Add Note…",
                       lambda: self._note_mark(page_index, annot))
        if annot.note:
            menu.addAction("Remove Note", lambda: self._remove_note(page_index, annot))

    def _on_layer_picked(
        self,
        page_index: int,
        rects: Sequence[Sequence[float]],
        mark_type: type[TextMarkup],
        noun: str,
        existed: bool,
        value: tuple[float, float, float] | None,
    ) -> None:
        """A swatch-row dot was clicked (M76.1): ``value`` is a colour → recolour/lay the layer
        through the merge, or ``None`` → erase it. Labels name what actually happens."""
        if value is None:
            self._erase_markup_layer(page_index, rects, mark_type, f"Remove {noun}")
        else:
            label = f"Recolour {noun}" if existed else noun.capitalize()
            self._paint_markup_layer(page_index, rects, mark_type, value, label)

    def _set_highlight_color(self, color: tuple[float, float, float]) -> None:
        self._highlight_color = color
        self._highlight_color_row.set_active(color)  # the ring follows for the next menu open
        self.view.highlight_preview_color = color    # an armed drag previews this now (M76.2)
        if self._text_selection is not None:
            self._text_selection.repaint()            # re-tint a live selection immediately

    def _set_underline_color(self, color: tuple[float, float, float]) -> None:
        self._underline_color = color
        self._underline_color_row.set_active(color)

    def _set_strike_color(self, color: tuple[float, float, float]) -> None:
        self._strike_color = color
        self._strike_color_row.set_active(color)

    # M78.5 — a colour pick both sets the verb's colour and arms it (applying to a live selection
    # at once), and makes the split-button face repeat that verb. The pure setters above stay the
    # colour-only seam (undo/redo repaint, tests).
    def _pick_highlight_color(self, color: tuple[float, float, float]) -> None:
        self._set_highlight_color(color)
        self._markup_button.setDefaultAction(self._armed_actions[ArmedTool.HIGHLIGHT])
        self._apply_or_arm(ArmedTool.HIGHLIGHT)

    def _pick_underline_color(self, color: tuple[float, float, float]) -> None:
        self._set_underline_color(color)
        self._markup_button.setDefaultAction(self._armed_actions[ArmedTool.UNDERLINE])
        self._apply_or_arm(ArmedTool.UNDERLINE)

    def _pick_strike_color(self, color: tuple[float, float, float]) -> None:
        self._set_strike_color(color)
        self._markup_button.setDefaultAction(self._armed_actions[ArmedTool.STRIKEOUT])
        self._apply_or_arm(ArmedTool.STRIKEOUT)

    def _on_markup_style_changed(self, style: MarkupStyle, changes: dict[str, object]) -> None:
        """One of the three style buttons changed → update the sticky style for the next mark, and —
        mirroring the text-markup 'apply to the current selection' rule — restyle the selected drawn
        object(s) in place (undoable) if any are selected (a whole group in one undo step, M59.6).

        The selection gets only ``changes``, the settings this edit set, not the whole ``style``
        (M154, #392): the buttons show one style, and a group's members can each have their own.

        Also broadcast the new style back to all three buttons (M78.6): each button holds the whole
        style but edits only its slice, so they must be re-synced or the next edit on another button
        would drop this one's change. ``set_style`` doesn't re-emit, so there is no feedback loop."""
        self._overlay.set_markup_style(style)
        self._overlay.restyle_selected_objects(**changes)
        for style_button in self._markup_style_buttons:
            style_button.set_style(style)

    def _reorder_objects(self, action: str) -> bool:
        """Move the selected object(s) in z-order (M59.8) as one undo step.

        Acts on the whole selection, so a group raises together. The page's annotation tuple *is*
        the z-order, so this is a pure reorder — it moves what paints on top in the saved PDF and
        what a click hits, in step. The marks survive the edit, so the selection is restored onto
        them afterwards."""
        selection = self._overlay.selected_objects if self._overlay else []
        if not selection:
            return False
        page_index = selection[0][0]
        marks = [mark for _p, mark in selection]
        current = self.vdoc.ordered[page_index].annotations
        reordered = reorder_marks(current, marks, action)
        if reordered == current:
            return False                                # already at that end — nothing to undo
        label = {"front": "Bring to front", "forward": "Bring forward",
                 "backward": "Send backward", "back": "Send to back"}[action]
        self._note_edit_on(page_index)
        self.undo_stack.push(SetAnnotationsCommand(self.vdoc, page_index, reordered, label))
        if self._overlay is not None:
            self._overlay.select_objects(page_index, marks)  # the reload cleared it
        return True

    def _on_object_selected(self, mark: object) -> None:
        """A free-placed mark was click-selected (M59.5): load a drawn mark's colour/width/fill into
        the picker (so a follow-up tweak edits *that* mark), like double-clicking a text box loads
        its style into the format bar. A text box keeps its own format bar, so it leaves the picker
        untouched.

        A shape with no border has no colour (M155), so the pen and the line keep the one they
        were drawing with."""
        style = MarkupStyle.from_mark(mark)
        if style is not None and not style.border:
            style = replace(style, color=self._overlay.current_markup_style.color)
        if style is not None:
            for style_button in self._markup_style_buttons:
                style_button.set_style(style)               # reflect it in all three (no emit)
            self._overlay.set_markup_style(style)   # …and as the sticky default

    def _highlight_selection(self) -> None:
        self._apply_markup(Highlight, self._highlight_color, "Highlight")  # curated wash (M59.9)

    def _underline_selection(self) -> None:
        # Underline and strikeout keep independent proofing-line colours since M78.5.
        self._apply_markup(Underline, self._underline_color, "Underline")

    def _strikeout_selection(self) -> None:
        self._apply_markup(Strikeout, self._strike_color, "Strike out")

    def _redact_selection(self) -> None:
        """Mark the selected text for redaction: one mark on each page, one undo step."""
        with busy():
            marks = marks_on_selection(self.view, self._text_selection)
        if not marks:
            return
        self._text_selection.clear()  # so the mark shows, not the blue selection over it
        self._note_edit_on(min(marks))   # a selection can span pages — follow the first marked
        self.undo_stack.push(AddMarksCommand(self.vdoc, {page: [mark] for page, mark in marks.items()},
                                             "Redact selection"))

    # ---- notes on text markup (M90.1; the M81 model) ----------------------------
    #
    # A note is a **field of its host mark**, so there is nothing to place and no second object to
    # keep in step — the whole interface is: decide which mark, collect text, write it to that
    # mark's ``note``. The two entry points differ only in how the host is decided (a swept
    # selection resolves one, a right-clicked mark *is* one) and converge on :meth:`_edit_note`.

    def _note_selection(self) -> None:
        """The armed Note tool was released on a text selection → write a note on the markup there.

        **Attaching is the primary act** (owner rule 4): the mark already under the selection
        receives the note as-is — no second mark, no geometry change — and a Highlight is created
        only when the span carries no markup at all. Which existing mark wins is
        :func:`resolve_note_host` (rule 6: a Highlight, else the topmost underline / strikeout).

        The editor opens **before** anything is created, so the fallback highlight and the note it
        holds land together as one undo step, and abandoning the popup leaves the document exactly
        as it was rather than a stray highlight the user never asked for.
        """
        by_page = self._selection_line_bars()
        if not by_page:
            return
        page_index = min(by_page)
        bars = tuple(by_page[page_index])
        host = resolve_note_host(self.vdoc.ordered[page_index].annotations, bars)
        self._text_selection.clear()   # the popup is the feedback now, not the blue selection
        self._open_note_editor(page_index, bars, host, by_page)

    def _note_mark(self, page_index: int, mark: TextMarkup | ForeignAnnot) -> None:
        """The context menu's Add / Edit Note on a right-clicked markup, and the M90.2 glyph's
        click — the host is not in question in either case, so it goes straight to the editor on
        that mark's own bars.

        A **foreign** mark arrives here too (its grey badge shares the hit-test) and gets its
        comment read-only, per M68's rule that another tool's mark is not editable until adopted.

        **Clicking an open note's badge closes it** (owner-reported): the badge is one control, so
        it toggles rather than being a one-way opener. It needs two checks because the two possible
        orderings both happen. A real click on the viewport takes focus off the popup, so its
        focus-out commit lands *before* this handler runs (measured) — by then the popup is gone
        and only :meth:`consume_just_closed` can tell "closed by this very click" from "was never
        open". A programmatic call reaches here with the popup still open, and the first check
        catches that. Either way the text is **committed**, never discarded: a toggle-shut is the
        same "I'm done" as clicking away, and Esc remains the way to abandon an edit.
        """
        from klarpdf.model.foreign_annots import ForeignAnnot

        notes = self._overlay.notes
        key = notes.key_for(page_index, mark)
        if (notes.is_open and notes.key_for(notes.page, notes.target) == key) or notes.consume_just_closed(key):
            if notes.is_open:
                notes.commit()
            return
        if isinstance(mark, ForeignAnnot):
            self._show_foreign_note(page_index, mark)
            return
        self._open_note_editor(page_index, tuple(mark.rects), mark)

    def _show_found_note(self, moved: bool) -> None:
        """The find bar's current match changed: close the note it opened for the one before, and open the note
        this one is in, with the match marked (M213.3). When the match only has a new place, because its page was
        read again, a note the reader closed stays closed."""
        was_open = self._overlay.notes.close_found()   # which can save an edit, and so change the matches
        current = self._search.current_comment()
        if current is None or not (moved or was_open):
            return
        page_index, comment = current
        found = (comment.start, comment.end)
        for mark in self.vdoc.ordered[page_index].annotations:
            if isinstance(mark, TextMarkup) and mark.id == comment.mark_id:
                self._open_note_editor(page_index, tuple(mark.rects), mark, found=found)
                return
        for annot in self._overlay.foreign_annotations(page_index):
            if annot.id == comment.mark_id:
                self._show_foreign_note(page_index, annot, found)
                return

    def _show_foreign_note(self, page_index: int, annot: ForeignAnnot, found: tuple[int, int] | None = None) -> None:
        """Display another tool's comment (M90.4) — the same popup, read-only and grey.

        **The same popup on purpose**: a reader should not have to learn a second place remarks
        appear based on who wrote one. What differs is what it says about itself — it cannot be
        typed in, and its placeholder names the way to make it editable, which is M68's existing
        double-click adoption rather than anything new here. Adoption already carries the comment
        across (M81.3), so the note the reader was just shown is the note they then own.

        A **sticky note** stands on its own, and KlarPDF has no such mark, so it cannot be made editable
        (M213.3). A reply to it is another note in the same place, under the same icon. A click on the icon
        shows them all, each with its author. Find opens only the one its match is in.
        """
        text, placeholder = annot.contents, "Double-click the mark to make it editable"
        if annot.kind == PDF_ANNOT_TEXT:
            placeholder = "This note is empty"
            if found is None:
                text = self._texts_under_icon(page_index, annot)
        self._overlay.notes.open_on(
            page_index, annot.rect, text, FOREIGN_NOTE_GREY, read_only=True,
            placeholder=placeholder, target=annot, found=found,
        )

    def _texts_under_icon(self, page_index: int, annot: ForeignAnnot) -> str:
        """What another program's mark says. For a sticky note, also what the other notes in the same place say, such as
        the replies to it, each with its author."""
        here = [a for a in self._overlay.foreign_annotations(page_index)
                if a.kind == PDF_ANNOT_TEXT and a.on_screen and a.rect == annot.rect and a.contents.strip()]
        if annot.kind != PDF_ANNOT_TEXT or len(here) < 2:
            return annot.contents
        return "\n\n".join(f"{a.author}: {a.contents}" if a.author else a.contents for a in here)

    def _note_from_sidebar(self, page_index: int, mark: TextMarkup) -> None:
        """An Annotations row was double-clicked (M90.3) → scroll the mark into view, then open
        **the same popup** the glyph and the context menu open.

        Reveal first, or the editor would open over a mark that is off-screen — you would be typing
        a remark about a passage you cannot see. Reusing the one editor is what makes "editing in
        the sidebar and editing on the page agree" true by construction rather than by keeping two
        implementations in step.
        """
        self.view.ensure_box_visible(page_index, mark_bounds(mark))
        self.view.set_current_page(page_index)
        self._note_mark(page_index, mark)

    def _open_note_editor(
        self,
        page_index: int,
        bars: tuple[Box, ...],
        host: TextMarkup | None,
        by_page: Mapping[int, Sequence[Box]] | None = None,
        found: tuple[int, int] | None = None,
    ) -> None:
        """Open the note popup over ``bars``, pre-filled from ``host`` (``None`` = nothing marked
        there yet, so the popup shows the colour of the highlight that would be created).

        ``by_page`` carries the rest of a multi-page selection, so the fallback highlight covers
        everything that was swept rather than only the page the note ends up on.
        """
        anchor = mark_bounds(host) if host is not None else (
            min(b[0] for b in bars), min(b[1] for b in bars),
            max(b[2] for b in bars), max(b[3] for b in bars))
        self._overlay.notes.open_on(
            page_index, anchor,
            host.note if host is not None else "",
            host.color if host is not None else self._highlight_color,
            lambda text: self._commit_note(page_index, bars, host, text, by_page),
            target=host, found=found,
        )

    def _commit_note(
        self,
        page_index: int,
        bars: tuple[Box, ...],
        host: TextMarkup | None,
        text: str,
        by_page: Mapping[int, Sequence[Box]] | None = None,
    ) -> None:
        """Write the typed note to its host, creating that host first if there wasn't one.

        One :class:`SetAnnotationsCommand` per touched page inside one macro, so "highlight this
        and note it" is a **single** undo step (owner rule 4). Three no-ops fall out and are worth
        naming: an unchanged note pushes nothing; an abandoned popup over plain text creates no
        highlight; and clearing the text writes ``note=""``, which drops the note and **leaves the
        mark** — a note is a field of the mark, so removing it is not removing the mark.

        **Whitespace decides whether the note exists, never how it reads** (M91.1). An all-blank
        note still drops the note and leaves the mark, but a note that *has* words keeps the
        indentation and trailing space the user typed — ``text.strip()`` used to quietly rewrite
        ``"    indented note"`` on its way into the model.
        """
        stripped = text.strip()
        text = text if stripped else ""
        if host is None and not text:
            return                     # nothing typed and nothing to attach to: leave no trace
        updates: dict[int, tuple[PageEdit, ...]] = {}
        if host is None:
            # Rule 4's fallback. Painted through the M59.10 merge, so a note-created highlight is
            # the same mark "Highlight Selection" would have made — including how it folds into a
            # neighbour — rather than a second kind of highlight.
            for index, rects in (by_page or {page_index: bars}).items():
                current = self.vdoc.ordered[index].annotations
                merged = merge_markup(current, tuple(rects), Highlight, self._highlight_color)
                if merged != current:
                    updates[index] = merged
            host = resolve_note_host(
                updates.get(page_index, self.vdoc.ordered[page_index].annotations), bars)
            if host is None:
                return                 # the merge produced nothing to hold the note — bail cleanly
            label = "Highlight and note"
        else:
            label = "Remove note" if not text else "Edit note" if host.note else "Add note"
        annotations = updates.get(page_index, self.vdoc.ordered[page_index].annotations)
        if host.note != text:
            # Identity, not equality: two marks on a page can compare equal (frozen value objects)
            # and only one of them is the host. It also means an **undo while the popup was open**
            # takes the host out of the tuple — then nothing matches, the rebuild is identical, and
            # the commit correctly does nothing instead of pushing an empty undo entry.
            updated = tuple(
                replace(mark, note=text) if mark is host else mark for mark in annotations
            )
            if updated != annotations:
                updates[page_index] = updated
        if not updates:
            return                     # re-committed unchanged text: nothing to undo
        self._note_edit_on(page_index)
        self.undo_stack.beginMacro(label)
        for index, updated in sorted(updates.items()):
            self.undo_stack.push(SetAnnotationsCommand(self.vdoc, index, updated, label))
        self.undo_stack.endMacro()

    def _remove_note(self, page_index: int, mark: TextMarkup) -> None:
        """The context menu's Remove Note — the same write with empty text, so there is one path
        that clears a note and it cannot drift from what emptying the editor does."""
        self._commit_note(page_index, tuple(mark.rects), mark, "")

    def _delete_foreign_annotation(self, page_index: int, mark: ForeignAnnot) -> None:
        """Mark a foreign annotation for removal at save (M66) — undoable like any page edit.

        Nothing is removed from the shared source: a :class:`ForeignDeletion` rides the PageRef and
        is applied to the materialised copy, so undo restores the annotation exactly and every other
        annotation on the page still passes through untouched.
        """
        self._note_edit_on(page_index)
        self.undo_stack.push(
            AddAnnotationCommand(self.vdoc, page_index,
                                 ForeignDeletion(mark.id, mark.label),
                                 text=f"Delete {mark.label}")
        )

    def _adopt_foreign_annotation(self, page_index: int, mark: ForeignAnnot) -> bool | None:
        """Double-click a foreign mark → make it an editable KlarPDF mark (M68).

        Adoption re-creates the annotation from our own descriptor, so anything the descriptor
        cannot carry is **lost**. That has to be said before the edit, with a way out, rather than
        discovered afterwards when the original is gone — hence the degrade warning, which fires
        exactly when something would actually be dropped.

        The mechanism is entirely M66's: a :class:`ForeignDeletion` of the original plus the parsed
        descriptor, in one macro. At materialise the original is stripped and ours is re-added
        author-tagged, so from then on it round-trips exactly like a mark we drew. ``None`` while it asks.
        """
        return start(self._adopt(page_index, mark))

    async def _adopt(self, page_index: int, mark: ForeignAnnot) -> bool:
        from klarpdf.model.foreign_annots import (
            ForeignDeletion,
            ForeignRename,
            adopt_annotation,
            degradations,
            find_annotation,
        )

        if self.view.lock.refuses(page_index, (mark,)):
            return False   # an own mark in its place can have its words elsewhere
        ref = self.vdoc.ordered[page_index]
        source = self.vdoc.page_of(ref)
        annot = find_annotation(source, mark.id)
        if annot is None:
            return False
        adopted = adopt_annotation(annot)
        # A copy of the mark on a duplicated or pasted page has an ID of its own (M112); the adopted
        # mark takes that one, not the original's.
        renamed = next((a.new_id for a in ref.annotations
                        if isinstance(a, ForeignRename) and a.mark_id == mark.id), None)
        if adopted is not None and renamed is not None:
            adopted = replace(adopted, id=renamed)
        if adopted is None:
            tell(self, "Edit annotation", f"KlarPDF can't edit a {mark.kind_name} annotation.\n\n"
                                          "You can still move it or delete it.")
            return False
        lost = degradations(annot)
        if lost and not await self._confirm_degrade(mark, lost):
            return False
        # Carry the pending move (M67) onto the adopted descriptor, so adopting a mark you have
        # already dragged keeps it where you put it rather than snapping back.
        from klarpdf.model.foreign_annots import ForeignMove
        from klarpdf.model.page_edits import translate_mark

        shift = next((a for a in ref.annotations
                      if isinstance(a, ForeignMove) and a.mark_id == mark.id), None)
        if shift is not None:
            try:
                adopted = translate_mark(adopted, shift.dx, shift.dy)
            except TypeError:
                pass                      # a text-anchored mark: its quads are already where it sits
        self._note_edit_on(page_index)
        self.undo_stack.beginMacro(f"Edit {mark.label}")
        if shift is not None:
            self.undo_stack.push(RemoveAnnotationCommand(self.vdoc, page_index, shift))
        # The new one comes first: a mark that is deleted, and not there under the same ID, takes its replies along.
        self.undo_stack.push(AddAnnotationCommand(self.vdoc, page_index, adopted))
        self.undo_stack.push(
            AddAnnotationCommand(self.vdoc, page_index, ForeignDeletion(mark.id,
                                                                       mark.label))
        )
        self.undo_stack.endMacro()
        return True

    async def _confirm_degrade(self, mark: ForeignAnnot, lost: Sequence[str]) -> bool:
        """Warn that editing will simplify this annotation."""
        listed = "\n".join(f"  • {item}" for item in lost)
        choice = await choose(
            self, "Editing will simplify this annotation",
            f"This {mark.kind_name} uses features KlarPDF can't reproduce. Editing it will "
            f"lose:\n\n{listed}\n\nEdit it anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return choice == QMessageBox.StandardButton.Yes

    def _move_foreign_annotation(self, page_index: int, mark: ForeignAnnot, dx: float, dy: float) -> None:
        """A foreign annotation was dragged (M67) — record the translation, undoably.

        Moves **combine rather than stack**: dragging the same mark twice replaces its descriptor
        with the summed delta. Beyond tidiness that is required for correctness — a computed ID is
        made from the annotation's box, so a second descriptor keyed on the moved position would no
        longer match the annotation as it arrives at materialise. One descriptor per mark, always
        holding the ID the page arrived with.

        The replies to the mark in the same place go with it (#607).
        """
        from klarpdf.model.foreign_annots import ForeignMove

        self._note_edit_on(page_index)
        edits = self.vdoc.page_annotations(page_index)
        moves = {edit.mark_id: edit for edit in edits if isinstance(edit, ForeignMove)}
        for one in self._overlay.with_replies_here(page_index, mark):
            before = moves.get(one.id, ForeignMove(one.id, 0.0, 0.0))
            moves[one.id] = ForeignMove(one.id, before.dx + dx, before.dy + dy, one.label)
        others = tuple(edit for edit in edits if not isinstance(edit, ForeignMove))
        self.undo_stack.push(SetAnnotationsCommand(
            self.vdoc, page_index, (*others, *moves.values()), f"Move {mark.label}"))

    def _on_crop_dragged(self, page_index: int, rect: Box) -> None:
        """An armed-CROP drag finished (M48): ask the scope, then crop as one undo step."""
        start(self._ask_and_crop(page_index, rect))

    async def _ask_and_crop(self, page_index: int, rect: Box) -> None:
        indices = await self._ask_crop_scope(page_index)
        if indices:
            self.undo_stack.push(CropPagesCommand(self.vdoc, indices, rect))

    async def _ask_crop_scope(self, page_index: int) -> list[int]:
        """Which pages the dragged crop applies to — this page / the sidebar selection / all —
        with the honesty wording (crop hides; Redact removes). Returns ``[]`` on cancel."""
        selection = self.thumbs.selected_rows()
        others = [r for r in selection if r != page_index]
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Crop pages")
        box.setText(
            "Crop to the dragged area?\n\nEverything outside it is hidden, not removed — use "
            "Redact to remove content permanently. Remove Crop restores the full page any time."
        )
        this_btn = box.addButton("This Page", QMessageBox.ButtonRole.AcceptRole)
        sel_btn = (
            box.addButton(f"Selected Pages ({len(others) + 1})", QMessageBox.ButtonRole.AcceptRole)
            if others
            else None
        )
        all_btn = box.addButton("All Pages", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(this_btn)
        await ask(box)
        clicked = box.clickedButton()
        if clicked is this_btn:
            return [page_index]
        if sel_btn is not None and clicked is sel_btn:
            return sorted({page_index, *selection})
        if clicked is all_btn:
            return list(range(self.vdoc.page_count))
        return []

    def _remove_crop(self) -> None:
        """View ▸ Remove Crop: restore the selected pages — or the current page — to the full
        MediaBox (also un-hides a crop the file arrived with). No-op on uncropped pages."""
        rows = self.thumbs.selected_rows() or [self.view.current_page]
        rows = [r for r in rows if 0 <= r < self.vdoc.page_count and self.vdoc.page_is_cropped(r)]
        if rows:
            self._finish_typing()
            self.undo_stack.push(ResetCropCommand(self.vdoc, rows))

    def _delete_rows(self, rows: Sequence[int]) -> None:
        if rows:
            self._finish_typing()
            self.undo_stack.push(DeleteCommand(self.vdoc, rows))

    def _copy_pages(self, rows: Sequence[int] | None = None) -> None:
        rows = rows if rows else self.thumbs.selected_rows()
        self._finish_typing()
        clipboard = []
        for i in rows:
            ref = self.vdoc.ordered[i]
            # Carry the page's per-page edits (rotation + annotations/redactions + crop) on the
            # clipboard so a paste into another document keeps what's on the page.
            clipboard.append((ref, self.vdoc.sources[ref.source_id], self.vdoc.source_needs_password(ref.source_id)))
        if clipboard:
            self._app.page_clipboard = clipboard

    def _cut_pages(self, rows: Sequence[int] | None = None) -> None:
        rows = rows if rows else self.thumbs.selected_rows()
        if not rows:
            return
        self._copy_pages(rows)
        self.undo_stack.push(DeleteCommand(self.vdoc, rows))

    def _paste_pages(self, before_index: int | None = None) -> None:
        payloads = self._app.page_clipboard
        if not payloads:
            return
        before = self._insertion_index() if before_index is None else before_index
        self._finish_typing()
        refs = []
        protected: list[str] = []
        for ref, doc, needs_password in payloads:
            self.vdoc.register_source(ref.source_id, doc)
            refs.append(ref)
            if needs_password:
                protected.append(ref.source_id)
        # A copied page's marks get new IDs; a cut page's keep theirs, as a move should (M112).
        refs = self.vdoc.pages_with_new_ids(refs)
        self.undo_stack.push(InsertCommand(self.vdoc, before, refs, text="Paste pages"))
        self._say_pages_lose_their_password(protected)

    def _say_pages_lose_their_password(self, files: Sequence[str]) -> None:
        """Tell the reader that pages from ``files``, which need a password to open, will be saved
        without one, when this document opens without one (M202).

        A save keeps the lock of the document the pages go into, and ignores theirs (the owner,
        2026-12-07). So their password and their limits are gone from the saved file, and the
        owner asked for the reader to be told when it happens (TC-052, note 1). Said after the
        pages are added: the reader can undo, or set a password before saving.

        What the saved file will have is this document's lock, so the message names this
        document's limits when it has some. It said "without limits" for every target until the
        owner's test TC-052 (P1) saved pages into a file that opens freely and has limits, and the
        saved file kept them. A password set in the Password Protection window does not bring
        back the other file's limits (TC-052, note A), so the message names the limits as well.
        """
        names = [f"“{os.path.basename(name)}”" for name in dict.fromkeys(files)]
        if not names or self.vdoc.password is not None:
            return
        if len(names) == 1:
            which, those, their = f"The pages from {names[0]} are", "That file needs", "that file's"
        else:
            listed = ", ".join(names[:-1]) + f" and {names[-1]}"
            which, those, their = f"The pages from {listed} are", "Those files need", "those files'"
        if self.vdoc.permissions == -1:
            limits = "without limits on printing, copying or changes"
        else:
            limits = f"with this file's limits on printing, copying or changes, not {their}"
        tell(
            self,
            "Pages added",
            f"{which} added. {those} a password to open, and this file does not, so it will save "
            f"them without a password and {limits}. To protect them, set a password and the "
            "limits you want in File ▸ Password Protection… before you save.",
        )

    @starts
    async def _insert_from_file(self) -> None:
        before = self._insertion_index()
        self._finish_typing()
        path = await name_to_open(self, "Insert Pages from PDF", "PDF files (*.pdf)")
        if not path:
            return
        # A file that needs a password is asked for it, as at open, and a cancelled prompt adds
        # nothing (the owner, 2026-12-07). Before M202 this raised here and added nothing. The
        # saved file keeps this document's lock; the inserted file's lock is ignored.
        try:
            source_id = await unlocked(self, path, partial(self.vdoc.open_source, path))
        except PasswordRequired:
            return
        # The pages bring our marks with them (#493). The file may be a copy of this one, so its
        # marks may arrive with IDs already here (M112).
        refs = self.vdoc.pages_with_new_ids(self.vdoc.source_pages(source_id))
        self.undo_stack.push(InsertCommand(self.vdoc, before, refs, text="Insert pages from file"))
        if self.vdoc.source_needs_password(source_id):
            self._say_pages_lose_their_password([path])

    def _insert_blank_page(self) -> None:
        """Edit ▸ Insert Blank Page (M51): one empty page after the selection — or after the
        current page — sized to match the page it follows (its visible, rotated frame), so a
        landscape scan gets a landscape blank. Undoable like any insert."""
        rows = self.thumbs.selected_rows()
        at = rows[-1] + 1 if rows else min(self.view.current_page + 1, self.vdoc.page_count)
        self._finish_typing()
        if self.vdoc.page_count:
            width, height = self.vdoc.page_visible_size(max(0, at - 1))
        else:
            width, height = 612.0, 792.0  # empty document — US Letter
        source_id = self.vdoc.open_blank_source(width, height)
        # Land the reader on the page they just made (#288). Without this the current row was a bare
        # integer that survived the rebuild, so after inserting it pointed at a *different* page than
        # it did before — and the new one was off-screen.
        #
        # **Both halves, or the two disagree** (owner, 2026-08-26). `_note_edit_on` is the M59.9 hook
        # and moves the sidebar marker, but it travels through `PdfView.set_current_page`, which is
        # deliberately *non-scrolling* — its whole purpose is to let the highlight follow a mark made
        # on a page that is not under the viewport. Right for an annotation; wrong here, and it left
        # the sidebar pointing at the new page while the main view still showed the one it was
        # inserted from. An insert is a "take me there" gesture, so the view goes too — after the
        # push, which is when the new page exists in the layout.
        self._note_edit_on(at)
        self.undo_stack.push(
            InsertCommand(self.vdoc, at, [PageRef(source_id, 0)], text="Insert blank page")
        )
        self.view.goto_page(at)

    def _duplicate_pages(self, rows: Sequence[int] | None = None) -> None:
        """Edit ▸ Duplicate Pages (M51): copies of the selected pages — or the current page —
        spliced in right after the last of them. The copies are the same frozen PageRefs, so they
        carry the pages' per-page edits (rotation / crop / annotations); the object-level copy
        happens at materialise, like every insert. One undo step."""
        rows = rows if rows else (self.thumbs.selected_rows() or [self.view.current_page])
        rows = sorted({r for r in rows if 0 <= r < self.vdoc.page_count})
        if not rows:
            return
        self._finish_typing()
        # The copies' marks get new IDs (M112): an ID names one mark in the document.
        refs = self.vdoc.pages_with_new_ids(self.vdoc.ordered[i] for i in rows)
        label = "Duplicate page" if len(refs) == 1 else f"Duplicate {len(refs)} pages"
        self.undo_stack.push(InsertCommand(self.vdoc, rows[-1] + 1, refs, text=label))

    def _on_files_dropped(self, paths: Sequence[str], before_index: int) -> None:
        """PDF(s) and/or image(s) dragged from Explorer onto the Pages panel — insert at the drop
        slot. An image (M35) is converted to a one-page PDF source; a PDF opens as-is."""
        start(self._insert_dropped(paths, before_index))

    async def _insert_dropped(self, paths: Sequence[str], before_index: int) -> None:
        refs: list[PageRef] = []
        protected: list[str] = []
        for path in paths:
            try:
                if os.path.splitext(path)[1].lower() in IMAGE_EXTENSIONS:
                    source_id = self.vdoc.open_image_source(path)  # raster image → 1-page PDF source
                else:
                    # Raises on a non-PDF / unreadable file. A file that needs a password is asked
                    # for it, as Insert Pages from PDF asks (M202).
                    source_id = await unlocked(self, path, partial(self.vdoc.open_source, path))
            except PasswordRequired:
                continue  # the prompt was cancelled: nothing to report
            except Exception as exc:  # noqa: BLE001 — report the bad file and go on with the rest
                await say(self, "Insert file", f"Could not open {os.path.basename(path)}:\n{exc}",
                          QMessageBox.Icon.Warning)
                continue
            refs.extend(self.vdoc.source_pages(source_id))  # with our marks (#493)
            if self.vdoc.source_needs_password(source_id):
                protected.append(path)
        if refs:
            refs = self.vdoc.pages_with_new_ids(refs)   # as Insert Pages from PDF (M112)
            label = "Insert dropped file" if len(paths) == 1 else f"Insert {len(paths)} dropped files"
            self.undo_stack.push(InsertCommand(self.vdoc, before_index, refs, text=label))
            self._say_pages_lose_their_password(protected)

    def _view_context_menu(self, scene_pt: QPointF) -> QMenu | None:
        """Build the view's right-click menu from the hit state under the cursor (M46): the verbs
        for our annotation / the live text selection / the link at ``scene_pt``, else the bare-page
        navigation set. Exec'd by ``PdfView.contextMenuEvent``; returned unexec'd so tests can
        assert contents. Later milestones hang their situational verbs here (paste object M59,
        extract M51)."""
        menu = QMenu(self)
        # Our annotation under the cursor → Remove (pre-M46 behaviour, now routed here). First:
        # the most specific hit wins, and Remove must stay reachable over a selection.
        hit = self._overlay.annotation_at(scene_pt) if self._overlay else None
        if hit is not None:
            page_index, annot = hit
            # Free-placed marks are copyable (M59); the text-anchored marks + redactions are not
            # (they belong to the text under them). The R4 content marks (M62) are free-placed too
            # — they already select, move, resize and Ctrl+C/X/V through the same object code — so
            # they list the same verbs here. Sourced from the overlay's own object-type tuple rather
            # than a second hand-written list, which is what let stamps fall off this menu while
            # working everywhere else.
            # …except a page-blanketing mark (a watermark), which is not a free-placed object: it
            # has nowhere to be moved to and is deliberately not grabbable (see `covers_page`), so
            # offering Copy / Cut / z-order on it would be chrome for verbs that do nothing. Its
            # right-click menu is just Remove — which is also its only removal path, the click that
            # would select it having been given back to text selection.
            page_wide = self._overlay is not None and \
                self._overlay.covers_page(page_index, annot)
            if isinstance(annot, (TextBox,) + OBJECT_TYPES) and not page_wide:
                # Right-clicking a free-placed mark selects it, so the verbs below (and the
                # z-order shortcuts) have an unambiguous target and you can *see* what you're
                # acting on. Right-clicking a member of a group leaves the group intact — that's
                # how you raise several marks at once.
                if self._overlay is not None and not any(
                    mark is annot for _p, mark in self._overlay.selected_objects
                ):
                    self._overlay.select_object(page_index, annot)
                # Copy/Cut act on the whole group when the clicked mark is part of it (M59.12),
                # so the labels count what will actually move.
                target = self._clipboard_target(hit)
                n = len(target[1]) if target else 1
                menu.addAction(self._object_label("Copy", n), lambda: self._copy_object(hit))
                menu.addAction(self._object_label("Cut", n), lambda: self._cut_object(hit))
                menu.addSeparator()
                # Z-order (M59.8) — the shared window actions, so their shortcuts show here (this
                # menu is their discovery path). Each is disabled at the end it's already at, so
                # the menu only offers what would actually change something.
                current = self.vdoc.ordered[page_index].annotations
                selected = [mark for _p, mark in self._overlay.selected_objects] \
                    if self._overlay else [annot]
                for key in ("front", "forward", "backward", "back"):
                    action = self._a_z_actions[key]
                    action.setEnabled(reorder_marks(current, selected, key) != current)
                    menu.addAction(action)
                menu.addSeparator()
            # A right-clicked **text markup** gets Preview's change set (M76/M76.1): the three
            # layer swatch rows — recolour / add / remove highlight · underline · strikeout on
            # the same words through the merge machinery. The rows are the whole menu: each row's
            # slashed dot removes its layer, so the generic "Remove <noun>" below would be the
            # same verb under a second wording (the duplication the owner reported).
            if isinstance(annot, (Highlight, Underline, Strikeout)):
                self._markup_layer_menu(menu, page_index, annot)
                self._note_menu_entries(menu, page_index, annot)
                return menu
            # `mark_noun` already names every free-placed mark for the undo labels; deferring to it
            # keeps one vocabulary in the app and means a new descriptor gets a real name here
            # instead of the generic fallback (which is what a stamp used to get).
            # A mark covering the whole page is a watermark whichever side of the content it is on
            # — that is what the user called for and what they will look for to remove. Keying this
            # on `under` broke the moment `under` stopped being the whole-page default (M69.5).
            noun = "watermark" if page_wide else mark_noun(annot)
            label = {
                "Highlight": "Remove highlight",
                "Underline": "Remove underline",
                "Strikeout": "Remove strikeout",
                "Redaction": "Remove redaction",
            }.get(type(annot).__name__) or f"Remove {noun}"
            menu.addAction(label, lambda: self._overlay.remove(page_index, annot))
            return menu
        # A **foreign** annotation — one another tool wrote (M66). Checked after our own marks, so
        # an editable mark the user just placed wins over a foreign one it happens to sit on, and
        # before the text-selection verbs, keeping the stated "most specific hit wins" rule.
        foreign = (self._overlay.foreign_annotation_at(scene_pt)
                   if self._overlay else None)
        if foreign is not None:
            page_index, mark = foreign
            self._overlay.outline_foreign(page_index, mark)  # show what will be deleted
            says = self._texts_under_icon(page_index, mark)
            if says:
                menu.addAction("Copy Comment Text", lambda: QGuiApplication.clipboard().setText(says))
            menu.addAction(f"Delete {mark.label}",
                           lambda: self._delete_foreign_annotation(page_index, mark))
            return menu
        # A live text selection → its verbs. Highlight/Redact Selection apply now to what is
        # selected — unlike the toolbar's armed one-shot tools, which select-then-apply.
        if self._text_selection is not None and self._text_selection.selected_words():
            menu.addAction(self._a_copy_text)
            menu.addSeparator()
            menu.addAction("Highlight Selection", self._highlight_selection)
            menu.addAction("Underline Selection", self._underline_selection)
            menu.addAction("Strike Out Selection", self._strikeout_selection)
            menu.addAction("Redact Selection", self._redact_selection)
            return menu
        if self._link_nav is not None:
            dest = self._link_nav.link_at(scene_pt)
            if dest is not None:
                menu.addAction(f"Go to Page {dest + 1}", lambda: self.view.goto_page(dest))
                return menu
            uri = self._link_nav.uri_at(scene_pt)
            if uri is not None:
                # A web link now has two verbs (M149): open it, the way a click does, or copy the
                # address and stay in the app. A URI of any other scheme keeps only the copy — the
                # menu offers exactly what a click would do, so neither surface can open what the
                # other refuses (``viewer.links.OPENABLE_SCHEMES``). The menu shows the address, so its Open Link
                # does not ask (M236).
                if openable_uri(uri) is not None:
                    from ui.link_question import in_one_line

                    address = in_one_line(uri, menu.fontMetrics())
                    menu.addAction(address.replace("&", "&&")).setEnabled(False)   # one "&" underlines a letter
                    menu.addSeparator()
                    menu.addAction("Open Link", lambda: self._open_external_link(uri, address_shown=True))
                menu.addAction("Copy Link Address",
                               lambda: QGuiApplication.clipboard().setText(uri))
                return menu
        # Bare page (or the gap between pages — these verbs are view-level, so no dead zone):
        # routes the same QAction objects as the View menu, so shortcuts show alongside. Paste
        # Object (M59) leads — the one verb that acts *at the clicked spot* (the pasted mark is
        # centred on it); disabled while the object clipboard is empty.
        paste_page, paste_at = self.view.page_and_local_at(scene_pt)
        if paste_page is not None and paste_at is not None:   # both None in the gap between pages
            point = (paste_at.x(), paste_at.y())
            a_paste_obj = menu.addAction(
                self._object_label("Paste", max(1, len(self._app.object_clipboard))),
                lambda: self._paste_object(paste_page, point),
            )
            a_paste_obj.setEnabled(bool(self._app.object_clipboard))
            menu.addSeparator()
        for action in (self._a_fitw, self._a_fitp, self._a_actual):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self._a_rotl)
        menu.addAction(self._a_rotr)
        menu.addSeparator()
        menu.addAction(self._a_goto)
        # The reading modes (M78) ride the bare-page menu too — same QActions as the View menu,
        # so labels / shortcuts / checked-state stay single-sourced.
        menu.addSeparator()
        menu.addAction(self._a_fullscreen)
        menu.addAction(self._a_slideshow)
        menu.addAction(self._a_twopage)
        return menu

    def _build_page_context_menu(self, rows: Sequence[int]) -> QMenu:
        """The Pages-sidebar right-click menu for the selected ``rows`` (M46; M51 adds Duplicate +
        the extract). Built unexec'd so tests can assert contents and trigger actions."""
        menu = QMenu(self)
        a_cut = menu.addAction("Cut", lambda: self._cut_pages(rows))
        a_copy = menu.addAction("Copy", lambda: self._copy_pages(rows))
        a_paste = menu.addAction("Paste", lambda: self._paste_pages(rows[-1] + 1 if rows else None))
        a_delete = menu.addAction("Delete", lambda: self._delete_rows(rows))
        a_dup = menu.addAction("Duplicate", lambda: self._duplicate_pages(rows))
        menu.addSeparator()
        # Same undoable per-page rotation as View ▸ Rotate; rows == the sidebar selection, which
        # is exactly what _rotate_pages acts on.
        a_rotl = menu.addAction("Rotate Left", lambda: self._rotate_pages(-90))
        a_rotr = menu.addAction("Rotate Right", lambda: self._rotate_pages(90))
        menu.addSeparator()
        menu.addAction("Insert Pages from File…", self._insert_from_file)
        menu.addAction("Insert Blank Page", self._insert_blank_page)
        # The selection-scoped extract (M51) — same handler as File ▸ Export ▸ Selected Pages
        # (it reads the sidebar selection, which is exactly these rows).
        a_extract = menu.addAction("Export as PDF…", self._export_selected_pages)
        for a in (a_cut, a_copy, a_delete, a_dup, a_rotl, a_rotr, a_extract):
            a.setEnabled(bool(rows))
        a_paste.setEnabled(bool(self._app.page_clipboard))
        return menu

    def _page_context_menu(self, pos: QPoint) -> None:
        self._build_page_context_menu(self.thumbs.selected_rows()).exec(self.thumbs.mapToGlobal(pos))

    # ---- save (materialize-on-save) ---------------------------------------------

    def _finish_typing(self) -> None:
        """Finish the form answer, text box or note that is still being typed, so that it is a part of the document
        (M241, #722). What writes the document does this first, and so does what asks whether changes may be lost. So
        does what adds, copies or deletes pages, or else the text would go to the page that is in its place then. A
        click elsewhere finishes them too, but the reader need not click: Ctrl+S leaves the keyboard where it is.

        This is a change, so only one page is marked in the sidebar afterwards. Read which pages are marked first."""
        if self._form_filler is not None:
            self._form_filler.commit_pending()
        self._overlay.finish_typing()

    def save(self) -> bool | None:
        """File ▸ Save. ``None`` while KlarPDF still waits for an answer of the reader."""
        return start(self._save())

    def save_as(self) -> bool | None:
        """File ▸ Save As…. ``None`` as in :meth:`save`."""
        return start(self._save_under(self.vdoc.path or ""))

    async def _save(self) -> bool:
        self._finish_typing()
        if self.vdoc.path is None:
            return await self._save_under("")
        if self._watcher.has_changed():  # the file changed on disk since we opened/last synced it
            choice = await self._confirm_overwrite_external()
            if choice == "reload":
                await self._reload_external()
                return False  # reloaded from disk; the in-place Save is superseded
            if choice != "overwrite":
                return False  # cancelled
        if await self._write_to(self.vdoc.path):
            self._watcher.record_current()  # our own write is the new synced state, not a change
            return True
        return self._elsewhere and await self._apply_and_save_as(agreed=True)

    async def _apply_and_save_as(self, *, agreed: bool = False) -> bool:
        """Apply and Save As… in Find and Redact, and in the question before a save. The reader asks for the marks to be
        applied, so those of another program are too, also when there are no others. ``agreed``: the reader has read
        the question, and is not asked again."""
        name = os.path.splitext(self.vdoc.path)[0] if self.vdoc.path else "Untitled"
        return await self._save_under(f"{name}-redacted.pdf", redact=True, agreed=agreed)

    async def _save_under(self, suggested: str, *, redact: bool = False, agreed: bool = False) -> bool:
        """Ask for a name, and save the document there."""
        self._finish_typing()
        path, _kind = await name_to_save(self, "Save PDF As", suggested, "PDF files (*.pdf)")
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        if self._is_open_elsewhere(path):
            return False
        if not await self._write_to(path, redact=redact, agreed=agreed):
            return self._elsewhere and await self._apply_and_save_as(agreed=True)
        old = self.path
        self.vdoc.path = self.path = path
        self._app.rename_window(old, path, self)
        self.thumbs.source_key = normalize_path(path)  # re-key for cross-window drag/drop
        self._watcher.watch(path)  # follow the new file; its signature is now the synced state
        self.setWindowTitle(f"{os.path.basename(path)} — KlarPDF[*]")
        return True

    async def _write_to(self, target_path: str, *, redact: bool = False, agreed: bool = False) -> bool:
        """Materialize to a temp file in the same directory, then atomically os.replace it in (``_put_in_place``).

        A save that applies **any** redaction is a *point of no return*: the redaction is destructive
        in the output, but the in-memory sources still hold the original bytes, so removing the
        redaction (right-click Remove, or undo) and re-saving could otherwise resurrect the removed
        content — and a redaction can be removed in any document that holds it, including one that
        received the page by drag/paste. We confirm first, and after writing reload from the clean
        file + clear the undo history, so the secret is gone from disk *and* memory.

        An R4 **content mark** (stamp / signature / watermark, M61) commits on the same path for a
        different reason: it bakes into the page content stream and leaves nothing author-tagged to
        read back, so a model copy surviving the save would bake a *second* mark on the next one.

        ``redact``: apply the marks for redaction that the file holds, also when the reader made none. ``agreed``: the
        reader has said yes to that already. They are asked all the same when it is the file that is open (M216.11).
        """
        self._applied, self._elsewhere = None, False
        redacting, stamping = redact or self.vdoc.has_redactions(), self.vdoc.has_content_marks()
        if redacting:
            self._applied = await self._apply_marks(target_path, agreed=agreed)
            saved = self._applied is not None
        else:
            def make(tmp: str) -> bool:
                with busy():
                    PyMuPDFEngine().materialize(self.vdoc, tmp)
                return True

            if stamping and (not await self._confirm_stamps() or self._is_open_elsewhere(target_path)):
                return False
            saved = self._put_in_place(target_path, make, failed="Save failed") is not None
        if not saved:
            return False
        self.undo_stack.setClean()
        if redacting and self.find_bar.isVisible():
            self.find_bar.hide_bar()   # the panel opens with its message
        if redacting or stamping:
            # Drop the un-redacted bytes from memory + clear undo so nothing can be brought back
            # into a leak. Same reload-in-place path as Revert.
            self._reset_to_file(target_path)
        if self._applied is not None:
            self.redact_panel.show_done(self._applied, show=self._chrome_state is None)
            if self._chrome_state is not None:   # in full screen, the panel waits
                self._chrome_state["redact"] = True
        return True

    async def _apply_marks(self, path: str, *, agreed: bool) -> Done | None:
        """Ask the reader, and write the document to ``path`` with its marks applied. ``None`` if they do not agree, or
        if it fails. ``_elsewhere`` then says whether they want a file of another name."""
        from ui.redaction_question import RedactionQuestion

        try:
            marks = MarksToApply(self.vdoc, self.view)
        except Exception as exc:  # noqa: BLE001 — say that any failure stopped the save
            self._say_failed("Save failed", path, exc)
            return None
        with marks:
            replaces = self._is_the_open_file(path)
            if replaces or not agreed:
                answer = await ask(RedactionQuestion(self, marks_in(self.vdoc), marks.said, path, replaces=replaces,
                                                     stamps=self.vdoc.has_content_marks()))
                self._elsewhere = answer == RedactionQuestion.ELSEWHERE
                if answer != QDialog.DialogCode.Accepted or self._is_open_elsewhere(path):
                    return None
            return self._put_in_place(path, marks.write, failed="Save failed")

    def _is_open_elsewhere(self, path: str) -> bool:
        """Whether another window has the file ``path`` open. Then it cannot be saved there, and this says so: KlarPDF
        would have two windows for one file, and each would undo what the other saved (M240.1)."""
        other = self._app.window_for_key(normalize_path(path))
        if other is None or other is self:
            return False
        name = os.path.basename(path)
        tell(self, "The file is open",
             f"“{name}” is open in another window, so this document cannot be saved under that name.\n\nNothing was "
             "saved. Choose another name, or close the other window first.", QMessageBox.Icon.Warning)
        return True

    def _is_the_open_file(self, path: str) -> bool:
        return self.vdoc.path is not None and normalize_path(path) == normalize_path(self.vdoc.path)

    def _say_failed(self, title: str, path: str, why: Exception) -> None:
        """Say that ``path`` was not written, and why. A check of the new file can be what stopped it."""
        said = f"“{os.path.basename(path)}” was not saved.\n\n{_why_not_written(why, path)}"
        if isinstance(why, NotRedacted):
            said = ("KlarPDF checked the new file and removed it again, because the redaction is not right in it.\n\n"
                    f"{why}\n\nNothing was saved. The marks are still on the pages.")
        elif isinstance(why, NotClean | StillThere):
            said = ("KlarPDF checked the new file and removed it again, because something is still in it that should "
                    f"be gone.\n\n{why}\n\nNothing was saved.")
        tell(self, title, said, QMessageBox.Icon.Critical)

    # ---- export (a derived copy, not the editable document) ---------------------

    def _export_pdf(self, path: str, write: Callable[[str], _Written]) -> _Written | None:
        """Export Selected Pages and Reduced Size: ``write`` a file of its own to ``path``. Each is a *derived* artifact
        like Print: the working document's path, undo history and file watcher are untouched.

        Returns the write's result on success, else ``None`` — so a caller can report on the written file. When it is
        the file that is open, the caller asks afterwards whether to load it again, as for any other change on the disk
        (``_prompt_external_change``)."""
        def make(tmp: str) -> _Written:
            with busy():
                return write(tmp)

        return self._put_export_in_place(path, make)

    async def _ask_where(self, title: str, default_tag: str) -> str | None:
        """Ask for the file that an export writes. The name it suggests is that of the document, and ``default_tag``."""
        self._finish_typing()
        default = self.vdoc.path or ""
        if default:
            base, _ext = os.path.splitext(default)
            default = f"{base} ({default_tag}).pdf"
        path, _kind = await name_to_save(self, title, default, "PDF files (*.pdf)")
        if not path:
            return None
        return path if path.lower().endswith(".pdf") else f"{path}.pdf"

    def _put_in_place(self, path: str, make: Callable[[str], _Written | None], *, failed: str = "Export failed"
                      ) -> _Written | None:
        """``make`` a file in the folder of ``path``, and give it that name when it is complete. A file that is there
        stays as it was when that fails, or when ``make`` gives ``None`` because the reader did not agree. A message
        with the title ``failed`` says why it failed. The folder can be what refuses the new file (#697)."""
        try:
            tmp = new_file_beside(path)
            try:
                made = make(tmp)
                if made is not None:
                    atomic_replace(tmp, path)
                return made
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        except Exception as exc:  # noqa: BLE001 — report any failure; an existing target is left intact
            self._say_failed(failed, path, exc)
            return None

    def _put_export_in_place(self, path: str, make: Callable[[str], _Written | None]) -> _Written | None:
        """An export can replace a file that is open, in this window or in another one. That window then says that
        KlarPDF has replaced its file, and not that another program did."""
        made = self._put_in_place(path, make)
        shows_it = self if self._is_the_open_file(path) else self._app.window_for_key(normalize_path(path))
        if made is not None and shows_it is not None:
            shows_it._watcher.record_export()
        return made

    @starts
    async def _export_flattened_pdf(self) -> None:
        """Export → Flattened PDF… (M218.3): a final copy, in which what the pages show of the fields and annotations is
        a part of the pages. The document in the window stays as it is. When the reader replaces the file that is open,
        the window shows the new file (``flatten-open-file`` in ``docs/redaction-scope.md``)."""
        from ui.flatten_message import AfterFlatten
        from ui.redaction_question import FlattenQuestion

        if await self._marks_come_first():
            return
        path = await self._ask_where("Export Flattened PDF", "flattened")
        if path is None:
            return
        try:
            copy = ToFlatten(self.vdoc)
        except Exception as exc:  # noqa: BLE001 — say that any failure stopped the export
            self._say_failed("Export failed", path, exc)
            return
        with copy:
            if copy.said is not None and not await ask(FlattenQuestion(self, copy.said, path)):
                return
            flattened = self._put_export_in_place(path, copy.write)
        if flattened is None:
            return
        if self._is_the_open_file(path):
            self._reset_to_file(path)
        await ask(AfterFlatten(self, flattened, path))

    @starts
    async def _export_sanitized_pdf(self) -> None:
        """Export → Sanitized PDF… (M219.6): a copy without what the file holds and its pages do not show. A panel lists
        that first, by kind, and the reader chooses the kinds. It takes the place of Find and Redact, which comes back
        when it is closed (the owner, 2026-12-31)."""
        if await self._marks_come_first():
            return
        self._finish_typing()
        if self.redact_panel.isVisible():
            self.redact_panel.hide()
            self._back_to_redact = True
        self.sanitize_panel.open()

    def _on_sanitize_closed(self) -> None:
        if self._back_to_redact:
            self._back_to_redact = False
            self.redact_panel.show()

    @starts
    async def _write_sanitized(self) -> None:
        """Sanitize and Save As…. The document in the window stays as it is. When the reader replaces the file that is
        open, the window shows the new file, as with Flattened PDF."""
        panel = self.sanitize_panel
        path = await self._ask_where("Export Sanitized PDF", "sanitized")
        if path is None or not panel.is_ready():   # a text that was still being typed is a change
            return
        done = self._put_export_in_place(path, lambda tmp: panel.write(tmp, replaces=self._is_the_open_file(path)))
        if done is None:
            panel.nothing_written()
            return
        if self._is_the_open_file(path):
            self._reset_to_file(path)
        panel.show_done(done, path)

    @starts
    async def _export_selected_pages(self) -> None:
        """Export → Selected Pages as PDF… (M51): the selected pages — or the current page when
        nothing is selected — extracted object-level into a new, still-editable PDF (text layer /
        forms / our annotations carried; origin bookmarks + internal links remapped)."""
        from klarpdf.model.export import export_selected_pages

        if await self._marks_come_first():
            return
        indices = self.thumbs.selected_rows() or [self.view.current_page]

        def write(tmp: str) -> bool:
            export_selected_pages(self.vdoc, indices, tmp)
            return True

        path = await self._ask_where("Export Selected Pages", "extracted")
        if path is not None and self._export_pdf(path, write):
            self._prompt_external_change()

    @starts
    async def _export_reduced_pdf(self) -> None:
        """Export → Reduced Size PDF… (M52): the lossy tier — images downsampled + re-encoded
        JPEG at the chosen preset/custom dpi & quality, fonts subset — reporting the **actual**
        before → after sizes. Overwriting the original goes through the guard below with
        permanent-quality-loss wording; by default the original is untouched."""
        from klarpdf.model.export import export_reduced_pdf
        from ui.reduce_dialog import ReduceSizeDialog, human_size

        if await self._marks_come_first():
            return
        dialog = ReduceSizeDialog(self)
        if not await ask(dialog):
            return
        dpi, quality = dialog.chosen()
        path = await self._ask_where("Export Reduced Size PDF", "reduced")
        if path is None or not await self._confirm_reduce_overwrite(path):
            return
        sizes = self._export_pdf(path, lambda tmp: export_reduced_pdf(self.vdoc, tmp, dpi, quality))
        if sizes is None:
            return
        before, after = sizes
        if after < before:
            percent = round(100 * (before - after) / before)
            message = f"Reduced from {human_size(before)} to {human_size(after)} (−{percent}%)."
        else:  # honesty over cheerleading: recompression can lose nothing worth having
            message = (
                f"The reduced copy is {human_size(after)} — no smaller than a plain save "
                f"({human_size(before)}). This document has little image data to recompress."
            )
        await say(self, "Reduced Size PDF", message)
        self._prompt_external_change()

    async def _confirm_reduce_overwrite(self, path: str) -> bool:
        """The reduced export chose the **original file** as its target: confirm with the
        permanent-quality-loss wording (any other target needs no guard — the original is
        untouched by default)."""
        if not self._is_the_open_file(path):
            return True
        return await choose(
            self, "Replace the original?",
            "This will overwrite the original file with the reduced copy. The removed image "
            "detail is permanently lost — the full-quality original will be gone.\n\n"
            "Replace it?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Save

    @starts
    async def _export_images(self) -> None:
        """Export → Image (M36): rasterise the selected page(s) — or the current page when nothing
        is selected — to PNG / JPEG at a chosen DPI, one file per page. Edits-aware like the flatten
        export (each image shows the annotations / fills a Save would write); a side
        artifact that leaves the working document untouched. To export every page, select all in the
        Pages sidebar (Ctrl+A) first."""
        if await self._marks_come_first():
            return
        indices = self.thumbs.selected_rows() or [self.view.current_page]
        self._finish_typing()   # this takes the marks off the other pages in the sidebar
        default = ""
        if self.vdoc.path:
            default = os.path.splitext(self.vdoc.path)[0] + ".png"
        path, selected = await name_to_save(self, "Export Image", default, "PNG image (*.png);;JPEG image (*.jpg)")
        if not path:
            return
        # Make the extension agree with the chosen filter, so the format is unambiguous.
        jpeg = "jpg" in selected.lower() or path.lower().endswith((".jpg", ".jpeg"))
        if jpeg and not path.lower().endswith((".jpg", ".jpeg")):
            path += ".jpg"
        elif not jpeg and not path.lower().endswith(".png"):
            path += ".png"
        # The largest picture that is made takes about 1 GB (M232). A page 200 inches wide has fewer dots for each inch,
        # and a JPEG fewer than a PNG, so the kind of file is asked for first.
        refs = [self.vdoc.ordered[index] for index in indices]
        most = max(1, most_dpi((fitz.Rect(ref.crop_override) if ref.crop_override else self.vdoc.page_of(ref).rect
                                for ref in refs), jpeg=jpeg))
        label = "Resolution (DPI):" if most >= 600 else f"Resolution (DPI), at most {most} for a page this large:"
        dpi = await number(self, "Export Image", label, min(150, most), min(36, most), min(600, most))
        if dpi is None:
            return
        try:
            from klarpdf.model.export import export_page_images

            written = export_page_images(self.vdoc, indices, path, dpi=dpi)
        except Exception as exc:  # noqa: BLE001 — report any failure rather than lose the window
            tell(self, "Export failed", str(exc), QMessageBox.Icon.Critical)
            return
        if len(written) > 1:
            tell(self, "Export Image", f"Exported {len(written)} pages to image files.")

    async def _confirm_stamps(self) -> bool:
        """Confirm a save that makes stamps, signatures and watermarks a part of their pages. After it they cannot be
        undone, which is what the reader has to agree to. A save that also applies marks for redaction asks its own
        question, which says this too (:mod:`ui.redaction_question`)."""
        return await choose(
            self, "Bake stamps into the pages?",
            "Saving draws the stamps, signatures and watermarks into the page content. They can no longer be moved "
            "or removed afterwards.\n\nContinue?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Save

    def _reset_to_file(self, path: str, password_provider: PasswordProvider | None = None) -> None:
        """Reload the document from ``path`` in place, dropping all in-memory edits and the undo
        history, then refresh every surface. Shared by the redaction commit (reload from the clean
        output) and Revert (reload from the on-disk original); afterwards the document is clean. When the file does not
        open, nothing has changed."""
        self.vdoc.reload_from_file(path, password_provider)
        # The text may differ on the same pages, so the search runs again (#553), once: in
        # _on_doc_changed, when clearing the history runs it, or below when the history was empty.
        self._search.file_reloaded()
        self.redact_panel.file_reloaded()
        self.sanitize_panel.file_reloaded()
        self.undo_stack.clear()        # empties history; an empty stack is clean → title * clears
        # After a reload-in-place, memory matches disk by definition — resync the watcher here, in
        # the one shared place. Revert previously skipped this: reverting while the file had also
        # changed on disk loaded the current bytes yet kept nagging "changed on disk".
        self._watcher.record_current()
        self._text_selection.clear()
        self.view.reload()
        self.find_bar.refresh_after_edit()
        self.redact_panel.document_changed()
        self.sanitize_panel.document_changed()
        self.thumbs.populate()
        self._foreign_presence.clear()  # fresh bytes: the per-source-page foreign scan is stale
        self._mount_sidebar()  # the freshly-read file may have gained or lost outline / marks

    def revert(self) -> None:
        """Discard all in-memory edits and reload the document from its on-disk file (M23).

        Behind a confirm because it throws away unsaved changes and clears the undo history (it
        cannot itself be undone). No-op for an untitled or already-clean document — the menu action
        is disabled in both of those cases."""
        if self.vdoc.path is None or self.undo_stack.isClean():
            return
        self._finish_typing()   # a text box that stays open would be on a page that may be gone
        start(self._revert(self.vdoc.path))

    async def _revert(self, path: str) -> None:
        if await self._confirm_revert():
            await self._load_again(path)

    async def _load_again(self, path: str) -> bool:
        """Show what the file holds now, and drop all changes. Another program can have put any file there. It can need
        another password, which locks this document while KlarPDF asks for it. When it does not open, the document
        stays as it is, and this gives False."""
        from app import unopenable_reason  # local import avoids a cycle at module load

        try:
            await unlocked(self, path, partial(self._reset_to_file, path))
        except PasswordRequired:
            return False
        except (OSError, RuntimeError) as exc:
            tell(self, "Can't open document",
                 f"“{os.path.basename(path)}” can't be opened. Keeping your version.\n\n{unopenable_reason(exc)}",
                 QMessageBox.Icon.Warning)
            return False
        return True

    async def _confirm_revert(self) -> bool:
        return await choose(
            self, "Revert to saved",
            f"Discard all changes to {os.path.basename(self.path)} and reload the saved "
            f"file?\n\nThis cannot be undone.",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    # ---- external on-disk change (M24) ------------------------------------------

    def _check_external_change(self) -> None:
        """Watcher signal / window-activation entry point. Prompt only while we are the visible,
        active window — a change noticed in the background waits until the user returns to this
        window. The visibility check matters: ``close()`` hides a window without destroying it, and
        a lingering closed window must never raise this prompt (nobody can "return" to it — and
        offscreen, a stray activation event on one turned the modal into a test-suite deadlock).

        It also waits while the window asks something else (M240.1), and looks again when that is answered."""
        if not self.isVisible() or not self._watcher.has_changed():
            return
        if (dialog := dialog_of(self)) is not None:
            dialog.finished.connect(self._check_external_change_soon)
        elif self.isActiveWindow():
            self._prompt_external_change()

    def _check_external_change_soon(self) -> None:
        """A moment later, when the answer to a dialog that closes now has taken effect."""
        QTimer.singleShot(0, self, self._check_external_change)

    def _prompt_external_change(self) -> None:
        if self._watcher.has_changed():
            start(self._ask_to_reload())

    async def _ask_to_reload(self) -> None:
        self._finish_typing()
        if await self._confirm_external_reload():
            await self._reload_external()
        else:
            self._watcher.record_current()  # Keep: acknowledge so we stop nagging

    async def _reload_external(self) -> None:
        if not os.path.exists(self.path):
            tell(self, "File changed on disk",
                 f"{os.path.basename(self.path)} no longer exists on disk. Keeping your version.",
                 QMessageBox.Icon.Warning)
            self._watcher.record_current()  # acknowledge the removal so we stop nagging
            return
        if not await self._load_again(self.path):   # when it does, this resyncs the watcher too
            self._watcher.record_current()

    async def _confirm_external_reload(self) -> bool:
        """Reload from disk (True) vs Keep my version (False) when the file changed under us."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("File changed on disk")
        text = self._what_changed()
        if not self.undo_stack.isClean():
            text += "\n\nReloading will discard your unsaved changes."
        box.setText(text + "\n\nReload it from disk?")
        reload_btn = box.addButton("Reload", QMessageBox.ButtonRole.AcceptRole)
        keep_btn = box.addButton("Keep My Version", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep_btn if not self.undo_stack.isClean() else reload_btn)
        await ask(box)
        return box.clickedButton() is reload_btn

    def _what_changed(self) -> str:
        name = os.path.basename(self.path)
        return (f"KlarPDF has replaced {name} with the file that you exported." if self._watcher.is_our_export() else
                f"{name} has been modified by another program.")

    async def _confirm_overwrite_external(self) -> str:
        """Before an in-place Save when the file changed on disk: 'overwrite' / 'reload' / 'cancel'."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("File changed on disk")
        box.setText(f"{self._what_changed()}\n\nSaving now will overwrite that file.")
        overwrite_btn = box.addButton("Overwrite", QMessageBox.ButtonRole.DestructiveRole)
        reload_btn = box.addButton("Reload", QMessageBox.ButtonRole.AcceptRole)
        cancel_btn = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel_btn)
        await ask(box)
        clicked = box.clickedButton()
        if clicked is overwrite_btn:
            return "overwrite"
        if clicked is reload_btn:
            return "reload"
        return "cancel"

    # ---- view-state persistence + close prompt ----------------------------------

    @staticmethod
    def _open_geometry(avail: QRect, width: int, frame_w: int, frame_h: int, title_bar: int) -> QRect:
        """Window content rect: the **full available height** of the screen, ``width`` clamped to the
        screen, **centred horizontally**, anchored so the window *frame* fills the height and stays
        on-screen. ``frame_w`` / ``frame_h`` / ``title_bar`` are the window-decoration sizes — the
        content is shortened by the frame and dropped by the title-bar height, so the title bar sits
        at the top of the available area and the bottom border at the bottom."""
        min_w, min_h = MIN_WINDOW_SIZE  # the same floor the window itself refuses to go below
        w = max(min_w, min(width, avail.width() - frame_w))
        h = max(min_h, avail.height() - frame_h)
        x = avail.x() + (avail.width() - w) // 2  # symmetric side borders → centring content centres the frame
        y = avail.y() + title_bar
        return QRect(x, y, w, h)

    def _place_window(self) -> None:
        """Size + position the window at full screen height, default width, centred horizontally —
        done **before** the window is shown, so it maps directly at its final geometry (no post-show
        resize jump / flicker). The native frame isn't realised yet, so use a typical title-bar /
        border allowance for the decoration sizes.

        The size and place that the window had before are not remembered, by the owner's decision
        (PLAN.md, Viewer).

        Open on the screen **under the cursor** — where the user just double-clicked in Explorer, or
        is working — so a launch from a second monitor opens there, not on the primary. (Before the
        window is shown ``self.screen()`` only ever reports the primary screen, which is why the
        placement was being forced onto it.)"""
        screen = (
            QGuiApplication.screenAt(QCursor.pos())
            or self.screen()
            or QGuiApplication.primaryScreen()
        )
        if screen is None:
            self.resize(1000, 800)
            return
        self.setGeometry(self._open_geometry(screen.availableGeometry(), 1000, 16, 39, 31))

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Catch a window the window system made too small, and schedule it back up (#358)."""
        super().resizeEvent(event)
        floor = self._smallest_allowed()
        if self.size() != self.size().expandedTo(floor):  # short in either direction
            self._min_size_timer.start(_MIN_SIZE_SNAP_MS)

    def _smallest_allowed(self) -> QSize:
        """:data:`MIN_WINDOW_SIZE`, never larger than the screen it is on.

        A minimum bigger than the available area is a window that cannot satisfy it, and pushing it
        back up forever is the one way this guard could misbehave on hardware nobody here has. The
        clamp costs a line and removes that possibility.
        """
        floor = QSize(*MIN_WINDOW_SIZE)
        screen = self.screen() or QGuiApplication.primaryScreen()
        return floor.boundedTo(screen.availableSize()) if screen is not None else floor

    def _snap_to_minimum_size(self) -> None:
        self.resize(self.size().expandedTo(self._smallest_allowed()))

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._initialized:
            return
        self._initialized = True
        # The window is already at its final geometry (set pre-show); now do the first render once,
        # at Fit Page, at the remembered page. No fit/resize happens after the first
        # paint, so there's no flicker.
        self.view.open_at(self._settings.get_doc_state(self.path))
        # Seed the sidebar's you-are-here marker. `open_at` now announces the restored page (M91.4),
        # so the row is already current by here — but a **selection** marker is what "the page is not
        # selected" described (M85), and `set_current` deliberately leaves an *empty* selection alone
        # rather than inventing one. This is that one marker, not a second copy of the highlight.
        self.thumbs.mark_open_page(self.view.current_page)

    async def _confirm_discard(self) -> QMessageBox.StandardButton:
        return await choose(
            self, "Unsaved changes", f"Save changes to {os.path.basename(self.path)} before closing?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save, QMessageBox.Icon.Question,
        )

    async def _may_close(self) -> bool:
        """Ask what has to be asked before the window closes. ``True`` if it can."""
        if not await self.sanitize_panel.may_close("document"):
            return False
        self._finish_typing()
        if self.undo_stack.isClean():
            return True
        choice = await self._confirm_discard()
        if choice != QMessageBox.StandardButton.Save:
            return choice == QMessageBox.StandardButton.Discard
        if not await self._save():
            return False
        if self._applied is not None:   # its message is in the panel, which closes with the window
            self.redact_panel.clear()
            from ui.redaction_message import AfterClosing

            await ask(AfterClosing(self, self._applied, self.path, self.vdoc.password))
        return True

    def _close_now(self, may: bool) -> None:
        if may:
            self._may_go = True
            self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        # While KlarPDF asks, the window stays open. It closes itself when the reader has answered.
        if not self._may_go and not start(self._may_close(), later=self._close_now):
            event.ignore()
            return
        # Persist the per-document page / rotation (to resume on reopen). Window size + position are
        # intentionally not remembered — every launch opens centred at Fit Page (see showEvent).
        self._settings.set_doc_state(self.path, self.view.view_state())
        self.view._drop_render_docs()  # release the fresh-opened render copies' file handles
        self.view._cache.release()     # hand this window's entries back to the shared store (M87.2)
        self.thumbs._close_baked()     # release the thumbnails' kept-open edits render, if any
        # Stop a search that is still reading pages. Closing hides the window without destroying
        # it, so its search went on to the last page (TC-056 P2).
        self._search.clear()
        self.redact_panel.clear()
        self.sanitize_panel.clear()
        self._app.forget_window(self.path)
        super().closeEvent(event)
