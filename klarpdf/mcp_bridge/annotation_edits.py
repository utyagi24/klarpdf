"""Changing the marks a document already carries: ``edit_annotations`` (M112.2).

``annotate`` adds marks. This changes the ones already there, whoever made them. Each edit names one
mark by the ID ``get_annotations`` reports (M112.1, :mod:`model.mark_ids`) and does one of three
things to it: deletes it, gives it a new colour, or gives it a new note.

**Another program's mark is left alone until an edit changes it** (owner, 2026-12-02). A new colour
or note on such a mark adopts it first: the mark becomes KlarPDF's, as a double-click does in the
app (M68). Deleting one does not adopt it. There is no edit that only adopts, so the caller never
has to know who made a mark.

**Nothing here is new to the core.** Each change is what the app already does when a person makes
it. Deleting another program's mark is a ``ForeignDeletion`` (M66). Adopting it is a
``ForeignDeletion`` plus the mark ``adopt_annotation`` reads from it (M68). A new colour or note is
``dataclasses.replace`` on our mark, which keeps its ID. What this module adds is finding a mark by
its ID.

**A loss is reported, not refused** (owner, 2026-12-02). Adopting draws the mark again from our own
record of it, so a feature the record cannot hold is dropped. The app warns first, with Yes and
Cancel. A tool cannot ask, and it never changes its input file, so a loss is not a disaster: the
edit is made and the reply's ``losses`` says what went. This replaces the owner's decision of
2026-12-01, which refused the edit until the caller accepted the loss.

Every edit is checked before any is made, so an edit that cannot be made at all leaves the document
as it was.

**Built to be a step of M181's batch** (owner, 2026-12-02: "whatever we do in this milestone should
align with what we are planning to add in M181"). So one call takes many edits and writes one
file, as ``annotate`` takes many marks. And :func:`apply_edits` works on an open
``VirtualDocument`` and reads no file, so a batch can run it between its other steps. It finds a
mark in the document as edited so far: a mark an earlier step deleted is gone, and a mark an
earlier step changed is found as it now is.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from klarpdf.mcp_bridge.annotations import (
    _NO_CAP,
    MARK_TYPES,
    _permission_warning,
    _resolve_color,
    get_annotations,
)
from klarpdf.mcp_bridge.queries import _page_of, open_document, resolve_pages
from klarpdf.mcp_bridge.transforms import _resolve_out, _write
from klarpdf.model.foreign_annots import (
    ForeignAnnot,
    ForeignDeletion,
    adopt_annotation,
    degradations,
    find_annotation,
    is_adoptable,
    read_foreign_annotations,
)
from klarpdf.model.page_edits import (
    ADDITIVE_MARK_TYPES,
    Highlight,
    InkStroke,
    Line,
    Shape,
    Strikeout,
    TextBox,
    Underline,
)

if TYPE_CHECKING:  # named in annotations only
    from klarpdf.mcp_bridge.replies import EditAnnotationsReply, Loss
    from klarpdf.model.page_edits import AdditiveMark
    from klarpdf.model.tuples import Color
    from klarpdf.model.virtual_document import VirtualDocument

# The keys an edit may have. Any other key is refused, as M106 refuses an unknown argument and M181
# refuses one inside a step: a misspelt `colour` must not be read as "no new colour" and leave the
# mark as it was, reporting success. #468 is that fault in `annotate`'s marks.
EDIT_KEYS = ("id", "page", "delete", "color", "note")

# Our marks' types by the name `get_annotations` gives them: the PDF's own name for the kind, in
# lower case. A shape is a `square` or a `circle` there, by its kind.
_TYPE_NAMES: dict[type, str] = {
    Highlight: "highlight",
    Underline: "underline",
    Strikeout: "strikeout",
    InkStroke: "ink",
    Line: "line",
    TextBox: "freetext",
}


@dataclass(frozen=True)
class _Edit:
    """One edit as the caller sent it, checked for its shape but not yet against the document."""

    number: int                     # its place in the request, from 1, for messages
    mark_id: str
    page: int | None                # 0-based, when the edit names a page
    delete: bool                    # else it changes the mark, adopting it if it is another program's
    color: object                   # as sent: a palette name or [r, g, b], resolved by the mark's type
    note: str | None                # None leaves the note; "" removes it


@dataclass(frozen=True)
class _Found:
    """A mark with a given ID: ours, as the document holds it, or another program's."""

    index0: int
    ours: AdditiveMark | None
    theirs: ForeignAnnot | None


