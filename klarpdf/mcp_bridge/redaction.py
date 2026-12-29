"""The bridge's three tools for redaction: ``mark_text``, ``mark_regions`` and ``apply_redactions`` (M217.3). And
``get_pictures``, which says where a region has to be to remove a whole picture (M217.4).

**Marking and removing are two steps.** The first two tools write marks into a copy of the file, the marked copy, and
say what they found. Nothing is removed there. The agent can leave out a wrong mark, and then the third tool removes
what is under the marks. ``docs/redaction-scope.md`` decides what each does ("Decisions"), and
``functional_tests/cases/REDACT.md`` says what an agent sees ("What the bridge shows").

**The core does the work.** The search, the marks and the removal are those of the app
(:mod:`klarpdf.model.reports`, :mod:`klarpdf.model.redaction_marks`, :mod:`klarpdf.model.redacted_copy`). What the app
keeps in its window, the bridge keeps in the marked copy (:mod:`klarpdf.model.marks_in_file`), because it remembers
nothing between two calls. This module checks what the agent asks for, and builds the replies.

**Which file a call writes** is one rule for the three tools (:func:`_target`). A marked copy is changed in place when
there is no ``out``. Any other file needs an ``out``, and is never changed.

**What a reply says is read from the new file.** It is written beside its place first. The marks in it are counted and
applied to a copy in memory, to see what else that does. Then it takes its place. So when any of this fails, no file is
new and none has changed.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from typing import TYPE_CHECKING, Any, NamedTuple

from klarpdf.mcp_bridge.queries import _file_of, _page_of, open_document, parse_box, resolve_pages
from klarpdf.mcp_bridge.replies import KEYS_WITH_A_PLACE
from klarpdf.mcp_bridge.transforms import _resolve_out, _write
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.find_text import ReadPage
from klarpdf.model.foreign_annots import ForeignDeletion
from klarpdf.model.marks_in_file import flags_in, marks_in, words_of, write_marks
from klarpdf.model.page_letters import box_outline, union
from klarpdf.model.page_parts import PageParts
from klarpdf.model.page_text import is_tilted, shown_area
from klarpdf.model.picture_places import picture_places
from klarpdf.model.redacted_copy import NotRedacted, RedactedCopy
from klarpdf.model.redaction_marks import Mark, Marking, Outlines, overlap
from klarpdf.model.redaction_warnings import ITEMS, MEANS, warnings
from klarpdf.model.reports import RedactionSearch
from klarpdf.util.paths import normalize_path

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Mapping, Sequence

    from klarpdf.mcp_bridge.replies import (
        ApplyReply,
        ItemTaken,
        LeftOutByOptions,
        MarkedArea,
        MarkedMatch,
        MarkedText,
        MarkRegionsReply,
        MarkTextReply,
        PictureEntry,
        PicturesReply,
        Place,
        ReportEntry,
        WhenApplied,
    )
    from klarpdf.model.apply_marks import Applied, Item
    from klarpdf.model.marks_in_file import MarkInFile
    from klarpdf.model.redaction_warnings import Flags
    from klarpdf.model.reports import LeftOut, Report
    from klarpdf.model.tuples import Box, Quad
    from klarpdf.model.virtual_document import VirtualDocument

#: How many characters the lists of one reply may have. ``get_annotations`` has the same limit, and says why.
MAX_CHARS = 60_000
#: How many characters of one text a reply gives. A region over a whole page has all the words of the page under it.
_LONGEST = 500
#: How far the corners of an outline may be from those of a rectangle, in points. The tools give two decimals.
_ROUNDED = 0.05
#: The keys that say where a region is, the most exact first.
_PLACES = ("outlines", "boxes", "box", "rect")


# ---- the tools ---------------------------------------------------------------------------------------


def mark_text(
    path: str,
    texts: list[str],
    out: str | None = None,
    *,
    match_case: bool = False,
    whole_words: bool = False,
    pages: list[int] | None = None,
    password: str | None = None,
    overwrite: bool = False,
    max_chars: int = MAX_CHARS,
) -> MarkTextReply:
    """Put a redaction mark on every match of ``texts``, in a marked copy. ``pages`` says where to look for matches,
    counted from 1. The places that belong to the whole file, such as its title, are reported with any ``pages``."""
    wanted = _texts(texts)
    with open_document(path, password) as vdoc:
        held = marks_in(_file_of(vdoc))
        target = _target(path, out, held, password, overwrite=overwrite)
        looked_at = resolve_pages(vdoc, pages)
        under = _Under(held)
        marks: dict[int, list[Mark]] = defaultdict(list)
        found = [_found(vdoc, text, looked_at, marks, under, match_case=match_case, whole_words=whole_words)
                 for text in wanted]
        copy, ids = _marked(vdoc, target, marks, password) if marks else (_Copy.of(vdoc), {})
    entries = [_about_text(one, marks, ids, copy) for one in found]
    not_checked = sorted({page + 1 for one in found for page in one.not_checked})
    lists = Lists(max_chars)
    for one in entries:
        lists.add(one["marks"], one, "marks_not_listed")
        lists.add(one["reports"], one, "reports_not_listed")
        if "left_out" in one:
            lists.add(one["left_out"]["words"], one["left_out"], "words_not_listed")
    reply: MarkTextReply = {
        "out": target if marks else None,
        "note": "",
        "texts": entries,
        "not_found": [one["text"] for one in entries
                      if not (one["count"] or one["already_marked"] or one["reports"] or "left_out" in one)],
        "marks_in_copy": len(copy.marks),
        "marks_before": len(held),
        "when_applied": copy.when_applied(lists),
    }
    if pages is not None:
        reply["pages_searched"] = [page + 1 for page in looked_at]
    if not_checked:
        reply["warnings"] = [f"The second check could not read page{'' if len(not_checked) == 1 else 's'} "
                             f"{', '.join(map(str, not_checked))}. Only KlarPDF looked for the words there."]
    lists.cut()
    reply["note"] = (_marked_note(sum(map(len, marks.values())), sum(len(one["marks"]) for one in entries)) if marks
                     else "There was nothing to mark, so no file was written.")
    return reply


def mark_regions(
    path: str,
    regions: list[dict[str, object]],
    out: str | None = None,
    *,
    password: str | None = None,
    overwrite: bool = False,
    max_chars: int = MAX_CHARS,
) -> MarkRegionsReply:
    """Put a redaction mark on each of ``regions``, in a marked copy. A region is a page and a place on it, or what
    another tool gave, just as it is."""
    if not regions:
        raise ValueError("`regions` is empty. Give at least one region. Nothing was written.")
    with open_document(path, password) as vdoc:
        held = marks_in(_file_of(vdoc))
        target = _target(path, out, held, password, overwrite=overwrite)
        marks: dict[int, list[Mark]] = defaultdict(list)
        placed = []
        for number, region in enumerate(regions, start=1):
            page, mark = _region(vdoc, number, region)
            placed.append((page, len(marks[page])))
            marks[page].append(mark)
        words = {}
        for page, some in marks.items():
            on_page = Marking(ReadPage(PageParts(_page_of(vdoc, page))))
            words[page] = [on_page.words_under(mark) for mark in some]
        copy, ids = _marked(vdoc, target, marks, password)
    entries: list[MarkedArea] = [{"id": ids[page][n], "page": page + 1, "text": short(words[page][n]),
                                  **_place(marks[page][n].outlines)} for page, n in placed]
    lists = Lists(max_chars)
    reply: MarkRegionsReply = {
        "out": target,
        "note": "",
        "marks": entries,
        "marks_in_copy": len(copy.marks),
        "marks_before": len(held),
        "when_applied": copy.when_applied(lists),
    }
    lists.add(entries, reply, "marks_not_listed")
    lists.cut()
    reply["note"] = _marked_note(len(placed), len(entries))
    return reply


def apply_redactions(
    path: str,
    out: str | None = None,
    *,
    reject: list[str] | None = None,
    password: str | None = None,
    overwrite: bool = False,
    max_chars: int = MAX_CHARS,
) -> ApplyReply:
    """Remove what is under the redaction marks of ``path``, and check the new file. The marks in ``reject``, named by
    their IDs, are taken out of the file, and what is under them stays."""
    with open_document(path, password) as vdoc:
        file = _file_of(vdoc)
        held = marks_in(file)
        if not held:
            raise ValueError("The file has no redaction marks, so there is nothing to apply. `mark_text` and "
                             "`mark_regions` make them.")
        target = _target(path, out, held, password, overwrite=overwrite)
        left_alone = _rejected(held, reject or [])
        words = words_of(file, left_alone)
        for mark in left_alone:
            vdoc.add_annotation(mark.page, ForeignDeletion(mark.id))
        copy = RedactedCopy(vdoc)
        try:
            _write(vdoc, target, writer=lambda _vdoc, new: copy.write(new))
        except NotRedacted as why:
            raise ValueError(f"KlarPDF checked the new file and removed it again, because the redaction is not right "
                             f"in it. {why} No file was written or changed, and the marks are still there.") from why
        finally:
            copy.close()
    applied = copy.applied
    reply: ApplyReply = {
        "out": target,
        "applied": len(held) - len(left_alone),
        "rejected": [{"id": mark.id, "page": mark.page + 1, "text": short(text)}
                     for mark, text in zip(left_alone, words, strict=True)],
        "left_whole": [{"page": page + 1, "box": outward(box_outline(box))} for page, box in applied.left_whole],
        "flattened": [_item(item) for item in applied.flattened],
        "removed": [_item(item) for item in applied.removed],
        "checked_with": ["KlarPDF", "PDFium"],
    }
    lists = Lists(max_chars)
    lists.add(reply["rejected"], reply, "rejected_not_listed")
    lists.add(reply["left_whole"], reply, "left_whole_not_listed")
    lists.add(reply["flattened"], reply, "flattened_not_listed")
    lists.add(reply["removed"], reply, "removed_not_listed")
    lists.cut()
    return reply


def get_pictures(
    path: str,
    pages: list[int] | None = None,
    *,
    password: str | None = None,
    offset: int = 0,
    max_chars: int = MAX_CHARS,
) -> PicturesReply:
    """Where each picture on ``pages`` is. ``offset`` leaves out as many as the last replies had."""
    if offset < 0:
        raise ValueError(f"offset must be >= 0; got {offset}")
    with open_document(path, password) as vdoc:
        looked_at = resolve_pages(vdoc, pages)
        places = {number: picture_places(_page_of(vdoc, number)) for number in looked_at}
        if any(place.xref for some in places.values() for place in some):   # other pages can show the same ones
            for number in range(vdoc.page_count):
                if number not in places:
                    places[number] = picture_places(_page_of(vdoc, number))
        shown = {number: shown_area(_page_of(vdoc, number)) for number in looked_at}
    pages_of: dict[int, list[int]] = defaultdict(list)
    for number, some in sorted(places.items()):
        for place in some:
            pages_of[place.xref].append(number + 1)
    entries: list[PictureEntry] = []
    outside = here = used = 0
    for number in looked_at:
        for xref, outline in places[number]:
            if not overlap(outline, box_outline(shown[number])):
                outside += 1
                continue
            others = [*pages_of[xref]] if xref else [number + 1]
            others.remove(number + 1)
            entry: PictureEntry = {"page": number + 1, "box": outward(outline), "same_picture_on": sorted(set(others))}
            if tilted := _place([outline]).get("outlines"):
                entry["outlines"] = tilted
            entries.append(entry)
    for entry in entries[offset:]:
        used += len(json.dumps(entry)) + 2
        if here and used > max_chars:   # one at least, or the next call would ask for the same
            break
        here += 1
    reply: PicturesReply = {
        "count": here,
        "total_pictures": len(entries),
        "offset": offset,
        "pictures": entries[offset:offset + here],
        "more_available": offset + here < len(entries),
    }
    if outside:
        reply["outside_the_page"] = outside
    return reply


# ---- what the agent asks for -------------------------------------------------------------------------


def _texts(texts: list[str]) -> list[str]:
    """``texts``, each once."""
    if not texts:
        raise ValueError("`texts` is empty. Give at least one text to look for.")
    for number, text in enumerate(texts, start=1):
        if not text.split():
            raise ValueError(f"Text {number} of `texts` is empty. Nothing was written.")
    return list(dict.fromkeys(texts))


def _region(vdoc: VirtualDocument, number: int, region: object) -> tuple[int, Mark]:
    """The page of a region, counted from 0, and its mark. ``number`` is its place in the list, for the message."""
    try:
        if not isinstance(region, dict):
            raise ValueError(f"it is not an object with a `page` and a `box`: {region!r}")
        if unknown := [key for key in region if key != "box" and key not in KEYS_WITH_A_PLACE]:
            raise ValueError(f"{', '.join(map(repr, unknown))}: a region has no such key. It has a `page`, and a `box` "
                             "or several `boxes`. What another tool gave can also go in just as it is.")
        if "box" in region and "boxes" in region:
            raise ValueError("it has a `box` and `boxes`. Give only one of the two.")
        where = next((key for key in _PLACES if region.get(key)), None)
        if region.get("page") is None or where is None:
            raise ValueError("it has no place on a page, so no mark can go there."
                             + (f" The advice for it: {region['advice']}." if region.get("advice") else ""))
        (page,) = resolve_pages(vdoc, [region["page"]])
        given = region[where] if where in ("outlines", "boxes") else [region[where]]
        if not isinstance(given, list):
            raise ValueError(f"`{where}` is a list; got {given!r}")
        outlines = tuple(_outline(one) if where == "outlines" else box_outline(parse_box(one)) for one in given)
        shows = shown_area(_page_of(vdoc, page))
        if not any(overlap(outline, box_outline(shows)) for outline in outlines):
            raise ValueError(f"the box is outside the page, which goes from {shows[0]:g}, {shows[1]:g} to "
                             f"{shows[2]:g}, {shows[3]:g}. Text can still be there, where nobody sees it. A region "
                             "cannot remove it. That is for Sanitize, which KlarPDF does not have yet.")
    except ValueError as why:
        raise ValueError(f"Region {number}: {why} Nothing was written.") from why
    return page, Mark(outlines, is_area=True)


def _outline(given: object) -> Quad:
    """The shape that a tool gave as four corners, in order around it. The corners in another order would be another
    shape, or none."""
    try:
        ul, ur, lr, ll = ((float(x), float(y)) for x, y in given)  # type: ignore[attr-defined]  # checked by trying
    except (TypeError, ValueError):
        raise ValueError(f"an outline has four corners, each with two numbers; got {given!r}") from None
    level = all(abs(a + c - b - d) <= _ROUNDED for a, b, c, d in zip(ul, ur, lr, ll, strict=True))
    if not level or (ur[0] - ul[0]) * (ll[1] - ul[1]) == (ur[1] - ul[1]) * (ll[0] - ul[0]):
        raise ValueError(f"an outline has the four corners of a rectangle, in order around it; got {given!r}")
    return ul, ur, ll, lr


def _target(path: str, out: str | None, held: Sequence[MarkInFile], password: str | None, *, overwrite: bool) -> str:
    """The file that a call on ``path`` writes, where ``held`` are the redaction marks of ``path``. A marked copy has
    one that KlarPDF wrote."""
    is_copy = any(mark.ours for mark in held)
    if out is None:
        if is_copy:
            return path
        why = "Another program made the marks in this file, so it" if held else "This file"
        raise ValueError(f"{why} is not a marked copy. Give an `out`, a name for the new file. The file you give as "
                         "`path` is never changed.")
    if is_copy and normalize_path(out) == normalize_path(path):
        raise ValueError("`out` is the marked copy itself. To change the marked copy, leave `out` out.")
    if normalize_path(out) != normalize_path(path) and _is_marked_copy(out, password):
        raise ValueError(f"{out!r} is a marked copy already, and its marks would be lost. To add to that marked copy, "
                         "give it as `path`, with no `out`. For a new file, give another name.")
    return _resolve_out(out, sources=[path], overwrite=overwrite)


def _is_marked_copy(path: str, password: str | None) -> bool:
    try:
        with open_document(path, password) as vdoc:
            return any(mark.ours for mark in marks_in(_file_of(vdoc)))
    except Exception:  # noqa: BLE001 — no file, or none that opens: nobody can add marks to it
        return False


def _rejected(held: Sequence[MarkInFile], reject: Sequence[str]) -> list[MarkInFile]:
    """Those of ``held`` that ``reject`` names."""
    if unknown := [one for one in reject if not one or one not in {mark.id for mark in held}]:
        raise ValueError(f"No redaction mark in the file has the ID {', '.join(map(repr, unknown))}. Nothing was "
                         "written. `get_annotations` lists the marks with their IDs.")
    named = [mark for mark in held if mark.id in reject]
    if len(named) == len(held):
        raise ValueError(f"`reject` names all {len(held)} marks, so nothing would be redacted. Nothing was written.")
    return named


# ---- marking -----------------------------------------------------------------------------------------


class _Under:
    """Says what lies under a mark of KlarPDF's already: what each of its outlines goes around. So does the app."""

    def __init__(self, held: Iterable[MarkInFile]) -> None:
        self._outlines: dict[int, list[Quad]] = defaultdict(list)
        for mark in held:
            if mark.ours:
                self._outlines[mark.page] += mark.outlines

    def add(self, page: int, marks: Iterable[Mark]) -> None:
        self._outlines[page] += [outline for mark in marks for outline in mark.outlines]

    def has(self, page: int, places: Sequence[Mark | Report]) -> list[bool]:
        marks = Outlines(self._outlines.get(page, ()))
        return [bool(place.outlines) and all(map(marks.any_around, place.outlines)) for place in places]


