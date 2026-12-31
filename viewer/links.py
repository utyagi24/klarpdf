"""In-viewer internal-link navigation (PLAN.md, M33).

Clicking an internal link (a GoTo or named-destination link) jumps to the page its target currently
sits on; hovering one shows a pointing-hand cursor. The target is resolved with the same
``(source_id, source_page) -> display index`` map the materialise remap uses (``links_remap``), so
navigation lands on the page exactly where Save would repoint the link — and it follows reorders /
deletes live, since the map is rebuilt from ``ordered`` (and invalidated on every edit).

**Since M150 (#362) a click also lands where on that page the link points.** A link can name a
spot, not just a page, and M33's contract stopped at the page — right for a link that names no
spot, wrong for the 3,709 in the corpus that name one. It read as a link landing on the wrong
*page*: Cisco's 10-K aims every contents entry at the foot of the page **before** its section, so
"Risk Factors" pointed at the bottom of page 12 while the heading is on page 13. The spot is read
by :mod:`model.destinations` and handed to
:meth:`~viewer.pdf_view.PdfView.goto_destination`, which puts it at the top of the window.

**Only how far *down* the page is used.** A link can name a left edge too, and acting on it moves
the page sideways under a reader who did not ask for that. The owner's rule (2026-09-20) is that a
bookmark or a link changes how far down the document you are and nothing else.

Hit-testing reuses the view's rotation-aware mapping (``page_and_local_at``), the same one the
text-selection and annotation overlays use, so link rects land correctly on rotated pages too. It
maps the pointer into the page once, rather than each link onto the screen: the hover cursor asks on
every mouse move since M175, and placing one box on the screen reads the page from the file twice.

**External (URI) links are clickable too, since M149** (#333) — the click hands the URL to the
system browser, as Help ▸ View Source and Help ▸ Donate… already do. Since M236 (#505) the window shows
the address and asks first. The menu of a right-click shows the address too, and its Open Link does not ask. This
reverses M33/M46's copy-only rule, and it does not weaken the offline guarantee, which is about what *the app* does:
KlarPDF still opens no socket of its own, and a URL leaves it only because the reader clicked a link
in the document in front of them. The hand-off itself stays out of this module — see
:meth:`LinkNavigator.openable_uri_at` — and Copy Link Address stays on the context menu either way.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, TypeVar
from urllib.parse import urlsplit

import pymupdf as fitz

from klarpdf.model.destinations import content_point, page_index_map, read_destination
from klarpdf.model.links_remap import internal_link_target, link_target_map

if TYPE_CHECKING:  # named in annotations only. This module loads no Qt (tests/test_mcp_no_qt.py)
    from PySide6.QtCore import QPointF

    from klarpdf.model.tuples import Box
    from viewer.pdf_view import PdfView

#: What a link points to: a display page and how far down it, or a URI.
_Target = TypeVar("_Target")

#: Link schemes a click may hand to the system browser (M149, #333; owner's call).
#:
#: A PDF can carry **any** URI, and ``QDesktopServices.openUrl`` hands whatever it is to the shell —
#: which for a registered app handler such as ``ms-msdt:`` means a document could start something
#: from a single click. So the gate is an allowlist, not a denylist: web pages open, a ``mailto:``
#: contact link opens the mail client (that is what a support link in a manual usually is — one of
#: the two documents in #333 is exactly that), and everything else stays copy-only, reachable
#: through the context menu just as it was before.
#:
#: ``file:`` is not on the list, and could not reach it anyway: measured on PyMuPDF 1.27.2.3, MuPDF
#: reports a ``file:`` action as ``LINK_LAUNCH`` with ``uri: None`` — whether MuPDF wrote the link
#: itself or it was hand-crafted as a ``/URI`` action — so such a link never reaches
#: :meth:`LinkNavigator.uri_at` at all. The schemes that *do* arrive as an ordinary ``LINK_URI`` are
#: ``javascript:``, ``data:``, ``ftp:`` and ``ms-msdt:``, which is what this is here to stop.
OPENABLE_SCHEMES = frozenset({"http", "https", "mailto"})


def openable_uri(uri: str) -> str | None:
    """``uri`` if a click may hand it to the browser (see :data:`OPENABLE_SCHEMES`), else ``None``.

    A scheme-less URI (``www.example.com``, which some PDFs really do carry) is **not** openable:
    it has no scheme to check, and handing it over would let the shell decide what it meant. It
    stays copy-only, which is what every URI was before M149.
    """
    uri = (uri or "").strip()
    try:
        scheme = urlsplit(uri).scheme.lower()
    except ValueError:
        return None  # a malformed URI is not one we hand to anything
    return uri if scheme in OPENABLE_SCHEMES else None


class LinkNavigator:
    def __init__(self, view: PdfView) -> None:
        self._view = view
        # display page -> [(box, (target display index, how far down the target page to land))].
        # The distance is in the target page's own points, measured from the top of its visible
        # area, and is None when the link names no height at all (M150).
        self._links: dict[int, list[tuple[Box, tuple[int, float | None]]]] = {}
        self._uris: dict[int, list[tuple[Box, str]]] = {}     # display page -> [(box, URI)]
        self._page_maps: dict[str, dict[int, int]] = {}       # source id -> page xref -> index
        self._name_memos: dict[str, dict[str, str | None]] = {}   # source id -> resolved dest names

    def _links_for(self, page_index: int) -> list[tuple[Box, tuple[int, float | None]]]:
        if page_index not in self._links:
            self._build(page_index)
        return self._links[page_index]

    def _uris_for(self, page_index: int) -> list[tuple[Box, str]]:
        if page_index not in self._uris:
            self._build(page_index)
        return self._uris[page_index]

    def _build(self, page_index: int) -> None:
        """One ``get_links`` scan fills both caches: internal (navigable) and URI (copy-only)."""
        vdoc = self._view._vdoc
        ref = vdoc.ordered[page_index]
        source = vdoc.sources[ref.source_id]
        page = vdoc.page_of(ref)
        target_map = link_target_map(vdoc.ordered)
        if ref.source_id not in self._page_maps:
            self._page_maps[ref.source_id] = page_index_map(source)
            self._name_memos[ref.source_id] = {}
        page_of_xref = self._page_maps[ref.source_id]
        names = self._name_memos[ref.source_id]
        boxes: list[tuple[Box, tuple[int, float | None]]] = []
        uris: list[tuple[Box, str]] = []
        for link in page.get_links():
            r = link["from"]
            box = (r.x0, r.y0, r.x1, r.y1)
            if link.get("kind") == fitz.LINK_URI and link.get("uri"):
                uris.append((box, link["uri"]))
                continue
            # The destination is read from the file rather than from ``link["to"]``, which
            # PyMuPDF reports in the *displayed* frame and leaves out entirely for every form but
            # ``/XYZ left top`` — 368 of the corpus's internal links are ``/XYZ null top``, whose
            # position it drops (M150).
            target = (
                read_destination(source, link["xref"], page_of_xref, names)
                if link.get("xref") else None
            )
            target_src = internal_link_target(link)
            if target_src is None:
                if target is None:
                    continue
                target_src = target.page
            dest = target_map.get((ref.source_id, target_src))
            if dest is None:
                continue  # target page isn't in the current document (deleted)
            top = None
            if target is not None and target.page == target_src:
                dest_ref = vdoc.ordered[dest]
                # Only the height is kept. A destination may also name a left edge, and acting on
                # it moves the page sideways under a reader who did not ask for that — the
                # owner's rule is that a link changes how far down the document you are and
                # nothing else (2026-09-20).
                _left, top = content_point(
                    vdoc.page_of(dest_ref), target
                )
            boxes.append((box, (dest, top)))
        self._links[page_index] = boxes
        self._uris[page_index] = uris

    def _hit(
        self, scene_pt: QPointF, entries_for: Callable[[int], Iterable[tuple[Box, _Target]]],
    ) -> _Target | None:
        # The pointer goes into page points once. Mapping each box onto the screen instead cost
        # 16 ms a move on a page with 91 links, because each mapping reads the page twice (M175).
        at = self._view.shown_point_at(scene_pt)
        if at is None:
            return None
        page_index, local = at
        x, y = local.x(), local.y()
        for (x0, y0, x1, y1), target in entries_for(page_index):
            if min(x0, x1) <= x <= max(x0, x1) and min(y0, y1) <= y <= max(y0, y1):
                return target
        return None

    def link_at(self, scene_pt: QPointF) -> int | None:
        """The target **display index** of the internal link under ``scene_pt``, else ``None``."""
        target = self.target_at(scene_pt)
        return None if target is None else target[0]

    def target_at(self, scene_pt: QPointF) -> tuple[int, float | None] | None:
        """``(display index, top)`` for the internal link under ``scene_pt``, else ``None``.

        ``top`` is how far down the target page the link points, in that page's own points from
        the top of its visible area; ``None`` when the link names no height. What
        :meth:`~viewer.pdf_view.PdfView.goto_destination` takes."""
        return self._hit(scene_pt, self._links_for)

    def uri_at(self, scene_pt: QPointF) -> str | None:
        """The URI of the external link under ``scene_pt``, else ``None`` — whatever the document
        says, openable or not. What the context menu's Copy Link Address copies."""
        return self._hit(scene_pt, self._uris_for)

    def openable_uri_at(self, scene_pt: QPointF) -> str | None:
        """The URI under ``scene_pt`` **if a click may open it** (:func:`openable_uri`), else ``None``.

        What a click and the hover cursor ask, so a ``javascript:`` link neither looks clickable nor
        becomes clickable. Returning the URI rather than opening it keeps the browser hand-off out of
        ``viewer/`` — the view emits ``externalLinkClicked`` and ``MainWindow`` calls
        ``ui.about._open_url``, so every URL this app hands to a browser still goes through the one
        function that has always done it.
        """
        uri = self.uri_at(scene_pt)
        return openable_uri(uri) if uri else None

    def navigate_at(self, scene_pt: QPointF) -> bool:
        """If an internal link is under ``scene_pt``, jump to its target page. Returns True if it
        consumed the click. Internal links only — an external one is the view's to hand on."""
        target = self.target_at(scene_pt)
        if target is None:
            return False
        self._view.goto_destination(*target)
        return True

    def invalidate(self) -> None:
        """Drop the cached per-page link boxes — after an edit remaps page indices / targets."""
        self._links.clear()
        self._uris.clear()
        self._page_maps.clear()
        self._name_memos.clear()