@dataclass(frozen=True)
class _Planned:
    """What one edit will do, worked out before anything is changed."""

    edit: _Edit
    index0: int
    ours: AdditiveMark | None       # our mark as it is now
    theirs: ForeignAnnot | None     # another program's mark, which this edit deletes or adopts
    new: AdditiveMark | None        # the mark as it will be; None when it is deleted
    lost: tuple[str, ...] = ()      # what adopting it loses


@dataclass(frozen=True)
class EditOutcome:
    """What :func:`apply_edits` did, for the reply."""

    deleted: list[str]
    adopted: list[str]
    losses: list[Loss]
    changed: list[tuple[int, str]]  # (0-based page, ID) of every mark named and not deleted


def _type_of(mark: AdditiveMark) -> str:
    """Our mark's type, by the name ``get_annotations`` reports for it."""
    if isinstance(mark, Shape):
        return "square" if mark.kind == "rect" else "circle"
    return _TYPE_NAMES[type(mark)]


def _parse_edit(raw: object, number: int, vdoc: VirtualDocument) -> _Edit:
    """One edit from the request, checked for its shape. Raises on the first fault."""
    where = f"edit {number}"
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: an edit must be an object; got {raw!r}")
    unknown = sorted(set(raw) - set(EDIT_KEYS))
    if unknown:
        raise ValueError(
            f"{where}: {', '.join(repr(key) for key in unknown)} is not a key of an edit. "
            f"An edit takes {', '.join(EDIT_KEYS)}."
        )
    ident = raw.get("id")
    if not isinstance(ident, str) or not ident.strip():
        raise ValueError(f"{where}: 'id' must be a mark's ID, as get_annotations reports it; got {ident!r}")
    page = None
    if raw.get("page") is not None:
        try:
            (page,) = resolve_pages(vdoc, [raw["page"]])
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
    delete = raw.get("delete", False)
    if not isinstance(delete, bool):
        raise ValueError(f"{where}: 'delete' must be true or false; got {delete!r}")
    note = raw.get("note")
    if note is not None and not isinstance(note, str):
        raise ValueError(f"{where}: 'note' must be text; got {note!r}")
    color = raw.get("color")
    changes = color is not None or note is not None
    if delete and changes:
        raise ValueError(f"{where}: a deletion takes only 'id' and 'page'. Delete the mark, or change it, not both.")
    if not delete and not changes:
        raise ValueError(f"{where}: it changes nothing. Give 'delete', 'color' or 'note'.")
    return _Edit(number, ident, page, delete, color, note)


def _refuse_repeats(edits: list[_Edit]) -> None:
    """Refuse two edits that could name the same mark.

    Two edits with one ID are allowed only when each names a different page: an ID can be on two
    pages of a file another program assembled from copies (M112), and the caller may want to change
    both.
    """
    pages: dict[str, list[int | None]] = {}
    for edit in edits:
        pages.setdefault(edit.mark_id, []).append(edit.page)
    for mark_id, named in pages.items():
        if len(named) > 1 and (None in named or len(set(named)) < len(named)):
            raise ValueError(
                f"the ID {mark_id!r} is in more than one edit. Put every change to one mark in one edit."
            )


def _find_marks(vdoc: VirtualDocument, indices: Iterable[int]) -> dict[str, list[_Found]]:
    """Every mark on ``indices`` by its ID, in the document as edited so far.

    Our marks are read from the document's own records, so a mark an earlier step added, changed or
    adopted is found as it now is. Another program's marks are read from the page as the file has
    it, less those an earlier step deleted or adopted.

    A copy of another program's mark that is waiting for a new ID (``ForeignRename``) is found under
    its old one. Such a copy arises only when pages are copied, which no bridge call does before
    this one, and which M181 keeps out of its batch.
    """
    found: dict[str, list[_Found]] = {}
    for index0 in indices:
        annotations = vdoc.page_annotations(index0)
        for mark in annotations:
            if isinstance(mark, ADDITIVE_MARK_TYPES):
                found.setdefault(mark.id, []).append(_Found(index0, mark, None))
        gone = {mark.mark_id for mark in annotations if isinstance(mark, ForeignDeletion)}
        for theirs in read_foreign_annotations(_page_of(vdoc, index0)):
            if theirs.id not in gone:
                found.setdefault(theirs.id, []).append(_Found(index0, None, theirs))
    return found