class _Found(NamedTuple):
    """What the search for one text found."""

    text: str
    #: The matches that get a mark: the page of each, counted from 0, and its number among the new marks there.
    marks: list[tuple[int, int]]
    already: int
    reports: list[Report]
    left_out: list[tuple[int | None, LeftOut]]
    not_checked: list[int]


def _found(vdoc: VirtualDocument, text: str, pages: Iterable[int], marks: dict[int, list[Mark]], under: _Under, *,
           match_case: bool, whole_words: bool) -> _Found:
    """Look for ``text`` on ``pages``. The new marks go into ``marks``, and ``under`` knows them from then on."""
    search = RedactionSearch(vdoc, text, match_case=match_case, whole_words=whole_words)
    found = _Found(text, [], 0, [], [], search.not_checked)
    already = 0
    for page in pages:
        here = search.on_page(page)
        new = [mark for mark, known in zip(here.marks, under.has(page, here.marks), strict=True) if not known]
        already += len(here.marks) - len(new)
        if new:
            found.marks.extend((page, len(marks[page]) + n) for n in range(len(new)))
            marks[page] += new
            under.add(page, new)
        found.reports.extend(one for one, known in zip(here.reports, under.has(page, here.reports), strict=True)
                             if not known)
        found.left_out.extend((page, one) for one in here.left_out)
    whole = search.in_file()
    found.reports.extend(whole.reports)
    found.left_out.extend((None, one) for one in whole.left_out)
    return found._replace(already=already)


