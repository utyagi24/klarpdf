"""Read-only PDF queries for the MCP bridge — the milestone's only genuinely new logic.

Everything here is plain Python over ``model/``: no Qt, no MCP SDK, JSON-ready return values. That
split is deliberate. ``server.py`` becomes a thin adapter whose bugs are schema bugs, and the PDF
behaviour is testable by calling functions rather than by driving a protocol.

Two conventions hold across every function and are part of the tool contract:

* **Pages are 1-based** at this boundary, as they are in the viewer's page counter, in a PDF
  outline (``get_toc`` already returns 1-based targets), and in how anyone asking for "page 4"
  means it. ``model/`` is 0-based throughout; the conversion happens here and nowhere else.
* **Documents are opened through** :class:`~model.virtual_document.VirtualDocument`, not through a
  bare ``fitz.open``. It reads the file into memory rather than holding a handle (so nothing blocks
  a concurrent save), it decrypts an encrypted source once, and it is the same object the transform
  tools will mutate — so the read and write halves of the bridge cannot drift apart on how a
  document is opened.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pymupdf as fitz

from klarpdf.model.destinations import content_point, page_index_map, read_destination
from klarpdf.model.hidden_text import PageMatches, all_text, hidden_lines, search_terms, shown_area
from klarpdf.model.links_remap import internal_link_target
from klarpdf.model.page_text import PageText, is_tilted
from klarpdf.model.pymupdf_constants import (
    PDF_ANNOT_LINK,
    PDF_PERM_ACCESSIBILITY,
    PDF_PERM_ANNOTATE,
    PDF_PERM_ASSEMBLE,
    PDF_PERM_COPY,
    PDF_PERM_FORM,
    PDF_PERM_MODIFY,
    PDF_PERM_PRINT,
    PDF_PERM_PRINT_HQ,
)
from klarpdf.model.shown_letters import read_page, without_copies
from klarpdf.model.virtual_document import PasswordProvider, PasswordRequired, VirtualDocument

if TYPE_CHECKING:  # named in annotations only, so nothing more is imported when the code runs
    from klarpdf.mcp_bridge.replies import (
        ExtractedPage,
        ExtractTextReply,
        FormFieldEntry,
        InfoReply,
        LinkEntry,
        LinksReply,
        OutlineEntry,
        PageSize,
        RenderedPage,
        SearchHit,
    )
    from klarpdf.model.destinations import LinkDict
    from klarpdf.model.tuples import Box

# How many pages `document_info` samples before reporting `has_text_layer: false`. A text document
# answers on page 1; the scan of an 800-page scanned file is what this bound exists to stop.
_TEXT_LAYER_SAMPLE_PAGES = 20

# The advisory permission bits, named — a bitfield is not an answer an agent can act on. The model
# normalises "restricts nothing" to -1, which has every bit set, so an unrestricted document falls
# out as all-true here with no special case.
PERMISSION_BITS = {
    "print": PDF_PERM_PRINT,
    "modify": PDF_PERM_MODIFY,
    "copy": PDF_PERM_COPY,
    "annotate": PDF_PERM_ANNOTATE,
    "fill_forms": PDF_PERM_FORM,
    "accessibility": PDF_PERM_ACCESSIBILITY,
    "assemble": PDF_PERM_ASSEMBLE,
    "print_high_quality": PDF_PERM_PRINT_HQ,
}


def _password_provider(password: str | None) -> PasswordProvider | None:
    """Adapt a plain password string to the model's ``(path, retry) -> str | None`` provider.

    Returns ``None`` when no password was given, which is what makes an encrypted document raise
    :class:`PasswordRequired` instead of hanging on a prompt that has no user behind it. On a wrong
    password the provider declines the retry rather than looping forever — an agent gets one answer,
    not an infinite authentication loop.
    """
    if password is None:
        return None
    return lambda _path, retry: None if retry else password


@contextmanager
def open_document(path: str | os.PathLike[str], password: str | None = None) -> Iterator[VirtualDocument]:
    """Open ``path`` as a :class:`VirtualDocument` and close it on the way out.

    Every tool goes through here so no code path can leak the in-memory source copies.
    """
    vdoc = VirtualDocument.from_path(os.fspath(path), password_provider=_password_provider(password))
    try:
        yield vdoc
    finally:
        vdoc.close()


def _page_of(vdoc: VirtualDocument, index0: int) -> fitz.Page:
    """The live source page behind output index ``index0`` (0-based)."""
    ref = vdoc.ordered[index0]
    return vdoc.sources[ref.source_id][ref.source_page_index]


_NO_PAGES = (
    "`pages` is an empty list, so it names no page. Name at least one page, or leave `pages` out "
    "to use every page."
)


def resolve_pages(
    vdoc: VirtualDocument, pages: Sequence[object] | None, *, when_empty: str = _NO_PAGES
) -> list[int]:
    """Turn a caller's 1-based page list into validated 0-based indices, in document order.

    ``None`` means the whole document. An out-of-range number is an error rather than a silent
    clamp: an agent that asked for page 900 of a 300-page file has a wrong belief, and quietly
    returning page 300 would confirm it.

    An empty list is an error too, with the message ``when_empty`` (M199, #503). It names no page,
    and every tool that took one did nothing and said nothing: a read found no marks on a file with
    160, `delete_pages` and `rotate` wrote a copy that changed nothing, and `redact_text` said its
    text was not found. A tool whose list cannot be left out passes a message of its own.
    """
    count = vdoc.page_count
    if pages is None:
        return list(range(count))
    if not pages:
        raise ValueError(when_empty)
    out: list[int] = []
    for page in pages:
        if not isinstance(page, int) or isinstance(page, bool):
            raise ValueError(f"page numbers must be integers, got {page!r}")
        if not 1 <= page <= count:
            raise ValueError(f"page {page} is out of range — the document has {count} pages")
        if page - 1 not in out:
            out.append(page - 1)
    return sorted(out)


def parse_box(entry: object) -> Box:
    """A caller's ``[x0, y0, x1, y1]`` as a box, or a ``ValueError`` saying what is wrong with it.

    Shared by ``annotate`` and ``redact_regions``, which read a box the same way. It has to be a list,
    not just anything that can be looped over: ``redact_regions`` read the string ``"1234"`` as four
    numbers, one per character, and redacted the box ``(1, 2, 3, 4)``. It also answered ``5`` and
    ``["a", 1, 2, 3]`` with Python's own error, where ``annotate`` said what a box is (M174.2).
    """
    if not isinstance(entry, (list, tuple)):
        raise ValueError(f"box must be four numbers; got {entry!r}")
    try:
        values = [float(v) for v in entry]
    except (TypeError, ValueError):
        raise ValueError(f"box must be four numbers; got {entry!r}") from None
    if len(values) != 4:
        raise ValueError(f"box must be [x0, y0, x1, y1]; got {list(entry)!r}")
    x0, y0, x1, y1 = values
    if x0 >= x1 or y0 >= y1:
        raise ValueError(f"box {values} is empty or inverted")
    return (x0, y0, x1, y1)


def _whole_page(page: fitz.Page) -> fitz.Rect:
    """All of ``page`` (its ``/MediaBox``), in the coordinates ``search`` reports boxes in.

    A file can show only part of a page. The rest still holds whatever was drawn there, and other
    programs read text from it (TC-045, #526). Those coordinates start at the top-left of the part
    shown, so the rest lies at negative numbers or beyond its width and height.

    PyMuPDF gives ``mediabox`` as the file has it, and ``cropbox`` measured down from the top of
    the media box. Neither turns with ``/Rotate``. ``page.mediabox * page.transformation_matrix *
    page.derotation_matrix`` looks like the same answer, and is wrong on a turned page whose shown
    part is smaller than the page. Measured on twelve shapes: three pairs of boxes, each at four
    rotations (M199).
    """
    media, crop = page.mediabox, page.cropbox
    # `0.0 - crop.y0`, not `-crop.y0`: the minus sign alone gives -0.0, and a message prints "-0".
    return fitz.Rect(media.x0 - crop.x0, 0.0 - crop.y0, media.x1 - crop.x0, media.height - crop.y0)


def require_on_page(vdoc: VirtualDocument, index0: int, box: Box, *, whole_page: bool = False) -> None:
    """Refuse ``box`` if no part of it lies on the page at ``index0`` (M199, #502, #520).

    Shared by ``annotate`` and ``redact_regions``. Both accepted such a box and reported success:
    ``annotate`` wrote a mark nobody could see, and ``redact_regions`` listed the page under
    ``pages_redacted`` with nothing removed. A box that is partly on the page is allowed, because
    its part on the page is marked or removed. A box that only touches an edge covers nothing on
    the page, so it is refused too.

    ``annotate`` measures the part a viewer shows, because a mark anywhere else cannot be seen.
    ``redact_regions`` passes ``whole_page``: text outside the part shown is still in the file, and
    a redaction must be able to remove it. Measuring the part shown refused that (TC-045, P1).
    With ``whole_page``, a box beyond even the whole page is allowed when text lies under it: a
    page can draw text there, ``search`` finds it, and a redaction removes it (M200).
    """
    page = _page_of(vdoc, index0)
    shown, whole = fitz.Rect(shown_area(page)), _whole_page(page)
    bounds = whole if whole_page else shown
    x0, y0, x1, y1 = box
    off_page = x1 <= bounds.x0 or x0 >= bounds.x1 or y1 <= bounds.y0 or y0 >= bounds.y1
    if off_page and whole_page and PageText(page, hidden=True).text_under(box).strip():
        return
    if off_page:
        shows_part = shown != whole
        raise ValueError(
            f"box {list(box)} lies wholly outside page {index0 + 1}, which is "
            f"[{bounds.x0:g}, {bounds.y0:g}, {bounds.x1:g}, {bounds.y1:g}] in points. Boxes "
            "measure from the top-left of "
            + ("the part of the page a viewer shows" if shows_part else "the page")
            + (f" without its {page.rotation}° rotation" if page.rotation else "")
            + ", as `search` reports them."
            + (" A mark outside that part could not be seen." if shows_part and not whole_page else "")
            # TC-048 N5: the rule is "unless text lies under it", and the message says so.
            + (" A box beyond the page is accepted only when text lies under it, and none does."
               if whole_page else "")
            + " Nothing was written."
        )


# ---- query/route: the cheap calls an agent makes before committing to content ----


def document_info(path: str, password: str | None = None) -> InfoReply:
    """Size, page count, encryption, text layer, outline — the routing call.

    Answers *before* any content is loaded, which is the point: it is how an agent decides whether
    to search, extract, or rasterise, instead of pulling an 800-page file into its context to find
    out. An encrypted document with no password reports what it is rather than failing, so the
    caller learns to supply one.

    **``encrypted`` is a fact about the file, not about this call.** It used to be
    ``password is not None`` — which answers "did the caller hand me a password?" — so an
    owner-password document, the kind that opens freely and still forbids copying, reported
    ``false`` from the one tool documented as the call that answers what changes everything else
    (TC-002 ISSUE 5). Two distinct protections have to come back true here: a *user* password,
    without which the file will not open, and an *owner* password, which restricts what may be
    done with it. ``needs_password`` is what separates them.
    """
    size = os.path.getsize(path)
    try:
        with open_document(path, password) as vdoc:
            first = _first_page_with_text(vdoc)
            info = vdoc.effective_metadata()
            encryption = vdoc.origin_encryption()
            return {
                "path": os.path.abspath(path),
                "pages": vdoc.page_count,
                "size_bytes": size,
                "encrypted": encryption is not None,
                "encryption": encryption,
                "needs_password": False,
                "permissions": _permissions(vdoc.permissions),
                "has_text_layer": first is not None,
                "first_page_with_text": first,
                "has_outline": vdoc.has_outline(),
                "title": info.get("title") or None,
                "author": info.get("author") or None,
                "page_sizes": _page_sizes(vdoc),
            }
    except PasswordRequired:
        return {
            "path": os.path.abspath(path),
            "size_bytes": size,
            "encrypted": True,
            "needs_password": True,
        }


def _permissions(flags: int) -> dict[str, bool]:
    """The document's advisory permissions, named. Advisory: honoured by most viewers, enforced by
    nothing but the password, so this reports what the document *asks* for. ``flags`` are the
    limits written in the file, whichever password opened it; given the owner password, this
    reported every permission as ``true`` (#550, M202.2)."""
    return {name: bool(flags & bit) for name, bit in PERMISSION_BITS.items()}


def _first_page_with_text(vdoc: VirtualDocument) -> int | None:
    """1-based number of the first sampled page carrying extractable text, else ``None``.

    Sampled, not exhaustive — see :data:`_TEXT_LAYER_SAMPLE_PAGES`. A ``None`` from a long document
    therefore means "no text in the first 20 pages", which is the honest claim and the one that
    matters: it is the difference between a searchable PDF and a scan that would need OCR.

    **Text a viewer does not show counts** (M201, #535): outside the visible area, or cut off on
    the page. ``search`` finds it and ``extract_text`` lists it since M200. Before, a file whose only
    text lay outside the visible area was reported as a scan, so a caller who trusted this would not
    look, and would render a page that shows nothing. Of the 565 files in the owner's test folder that
    open without a password, only the copies of TC-048's ``f13_only_hidden.pdf`` get a different
    answer (2026-12-06).
    """
    for index0 in range(min(vdoc.page_count, _TEXT_LAYER_SAMPLE_PAGES)):
        if all_text(_page_of(vdoc, index0)).strip():
            return index0 + 1
    return None


def _page_sizes(vdoc: VirtualDocument) -> list[PageSize]:
    """Distinct page geometries with the pages holding each — a mixed-size document is worth
    knowing about before a split, and listing all 800 pages of a uniform one is noise.

    ``rotation`` is reported, and is part of what makes two geometries distinct, because
    ``width_pt``/``height_pt`` are the **displayed** dimensions while ``clip`` and
    ``redact_regions`` take **unrotated** ones. Without it a natively-landscape page and a
    portrait page turned 90° are the same row, so a caller computing a box from these numbers has
    no way to know which convention it is in (TC-008). Reporting the angle is what lets them tell:
    a non-zero rotation means box coordinates are not in the space these dimensions describe.
    """
    seen: dict[tuple[float, float, int], list[int]] = {}
    for index0 in range(vdoc.page_count):
        width, height = vdoc.page_visible_size(index0)
        ref = vdoc.ordered[index0]
        native = vdoc.sources[ref.source_id][ref.source_page_index].rotation
        rotation = native if ref.rotation_override is None else ref.rotation_override
        seen.setdefault((round(width, 1), round(height, 1), rotation % 360), []).append(index0 + 1)
    return [
        {"width_pt": w, "height_pt": h, "rotation": rot, "pages": pages}
        for (w, h, rot), pages in sorted(seen.items(), key=lambda kv: -len(kv[1]))
    ]


def outline(path: str, password: str | None = None) -> list[OutlineEntry]:
    """The document outline (bookmarks) as ``{level, title, page, top}``, nesting preserved.

    Read through ``remapped_toc`` rather than raw ``get_toc`` so the transform tools get the correct
    outline for free once they start reordering pages — the remap is what keeps a bookmark pointing
    at its own page after a move, and dropping it here would mean two different answers to
    "what is the outline" depending on which tool asked.

    ``top`` is **how far down its page the bookmark lands**, in that page's own points measured
    from the top of its visible area — the frame ``search`` and ``get_heading_candidates`` report
    boxes in. ``null`` means the bookmark names only the page, which is what most outlines do.

    It is here so that read → edit → write is lossless (M150.2, #361): the shape ``set_outline``
    takes is the shape this returns, so carrying a position through is sending back the key that
    arrived. Without it, a caller who renamed one bookmark flattened every other bookmark's
    position to a page top and was told only ``replaced: N``.

    **What the file says, not what a viewer will do with it.** 51 bookmarks in the corpus name a
    spot outside their own page; the number is reported as written, and a viewer pulls it back onto
    the page. Clamping here would make this tool disagree with the document it is describing.
    """
    with open_document(path, password) as vdoc:
        return [
            {"level": entry[0], "title": entry[1], "page": entry[2],
             "top": _round(vdoc.entry_top(entry))}
            for entry in vdoc.remapped_toc()
        ]


def _round(value: float | None) -> float | None:
    """A measurement rounded for the reply, or ``None``. Two decimals, as every box here is."""
    return None if value is None else round(value, 2)


# ---- query: links (M138) -----------------------------------------------------
#
# How many links one `get_links` reply may carry, and how many characters of JSON, on the two-cap
# pattern `get_annotations` arrived at the hard way (M113.2). Kept here rather than taken from
# `config.py` for the reason that module's own docstring gives: this layer is a library that does
# not know it is being served, and `server.py` passes the server's numbers in.
#
# The count is sized against real navigation sets — 621 links on a 146-page manual, 502 on a
# 320-page prospectus — and the character cap exists because the count alone does not bound a
# reply: an entry runs 127-647 characters, and those 502 links serialise to 79,518.
MAX_LINKS = 500
MAX_LINK_CHARS = 60_000

# PyMuPDF's own kind constants, named. An integer is not an answer an agent can branch on, and the
# names are the vocabulary the PDF spec uses for the action types, so a caller who knows PDFs and a
# caller who does not both read the same word.
_LINK_KINDS = {
    fitz.LINK_NONE: "none",
    fitz.LINK_GOTO: "goto",
    fitz.LINK_URI: "uri",
    fitz.LINK_LAUNCH: "launch",
    fitz.LINK_NAMED: "named",
    fitz.LINK_GOTOR: "gotor",
}

# The kinds that name a file rather than a page — `file` is where they point, and is as much part
# of "where does this document send me" as a URI is.
#
# There is no matching `_INTERNAL_KINDS` here any more, and its absence is the point (M138.2). The
# internal-target rule lives in `model/links_remap.py:internal_link_target` and is *imported*: this
# module had its own copy, which agreed with the model on the restriction that matters — a
# `LINK_GOTOR`'s `page` belongs to the *other* file, so it is never a `target_page` — and then
# diverged on the part it had not measured. The model guards `isinstance(page, int)`; the copy
# tested `page >= 0`, which raises `TypeError` on the string spelling PyMuPDF hands back for a
# destination it could not pattern-match, and took a whole 119-link document down over 18 of them
# (TC-019). One rule, one place, read by the viewer and the bridge alike.
_FILE_KINDS = (fitz.LINK_LAUNCH, fitz.LINK_GOTOR)


def _kind_name(link: LinkDict) -> str:
    """``link``'s action type as a name — **what the document declares**, not how it parsed (M138.3).

    A kind PyMuPDF grows later reports as its own integer, in string form — honest about being
    unrecognised, where falling back to ``"none"`` would claim the link goes nowhere.

    **One correction is applied, to ``named``.** The two internal kinds answer different questions
    for a caller: ``goto`` writes its destination down, ``named`` writes a *nickname* the document
    keeps a lookup table for. PyMuPDF decides between them by pattern-matching a URI it builds
    itself, and only recognises ``#page=N`` and ``#page=N&zoom=…``; a perfectly ordinary
    ``<< /S /GoTo /D [46 0 R /Fit] >>`` becomes ``#page=4&view=Fit``, matches neither, and is
    labelled ``LINK_NAMED``. Nothing about that link is named — it has no nickname and there is no
    table to look it up in. Measured: **18 of the Cisco 2025 annual report's 119 links**, beside
    95 identical links whose only difference is a ``/XYZ`` view instead of ``/Fit``.

    ``nameddest`` is what separates them, and it is set by construction rather than inferred:
    PyMuPDF writes it **only** on the branch that actually resolved a name
    (``self.named['nameddest'] = named``), so its absence on a ``LINK_NAMED`` means the link
    reached that label through the URI fallback. Verified on two real documents with no overlap —
    all 18 Cisco links lack it, all 37 of `kasaragodhr.pdf`'s genuine named destinations carry it.

    A named destination that fails to resolve still reports ``named``: the document really does use
    a nickname there, and the lookup failing is a fact about the document, not about the parse.
    """
    kind = link.get("kind", fitz.LINK_NONE)
    if kind == fitz.LINK_NAMED and "nameddest" not in link:
        return _LINK_KINDS[fitz.LINK_GOTO]
    return _LINK_KINDS.get(kind, str(kind))


def _describe_link(
    link: LinkDict, page: fitz.Page, page_number: int, page_count: int, text: PageText,
    vdoc: VirtualDocument | None = None, names: dict[str, str | None] | None = None,
) -> LinkEntry:
    """One ``get_links()`` entry as the tool reports it, with its anchor text read off the page.

    **The rect is derotated, and that is not cosmetic** (M138.1). ``page.get_links()`` reports a
    link's rectangle in *displayed* space — the space that turns with ``/Rotate`` — while
    ``search``, ``redact_regions``, ``clip`` and ``annot.rect`` all work in the **unrotated** one.
    Links are the odd one out: an annotation's own ``rect`` comes back unrotated at every angle
    (`annotations.py:_describe` pins it), so the two APIs that look like siblings disagree, and
    assuming they agreed was wrong at 90°, 180° and 270° alike.

    Measured on a 400x700 page carrying one link at ``[70, 88, 220, 104]``: `get_links` reports
    ``[596, 70, 612, 220]`` at 90°, ``[180, 596, 330, 612]`` at 180°, ``[88, 180, 104, 330]`` at
    270°. ``* page.derotation_matrix`` returns the original quadruple at all four angles.

    Two things were broken by it, one loud and one silent. A caller feeding a link's rect to
    `redact_regions` — "redact every external link on this page", the tool's own privacy use
    case — would have cleared a band somewhere else on the page. And ``text`` came back **null on
    every rotated page**, because :class:`PageText` indexes ``get_text("words")`` in unrotated
    space, so no word centre could ever fall inside a rotated rectangle. Both are fixed by the one
    multiplication, which is why it happens here rather than at the field.
    """
    box = tuple(link["from"] * page.derotation_matrix)
    kind = link.get("kind", fitz.LINK_NONE)
    anchor = text.word_text_under(box)
    target_page = _target_page(link, page_count)
    return {
        "page": page_number,
        "rect": [round(v, 2) for v in box],
        "kind": _kind_name(link),
        "target_page": target_page,
        "target_top": _round(_target_top(link, page, target_page, vdoc, names)),
        "uri": link.get("uri") if kind == fitz.LINK_URI else None,
        "file": link.get("file") if kind in _FILE_KINDS else None,
        "text": anchor or None,
    }


def _target_top(
    link: LinkDict, page: fitz.Page, target_page: int | None,
    vdoc: VirtualDocument | None, names: dict[str, str | None] | None,
) -> float | None:
    """How far down its target page this link lands, or ``None`` when it names no spot.

    Measured in the target page's own points from the top of its visible area — the frame
    ``search`` and ``get_heading_candidates`` use, and the frame ``set_outline`` takes. That is the
    whole point of returning it (M150.2, #361): for a large class of documents the printed contents
    page *is* a stack of links, and the publisher already aimed each one at the right line. On
    `Cisco_FORM10-K.pdf` all 221 internal links carry a height, spread from 18 to 734 pt down their
    pages — *Risk Factors* lands 644.5 pt down page 12. Without this, the route from that contents
    page to a real outline threw every one of those lines away and kept only the page number.

    Read from the file rather than from ``get_links``'s own ``to``, which reports the spot in the
    *displayed* frame and omits it entirely for every destination form but one — 368 of the
    corpus's internal links name a spot it does not report at all (`PLAN.md` §M150.1).
    """
    xref = link.get("xref")
    if vdoc is None or not xref or target_page is None:
        return None
    dest = read_destination(page.parent, xref, page_index_map(page.parent), names)
    if dest is None:
        return None
    return content_point(_page_of(vdoc, target_page - 1), dest)[1]


def _target_page(link: LinkDict, page_count: int) -> int | None:
    """The **1-based** page an internal link jumps to, or ``None`` when it names none.

    The resolution itself is :func:`~model.links_remap.internal_link_target`, shared with the
    viewer's click navigation and with the save path's link remap, so all three agree on what a
    destination means — including that PyMuPDF spells the target page two ways with two different
    bases, which that function documents and measures.

    What is added here is the **range check**, which the other two callers get for free: they look
    the index up in a page map and a miss simply drops the link, while this one would otherwise
    print it. A destination naming page 900 of a 128-page document is a broken link, and answering
    ``900`` sends a reader somewhere that does not exist.
    """
    index = internal_link_target(link)
    if index is None or index >= page_count:
        return None
    return index + 1


def _resolve_kinds(kinds: list[str] | None) -> set[str] | None:
    """A caller's ``kinds`` filter as a set of kind names, or ``None`` for no filter.

    An unknown name is an error naming the ones that exist, not a silent empty result — the same
    rule M106 settled for annotation colours. A caller who asked for ``"external"`` and got
    ``count: 0`` has been told this document has no external links, which may be false.

    ``"none"`` is deliberately **not** offered (M138.1, TC-017 FINDING 1): a ``/Link`` carrying no
    action at all is never returned, so filtering for it could only ever produce ``count: 0`` —
    which is the same false statement the paragraph above exists to prevent, made by the error
    message instead of by the reply. Those links are reported as ``links_without_action`` on the
    reply rather than as rows. The kind stays in :data:`_LINK_KINDS` so that a link PyMuPDF someday
    does hand back as kind 0 is *named* rather than rendered as a bare integer.
    """
    if kinds is None:
        return None
    known = set(_LINK_KINDS.values()) - {"none"}
    unknown = [k for k in kinds if k not in known]
    if unknown:
        raise ValueError(
            f"unknown link kind(s) {', '.join(repr(k) for k in unknown)}; this document format "
            f"has {', '.join(sorted(known))}"
        )
    return set(kinds)


def links(
    path: str,
    pages: list[int] | None = None,
    *,
    kinds: list[str] | None = None,
    password: str | None = None,
    max_links: int = MAX_LINKS,
    max_chars: int = MAX_LINK_CHARS,
    offset: int = 0,
) -> LinksReply:
    """Every link annotation on ``pages`` (default: all), in document order.

    The navigation structure a PDF already carries and nothing here could read. It is exact rather
    than inferred: for a large class of documents the printed contents page *is* a stack of link
    annotations, each one carrying its target page, its title as the words under its rectangle, and
    its level as the indent of that rectangle — authored by the publisher, not guessed from
    typography (PLAN.md §M138-M140). It is also the only way to ask where a document points
    outwards, which is a privacy question as much as a navigation one.

    **Links are not annotations here**, however the spec files them. PyMuPDF excludes them from
    ``Page.annots()`` entirely — 0 returned across a 146-page document carrying 621 links, even
    asking for ``PDF_ANNOT_LINK`` explicitly — so this is a second traversal, not a filter over
    ``get_annotations``.

    **Nothing is deduplicated.** A magazine links each contents entry twice, once on its photograph
    and once on its caption, and the photograph's rectangle covers no text, so that entry arrives as
    two rows, one of them with ``text: null``. Both are true statements about the file; which of
    them is a contents entry is a judgement, and a judgement made here would be invisible and
    unappealable (the rule M140 states as *tag, do not filter*).

    **One thing is not returned, and it is counted rather than hidden.** ``get_links()`` omits a
    ``/Link`` annotation carrying no ``/A`` and no ``/Dest`` — a dead hotspot, of which one real
    35-page brochure has exactly one. Omitting it is right: it is not a place the document points.
    Omitting it *silently* was not, because the natural way to check this tool is to count
    ``/Subtype/Link`` in the file, and that count came out one higher with nothing in the reply to
    say why (TC-017 FINDING 1). ``links_without_action`` closes the arithmetic.

    **What it reads is annotations**, which is less than every address the document shows a reader:
    a URL merely typeset on the page carries no annotation and is not here, though most viewers
    auto-linkify it. That belongs in the contract rather than in the code, and it is in the tool's
    description and in ``klarpdf://docs/get_links``.

    **Paginated on the same two bounds as ``get_annotations``, and for the same measured reason.**
    A count cap alone does not bound a reply: 502 links on a 320-page prospectus serialise to
    79,518 characters. Whichever cap is reached first, whole links are dropped rather than trimmed
    and ``more_available`` is set. ``kinds`` narrows *before* the caps, so filtering to ``uri``
    reduces the total honestly rather than hiding part of it behind a page boundary.
    """
    if offset < 0:
        raise ValueError(f"offset must be >= 0; got {offset}")
    wanted = _resolve_kinds(kinds)
    with open_document(path, password) as vdoc:
        indices = resolve_pages(vdoc, pages)
        all_found: list[LinkEntry] = []
        name_memos: dict[str, dict[str, str | None]] = {}
        by_kind: Counter[str] = Counter()
        without_action = 0
        unresolved = 0
        for index0 in indices:
            page = _page_of(vdoc, index0)
            # The word index is the cost of this loop, so it is built only once a link on this
            # page has survived `kinds` — which is what makes a filtered call cheap as well as
            # small: all 502 links of a 320-page prospectus take 0.99 s, its 37 `uri` ones 0.06 s.
            text = None
            # One cache of resolved destination names per page's source document. Without it every
            # link re-parses the whole table, which is quadratic on the documents that lean on
            # names (`PLAN.md` §M150.1 measured 197 ms on one manual).
            names = name_memos.setdefault(vdoc.ordered[index0].source_id, {})
            raw = page.get_links()
            # `get_links()` silently omits a `/Link` annotation with no `/A` and no `/Dest` — a
            # dead hotspot a designer left behind. Excluding it from *where this document points*
            # is right; excluding it without saying so is what left an auditor reconciling 156
            # against a raw count of 157 with nothing in the reply to explain the gap (TC-017
            # FINDING 1). `annot_xrefs()` is a metadata read, measured at 0.03 s over 35 pages.
            without_action += sum(
                1 for _xref, subtype, _name in page.annot_xrefs()
                if subtype == PDF_ANNOT_LINK
            ) - len(raw)
            for link in raw:
                kind = _kind_name(link)
                by_kind[kind] += 1          # the census is of the document, not of the filter
                if wanted is not None and kind not in wanted:
                    continue
                if text is None:
                    text = PageText(page)
                entry = _describe_link(
                    link, page, index0 + 1, vdoc.page_count, text, vdoc, names
                )
                if entry["target_page"] is None and entry["kind"] in ("goto", "named"):
                    unresolved += 1
                all_found.append(entry)
        total = len(all_found)
        found: list[LinkEntry] = []
        used = 0
        for entry in all_found[offset:]:
            if len(found) >= max_links:
                break
            size = len(json.dumps(entry))
            # Always take at least one: an empty batch with `more_available: true` pages forever.
            if found and used + size > max_chars:
                break
            found.append(entry)
            used += size
        more_available = offset + len(found) < total
        result: LinksReply = {
            "count": len(found),
            "total_links": total,
            "offset": offset,
            "links": found,
            # Over the whole scanned range and before `kinds`, so a caller who filtered to `uri`
            # still learns the document holds 465 internal jumps — and one who filtered to nothing
            # learns what a second, narrower call would cost.
            "kinds": dict(sorted(by_kind.items())),
            # Not a row and not an error: the number of `/Link` annotations in scope that name no
            # destination at all. Almost always 0; when it is not, it is the difference between
            # `total_links` and a raw `/Subtype/Link` count, and saying so is what makes that
            # reconciliation possible.
            "links_without_action": without_action,
            # An internal link that named no page this tool could find — a destination missing from
            # the document's own name tree, or one pointing past its last page. The row is still
            # returned, with `target_page: null`: it is a real link and its rectangle and anchor
            # text are still true, so dropping it would hide a broken document rather than report
            # one. Counted over the rows actually returned, so it moves with `kinds` and `offset`.
            "links_with_unresolved_target": unresolved,
            "pages_scanned": [i + 1 for i in indices],
            "source": os.path.abspath(path),
            "more_available": more_available,
        }
        if more_available:
            result["warnings"] = [
                f"{total} links in scope; returned {len(found)} starting at offset {offset}. "
                f"Call again with offset: {offset + len(found)} for the rest, or narrow with "
                "`kinds` / `pages`."
            ]
        return result


def search(
    path: str,
    query: str,
    *,
    match_case: bool = False,
    whole_words: bool = False,
    password: str | None = None,
) -> list[SearchHit]:
    """Locate ``query`` and return one hit per **occurrence**: page, snippet, and boxes.

    The same semantics as the app's find bar (M75.1), because they are the same primitives — MuPDF's
    ``search_for`` is always case-insensitive and always matches inside words, so both filters are
    applied afterwards against the text actually under each hit box:

    * ``whole_words`` off, the query is a **list of words**, any of which matches on its own, each
      still matching inside longer words. On, the query is **one phrase** and neither end may sit
      inside a longer word.
    * ``match_case`` compares the text under the box against the term that found it.

    A phrase that wraps a line break occupies a rectangle on **each** line — MuPDF returns the
    match that way, and every rectangle is real because ``redact_text`` has to clear all of them.
    They are grouped back into one hit rather than reported as several, so a count is a count of
    occurrences: ``boxes`` is normally one box, and two when the match wraps. The ``snippet`` joins
    the lines, so a wrapped match reads as the whole phrase.

    Per-hit text comes from :class:`~model.page_text.PageText`, which indexes a page once and serves
    every hit on it. This is the reuse the milestone was shrunk for: the naive ``get_textbox`` call
    re-extracts the whole page per hit (~31 ms), which took ~37 minutes on a one-letter query over a
    320-page file, and it answers by clipping so it returns the neighbouring line as often as not.

    Unlike the viewer, hits inside the app's own overlay text boxes and form widgets are **not**
    excluded — a freshly opened document has no pending overlays, and an agent searching a file
    wants what the file says.

    Each hit carries ``invisible`` (M95): the text is in the file but a reader cannot see it. It is
    reported because a caller has no other way to find out. ``search`` looks identical for visible
    and invisible text, ``render_page`` shows nothing there, and a human comparing renders before
    and after a redaction sees a clean result either way — which is how TC-003's bill kept its
    account number through a redaction that everything reported as successful.

    ``invisible_reason`` says why (M200): ``outside_visible_area``, ``clipped``,
    ``no_visible_ink`` or ``not_drawn``. The first two are text PyMuPDF's ordinary reading leaves
    out and other programs read, so ``search`` found neither before M200 (TC-045, #526). See
    :mod:`klarpdf.model.hidden_text`, and :meth:`~model.page_text.PageText.unseen` for what
    the third can and cannot see. The fourth is a tag's replacement text, or an invisible copy of
    drawn text (M209, #579): ``search`` reads the letters the page shows
    (:mod:`klarpdf.model.shown_letters`). ``partly_shown`` says that part of the match shows
    (TC-048 N1).
    """
    terms = search_terms(query, whole_words)   # an empty query has none (#537)
    hits: list[SearchHit] = []
    if not terms:
        return hits
    with open_document(path, password) as vdoc:
        for index0 in range(vdoc.page_count):
            page = _page_of(vdoc, index0)
            matches = PageMatches(page, terms)
            if not matches:
                continue
            text = PageText(page, hidden=True)
            found = matches.grouped(text)
            if len(terms) > 1:  # one term already arrives in reading order
                found.sort(key=lambda f: (round(f.boxes[0][1], 1), f.boxes[0][0]))
            seen: set[tuple[tuple[float, ...], ...]] = set()
            for boxes, term, read in found:   # `read`: the reading the match was found in (M209)
                key = tuple(tuple(round(v, 2) for v in box) for box in boxes)
                if key in seen:
                    continue  # two terms landing on the same text is still one hit
                seen.add(key)
                if whole_words and not all(read.is_whole_word(box) for box in boxes):
                    continue
                if match_case and not all(read.matches_case(box, term) for box in boxes):
                    continue
                hidden = matches.hidden(boxes, read)
                hit: SearchHit = {
                    "page": index0 + 1,
                    "snippet": read.snippet_for(boxes),
                    "boxes": [[round(v, 2) for v in box] for box in boxes],
                    "invisible": hidden is not None,
                    "invisible_reason": hidden.reason if hidden else None,
                    "partly_shown": hidden.partly if hidden else False,
                }
                outlines = matches.outlines(boxes)
                if any(is_tilted(outline, box) for outline, box in zip(outlines, boxes, strict=True)):
                    # Corners in order around the shape, so a caller can draw it as given (M208.2).
                    hit["outlines"] = [[[round(x, 2), round(y, 2)] for x, y in (ul, ur, lr, ll)]
                                       for ul, ur, ll, lr in outlines]
                hits.append(hit)
    return hits


# ---- query: content ----------------------------------------------------------


def extract_text(path: str, pages: list[int] | None = None, password: str | None = None) -> ExtractTextReply:
    """Text of ``pages`` (1-based; ``None`` = all), one entry per page, in document order.

    ``table_pages`` names the pages carrying ruled lines or shaded bands, where ``get_tables`` may
    return the same content as rows instead of as a flat run of values (M141).

    **It exists because nothing else tells the caller a table was there.** The text of a table comes
    back complete — every cell, in reading order — but flattened, so an agent reading a filing sees
    a column of names and percentages with nothing saying they form a grid, and never calls the tool
    that would hand it back structured. Reading the tables to find out is not affordable here: on
    the M141 corpus (2026-09-13) it cost 72x ``get_text``. Counting ruled and shaded edges cost
    1.0-1.6x, so the hint roughly doubles this call and still leaves it far below ``get_tables``.

    Deliberately over-inclusive: on that corpus it names all 72 of the 172 pages where
    ``get_tables`` returns a table, plus 84 where it does not. Missing a table is the expensive
    error; naming one page too many costs a call.

    ``hidden_text`` lists the text a page holds and does not show (M200, #526): outside the part a
    viewer shows, or cut off on the page. ``text`` stays what the page shows, so an agent cannot
    take hidden text for what the reader sees. Present only on a page that has some. See
    :func:`klarpdf.model.hidden_text.hidden_lines` for what it costs.

    ``text`` is what the app gives when the reader selects the page's text and copies it (the owner,
    2026-12-12): the letters the page shows, not a tag's replacement text, and an invisible copy of
    drawn text left out (M209, :mod:`klarpdf.model.shown_letters`). Neither is listed in
    ``hidden_text``.
    """
    # Imported here rather than at module scope: `tables` imports this module for `open_document`
    # and `resolve_pages`, so a top-level import would be circular.
    from klarpdf.mcp_bridge.tables import MIN_RULES, horizontal_rules

    with open_document(path, password) as vdoc:
        indices = resolve_pages(vdoc, pages)
        rendered: list[ExtractedPage] = []
        ruled: list[int] = []
        for i in indices:
            page = _page_of(vdoc, i)
            textpage = read_page(page, fitz.TEXTFLAGS_TEXT, everything=False)
            full = str(page.get_text("text", textpage=textpage))
            # What selecting the page's text in the app and copying it gives (M209): the letters the
            # page shows, less an invisible copy of drawn text.
            entry: ExtractedPage = {"page": i + 1, "text": without_copies(page, textpage, full)}
            hidden = hidden_lines(page, full)
            if hidden:
                entry["hidden_text"] = [
                    {"text": run.text, "reason": run.reason, "line": run.line} for run in hidden
                ]
            rendered.append(entry)
            if horizontal_rules(page) >= MIN_RULES:
                ruled.append(i + 1)
        return {"page_count": vdoc.page_count, "pages": rendered, "table_pages": ruled}


def render_page(
    path: str,
    page: int,
    dpi: int = 150,
    password: str | None = None,
    clip: list[float] | None = None,
) -> RenderedPage:
    """Rasterise one page — or one region of it — to PNG bytes, for what text cannot answer.

    Rendered from :meth:`PyMuPDFEngine.render_output`, the same in-memory build a Save would write,
    so the image shows the document as it *would be* produced rather than as it was stored: page
    order, rotation and any pending edits are already applied. On a freshly opened file those are
    identity, but the transform tools share this path and must not need a second one.

    ``clip`` (M99) narrows the render to ``[x0, y0, x1, y1]`` in page points — validated against the
    *rendered* page rather than the stored one, because that is the rect ``get_pixmap`` will clip
    against once rotation has been applied. ``width_px``/``height_px`` follow the clip, not the
    page: a caller sizing anything from them would otherwise be told the dimensions of an image it
    did not receive.
    """
    from klarpdf.model.edit_engine import PyMuPDFEngine
    from klarpdf.model.export import resolve_clip

    if dpi <= 0:
        raise ValueError(f"dpi must be positive, got {dpi}")
    with open_document(path, password) as vdoc:
        (index0,) = resolve_pages(vdoc, [page])
        out = PyMuPDFEngine().render_output(vdoc)
        try:
            rect = resolve_clip(out[index0], clip)
            pixmap = out[index0].get_pixmap(
                matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), clip=rect, alpha=False
            )
            return {
                "page": page,
                "dpi": dpi,
                # Echoed in the caller's own space, not `rect`'s. `resolve_clip` hands back a
                # *displayed*-space rect for the rasteriser, and on a rotated page that is a
                # different quadruple from the one that was passed in — reporting it would tell the
                # caller their clip had been changed (M99.1).
                "clip": None if clip is None else [float(v) for v in clip],
                "width_px": pixmap.width,
                "height_px": pixmap.height,
                "png": pixmap.tobytes("png"),
            }
        finally:
            out.close()


def form_fields(path: str, password: str | None = None) -> list[FormFieldEntry]:
    """Every fillable widget, in page order — the input ``fill_form`` (M40) takes.

    One entry per *occurrence*: a field appearing on three pages is three entries sharing a ``name``
    and therefore a value, which is what a caller has to know before filling it.

    Beyond locating each field this reports what it takes to **fill** it, which is a different
    question and was unanswerable before M94 (TC-002 ISSUE 6):

    * ``on_state`` / ``states`` — a checkbox's ticked value is per-widget, not a convention. The
      SSA-3 uses ``"1"`` on one box and ``"2"`` on another, and ``choices`` cannot carry it because
      PyMuPDF populates ``choice_values`` for combo/list only. A caller with neither has to guess
      ``"Yes"``. (``fill_form`` also takes a plain ``true``, which is the easy path — but a tool
      that only works if you know an undocumented convenience is a tool that does not work.)
    * ``read_only`` / ``required`` / ``multiline`` / ``max_len`` — the SSA-3 carries three 3-pt
      plumbing fields (``P2_PAReadOnly_FLD`` and friends) that were indistinguishable from the
      fields a person is meant to fill.
    """
    from klarpdf.model.page_edits import read_form_fields

    with open_document(path, password) as vdoc:
        return [
            {
                "name": field.name,
                "type": field.type_string,
                "page": field.page_index + 1,
                "rect": [round(v, 2) for v in field.rect],
                "choices": list(field.choices) if field.choices else None,
                "value": field.current_value,
                "on_state": field.on_state,
                "states": list(field.states) or None,
                "read_only": field.read_only,
                "required": field.required,
                "multiline": field.multiline,
                "max_len": field.max_len,
            }
            for field in read_form_fields(vdoc)
        ]