def _changes(edit: _Edit, kind: str) -> tuple[Color | None, str | None]:
    """The new colour and note ``edit`` gives a mark of type ``kind``; ``None`` for each it leaves."""
    if edit.color is None and edit.note is None:
        return (None, None)
    # Only these three have a colour with a name and a note (owner, 2026-12-02): they are the kinds
    # `annotate` writes, and the palettes are theirs. A pen stroke, line, shape or text box can
    # still be deleted.
    if kind not in MARK_TYPES:
        raise ValueError(
            f"it is a {kind!r} mark, and only a highlight, underline or strikeout takes a color or a note here"
        )
    color = None if edit.color is None else _resolve_color(edit.color, kind)
    return (color, edit.note)


def _changed(mark: AdditiveMark, color: Color | None, note: str | None) -> AdditiveMark:
    """``mark`` with ``color`` and ``note`` where they are given. ``replace`` keeps its ID.

    The same object when nothing is given, so :func:`_make` can tell that nothing changed.
    """
    if not isinstance(mark, (Highlight, Underline, Strikeout)):
        return mark                 # `_changes` refused a colour or a note for every other kind
    if color is not None:
        mark = replace(mark, color=color)
    if note is not None:
        mark = replace(mark, note=note)
    return mark


def _plan(edit: _Edit, found: list[_Found], vdoc: VirtualDocument) -> _Planned:
    """What ``edit`` will do to the mark ``found`` holds. Raises with the reason when it cannot."""
    if not found:
        if edit.page is not None:
            raise ValueError(
                f"page {edit.page + 1} has no mark with this ID. Read the page again with get_annotations."
            )
        raise ValueError(
            "no mark has this ID. An ID matches no mark only when the mark was deleted, or joined into "
            "another highlight. Read the marks again with get_annotations."
        )
    if len(found) > 1:
        pages = ", ".join(str(spot.index0 + 1) for spot in found)
        raise ValueError(
            f"this ID is on pages {pages}, as in a file assembled from copies of one page. "
            "Add 'page' to the edit to say which."
        )
    (spot,) = found
    if spot.ours is not None:
        mark = spot.ours
        if edit.delete:
            return _Planned(edit, spot.index0, mark, None, None)
        return _Planned(edit, spot.index0, mark, None, _changed(mark, *_changes(edit, _type_of(mark))))
    theirs = spot.theirs
    if theirs is None:              # a _Found holds one or the other
        raise RuntimeError("a mark was found that is neither ours nor another program's")
    if edit.delete:
        return _Planned(edit, spot.index0, None, theirs, None)
    kind = theirs.kind_name.lower()
    page = _page_of(vdoc, spot.index0)          # kept in a variable: a mark dies with its page
    annot = find_annotation(page, edit.mark_id)
    if annot is None:
        raise RuntimeError(f"the mark {edit.mark_id!r} was listed on page {spot.index0 + 1} and is not there")
    if not is_adoptable(annot):
        raise ValueError(f"KlarPDF cannot edit a {kind!r} mark. It can only delete it.")
    color, note = _changes(edit, kind)
    # What the adoption loses is reported, not refused (owner, 2026-12-02): see the module's notes.
    lost = degradations(annot, new_color=color is not None, new_note=note is not None)
    adopted = adopt_annotation(annot)
    if adopted is None:             # `is_adoptable` said it could be
        raise RuntimeError(f"the {kind!r} mark {edit.mark_id!r} could not be read")
    return _Planned(edit, spot.index0, None, theirs, _changed(adopted, color, note), tuple(lost))


def _make(vdoc: VirtualDocument, planned: _Planned) -> None:
    """Make one planned edit, the way the app makes the same edit (M66, M68)."""
    index0 = planned.index0
    if planned.ours is not None:
        if planned.new is None:
            vdoc.remove_annotation(index0, planned.ours)
        elif planned.new is not planned.ours:
            vdoc.replace_annotation(index0, planned.ours, planned.new)
        return
    if planned.theirs is None:
        raise RuntimeError("a planned edit names no mark")
    if planned.new is not None:   # first, or the deletion takes the replies along
        vdoc.add_annotation(index0, planned.new)
    vdoc.add_annotation(index0, ForeignDeletion(planned.edit.mark_id, planned.theirs.label))


def _deletions(vdoc: VirtualDocument, pages: Iterable[int]) -> list[tuple[int, str]]:
    """The page and the ID of each mark of another program that is deleted on ``pages``."""
    return [(index0, mark.mark_id) for index0 in pages for mark in vdoc.page_annotations(index0)
            if isinstance(mark, ForeignDeletion)]