class _Copy(NamedTuple):
    """A marked copy: its redaction marks, what is to be said about each, and what applying them all does."""

    marks: list[MarkInFile]
    flags: dict[str, Flags]
    applying: list[WhenApplied]

    @classmethod
    def of(cls, vdoc: VirtualDocument) -> _Copy:
        """What the file of ``vdoc`` holds."""
        file = _file_of(vdoc)
        marks = marks_in(file)
        if not marks:
            return cls([], {}, [])
        flags = flags_in(file, marks)
        copy = RedactedCopy(vdoc)
        copy.close()
        # In a marked copy, those that KlarPDF wrote are not marks that were there before.
        applied = copy.applied._replace(marks_in_file=sum(not mark.ours for mark in marks))
        return cls(marks, {mark.id: flag for mark, flag in zip(marks, flags, strict=True)},
                   what_it_does(applied, flags, vdoc.page_count))

    def when_applied(self, lists: Lists) -> list[WhenApplied]:
        for one in self.applying:
            lists.add(one["found"], one, "not_listed")
        return self.applying


def _marked(vdoc: VirtualDocument, target: str, marks: Mapping[int, Sequence[Mark]],
            password: str | None) -> tuple[_Copy, dict[int, list[str]]]:
    """Write ``vdoc`` with ``marks`` to ``target``. Returns what the new file holds, and the IDs of the marks."""
    copy, ids = _Copy([], {}, []), {}

    def write(vdoc: VirtualDocument, new: str) -> None:
        nonlocal copy, ids
        engine = PyMuPDFEngine()
        doc = engine.render_output(vdoc)
        try:
            ids = write_marks(doc, marks)
            doc.save(new, **engine.save_keywords(vdoc))
        finally:
            doc.close()
        with open_document(new, password) as written:
            copy = _Copy.of(written)

    _write(vdoc, target, writer=write)
    return copy, ids


