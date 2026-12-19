"""Find-in-document: ``page.search_for`` highlighting + hit navigation (PLAN.md, Viewer).

:class:`SearchController` collects every hit across the document — each with a **context
snippet** (M47) — paints them, and tracks a "current" hit for next/prev navigation (wrapping),
scrolling each into view. :class:`FindBar` is the small UI (text field + Match case / Whole words
toggles (M75) + prev/next/close + List All) MainWindow shows on Ctrl+F; :class:`SearchResultsPanel`
is the M47 doc-wide hit list
(page + snippet, click-to-jump) that appears only on List All — and is the reviewable-hit-list
surface M64 (search & redact) later extends with checkboxes.

The per-hit text lookups — the snippet, Whole words, and Match case's read of the text under a hit
— all come from :class:`model.page_text.PageText`, which indexes a page once and is shared with the
annotations list. Live typing is debounced (``SEARCH_DEBOUNCE_MS``); both are M78.7/M78.8, and that
module's docstring records why the obvious ``page.get_textbox`` is not used.

**It finds text the page does not show, and says why** (M200, #526). A file can hold text outside
the part of the page a viewer shows, text the page cuts off, and white-on-white text. Other programs
read all three, so Find and Redact always finds them. The find bar finds them when its **Hidden
text** box is ticked (M203, #532). Unticked, it leaves out every match the page does not show at
all, and its count says how many it left out; a match that partly shows is still found. Each hidden
hit says why it cannot be seen: in the bar's count, and on its row in the list. On any other hit,
the bar's count says how many hits are hidden.
:mod:`klarpdf.model.hidden_text` says how a hidden match is told from a shown one. A highlight is
drawn only where it falls on the page, so a hit outside the page shows none.

**A search reads one page at a time** (M205.3, #558). After each page the window handles any
clicks and keys that are waiting, so it stays usable while a search runs. Each page's hits are
added, painted and listed as it is read, and the count grows with them. Next and Previous act at
once on the hits found so far, as they would once the search has ended: the owner's choice
(2026-12-10). Find and Redact can mark only once every page has been read. A new search, or closing
the bar or the window, stops the one before. Not a second thread: PyMuPDF does not support one
(``docs/milestones/M152.md``).

**The find bar's search starts where the reader is** (M206). It reads the page at the top of the
view, then the pages after and before it in turn, outward. The first hit at or below the top of the
view is current. When no page after has one, the closest hit before it is. Hits stay in the order of
the document, so hits found on earlier pages go in above the current one, and its number grows.
Find and Redact reads from page 1, so its rows are only ever added at the end. All of this is the
owner's choice (2026-12-10).

**Closing the find bar keeps its hits** (M205.4). It takes their highlights off the page, and
reopening it shows them again with the same current hit, unless an edit since may have changed
them: then it searches again. A search closed before it ended stops where it is, and carries on
from there when the bar opens again. Both are the owner's choices (2026-12-10).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QHideEvent, QKeyEvent, QPolygonF, QShowEvent
from PySide6.QtWidgets import (
    QAbstractGraphicsShapeItem,
    QCheckBox,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QWidget,
)

from klarpdf.model.hidden_text import (
    CLIPPED,
    NO_INK,
    OUTSIDE,
    Hidden,
    HiddenReason,
    PageMatches,
    search_terms,
)
from klarpdf.model.page_text import PageText, is_tilted
from klarpdf.model.pymupdf_constants import PDF_ANNOT_FREE_TEXT

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Callable

    import pymupdf as fitz

    from klarpdf.model.tuples import Box, Quad, Word
    from viewer.pdf_view import PdfView

_HIT = QColor(255, 235, 59, 90)        # all matches: translucent yellow
_CURRENT = QColor(255, 138, 0, 150)    # current match: stronger orange

#: Why a hit cannot be seen, in a few words for the find bar's count and the list's rows (M200).
_REASON_WORDS: dict[HiddenReason, str] = {
    OUTSIDE: "outside the page",
    CLIPPED: "cut off",
    NO_INK: "white on white or covered",
}

#: The same, in a sentence, for a row's tooltip: the hit wholly hidden, then partly shown.
_REASON_SENTENCES: dict[HiddenReason, tuple[str, str]] = {
    OUTSIDE: ("The file holds this text, but it lies outside the part of the page a viewer shows.",
              "The file holds this text, but part of it lies outside the part of the page a viewer "
              "shows."),
    CLIPPED: ("The file holds this text, but the page cuts it off.",
              "The file holds this text, but the page cuts part of it off."),
    NO_INK: ("The file holds this text, but nothing shows where it is drawn: white on white, "
             "transparent, or covered.",
             "The file holds this text, but nothing shows where part of it is drawn: white on white, "
             "transparent, or covered."),
}


def hidden_label(hidden: Hidden) -> str:
    """A hidden hit in a few words: ``not shown: cut off``, or ``partly shown: cut off`` when part
    of it shows (TC-048 N1)."""
    return f"{'partly shown' if hidden.partly else 'not shown'}: {_REASON_WORDS[hidden.reason]}"

#: Live search-as-you-type is coalesced over this idle gap (ms). Read at call time so tests can
#: set it to 0 for a synchronous search — see :meth:`FindBar._on_text`.
SEARCH_DEBOUNCE_MS = 250

#: A search reads one page at a time, and the window handles clicks and keys between two pages
#: (M205.3, #558). Read at call time, so the tests can turn it off: a search then reads every page
#: before :meth:`SearchController.search` returns. The same code reads each page either way.
SEARCH_IN_STEPS = True


@dataclass
class _Run:
    """A search that has pages left to read (M205.3)."""

    terms: list[str]
    case_sensitive: bool
    whole_word: bool
    include_hidden: bool
    keep_current: bool
    #: The hit that was current before a search run again, to find again: at the end after an edit
    #: (#553), and once its page is read after a change of option (M206.1).
    was: tuple[int, str, int, tuple[tuple[float, ...], ...]] | None
    #: The pages, in the order they are read: from page 1, or outward from the reader (M206).
    pages: list[int]
    #: The pages at the top of the view when the search started, and how far down them the top was,
    #: in points (:meth:`~viewer.pdf_view.PdfView.top_of_view`). No pages for a search from page 1.
    top_pages: range
    top: float
    #: How many of ``pages`` are read.
    read: int = 0
    #: The reader moved to a hit before the search ended, so the search leaves the current hit
    #: alone: it no longer makes the first hit current, or finds the old one again.
    moved: bool = False


def _outward(start: int, count: int) -> list[int]:
    """Pages 0 to ``count`` - 1, outward from ``start``: the page itself, the one after it, the one
    before it, the second after, and so on (M206)."""
    order = [start]
    for distance in range(1, count):
        order += [page for page in (start + distance, start - distance) if 0 <= page < count]
    return order


def _page_of(hit: tuple[int, tuple[Box, ...], str]) -> int:
    return hit[0]


def _rounded(box: Box) -> tuple[float, ...]:
    """A box to compare with another reading of the same text: both give it the same numbers."""
    return tuple(round(v, 2) for v in box)


def _overlay_text_rects(page: fitz.Page) -> list[fitz.Rect]:
    """The page's **text-bearing overlays** — FreeText annotations (typed boxes, ours and foreign)
    and form-field widgets. Search excludes hits landing on these so it returns the page's printed
    *content-stream* text only, the way Preview and Edge do (PLAN §Future enhancements → Direction A):
    a typed text box or a filled field is never a search hit. Markup annotations (highlight /
    underline / strikeout) are deliberately **absent** — they add no text of their own and sit *over*
    real content, so a hit under one is a genuine content hit that must survive."""
    rects = [a.rect for a in (page.annots() or []) if a.type[0] == PDF_ANNOT_FREE_TEXT]
    rects.extend(w.rect for w in (page.widgets() or []))
    return rects


def _center_in_any(box: Box, rects: list[fitz.Rect]) -> bool:
    """Is ``box``'s centre inside any of ``rects``? Centre rather than full containment because a
    FreeText / widget appearance often paints a hair above its ``/Rect`` (the hit box overhangs the
    top), so strict containment would miss it — and the centre is the same test :class:`PageText`
    uses to decide which box owns a character."""
    cx = (box[0] + box[2]) / 2.0
    cy = (box[1] + box[3]) / 2.0
    return any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in rects)


def is_whole_word(words: list[Word], box: Box, tol: float = 0.5) -> bool:
    """Is the hit at ``box`` a whole word rather than part of a longer one? (M64)

    A hit is a whole word when the words it touches do not extend past it on either side. Searching
    "Smith" matches inside "Smithsonian", whose word box runs well beyond the hit — precisely the
    false positive the review step exists to catch, and this toggle to prevent wholesale.

    Words-only, so the answer is purely geometric: punctuation glued to a word cannot be told from
    more word without characters to look at (see :meth:`PageText.is_whole_word`). Callers holding a
    page should use that method directly — the controller below does.
    """
    return PageText(words=words).is_whole_word(box, tol)


class SearchController:
    def __init__(self, view: PdfView) -> None:
        self._view = view
        self._hits: list[tuple[int, tuple[Box, ...], str]] = []   # (page_index, boxes, snippet)
        self._hidden: list[Hidden | None] = []   # why each hit cannot be seen, or None
        # Each hit's outline on each line, tilted with a word drawn at an angle (M208.2).
        self._outlines: list[tuple[Quad, ...]] = []
        self._left_out = 0   # hits the page does not show at all, left out of the list (M203)
        self._pages: list[tuple[str, int, Box | None]] | None = []   # the pages it read (#553)
        self._idx = -1
        self._items: list[QAbstractGraphicsShapeItem] = []
        # Each hit's highlights, one for each line of it on the page, so a new current hit
        # changes two colours rather than painting every hit again (M205.3).
        self._items_of: list[list[QAbstractGraphicsShapeItem]] = []
        # The pages with hits, in the order they were read. The results panel adds each page's rows
        # once, at their place among those it has (M206).
        self._found_on: list[int] = []
        self._query = ""
        # Match case, Whole words and Hidden text, as the last search ran with them (M205.4).
        self._options: tuple[bool, bool, bool] | None = None
        # The highlights are on the page. The find bar takes them off when it closes, and keeps
        # the hits to show again when it opens (M205.4).
        self._visible = True
        # A search the find bar stopped when it closed, to carry on when it opens (M205.4).
        self._paused = False
        # The pages are read one at a time, from the event loop (M205.3). The timer belongs to the
        # view, so it stops when the view is destroyed.
        self._steps = QTimer(view)
        self._steps.setInterval(0)
        self._steps.timeout.connect(self._step)
        self._run: _Run | None = None
        self._on_change: Callable[[], None] | None = None

    def search(self, query: str, case_sensitive: bool = False,
               whole_word: bool = False, include_hidden: bool = True,
               keep_current: bool = False, keep_if_found: bool = False, from_view: bool = False,
               on_change: Callable[[], None] | None = None) -> int:
        """Find all matches for ``query``, one page at a time, and select the first.

        **It reads one page each time the window's event loop runs** (M205.3, #558), so the window
        handles clicks and keys between two pages. Each page's hits are added, and painted, as it
        is read, and ``on_change`` is called after each page and once at the end:
        :meth:`running` then says ``False``. A new search, or :meth:`clear`, stops the one before.
        Returns the number of hits found so far: all of them when :data:`SEARCH_IN_STEPS` is off,
        as in the tests.

        The query is one phrase: its words together, in order (M211). ``whole_word`` off, either
        end may sit inside a longer word, so "fast car" finds "superfast cars". On, neither may
        (see :func:`is_whole_word`). ``case_sensitive`` compares the text actually under each hit
        box against the query. Both filters exist because MuPDF's ``search_for`` is always
        case-insensitive and always matches inside words.

        ``include_hidden`` off leaves out every hit the page does not show at all, and counts them
        in :meth:`left_out` (M203, #532). A hit that partly shows is kept: the reader can see it.
        Find and Redact keeps them all, so that a redaction removes the hidden copies too.

        ``keep_current`` is for a search run again after an edit (#553): the view stays where it is,
        and the hit that was current stays current if it is still found (:meth:`_find_again`).
        Otherwise there is no current hit, and Next and Previous start from the page in view. The
        owner's choice (2026-12-09), after the first version made the first hit on or after that
        page current without showing it, so the first Next passed it (TC-054 P1). Without
        ``keep_current``, the first hit is current and is brought into view.

        ``keep_if_found`` is for a find option ticked or unticked (M206.1): the current hit stays
        current if it is still found, and the view stays where it is. If it is not, the first hit is
        current, as without it.

        ``from_view`` reads the pages outward from the top of the view, and the first hit is the
        one nearest the reader (M206, :meth:`_choose_first`). Without it, the pages are read from
        page 1, and the first hit is the first in the document.
        """
        was = self._current_hit() if keep_current or keep_if_found else None
        self._steps.stop()
        self._run = None
        self._query = query or ""
        self._hits = []
        self._hidden = []
        self._outlines = []
        self._found_on = []
        self._left_out = 0
        self._pages = self._page_keys()
        self._idx = -1
        self._on_change = on_change
        self._options = (case_sensitive, whole_word, include_hidden)
        self._visible = True
        self._paused = False
        self._clear_items()
        terms = search_terms(self._query, whole_word)   # an empty query has none (#537)
        if not terms:
            self._done()
            return 0
        top_pages, top = self._view.top_of_view() if from_view else (range(0), 0.0)
        count = self._view._vdoc.page_count
        pages = _outward(top_pages.start, count) if top_pages else list(range(count))
        self._run = _Run(terms, case_sensitive, whole_word, include_hidden, keep_current, was,
                         pages, top_pages, top)
        self._read_on()
        return len(self._hits)

    def _read_on(self) -> None:
        """Read the pages left: one each time the event loop runs, or all of them now when
        :data:`SEARCH_IN_STEPS` is off."""
        if SEARCH_IN_STEPS:
            self._steps.start()
        else:
            while self._run is not None:
                self._step()

    def running(self) -> bool:
        """Has the search pages left to read? (M205.3)"""
        return self._run is not None

    def holds(self, query: str, case_sensitive: bool, whole_word: bool, include_hidden: bool) -> bool:
        """Are the hits the answer to this search, as it would run now? (M205.4)

        Yes when the last search was for the same query with the same options, read every page or
        was stopped when the find bar closed, and nothing since has changed what it finds: no page
        added, removed, moved or cropped, and the file not read again (:meth:`pages_changed`). A
        mark or a rotation changes no hit (#553). Hidden text makes no difference to a search that
        found no hidden hit, so it is compared only when one was found: the find bar unticks the
        box after such a search (M203).
        """
        if (self._run is not None and not self._paused) or not self._query or self._options is None:
            return False
        case, words, hidden = self._options
        return (query == self._query and (case, words) == (case_sensitive, whole_word)
                and (hidden == include_hidden or self.hidden_found() == 0)
                and not self.pages_changed())

    def hide_highlights(self) -> None:
        """Take the highlights off the page, and keep the hits and the current one, for the find
        bar to show again (M205.4). A search with pages left to read stops where it is, and
        carries on from there when the bar opens again: the owner's choice (2026-12-10)."""
        self._steps.stop()
        self._paused = self._run is not None
        self._visible = False
        self._clear_items()

    def show_highlights(self) -> None:
        """Put the highlights of the kept hits back on the page, and carry on with a search the
        find bar stopped when it closed (M205.4)."""
        self._visible = True
        self.repaint()
        if self._paused:
            self._paused = False
            self._read_on()

    def _step(self) -> None:
        """Read the next page, add its hits, and say so to the caller."""
        run = self._run
        if run is None:
            self._steps.stop()
            return
        if run.read < len(run.pages):
            page_index = run.pages[run.read]
            run.read += 1
            new = self._read_page(page_index, run) if page_index < self._view._vdoc.page_count else range(0)
            self._paint(new)
            if self._idx < 0 and not run.keep_current and not run.moved:
                self._choose_first(run, new)
        if run.read >= len(run.pages):
            self._done()
            return
        self._changed()

    def _choose_first(self, run: _Run, new: range) -> None:
        """Make the hit nearest the reader current and show it, once it is known (M206).

        It is the first hit at or below the top of the view when the search started. The pages from
        there on are read in order, so it is the first such hit found: one of ``new``, the hits of
        the page just read. When those pages are all read and have none, it is the closest hit
        before the top: the last of those found. A search from page 1 has every hit after its top,
        so its first hit is the first in the document.

        With an old hit to keep if it is found again (M206.1), nothing is chosen until its page has
        been read. If it is gone, the choice is made among all the hits found by then.
        """
        if run.was is not None:
            if run.was[0] in run.pages[run.read:]:
                return
            kept, run.was = self._find_again(run.was), None
            if kept >= 0:
                self._set_current(kept)
                return
            new = range(len(self._hits))
        first = next((i for i in new if self._is_after_top(run, i)), -1)
        if first < 0 and self._hits and len(run.pages) - 1 in run.pages[:run.read]:
            first = len(self._hits) - 1
        if first >= 0:
            self._set_current(first)
            self._reveal()

    def _is_after_top(self, run: _Run, index: int) -> bool:
        """Does hit ``index`` start at or below the top of the view the search started from?"""
        page_index, boxes, _snippet = self._hits[index]
        if page_index not in run.top_pages:
            return page_index >= run.top_pages.stop
        box = self._view.clamp_to_page(page_index, boxes[0])   # where _reveal goes
        down = self._view.scene_rect_for_box(page_index, box).top() - self._view.page_scene_rect(page_index).top()
        return down / self._view.scene_scale >= run.top

    def _read_page(self, page_index: int, run: _Run) -> range:
        """Put the hits on page ``page_index`` at their place among those found, in reading order,
        and return where they are."""
        ref = self._view._vdoc.ordered[page_index]
        page = self._view._vdoc.sources[ref.source_id][ref.source_page_index]
        matches = PageMatches(page, run.terms)   # hidden text too (M200)
        if not matches:
            return range(0)
        text = PageText(page, hidden=True)   # one extraction + index serves the page's hits
        # A phrase wrapping a line break comes back as one box per line; group them so a match is
        # an occurrence, not a fragment (the count and next/prev both read it).
        found = matches.grouped(text)
        overlay_rects = _overlay_text_rects(page)  # typed boxes / fields — excluded below
        seen: set[tuple[tuple[float, ...], ...]] = set()
        hits: list[tuple[int, tuple[Box, ...], str]] = []
        reasons: list[Hidden | None] = []
        outlines: list[tuple[Quad, ...]] = []
        for boxes, term in found:
            key = tuple(_rounded(box) for box in boxes)
            if key in seen:
                continue    # the same text drawn twice in one place is one hit
            seen.add(key)
            if overlay_rects and any(_center_in_any(b, overlay_rects) for b in boxes):
                continue    # a text box / form-field hit, not the printed page (Direction A)
            if run.whole_word and not all(text.is_whole_word(b) for b in boxes):
                continue
            if run.case_sensitive and not all(text.matches_case(b, term) for b in boxes):
                continue
            # A crop not yet saved shows less of the page than the file does (M48).
            hidden = matches.hidden(boxes, text, ref.crop_override)
            if not run.include_hidden and hidden is not None and not hidden.partly:
                self._left_out += 1
                continue
            hits.append((page_index, boxes, text.snippet_for(boxes)))
            reasons.append(hidden)
            outlines.append(matches.outlines(boxes))
        if not hits:
            return range(0)
        at = bisect_right(self._hits, page_index, key=_page_of)
        self._hits[at:at] = hits
        self._hidden[at:at] = reasons
        self._outlines[at:at] = outlines
        self._items_of[at:at] = [[] for _ in hits]
        self._found_on.append(page_index)
        if self._idx >= at:   # the current hit stays the same one, and its number goes up (M206)
            self._idx += len(hits)
        return range(at, at + len(hits))

    def _done(self) -> None:
        """The search has read every page: find the old current hit again, and say so to the
        caller."""
        run = self._run
        self._run = None
        self._steps.stop()
        if run is not None and run.keep_current and not run.moved:
            self._set_current(self._find_again(run.was))
        self._changed()
        self._on_change = None

    def _changed(self) -> None:
        if self._on_change is not None:
            self._on_change()

    def _current_hit(self) -> tuple[int, str, int, tuple[tuple[float, ...], ...]] | None:
        """The current hit as its page index, the file and page it comes from, and its boxes:
        what :meth:`_find_again` looks for. ``None`` with no current hit, or after the file was
        read again, when the same place may hold other text."""
        if self._idx < 0 or self._pages is None:
            return None
        page_index, boxes, _snippet = self._hits[self._idx]
        source_id, source_page, _crop = self._pages[page_index]
        return page_index, source_id, source_page, tuple(_rounded(box) for box in boxes)

    def _find_again(self, was: tuple[int, str, int, tuple[tuple[float, ...], ...]] | None) -> int:
        """The index of the hit at the same place on the same page of the same file as ``was``, or
        -1. Compared, not guessed: a page keeps its file and page through every edit, and its text
        does not move. The one nearest the old place wins when a page appears twice."""
        if was is None or self._pages is None:
            return -1
        old_index, source_id, source_page, boxes = was
        found = [i for i, (page_index, hit_boxes, _snippet) in enumerate(self._hits)
                 if self._pages[page_index][:2] == (source_id, source_page)
                 and tuple(_rounded(box) for box in hit_boxes) == boxes]
        return min(found, key=lambda i: abs(self._hits[i][0] - old_index), default=-1)

    def _page_keys(self) -> list[tuple[str, int, Box | None]]:
        """Each page as the file it comes from, its page in that file, and its crop."""
        return [(ref.source_id, ref.source_page_index, ref.crop_override)
                for ref in self._view._vdoc.ordered]

    def pages_changed(self) -> bool:
        """Do the pages differ from those the last search read? (#553)

        A page added, removed or moved changes which page a hit is on, and a crop changes which
        hits the page shows. A rotation changes neither: a hit is kept as its page and its box on
        the unturned page, and the view turns the box when it draws it. So after a rotation the
        hits stay, and the current one with them.
        """
        return bool(self._query) and self._pages != self._page_keys()

    def file_reloaded(self) -> None:
        """The file was read again, as Revert and a save with redactions do, so its text may
        differ on the same pages. The next :meth:`pages_changed` says yes, once (#553)."""
        self._pages = None

    def hits(self) -> list[tuple[int, tuple[Box, ...], str]]:
        """Every hit as ``(page_index, boxes, snippet)`` in document order (M47 results panel).

        ``boxes`` is a tuple of one box per line the match occupies — normally one, and two when
        the match wraps a line break. It is a *match*, not a rectangle: the count, next/prev and
        the results panel all speak in occurrences.
        """
        return list(self._hits)

    def found_on(self) -> list[int]:
        """The pages with hits, in the order they were read: a caller that keeps how many it has
        seen knows which are new (M205.3, M206)."""
        return list(self._found_on)

    def hits_on(self, page_index: int) -> range:
        """Where the hits of page ``page_index`` are among :meth:`hits`."""
        return range(bisect_left(self._hits, page_index, key=_page_of),
                     bisect_right(self._hits, page_index, key=_page_of))

    def hidden(self, index: int) -> Hidden | None:
        """Why hit ``index`` cannot be seen on the page, and whether part of it shows; ``None`` when
        all of it can be seen (M200)."""
        return self._hidden[index] if 0 <= index < len(self._hidden) else None

    def hidden_summary(self) -> str:
        """How many hits the page does not show, in a few words: ``2 not shown``, ``2 partly
        shown``, or ``1 not shown, 1 partly shown``. Empty when there are none (M200)."""
        wholly = sum(hidden is not None and not hidden.partly for hidden in self._hidden)
        partly = sum(hidden is not None and hidden.partly for hidden in self._hidden)
        return ", ".join(f"{count} {words}" for count, words in
                         ((wholly, "not shown"), (partly, "partly shown")) if count)

    def left_out(self) -> int:
        """How many hits the page does not show at all the last search left out (M203)."""
        return self._left_out

    def hidden_found(self) -> int:
        """How many hits the page does not show at all the last search found, whether it listed
        them or left them out (M203). The find bar's Hidden text box changes nothing without
        them."""
        listed = sum(hidden is not None and not hidden.partly for hidden in self._hidden)
        return listed + self._left_out

    def position(self) -> tuple[int, int]:
        """``(current_index, total)`` — current is -1 when there are no hits, and after a search
        run again lost the current one (:meth:`search`'s ``keep_current``)."""
        return self._idx, len(self._hits)

    def goto(self, index: int) -> None:
        """Make hit ``index`` current and scroll it into view (M47 click-to-jump)."""
        if 0 <= index < len(self._hits):
            self._go(index)

    def next(self) -> None:
        """The hit after the current one, wrapping to the first. With none current, the first on
        or after the page in view, so nothing on or after it is passed (M203).

        While the search runs, it acts on the hits found so far, at once, as it would once the
        search has ended (M205.3, the owner's choice, 2026-12-10). After the last hit found so far,
        it wraps to the first. Before the first is found, it does nothing. A first version waited
        for a hit not found yet, and lost or merged presses (TC-056 P3).

        With the highlights off the page, as the closed find bar keeps its hits (M205.4), it does
        nothing: Find Next would move through hits the reader cannot see.
        """
        if self._hits and self._visible:
            if self._idx < 0:
                page = self._view.current_page
                self._go(next((i for i, (page_index, _boxes, _snippet) in enumerate(self._hits)
                               if page_index >= page), 0))
            else:
                self._go((self._idx + 1) % len(self._hits))

    def prev(self) -> None:
        """The hit before the current one, wrapping to the last. With none current, the last
        before the page in view. While the search runs, it acts on the hits found so far, as
        :meth:`next` does: from the first hit, it goes to the last hit found so far. With the
        highlights off the page, it does nothing (M205.4)."""
        if self._hits and self._visible:
            if self._idx < 0:
                page = self._view.current_page
                before = [i for i, (page_index, _boxes, _snippet) in enumerate(self._hits)
                          if page_index < page]
                self._go(before[-1] if before else len(self._hits) - 1)
            else:
                self._go((self._idx - 1) % len(self._hits))

    def _go(self, index: int) -> None:
        """Make hit ``index`` current and show it. A search still running then leaves the current
        hit alone: it no longer makes its first hit current, or finds the old one again."""
        if self._run is not None:
            self._run.moved = True
        self._set_current(index)
        self._reveal()

    def _set_current(self, index: int) -> None:
        """Make hit ``index`` current, or none with -1, and change the colour of the two hits
        whose colour changes. Painting every hit again took half a second for each Next with
        15,474 hits, and as long at the end of a search (M205.3)."""
        old, self._idx = self._idx, index
        try:
            for i, colour in ((old, _HIT), (index, _CURRENT)):
                for item in self._items_of[i] if i >= 0 else []:
                    item.setBrush(QBrush(colour))
        except RuntimeError:   # a scene rebuilt without its highlights painted again
            self.repaint()

    def clear(self) -> None:
        self._steps.stop()
        self._run = None
        self._on_change = None
        self._query = ""
        self._options = None
        self._visible = True
        self._paused = False
        self._hits = []
        self._hidden = []
        self._outlines = []
        self._found_on = []
        self._left_out = 0
        self._pages = []
        self._idx = -1
        self._clear_items()

    def _reveal(self) -> None:
        page_index, boxes, _snippet = self._hits[self._idx]
        # A wrapped match starts on line 1. A match outside the page is brought to the page's edge
        # nearest it, rather than to the gap or the next page (M200).
        self._view.ensure_box_visible(page_index, self._view.clamp_to_page(page_index, boxes[0]))

    def _clear_items(self) -> None:
        scene = self._view.scene()
        for item in self._items:
            try:
                if item.scene() is scene:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # already destroyed by scene.clear() during a rebuild
        self._items.clear()
        self._items_of = [[] for _ in self._hits]

    def repaint(self) -> None:
        self._clear_items()
        self._paint(range(len(self._hits)))

    def _paint(self, indices: range) -> None:
        """Paint the hits at ``indices``. A running search paints only the hits each page adds, so
        the work does not grow with every page it reads (M205.3). Nothing is painted while the find
        bar keeps the hits closed (M205.4)."""
        if not self._visible:
            return
        scene = self._view.scene()
        page_count = len(self._view._pages)
        for i in indices:
            page_index, boxes, _snippet = self._hits[i]
            if page_index >= page_count:
                continue  # a structural edit shrank the doc; these stale hits are about to be cleared
            for box, outline in zip(boxes, self._outlines[i], strict=True):   # one per line
                # Only the part on the page: a match outside it must not paint the gap or the
                # next page (M200).
                page_rect = self._view.page_scene_rect(page_index)
                item: QAbstractGraphicsShapeItem
                if is_tilted(outline, box):
                    # A word drawn at an angle: its upright box covers the text around it, and its
                    # outline covers only its letters (M208.2, #573).
                    ul, ur, ll, lr = outline
                    shape = QPolygonF([self._view.scene_point_for(page_index, corner)
                                       for corner in (ul, ur, lr, ll)])
                    if not page_rect.contains(shape.boundingRect()):
                        shape = shape.intersected(QPolygonF(page_rect))
                    if shape.isEmpty():
                        continue
                    item = QGraphicsPolygonItem(shape)
                else:
                    rect = self._view.scene_rect_for_box(page_index, box).intersected(page_rect)
                    if rect.isEmpty():
                        continue
                    item = QGraphicsRectItem(rect)
                item.setBrush(QBrush(_CURRENT if i == self._idx else _HIT))
                item.setPen(QColor(0, 0, 0, 0))
                item.setZValue(9)
                scene.addItem(item)
                self._items.append(item)
                self._items_of[i].append(item)


def search_of(view: PdfView) -> SearchController:
    """The view's search controller. MainWindow gives the view one before it builds the bar or the
    results panel, so a missing one is a wiring mistake, and this says so rather than failing on
    `None`."""
    if view.search is None:
        raise RuntimeError("the page view has no search controller; MainWindow sets it first")
    return view.search


class SearchResultsPanel(QListWidget):
    """The M47 doc-wide hit list: one row per hit — "p. N   …snippet…" — click to jump, or press
    Enter on the highlighted row (M204). Up and Down move only the highlight. Exists in
    the layout but stays hidden until the FindBar's List All toggle shows it (no dead chrome).

    In **checkable** mode (M64) each row gains a checkbox and the list becomes the review step of
    search-&-redact: the snippet is what lets you untick the "Smithsonian" that a search for "Smith"
    turned up. Clicking a row still jumps to the hit, so a doubtful one can be inspected on the page
    before deciding — which is the point of reviewing on the real panel rather than in a bare list.

    :attr:`hitChosen` fires after a click or Enter has made a row's hit current, so the find bar
    can redraw its count (M203, #531).
    """

    hitChosen = Signal()

    def __init__(self, view: PdfView, parent: QWidget | None = None, checkable: bool = False) -> None:
        super().__init__(parent)
        self._view = view
        self._checkable = checkable
        self._listed = 0   # how many of the controller's found_on() pages have rows
        self.setUniformItemSizes(True)
        self.setMaximumHeight(180)  # a band under the find bar, never crowding out the page
        self.itemClicked.connect(self._on_item_clicked)
        self.hide()

    def refresh(self) -> None:
        """Rebuild the rows from the controller's current hits and mark the current one."""
        self.clear()
        self.extend()

    def extend(self) -> None:
        """Add a row for each hit found since the rows were last built, and mark the current hit.

        While a search runs, its hits arrive page by page, and the rows already there keep their
        ticks (M205.3). A new row arrives ticked. Each page's rows go in at their place in the
        document, so row ``i`` is always hit ``i``. The find bar's search finds earlier pages too
        (M206). Their rows go in above, and the list scrolls by as many, so the rows on screen stay
        where they are. With too few rows below them to fill the list, it scrolls as far as it can,
        and they move down.
        """
        search = search_of(self._view)
        if not self.count():
            self._listed = 0   # cleared for a new search
        found_on = search.found_on()
        # New rows go in at the top or at the bottom, as the pages read are always next to each other.
        # So every row on screen moves by as many as go in above the first of them.
        first = self.itemAt(0, 0)
        row_before = self.row(first) if first is not None else 0
        # In document order, each page's hits are at the place their rows go: those before them
        # all have their rows by then.
        for page_index in sorted(found_on[self._listed:]):
            self._insert_rows(search, search.hits_on(page_index))
        self._listed = len(found_on)
        if first is not None and self.row(first) > row_before:
            scrolled = self.verticalScrollBar().value() + self.row(first) - row_before
            self.doItemsLayout()   # or the scrollbar still ends at the old last row
            self.verticalScrollBar().setValue(scrolled)
        idx, _total = search.position()
        if idx >= 0 and self.currentRow() != idx:
            self.setCurrentRow(idx)

    def _insert_rows(self, search: SearchController, indices: range) -> None:
        """A row for each of the hits at ``indices``, at the same place in the list."""
        hits = search.hits()
        for i in indices:
            page_index, _boxes, snippet = hits[i]
            hidden = search.hidden(i)
            label = f"p. {page_index + 1}   {snippet}"
            tip = f"Page {page_index + 1}"
            if hidden is not None:   # say why it cannot be seen (M200)
                label += f"   [{hidden_label(hidden)}]"
                tip += f". {_REASON_SENTENCES[hidden.reason][hidden.partly]}"
            item = QListWidgetItem(label)
            item.setToolTip(tip)
            if self._checkable:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)   # opt-out, not opt-in: the user asked
            self.insertItem(i, item)                        # for all of them, then prunes

    def checked_hits(self) -> list[tuple[int, Box]]:
        """``(page_index, box)`` for every ticked row — what a redaction would actually cover.

        One row can yield **more than one box**: a match wrapping a line break occupies a rectangle
        on each, and redacting only the first is what leaves the tail of the phrase readable under
        a black box. A row is a match; redaction works in rectangles, so the rows are flattened.
        """
        hits = search_of(self._view).hits()
        return [
            (page_index, box)
            for row, (page_index, boxes, _snippet) in zip(range(self.count()), hits, strict=False)
            if self.item(row).checkState() == Qt.CheckState.Checked
            for box in boxes
        ]

    def set_all_checked(self, checked: bool) -> None:
        """Tick or untick every row. Without :attr:`itemChanged` for each: a caller that counts the
        ticked rows on each change would count 23,964 rows 23,964 times."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        blocked = self.blockSignals(True)
        for row in range(self.count()):
            self.item(row).setCheckState(state)
        self.blockSignals(blocked)

    def any_checked(self) -> bool:
        """Is any row ticked? (TC-056 P1)"""
        return any(self.item(row).checkState() == Qt.CheckState.Checked for row in range(self.count()))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Enter goes to the highlighted row's hit, as a click does (M204, #556). The arrow keys
        # only move the highlight, and the page stays: the owner's choice (2026-12-09). Accepting
        # Enter here keeps it from reaching Find and Redact's Search button, which Enter presses
        # where no button has the focus (M205.1).
        item = self.currentItem()
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and item is not None:
            self._on_item_clicked(item)
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        search_of(self._view).goto(self.row(item))
        self.hitChosen.emit()


class FindBar(QWidget):
    """Text field + match options + prev/next/List All/close, wired to a view's
    :class:`SearchController`.

    **Match case** and **Whole words** (M75) are M64's existing ``search()`` filters, surfaced on
    the interactive bar at last — same labels as the Find-and-Redact dialog, both off by default.
    Toggling one re-runs the live query in place, so the hits, the count label and a visible results
    panel all follow without retyping. A query of several words is a phrase either way
    (see :meth:`SearchController.search`).

    **Hidden text** (M203, #532) adds the hits the page does not show at all. It starts unticked,
    and keeps its setting while the window is open, like the other two. It is greyed out, and
    unticked, when the search found no such hits: the owner's choice (2026-12-09).

    Previous / Next / List All are disabled while the search has no hits — see
    :meth:`_sync_controls`.

    ``results_panel`` (given by MainWindow through :meth:`set_results_panel`) is the
    :class:`SearchResultsPanel` this bar drives: the List All toggle shows/hides it, a re-typed
    query refreshes it while visible, a click on a row redraws the count, and closing the bar
    hides it with everything else.

    :attr:`visibilityChanged` fires whenever the bar shows or hides, from *any* path — the ✕, Esc,
    a document change, the fullscreen chrome save/restore's direct ``setVisible`` — so the toolbar's
    checkable Find button can mirror the bar's state without each caller remembering to. Emitted
    from :meth:`showEvent` / :meth:`hideEvent`, the one chokepoint Qt routes all of those through."""

    visibilityChanged = Signal(bool)

    def __init__(self, view: PdfView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view = view
        self.results_panel: SearchResultsPanel | None = None
        self._edit = QLineEdit()
        self._edit.setPlaceholderText("Find in document")
        self._label = QLabel("")
        self._case_box = QCheckBox("Match case")
        self._word_box = QCheckBox("Whole words")
        self._word_box.setToolTip("On: find the text only as whole words\n"
                                  "Off: find it inside longer words too")
        self._hidden_box = QCheckBox("Hidden text")
        self._hidden_box.setToolTip("Also find text the file holds but the page does not show:\n"
                                    "outside the page, cut off, white on white, or covered.\n"
                                    "Text that partly shows is always found.")
        self._prev_btn = QPushButton("Previous")
        self._next_btn = QPushButton("Next")
        self._list_btn = QPushButton("List All")
        self._list_btn.setCheckable(True)
        self._list_btn.setToolTip("List every match with its context.\n"
                                  "Click a row, or press Enter on it, to go to that match")
        close_btn = QPushButton("✕")
        close_btn.setMaximumWidth(32)
        close_btn.setToolTip("Close (Esc)")  # a bare glyph, so name it — screen readers say "✕"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._case_box)
        layout.addWidget(self._word_box)
        layout.addWidget(self._hidden_box)
        layout.addWidget(self._label)
        layout.addWidget(self._prev_btn)
        layout.addWidget(self._next_btn)
        layout.addWidget(self._list_btn)
        layout.addWidget(close_btn)

        self._pending = QTimer(self)   # the debounce behind live search — see _on_text
        self._pending.setSingleShot(True)
        self._pending.timeout.connect(self._run_query)

        self._edit.textChanged.connect(self._on_text)
        self._edit.returnPressed.connect(self._on_next)
        self._case_box.toggled.connect(self._on_options_changed)
        self._word_box.toggled.connect(self._on_options_changed)
        self._hidden_box.toggled.connect(self._on_options_changed)
        self._prev_btn.clicked.connect(self._on_prev)
        self._next_btn.clicked.connect(self._on_next)
        self._list_btn.toggled.connect(self._on_list_toggled)
        close_btn.clicked.connect(self.hide_bar)
        self._sync_controls()   # nothing searched yet: the three hit verbs start dead
        self.hide()

    def set_results_panel(self, panel: SearchResultsPanel) -> None:
        """Drive ``panel`` as this bar's List All list, and redraw the count when a click on one of
        its rows chooses a hit (#531)."""
        self.results_panel = panel
        panel.hitChosen.connect(self._update_label)

    def show_bar(self) -> None:
        was_open = not self.isHidden()
        self.show()
        self._edit.setFocus()
        self._edit.selectAll()
        if was_open or not self._edit.text():
            return   # Ctrl+F while open keeps the current hit
        # Closing the bar keeps its hits and the current one, and takes their highlights off the
        # page. Reopened, it shows them again, and a search closed before it ended carries on from
        # the page where it stopped. Unless they may no longer be the answer: then it searches
        # again, and keeps the current hit if it is still found (#553). The owner's choices
        # (2026-12-10), in place of searching again every time (M47, 2026-07-18).
        search = search_of(self._view)
        if search.holds(self._edit.text(), self._case_box.isChecked(),
                        self._word_box.isChecked(), self._hidden_box.isChecked()):
            search.show_highlights()
            self._update_label()
        else:
            self._run_query(keep_current=True)

    def hide_bar(self) -> None:
        self._pending.stop()   # a queued keystroke must not re-populate hits behind a closed bar
        search_of(self._view).hide_highlights()   # kept for reopening (M205.4)
        self._list_btn.setChecked(False)  # also hides the results panel (toggled handler)
        self.hide()
        self._view.setFocus()

    def find_next(self) -> None:
        self.flush_pending_search()   # Enter mid-debounce searches what was typed, not the last run
        search_of(self._view).next()
        self._sync_results()
        self._update_label()

    def find_prev(self) -> None:
        self.flush_pending_search()
        search_of(self._view).prev()
        self._sync_results()
        self._update_label()

    def refresh_after_edit(self) -> None:
        """After an edit, run the bar's search again if the pages changed under it: a page added,
        removed or moved, a crop, or the file read again (#553). The page stays where it is, and
        the current hit is the first on or after the page the reader is on: the owner's choice
        (2026-12-09). After a rotation or a mark, or with no search, nothing changes.

        A closed bar searches nothing: when it opens, it checks whether its hits are still the
        answer (M205.4, :meth:`show_bar`).
        """
        if self.isHidden() or not search_of(self._view).pages_changed():
            return
        self._pending.stop()
        self._run_query(keep_current=True)

    def flush_pending_search(self) -> None:
        """Run a debounced query now, if one is waiting."""
        if self._pending.isActive():
            self._pending.stop()
            self._run_query()

    def _on_text(self, _text: str = "") -> None:
        """A keystroke schedules the search rather than running it (``SEARCH_DEBOUNCE_MS``).

        Every prefix of a query is a throwaway search, and the *first* one — a single letter — is
        the most expensive search the document has: on a 320-page file "s" matches ~72 000 times,
        so typing a five-letter word ran five full-document scans, the worst of them first. Coalescing
        the burst means one scan, for the query the user actually meant. A 0 interval runs
        synchronously, which is what the tests assert against."""
        if SEARCH_DEBOUNCE_MS > 0:
            self._pending.start(SEARCH_DEBOUNCE_MS)
        else:
            self._run_query()

    def _run_query(self, keep_current: bool = False, keep_if_found: bool = False) -> None:
        if self.results_panel is not None:
            self.results_panel.clear()   # the rows of the search before; this one's come as found
        search_of(self._view).search(
            self._edit.text(), case_sensitive=self._case_box.isChecked(),
            whole_word=self._word_box.isChecked(), include_hidden=self._hidden_box.isChecked(),
            keep_current=keep_current, keep_if_found=keep_if_found, from_view=True,
            on_change=self._on_progress)
        self._update_label()   # "Searching…" from the start, not the count of the search before

    def _on_progress(self) -> None:
        """The search read a page, or ended (M205.3): the count, the list and the buttons follow
        the hits found so far."""
        search = search_of(self._view)
        if not search.running() and not search.hidden_found() and self._hidden_box.isChecked():
            # Greyed out, the box is unticked too: the owner's choice (2026-12-09). Only once the
            # search has ended, as a hidden hit may still be found. Without the signal, as the
            # search it would run again has just run.
            blocked = self._hidden_box.blockSignals(True)
            self._hidden_box.setChecked(False)
            self._hidden_box.blockSignals(blocked)
        if self.results_panel is not None and self._list_btn.isChecked():
            self.results_panel.extend()  # a live panel follows the query as it is typed
        self._update_label()

    def _on_options_changed(self) -> None:
        """A match option toggled → re-run the live query under the new filters (M75). The label,
        highlights and a visible results panel all refresh through the ordinary ``_run_query`` path;
        an empty field is a cheap no-op search. Not debounced: a deliberate click has no burst to
        coalesce, so it answers at once. The match the reader is on stays current if it is still
        found: the owner's choice (M206.1, 2026-12-19)."""
        self._pending.stop()
        self._run_query(keep_if_found=True)

    def _on_next(self) -> None:
        self.find_next()

    def _on_prev(self) -> None:
        self.find_prev()

    def _on_list_toggled(self, checked: bool) -> None:
        if self.results_panel is None:
            return
        if checked:
            self.results_panel.refresh()
        self._sync_controls()

    def _sync_controls(self) -> None:
        """Previous / Next / List All act on hits, so with none they are **dead verbs** — disabled
        rather than clickable no-ops, which is the same rule as the outline tab that only exists
        when the document has one. The list panel goes with them: an empty band under the bar says
        nothing the "No results" label doesn't, and it returns (still listing) the moment the query
        matches again.

        Hidden text is greyed out when the search found no hit the page hides, as ticking it would
        change nothing (M203)."""
        search = search_of(self._view)
        _idx, total = search.position()
        for button in (self._prev_btn, self._next_btn, self._list_btn):
            button.setEnabled(total > 0)
        self._hidden_box.setEnabled(search.hidden_found() > 0)
        if self.results_panel is not None:
            self.results_panel.setVisible(self._list_btn.isChecked() and total > 0)

    def _sync_results(self) -> None:
        """Keep the visible panel's current-row marker on the controller's current hit."""
        if self.results_panel is not None and self.results_panel.isVisible():
            idx, _total = search_of(self._view).position()
            if idx >= 0:
                self.results_panel.setCurrentRow(idx)

    def _update_label(self) -> None:
        search = search_of(self._view)
        idx, total = search.position()
        notes = []
        if total:
            # Text the page does not show (M200). On a hidden hit, why; on any other, or with none
            # current (M203), how many hits are hidden, so the reader knows from the first hit, not
            # only on reaching one. The owner's choice (2026-12-04), after the first version said
            # nothing until then.
            hidden, summary = search.hidden(idx), search.hidden_summary()
            if hidden is not None:
                notes.append(hidden_label(hidden))
            elif summary:
                notes.append(summary)
        if search.left_out():   # Hidden text unticked: say how many it left out (M203)
            notes.append(f"{search.left_out()} hidden left out")
        if idx >= 0:
            count = f"{idx + 1} of {total}"   # the total grows while the search runs (M205.3)
        elif total:   # none current after an edit (M203)
            count = f"{total} match{'es' if total != 1 else ''}"
        elif search.running():
            count = "Searching…"   # nothing found yet is not "No results" (M205.3)
        else:
            count = "No results" if self._edit.text() else ""
        self._label.setText(" · ".join([count, *notes]))
        self._sync_controls()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide_bar()
            return
        super().keyPressEvent(event)

    # -- visibility signal ---------------------------------------------------------------------
    # show/hide is the one thing every open/close path passes through (show_bar/hide_bar, Esc, a
    # document change, the fullscreen save/restore's direct setVisible), so emitting here — rather
    # than from each caller — is what lets the toolbar's Find toggle stay in sync no matter who
    # moved the bar. The emitted bool is redundant with isVisible(); the receiver reads it directly.
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.visibilityChanged.emit(True)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.visibilityChanged.emit(False)