def apply_edits(vdoc: VirtualDocument, edits: list[dict[str, object]]) -> EditOutcome:
    """Make ``edits`` in ``vdoc``, all or none. Reads and writes no file.

    The shape of every edit is checked first, and the first fault is raised. Then every edit is
    matched to its mark and checked against it, and every refusal is raised together, so a caller
    who sends ten edits learns of all three it cannot make at once. Only then is anything changed.
    """
    if not isinstance(edits, list) or not edits:
        raise ValueError("no edits given. edit_annotations must change something.")
    parsed = [_parse_edit(raw, number, vdoc) for number, raw in enumerate(edits, start=1)]
    _refuse_repeats(parsed)
    # A call whose edits all name a page reads only those pages.
    named = {edit.page for edit in parsed}
    indices = range(vdoc.page_count) if None in named else sorted(i for i in named if i is not None)
    marks = _find_marks(vdoc, indices)
    plans: list[_Planned] = []
    refusals: list[str] = []
    for edit in parsed:
        found = [spot for spot in marks.get(edit.mark_id, []) if edit.page in (None, spot.index0)]
        try:
            plans.append(_plan(edit, found, vdoc))
        except ValueError as exc:
            refusals.append(f"edit {edit.number} ({edit.mark_id}): {exc}")
    if refusals:
        raise ValueError(
            f"{len(refusals)} of the {len(parsed)} edits cannot be made, so none was made.\n"
            + "\n".join(f"- {refusal}" for refusal in refusals)
        )
    pages = sorted({planned.index0 for planned in plans})
    before = _deletions(vdoc, pages)
    for planned in sorted(plans, key=lambda plan: plan.new is None):   # deletions last: a changed reply stays by then
        _make(vdoc, planned)
    named_here = {(p.index0, p.edit.mark_id) for p in plans}
    replies = [gone for gone in _deletions(vdoc, pages) if gone not in before and gone not in named_here]
    return EditOutcome(
        deleted=[p.edit.mark_id for p in plans if p.new is None] + [mark_id for _index0, mark_id in replies],
        adopted=[p.edit.mark_id for p in plans if p.theirs is not None and p.new is not None],
        losses=[{"id": p.edit.mark_id, "lost": list(p.lost)} for p in plans if p.lost],
        changed=[(p.index0, p.edit.mark_id) for p in plans if p.new is not None],
    )


def edit_annotations(
    path: str,
    edits: list[dict[str, object]],
    out: str,
    *,
    password: str | None = None,
    overwrite: bool = False,
) -> EditAnnotationsReply:
    """Make ``edits`` to the marks of ``path`` and write the result to ``out``.

    The written file is read back, and each changed mark must be there under its ID: that is the
    promise an agent relies on when it edits the same mark again in a later call. If one is missing,
    the file is removed and the call fails.

    The marks themselves are not sent back (owner, 2026-12-02). ``annotate`` sends them because a
    merge can change what it laid down; here the result is what the caller asked for, and what it
    cannot predict has its own fields, ``adopted`` and ``losses``. A caller that wants to show the
    marks calls ``get_annotations``.
    """
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        outcome = apply_edits(vdoc, edits)
        permission_warning = _permission_warning(vdoc)
        _write(vdoc, target)
        page_count = vdoc.page_count
    if outcome.changed:
        wanted = {(index0 + 1, mark_id) for index0, mark_id in outcome.changed}
        pages = sorted({page for page, _ in wanted})
        listed = get_annotations(target, pages, password=password, max_annotations=_NO_CAP, max_chars=_NO_CAP)
        missing = wanted - {(mark["page"], mark["id"]) for mark in listed["annotations"]}
        if missing:
            os.remove(target)
            raise RuntimeError(
                f"the written file lost the ID of a changed mark ({sorted(missing)}), so it was removed. "
                "This is a fault in KlarPDF, not in the request."
            )
    result: EditAnnotationsReply = {
        "out": target,
        "source": os.path.abspath(path),
        "source_unchanged": True,
        "pages": page_count,
        "bytes": os.path.getsize(target),
        "deleted": outcome.deleted,
        "changed": [mark_id for _page, mark_id in outcome.changed],
        "adopted": outcome.adopted,
        "losses": outcome.losses,
    }
    if permission_warning:
        result["warnings"] = [permission_warning]
    return result