# ---- the replies -------------------------------------------------------------------------------------


def what_it_does(applied: Applied, flags: Iterable[Flags], pages: int) -> list[WhenApplied]:
    """What applying the marks of a file with this many ``pages`` does, besides removing what is under them."""
    kinds: dict[str, WhenApplied] = {}
    for one in warnings(applied, flags, range(1, pages + 1)):
        kind = kinds.setdefault(one.kind, {"kind": one.kind, "means": MEANS[one.kind], "found": []})
        kind["found"].append({"about": short(one.about), "pages": [*one.pages], "marks": one.marks})
    return [*kinds.values()]


def _about_text(found: _Found, marks: Mapping[int, Sequence[Mark]], ids: Mapping[int, Sequence[str]],
                copy: _Copy) -> MarkedText:
    """What the reply has for one text. ``marks`` are all the new marks of ``copy``, and ``ids`` are their IDs."""
    entries: list[MarkedMatch] = []
    for page, n in found.marks:
        mark, mark_id = marks[page][n], ids[page][n]
        match = mark.found
        entry: MarkedMatch = {"id": mark_id, "page": page + 1, "text": match.snippet if match else "",
                              "labels": [*match.labels] if match else [], **_place(mark.outlines)}
        if mark.inside:
            entry["inside"] = mark.inside
        if also := copy.flags[mark_id].also_covers:   # what no other mark of the copy is for
            entry["also_covers"] = [*map(short, also)]
        entries.append(entry)
    about: MarkedText = {"text": found.text, "count": len(entries), "marks": entries, "already_marked": found.already,
                         "reports": [_report(one) for one in found.reports]}
    if found.left_out:
        about["left_out"] = _left_out(found.left_out)
    return about


def _report(report: Report) -> ReportEntry:
    return {"kind": report.kind, "page": None if report.page is None else report.page + 1, "text": short(report.text),
            "advice": report.advice, **_place(report.outlines or tuple(map(box_outline, report.boxes)))}


def _left_out(left_out: Sequence[tuple[int | None, LeftOut]]) -> LeftOutByOptions:
    return {"count": len(left_out),
            "words": [*dict.fromkeys(short(word) for _page, one in left_out for word in one.words)],
            "pages": sorted({page + 1 for page, _one in left_out if page is not None})}


def _item(item: Item) -> ItemTaken:
    return {"kind": ITEMS.get(item.kind, "comment"), "text": short(item.text), "pages": [n + 1 for n in item.pages]}


def _marked_note(marked: int, listed: int) -> str:
    some = "" if listed == marked else (
        f" This reply lists the first {listed} of the {marked} new marks. `get_annotations` on the marked copy lists "
        "them all, with the type `redact`.")
    return ("Nothing is removed yet. `out` is a marked copy, and every word in it can still be read." + some
            + " Look at the marks and at `when_applied`. Then call `apply_redactions` on the marked copy. Give it the "
              "IDs of wrong marks in `reject`.")


def _place(outlines: Sequence[Quad]) -> Place:
    """The boxes of ``outlines``, and the shapes themselves when one is tilted."""
    place: Place = {"boxes": [outward(outline) for outline in outlines]}
    if any(is_tilted(outline, _around(outline)) for outline in outlines):
        place["outlines"] = [[[round(x, 2), round(y, 2)] for x, y in (ul, ur, lr, ll)] for ul, ur, ll, lr in outlines]
    return place


def outward(outline: Quad) -> list[float]:
    """The upright box around ``outline``. It is rounded outward, so that no strip of what is there stays outside."""
    x0, y0, x1, y1 = _around(outline)
    return [math.floor(x0 * 100) / 100, math.floor(y0 * 100) / 100,
            math.ceil(x1 * 100) / 100, math.ceil(y1 * 100) / 100]


def _around(outline: Quad) -> Box:
    return union((x, y, x, y) for x, y in outline)


def short(text: str) -> str:
    """The start of a long ``text``."""
    return text if len(text) <= _LONGEST else text[:_LONGEST] + " […]"


class Lists:
    """The lists of a reply, which together may have ``room`` characters. Each gets the same room, and what a short one
    does not need goes to the longer ones. So one long list never leaves the others out."""

    def __init__(self, room: int) -> None:
        self._room = room
        self._lists: list[tuple[list[Any], Any, str]] = []

    def add(self, entries: list[Any], about: Any, not_listed: str) -> None:
        """``about[not_listed]`` will say how many of ``entries`` had to go."""
        self._lists.append((entries, about, not_listed))

    def cut(self) -> None:
        """Keep the first entries of each list, as many as it has room for."""
        sizes = [[len(json.dumps(entry)) + 2 for entry in entries] for entries, _about, _name in self._lists]
        room = self._room
        for done, which in enumerate(sorted(range(len(sizes)), key=lambda n: sum(sizes[n]))):
            share = room // (len(sizes) - done)
            kept = used = 0
            while kept < len(sizes[which]) and used + sizes[which][kept] <= share:
                used += sizes[which][kept]
                kept += 1
            room -= used
            entries, about, not_listed = self._lists[which]
            if gone := len(entries) - kept:
                del entries[kept:]
                about[not_listed] = gone
