"""Write-side PDF operations for the MCP bridge — organize pages, split, merge, rotate, fill, flatten.

The same split as :mod:`mcp_bridge.queries`: plain Python over ``model/``, no SDK import, JSON-ready
returns. Every function here drives a :class:`~model.virtual_document.VirtualDocument` exactly the
way the GUI's own Save does and then materialises it — object-level page copy, per-page edits,
outline remap and internal-link remap all come from the shared engine rather than from anything
written here. `tests/test_mcp_transforms.py` asserts the same invariants as
`tests/test_materialize.py`, against the same fixtures.

That shared engine is also what bounds the word **lossless** here, and the bound is worth stating
because the tool docs used to overstate it (TC-002 ISSUE 2). Content — text layer, annotations,
form fields, bookmarks, internal links — always survives. Everything a PDF keeps at the *document*
level, the structure tree included, survives only when the page set is unchanged, because moving
pages means grafting a new document and pages do not carry it. PLAN.md §Key design idea, M93. The
lock is the exception: every write keeps the file's passwords and limits, whichever password opened
it, because the new document is built inside the old file (M202).

**The safety model (PLAN.md §Safety model — agent-driven means untrusted caller):**

* **The source is never written to.** Every function takes an explicit ``out`` path, in-place save
  is not exposed at all, and :func:`_resolve_out` refuses an output that resolves to the same file
  as any input — through symlinks and Windows case-folding, since ``util/paths.py:normalize_path``
  is the project's single identity chokepoint and a string compare would miss both.
* **Existing files are not clobbered** unless the caller passes ``overwrite=True``. PLAN.md only
  required protecting the *source*; refusing to silently overwrite an unrelated file is the same
  argument applied consistently, and an agent that meant it can say so in one word.
* **Writes go to a sibling temp and are renamed into place** — through the same
  :func:`util.atomic.atomic_replace` the GUI's Save uses (M38.5), so a transient antivirus lock on
  the fresh temp cannot fail a write that would succeed a moment later, and a failure leaves nothing
  half-written for the caller to read back as a corrupt PDF.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING, TypedDict

from klarpdf.mcp_bridge.queries import _file_of, open_document, resolve_pages
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.marks_in_file import marks_in
from klarpdf.model.page_letters import box_outline
from klarpdf.model.pymupdf_constants import PDF_WIDGET_TYPE_RADIOBUTTON, PDF_WIDGET_TYPE_TEXT
from klarpdf.model.redaction_marks import Outlines
from klarpdf.model.virtual_document import PasswordRequired, VirtualDocument
from klarpdf.util.atomic import atomic_replace
from klarpdf.util.paths import normalize_path

if TYPE_CHECKING:  # named in annotations only; the module is imported where it is used
    from klarpdf.mcp_bridge.replies import (
        DeleteReply,
        ExportImagesReply,
        FillFormReply,
        FlattenReply,
        LevelChange,
        MergeReply,
        OrganizeReply,
        RotateReply,
        SetOutlineReply,
        SplitPart,
        SplitReply,
        TopOutsideItsPage,
        WriteReply,
        XfaInfo,
    )
    from klarpdf.model.form_choices import Choices
    from klarpdf.model.page_edits import FormField
    from klarpdf.model.toc_remap import TocEntry
    from klarpdf.model.tuples import Quad


class _OutlineIn(TypedDict):
    """One entry of ``set_outline``'s ``entries``, with the keys checked and the values not.

    The values are the agent's, as sent. ``set_outline_override`` checks each one, so they are
    ``object`` until then: code that reads one first has to check it too (M174.2).
    """

    level: object
    title: object
    page: object
    top: object


class _XfaReport(TypedDict, total=False):
    xfa: XfaInfo
    warnings: list[str]

# Rotation is stored as a multiple of 90 (PDF /Rotate); anything else is a caller mistake.
_QUARTER_TURN = 90


def _resolve_out(out: str, *, sources: list[str], overwrite: bool) -> str:
    """Validate an output path against the inputs and the filesystem. Returns the absolute path.

    The identity test goes through ``normalize_path`` — the project's one chokepoint for "are these
    the same file" — so a symlink, a ``..`` segment or a case-different spelling on Windows cannot
    smuggle the source in as the destination.
    """
    absolute = os.path.abspath(out)
    if os.path.isdir(absolute):
        raise ValueError(f"{out!r} is a directory; give a file path for the output")
    key = normalize_path(absolute) if os.path.exists(absolute) else os.path.normcase(absolute)
    for source in sources:
        if key == normalize_path(source):
            raise ValueError(
                f"refusing to write over the input document ({source!r}), which is never changed. "
                "Give `out` another name."
            )
    if os.path.exists(absolute) and not overwrite:
        raise ValueError(f"{out!r} already exists; pass overwrite=true to replace it")
    parent = os.path.dirname(absolute) or "."
    if not os.path.isdir(parent):
        raise ValueError(f"the output directory {parent!r} does not exist")
    return absolute


def _write(vdoc: VirtualDocument, out: str, writer: Callable[[VirtualDocument, str], object] | None = None) -> None:
    """Materialise ``vdoc`` to ``out`` via a sibling temp file, then rename it into place.

    ``writer(vdoc, tmp)`` overrides the default materialise for the derived exports (flatten).

    The rename goes through :func:`util.atomic.atomic_replace` (M38.5), the same helper the GUI's
    Save and Export use: on Windows the rename needs exclusive access to both paths, and an
    on-access antivirus scanner holding the just-written temp is enough to fail a write that would
    succeed 200 ms later. The two write paths deliberately do not diverge on this.
    """
    directory = os.path.dirname(out) or "."
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=directory)
    os.close(fd)
    try:
        if writer is None:
            PyMuPDFEngine().materialize(vdoc, tmp)
        else:
            writer(vdoc, tmp)
        atomic_replace(tmp, out)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _result(out: str, vdoc: VirtualDocument, source: str) -> WriteReply:
    """What every transform reports first: what was written, and the promise about the input.

    Each transform adds its own fields after these: ``{**_result(...), "deleted": ...}``.
    """
    return {
        "out": out,
        "pages": vdoc.page_count,
        "bytes": os.path.getsize(out),
        "source": os.path.abspath(source),
        "source_unchanged": True,
    }


# ---- page-set transforms ------------------------------------------------------


def delete_pages(
    path: str,
    pages: list[int],
    out: str,
    *,
    password: str | None = None,
    overwrite: bool = False,
) -> DeleteReply:
    """Write a copy of ``path`` without ``pages`` (1-based). Bookmarks to deleted pages are dropped
    and the survivors re-point at their new positions."""
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        indices = resolve_pages(
            vdoc, pages, when_empty="`pages` is an empty list, so it names no page to delete."
        )
        if len(indices) >= vdoc.page_count:
            raise ValueError("refusing to delete every page — the result would be an empty document")
        vdoc.delete_pages(indices)
        _write(vdoc, target)
        reply: DeleteReply = {**_result(target, vdoc, path), "deleted": sorted(p for p in pages)}
        return reply


def organize_pages(
    path: str,
    pages: Sequence[int | str],
    out: str,
    *,
    password: str | None = None,
    overwrite: bool = False,
) -> OrganizeReply:
    """Write a new PDF that holds ``pages`` of ``path``, in that order (M220, #596).

    One list says what the new file holds, so moving, copying, deleting and extracting are one
    operation: a page listed twice is copied, and a page left out is deleted. Every number refers to
    the original file, which separate calls could not offer. ``parse_page_list`` says what the list
    may hold.

    The reply names the pages copied and left out, so a caller can check them against what it meant.
    """
    from klarpdf.util.page_range import format_page_ranges, parse_page_list

    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        wanted = parse_page_list(pages, vdoc.page_count)
        left_out = set(range(vdoc.page_count)) - set(wanted)
        listed: set[int] = set()
        repeats: list[int] = []  # places in the new file, not page numbers
        for place, i in enumerate(wanted):
            if i in listed:
                repeats.append(place)
            listed.add(i)
        # After the first time a page is listed, it is a copy, and a copy's marks get IDs of their
        # own, as in the app's Duplicate Pages (M112). Without them, both pages point at the same
        # marks, and another program that changes one changes both.
        copies = vdoc.pages_with_new_ids(vdoc.ordered[wanted[place]] for place in repeats)
        ordered = [vdoc.ordered[i] for i in wanted]
        for place, copy in zip(repeats, copies, strict=True):
            ordered[place] = copy
        vdoc.ordered = ordered
        _write(vdoc, target)
        reply: OrganizeReply = {
            **_result(target, vdoc, path),
            "copied": format_page_ranges(wanted[place] for place in repeats),
            "left_out": format_page_ranges(left_out),
        }
        return reply


def rotate(
    path: str,
    degrees: int,
    out: str,
    *,
    pages: list[int] | None = None,
    password: str | None = None,
    overwrite: bool = False,
) -> RotateReply:
    """Turn ``pages`` (1-based; ``None`` = all) by ``degrees``, a multiple of 90.

    ``degrees`` is a **delta**, which is what the verb means: 90 turns a page a quarter turn
    clockwise from wherever it already is, so calling it twice gives 180. A page that a scanner
    already stored rotated stays consistent with what the reader sees.
    """
    if degrees % _QUARTER_TURN:
        raise ValueError(f"degrees must be a multiple of 90, got {degrees}")
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        indices = resolve_pages(vdoc, pages)
        vdoc.rotate_pages(indices, degrees)
        _write(vdoc, target)
        reply: RotateReply = {
            **_result(target, vdoc, path), "rotated": [i + 1 for i in indices], "degrees": degrees
        }
        return reply


def split(
    path: str,
    out_dir: str,
    *,
    ranges: list[str] | None = None,
    password: str | None = None,
    overwrite: bool = False,
) -> SplitReply:
    """Split ``path`` into several PDFs in ``out_dir``. Returns the written paths in order.

    ``ranges`` are print-dialog page-range strings — ``["1-3", "4", "5-"]`` — one output file per
    entry, using the same parser as the app's own dialogs (``util/page_range.py``), so the syntax an
    agent uses is the syntax a person types. Omit ``ranges`` to write one file per page.

    Each part keeps the content of its pages: text layer, form fields, annotations, and the
    bookmarks whose targets landed in that part. A split is a page-set change, so the parts do not
    inherit the document-level structure of the original — see this module's docstring. Each part
    keeps the original's lock (M202, #542).
    """
    from klarpdf.util.page_range import parse_page_range

    if not os.path.isdir(out_dir):
        raise ValueError(f"the output directory {out_dir!r} does not exist")
    stem = os.path.splitext(os.path.basename(path))[0]
    written: list[SplitPart] = []
    with open_document(path, password) as vdoc:
        if ranges is None:
            groups = [[i] for i in range(vdoc.page_count)]
            labels = [str(i + 1) for i in range(vdoc.page_count)]
        else:
            # An empty list names no part, and the call wrote nothing and reported success (#521).
            if not ranges:
                raise ValueError(
                    "`ranges` is an empty list, so it names no part to write. Name at least one "
                    "range, or leave `ranges` out to split into single pages."
                )
            # An empty spec means "every page" to parse_page_range — the right default for a
            # dialog's untouched Pages box, and a trap here: `["1-2", ""]` would silently make part
            # two the whole document. In a split list it can only be a mistake, so it is refused.
            for spec in ranges:
                if not spec.strip():
                    raise ValueError(
                        "an empty range means 'every page'; name the pages you want, "
                        "or omit `ranges` to split into single pages"
                    )
            # A page past the end is refused, not moved to the last page (#523).
            groups = [parse_page_range(spec, vdoc.page_count, clamp=False) for spec in ranges]
            labels = [spec.replace(" ", "").replace(",", "_") for spec in ranges]
            for spec, group in zip(ranges, groups, strict=True):
                if not group:
                    raise ValueError(f"the range {spec!r} selects no pages")
        pad = max(2, len(str(len(groups))))
        for n, (group, label) in enumerate(zip(groups, labels, strict=True), start=1):
            out = _resolve_out(
                os.path.join(out_dir, f"{stem}-{n:0{pad}d}-p{label}.pdf"),
                sources=[path],
                overwrite=overwrite,
            )
            part = vdoc.subset(group)
            _write(part, out)
            written.append(
                {"out": out, "pages": len(group), "source_pages": [i + 1 for i in group]}
            )
    return {
        "parts": written,
        "count": len(written),
        "source": os.path.abspath(path),
        "source_unchanged": True,
    }


def _locked_for_merge(locked: list[str]) -> ValueError:
    """The error for the files ``merge`` cannot open without a password (M199, #510).

    The server's own message for a locked file says to call again with `password`, and `merge`
    has none. So this one names what the caller can do instead. It names every locked file, so
    the caller does not learn of the second only after unlocking the first (TC-045, N5).

    Until M202 it said to make an unlocked copy with `extract_pages`. Since M202 that copy keeps
    the file's lock (#542), and no bridge tool removes a password (the owner, 2026-12-06), so it
    names the app's Password Protection window. `merge` takes no password, by the owner's decision
    of 2026-12-07: "User needs to bring files which could open password free."
    """
    names = list(dict.fromkeys(locked))   # a file listed twice is named once
    how = (
        "In KlarPDF's app, open it, choose File ▸ Password Protection…, remove the password, and "
        "save a copy under a new name."
    )
    if len(names) == 1:
        return ValueError(
            f"{names[0]} needs a password to open, and merge takes no password. Make a copy "
            f"without the password first. {how} Merge the copy, and delete it afterwards, "
            "because it is not protected. Nothing was written."
        )
    return ValueError(
        f"{', '.join(names[:-1])} and {names[-1]} need a password to open, and merge takes no "
        f"password. Make a copy of each without its password first. {how} Merge the copies, and "
        "delete them afterwards, because they are not protected. Nothing was written."
    )


def _limits_not_kept(vdoc: VirtualDocument, first: str, later: dict[str, str]) -> list[str]:
    """A warning for each file after the first whose limits the merged file does not keep (M202).

    The merged file keeps the first file's lock, so a later file's limits that the first does not
    have are dropped. Such a file opens without a password and has an owner password: a file that
    needs a password is refused. The owner asked for the warning (2026-12-07). The limits are named
    as ``get_info`` names its ``permissions``.
    """
    from klarpdf.mcp_bridge.queries import PERMISSION_BITS

    origin = vdoc.origin_source_id
    first_limits = -1 if origin is None else vdoc.source_limits(origin)
    warnings: list[str] = []
    for source_id, path in later.items():
        limits = vdoc.source_limits(source_id)
        dropped = [name for name, bit in PERMISSION_BITS.items()
                   if first_limits & bit and not limits & bit]
        if dropped:
            warnings.append(
                f"{path} does not allow {', '.join(dropped)}. The merged file has the limits of "
                f"the first file, {first}, which allows them, so these limits are not kept. Tell "
                "the user before the merged file is shared."
            )
    return warnings


def merge(paths: list[str], out: str, *, overwrite: bool = False) -> MergeReply:
    """Concatenate ``paths`` into one PDF, in the order given.

    Lossless in the way that matters on a merge: colliding AcroForm field names are **renamed rather
    than dropped**, so two documents that both have a field called `name` come out with two working
    fields — the shared engine's dedup, not a re-implementation.

    The output keeps the first file's lock, if it has one (M202): a first file that opens freely
    but has an owner password and limits gives the output the same. The other files' locks are
    ignored, as the app ignores the lock of a file whose pages it inserts (the owner, 2026-12-07:
    "opening password, owner passowrd and limits of file A should take precedence and be
    preserved and all three from the file B be ignored").
    """
    if len(paths) < 2:
        raise ValueError("merge needs at least two documents")
    target = _resolve_out(out, sources=paths, overwrite=overwrite)
    # Every file is opened before any refusal, so a refusal names every locked file (TC-045, N5).
    # A locked first file leaves the next one to start the document; the call is refused anyway.
    vdoc: VirtualDocument | None = None
    locked: list[str] = []
    later: dict[str, str] = {}      # source id -> path, for every file after the first
    try:
        for source in paths:
            try:
                if vdoc is None:
                    vdoc = VirtualDocument.from_path(source)
                    continue
                source_id = vdoc.open_source(source)
            except PasswordRequired:
                locked.append(source)
                continue
            if source_id != vdoc.origin_source_id:
                later.setdefault(source_id, source)
            # The pages bring our marks with them (#493). The same file twice, or a copy of one,
            # brings marks whose IDs are already in the output; those get new ones, so an ID names
            # one mark (M112).
            vdoc.append_pages(vdoc.pages_with_new_ids(vdoc.source_pages(source_id)))
        if locked or vdoc is None:
            raise _locked_for_merge(locked)
        _write(vdoc, target)
        reply: MergeReply = {
            "out": target,
            "pages": vdoc.page_count,
            "bytes": os.path.getsize(target),
            "sources": [os.path.abspath(p) for p in paths],
            "source_unchanged": True,
        }
        warnings = _limits_not_kept(vdoc, paths[0], later)
        if warnings:
            reply["warnings"] = warnings
        return reply
    finally:
        if vdoc is not None:
            vdoc.close()


# ---- content transforms --------------------------------------------------------


def fill_form(
    path: str,
    values: dict[str, object],
    out: str,
    *,
    password: str | None = None,
    overwrite: bool = False,
) -> FillFormReply:
    """Set AcroForm field values and write the filled copy. Fields stay **editable**.

    ``values`` maps field name to value; a field appearing on several pages is filled on all of
    them, because the name is what carries the value. Use ``get_form_fields`` first — an unknown
    name is an error rather than a silent no-op, since a typo that writes nothing and reports
    success is the worst outcome here.

    A checkbox takes ``True``/``False`` and the widget's own on-state is looked up for you, or the
    export value itself (``"1"``, ``"2"``, ``"Off"`` — it is per-widget) if you would rather be
    explicit. ``get_form_fields`` reports it as ``on_state``. **Anything else is an error**, for
    the reason the unknown-name check exists — see :func:`_check_button_values`. So is an answer that
    the form does not allow in a dropdown, a list or a text field — see :func:`_answers`.

    Writing a **read-only** field is allowed and reported: the caller may mean it, but the document
    says a person may not do it, so it is not something to do quietly.

    An **XFA** input is filled on its AcroForm side only and says so — see :func:`_describe_xfa`.
    """
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    from klarpdf.model.page_edits import read_form_fields

    with open_document(path, password) as vdoc:
        fields = read_form_fields(vdoc)
        known = {field.name for field in fields}
        unknown = sorted(set(values) - known)
        if unknown:
            raise ValueError(
                f"no such form field(s): {unknown} — the document has {sorted(known)}"
            )
        _refuse_marked(vdoc, [field for field in fields if field.name in values])
        for name, value in _answers(fields, values).items():
            # `null` empties the field (M199, #519). The core reads None as "drop the change made
            # to this field", and the app's undo relies on that. Passed through, it kept the old
            # value, and the reply still listed the field under `filled`. Empty text clears every
            # kind: the save unticks a checkbox or a radio button given it (`apply_form_values`).
            vdoc.set_field_value(name, "" if value is None else value)
        _write(vdoc, target)

        xfa = _describe_xfa(vdoc)
        warnings = list(xfa.pop("warnings", []))
        written_read_only = sorted({f.name for f in fields if f.read_only and f.name in values})
        if written_read_only:
            warnings.append(
                f"{len(written_read_only)} field(s) marked **read-only** by the document were "
                f"filled: {written_read_only}. That is allowed and the values are written — but a "
                "reader cannot edit or clear them in a viewer, and on a real form these are "
                "usually either plumbing or a signature line. Check this is what you meant."
            )
        if warnings:
            xfa["warnings"] = warnings
        reply: FillFormReply = {**_result(target, vdoc, path), "filled": sorted(values), **xfa}
        return reply


def _refuse_marked(vdoc: VirtualDocument, fields: Iterable[FormField]) -> None:
    """Refuse a change to ``fields`` when a redaction mark is on one of them (M217.3). The mark is for the answer that
    the field has now, and part of a new one could show beside the mark. The app does the same (M216.8)."""
    marks: dict[int, list[Quad]] = {}
    for mark in marks_in(_file_of(vdoc)):
        marks.setdefault(mark.page, []).extend(mark.outlines)
    under = [f"{field.name!r} has a redaction mark on it, on page {field.page_index + 1}" for field in fields
             if Outlines(marks.get(field.page_index, ())).any_over(box_outline(field.rect))]
    if under:
        raise ValueError(
            f"The form field {'; '.join(dict.fromkeys(under))}. Its answer cannot change, because the mark may not "
            "cover all of the new one. Apply the marks first with `apply_redactions`, or delete that mark with "
            "`edit_annotations`. Nothing was written."
        )


# Values a caller may reasonably write for a button instead of naming its export state. The point of
# the check below is that it is a *closed* set, not that anything truthy will do.
_BOOLEAN_WORDS = frozenset({"true", "false", "yes", "no", "on", "off"})


def _button_answer(buttons: list[FormField], value: object) -> object:
    """The answer for a radio button or a tick box, or an error for one that says nothing the field knows.

    ``fill_form`` already refuses an unknown field *name* — "a typo that writes nothing and reports
    success is the worst outcome here" — and the guarantee stopped there, one argument short. A
    state that matches nothing was resolved as falsy and written as ``Off``, so asking to tick a box
    with ``"3"`` (the obvious slip on a form whose states are ``"1"`` and ``"2"``) **cleared** it
    and reported the field under ``filled``. That is worse than the no-op the name check exists to
    prevent: it is a wrong answer on a form, reported as success (TC-002 retest, NEW ISSUE 8).
    ``"Of"`` is rejected too (the owner, 2026-08-16).

    Several buttons can be one field, such as Cash, Card and Cheque (M227.4). Then ``true`` does not say which, and
    ``false`` could be the answer No.
    """
    name = buttons[0].name
    answers = list(dict.fromkeys(button.on_state for button in buttons if button.on_state))
    states = {state for button in buttons for state in button.states}
    if value is None:
        return None
    if not isinstance(value, bool) and str(value) in states:
        return str(value)
    if not answers and len(buttons) > 1 and buttons[0].type == PDF_WIDGET_TYPE_RADIOBUTTON:
        raise ValueError(f"the form does not say what the buttons of {name!r} stand for, so none can be chosen. "
                         "Nothing was written.")
    word, several = str(value).casefold(), len(answers) > 1
    if word in _BOOLEAN_WORDS and several:
        raise ValueError(f"the field {name!r} has several buttons, and {json.dumps(value)} does not say which. "
                         f"Send one of {answers}, or null to empty the field. Nothing was written.")
    if word in _BOOLEAN_WORDS:
        return word in ("true", "yes", "on")
    other = "null, which empties it" if several else "a boolean (true ticks it, false clears it)"
    raise ValueError(
        f"{value!r} is not a state of the button field {name!r} — it accepts {sorted(states)}, or {other}. "
        "Nothing was written; `get_form_fields` reports each widget's `on_state` and `states`."
    )


#: How many of a field's choices an error lists. A list of countries has about 200.
_MOST_CHOICES_LISTED = 50


def _answers(fields: Iterable[FormField], values: dict[str, object]) -> dict[str, object]:
    """``values`` as the core takes them, or an error for one that its field does not allow (M227).

    In a dropdown or a list, an answer is the words of a choice or its code. The form says whether another answer is
    allowed too. Before M227, a choice that was not there was written, and ``filled`` listed the field.
    """
    kinds: dict[str, list[FormField]] = {}
    for field in fields:
        kinds.setdefault(field.name, []).append(field)
    return {name: _answer(kinds[name], value) for name, value in values.items()}


def _answer(places: list[FormField], value: object) -> object:
    """``value`` for one field, given each place the pages show it."""
    field = places[-1]
    offered = field.choices
    if offered is None and field.type != PDF_WIDGET_TYPE_TEXT:
        return _button_answer(places, value)
    if value is None:
        return value
    if offered is not None and offered.several and isinstance(value, list):
        return offered.pick(_row(field.name, offered, one) for one in value)
    if isinstance(value, list) and offered is not None:
        raise ValueError(f"the field {field.name!r} takes one answer, and got a list: {value!r}. Send one text. "
                         "Nothing was written.")
    if offered is None:
        text = _text(field.name, value)
        if field.max_len and len(text) > field.max_len:
            raise ValueError(f"the field {field.name!r} takes {field.max_len} characters and got {len(text)}: "
                             f"{'its password' if field.password else repr(text)}. Nothing was written.")
        return text
    if value == "" and "" not in offered.codes:
        return ""
    if offered.other_allowed and value not in offered.codes and value not in offered.words:
        return _text(field.name, value)
    return offered.pick([_row(field.name, offered, value)])


def _text(name: str, value: object) -> str:
    """``value``, which has to be a text. 1200.00 sent as a number arrives as 1200.0, so none is turned into one."""
    if isinstance(value, str):
        return value
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    how = f', such as "{value}"' if number else ""
    raise ValueError(f"the answer of the field {name!r} has to be text, and got {json.dumps(value)}. Send it in "
                     f"quotes, as the page should show it{how}. Nothing was written.")


def _row(name: str, offered: Choices, value: object) -> int:
    """The row of the choice ``value`` names, by its words or its code."""
    text = _text(name, value)
    pairs = list(zip(offered.codes, offered.words, strict=True))
    # Two rows with the same words and the same code are the same answer, so the first will do.
    rows = [row for row, pair in enumerate(pairs) if text in pair and pair not in pairs[:row]]
    if len(rows) == 1:
        return rows[0]
    if rows:
        ways = [_only_name(pairs, row) for row in rows]
        raise ValueError(f"{len(rows)} choices of the field {name!r} go by {text!r}. Send the one you mean: "
                         f"{', '.join(ways)}. Nothing was written.")
    listed = [repr(words) if code == words else f"{words!r} (code {code!r})" for code, words in pairs]
    more = len(listed) - _MOST_CHOICES_LISTED
    raise ValueError(f"{text!r} is not a choice of the field {name!r}. Its choices are: "
                     f"{', '.join(listed[:_MOST_CHOICES_LISTED])}"
                     + (f", and {more} more, which `get_form_fields` lists" if more > 0 else "")
                     + ". Nothing was written.")


def _only_name(pairs: list[tuple[str, str]], row: int) -> str:
    """What to send for ``row``: its code or its words, whichever no other choice has."""
    code, words = pairs[row]
    others = {text for n, pair in enumerate(pairs) if n != row for text in pair}
    return f"{code!r} for {words!r}" if code not in others else repr(words)


def _describe_xfa(vdoc: VirtualDocument) -> _XfaReport:
    """``{}`` for an ordinary AcroForm; an ``xfa`` block and a ``warnings`` list for an XFA one.

    An XFA form (LiveCycle Designer) keeps a second copy of itself as XML under ``/AcroForm/XFA``,
    and its ``datasets`` packet is where an XFA-aware consumer reads the values from. A fill writes
    the AcroForm widgets, which is what every ordinary viewer renders, and leaves ``datasets``
    byte-identical — so the file ends up asserting two different things (TC-002 ISSUE 3).

    **The bridge reports this rather than resolving it, deliberately** (owner decision,
    2026-08-15). Writing the values into ``datasets`` too means mapping AcroForm names onto XFA
    nodes, where a wrong write is worse than no write; dropping ``/XFA`` so the file degrades to a
    plain AcroForm is the conventional fix but removes the only thing that renders a *dynamic*
    form. Both remain open (`PROGRESS.md` §Open follow-ups); neither is silently guessed at here.
    """
    from klarpdf.model.page_edits import describe_xfa

    origin = vdoc.origin_source_id
    xfa = describe_xfa(vdoc.sources[origin]) if origin in vdoc.sources else None
    if xfa is None:
        return {}
    warning = (
        "this is an XFA (LiveCycle) form: the AcroForm widgets were filled but the XFA `datasets` "
        "packet was not, so a consumer that reads the XFA data — Acrobat's form-data export, "
        "agency intake tooling — sees an empty form. "
    ) + (
        "This one is **dynamic** XFA, which is the case that also renders wrong: Acrobat builds "
        "its pages from the XFA template rather than from the page content, so it may show the "
        "form unfilled. Check the output in Acrobat before sending it anywhere."
        if xfa["dynamic"]
        else "This one is static XFA, so the values are visible on the page in every viewer, "
        "including `render_page`."
    )
    return {
        "xfa": {"present": True, "dynamic": xfa["dynamic"], "datasets_updated": False},
        "warnings": [warning],
    }


def flatten(
    path: str, out: str, *, password: str | None = None, overwrite: bool = False
) -> FlattenReply:
    """Write a copy whose annotations and form fields are **baked into the page content**.

    The text layer survives; what goes away is the ability to edit or un-fill any of it. This is the
    "final copy" operation — a filled form nobody can change back, a marked-up review nobody can
    peel the markup off.

    It refuses a file with redaction marks that are not applied, until M218 decides what it does with
    them (M217.3). It drew the outlines into the page and took the marks away, and the words stayed in
    the file.
    """
    from klarpdf.model.export import export_flattened_pdf

    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        if marks := marks_in(_file_of(vdoc)):
            raise ValueError(
                f"The file has {len(marks)} redaction marks that are not applied, and the words under them are still "
                "in it. `apply_redactions` applies them. Flatten the file after that. Nothing was written."
            )
        _write(vdoc, target, writer=export_flattened_pdf)
        reply: FlattenReply = {**_result(target, vdoc, path), "flattened": True}
        return reply


def set_outline(
    path: str,
    entries: list[dict[str, object]],
    out: str,
    *,
    replace_outline: bool = False,
    password: str | None = None,
    overwrite: bool = False,
) -> SetOutlineReply:
    """Write ``entries`` into a copy of ``path`` as its outline (bookmarks).

    ``entries`` is ``[{level, title, page}]`` — the shape ``get_outline`` returns, so a document's
    outline can be read, edited and written back without reshaping anything in between.

    **The page set does not change**, so this is the preserving route: the structure tree, the
    ``/Names`` tree, ``/Perms`` and encryption all come through, which is the property that makes
    it usable on the documents that need it most. Restricted PDFs are the ordinary case for a
    published manual, and the whole point of adding navigation to one is to hand back the same
    document with bookmarks, not a permissive copy of it.

    **An outline the document already has is not replaced unless ``replace_outline`` says so**, and
    the split that rule draws is the point of it. Deciding what an *enriched* outline should say is
    a judgement about meaning — whether a derived "Revenue by quarter" duplicates the existing "Q3
    Revenue", parents it, or sits beside it — and nothing mechanical can make it. That onus is the
    caller's and this function will not take it: it does not merge, ever. But making sure the
    caller *made* that decision is this function's job, and it was not being done — the old tree
    simply vanished, with a ``replaced`` count in the reply as the only trace.

    So the refusal, on exactly the argument this module already makes about output files one level
    up: *"refusing to silently overwrite an unrelated file is the same argument applied
    consistently, and an agent that meant it can say so in one word."* An existing outline is
    content that disappears silently, which is the same shape of thing. Note what it does **not**
    cost: a document with no outline — the case this tool was built for, a 146-page manual with
    zero bookmarks — never sees the argument at all.
    """
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    if not isinstance(entries, list):
        raise ValueError(
            "entries must be a list of {level, title, page}, got "
            f"{type(entries).__name__}"
        )
    if not entries:
        # An agent that builds entries from `get_links` and filters them all away arrives here with
        # `[]`, and the destructive reading of that is not the one it meant. `set_outline` is
        # scoped to *writing* a table of contents (PLAN.md §M139); removing one is a different verb
        # and is not offered, so there is no ambiguity to resolve in the caller's favour.
        raise ValueError(
            "entries is empty, so there is nothing to write. This tool writes an outline; it does "
            "not remove one, and an empty list is far more often a filter that matched nothing "
            "than a request to strip a document's navigation. Nothing was written."
        )
    prepared = _outline_entries(entries)
    with open_document(path, password) as vdoc:
        existing = vdoc.remapped_toc()
        had = len(existing)
        if had and not replace_outline:
            raise ValueError(
                f"this document already has an outline of {had} bookmark(s), and writing yours "
                "would discard all of it — this tool replaces an outline, it never merges one. "
                "Nothing was written. To **enrich** what is there, call `get_outline`, weave your "
                "entries into the list it returns (the shapes are identical, so keeping an entry "
                "is one `+`) and send the whole tree; deciding what the combined outline should "
                "say is a judgement only you can make. To discard the existing bookmarks "
                "deliberately, pass replace_outline=true."
            )
        discarded = _positions_discarded(vdoc, existing, prepared)
        outside = _tops_outside_their_page(vdoc, prepared)
        authored = [[e["level"], e["title"], e["page"], e["top"]] for e in prepared]
        vdoc.set_outline_override(authored)
        written = vdoc.remapped_toc()
        _write(vdoc, target)
        renumbered: list[LevelChange] = []
        for i, entry in enumerate(written):
            level = authored[i][0]          # an int: `set_outline_override` refused anything else
            if isinstance(level, int) and entry[0] != level:
                renumbered.append({"index": i, "title": entry[1], "from": level, "to": entry[0]})
        reply: SetOutlineReply = {**_result(target, vdoc, path), "entries": len(written), "replaced": had}
        warnings: list[str] = []
        if discarded:
            # Counted and named, never silently absorbed (#361 item 4). A caller who reads an
            # outline, edits the titles and writes it back without carrying `top` through turns a
            # document whose bookmarks land on their headings into one whose bookmarks all land on
            # a page top — and the old reply said `replaced: 104` and nothing else.
            reply["positions_discarded"] = discarded
            warnings.append(
                f"{discarded} of the {had} bookmark(s) replaced landed on a spot within their "
                "page, and the entries you sent name no `top`, so those bookmarks now open at the "
                "top of their page. `get_outline` returns `top` for exactly this reason — send it "
                "back to keep them."
            )
        if outside:
            reply["tops_outside_the_page"] = outside
            warnings.append(
                f"{len(outside)} entry/entries name a `top` outside their page, and it was written "
                "as given. A viewer pulls such a spot back onto the page, so the bookmark opens at "
                "the page's edge rather than where you asked. Check these if they were not "
                "deliberate: " + ", ".join(
                    # `index` counts from 0, as the reply's field does; the text counts from 1.
                    f"entry {o['index'] + 1} ({o['title']!r}) top {o['top']:g} on a page "
                    f"{o['page_height']:g} pt tall" for o in outside[:5]
                ) + ("…" if len(outside) > 5 else "")
            )
        if renumbered:
            reply["levels_normalised"] = renumbered
            warnings.append(
                f"{len(renumbered)} entry level(s) were normalised: a PDF outline must start at "
                "level 1 and may not skip a level, so the nesting was repaired while keeping the "
                "relative depth you asked for. `entries` in the reply is what was written."
            )
        if warnings:
            reply["warnings"] = warnings
        return reply


def _positions_discarded(vdoc: VirtualDocument, existing: list[TocEntry], prepared: list[_OutlineIn]) -> int:
    """How many replaced bookmarks landed on a spot that the new entries do not name.

    Zero when the caller supplied any ``top`` at all: at that point they are steering the
    positions themselves, and a count of what the old outline happened to have is noise rather
    than a warning.
    """
    if any(e["top"] is not None for e in prepared):
        return 0
    return sum(1 for entry in existing if vdoc.entry_top(entry) is not None)


def _tops_outside_their_page(vdoc: VirtualDocument, prepared: list[_OutlineIn]) -> list[TopOutsideItsPage]:
    """Entries whose ``top`` names a spot their page does not contain.

    Reported, not refused (owner's call, 2026-09-20). Real documents do this constantly — 51
    bookmarks and 232 links across the 123-file corpus — so refusing would break the read → edit →
    write round trip on documents that already work today.
    """
    outside: list[TopOutsideItsPage] = []
    for index, entry in enumerate(prepared):
        top, page = entry["top"], entry["page"]
        if top is None or not isinstance(top, (int, float)) or isinstance(top, bool):
            continue
        # A page that is not a whole number is refused, with its reason, by `set_outline_override`.
        # Subtracting from it here first answered `page: "3"` with Python's own complaint about
        # `str` and `int` instead (M174.2).
        if not isinstance(page, int) or isinstance(page, bool):
            continue
        page0 = page - 1
        if not 0 <= page0 < len(vdoc.ordered):
            continue
        ref = vdoc.ordered[page0]
        height = vdoc.page_of(ref).rect.height
        if -0.5 <= top <= height + 0.5:
            continue
        outside.append({"index": index, "title": entry["title"], "top": float(top),
                        "page": page, "page_height": round(height, 2)})
    return outside


#: The keys every entry must carry. ``top`` is optional and so is not in here.
_REQUIRED = {"level", "title", "page"}


def _outline_entries(entries: list[dict[str, object]]) -> list[_OutlineIn]:
    """Validate the caller's ``entries`` into ``[{level, title, page}]`` dicts, or refuse.

    Shape only — the *meaning* checks (a page the document does not have, a level below 1, a blank
    title) belong to :meth:`~model.virtual_document.VirtualDocument.set_outline_override`, which is
    the chokepoint both consumers reach and the only place that knows the page count. Splitting it
    this way is what stops the GUI ever gaining an outline editor with weaker rules than the
    bridge.

    An unknown key is an error rather than an ignored extra, for the reason ``fill_form`` refuses
    an unknown field name: an agent that writes ``{"level", "text", "page"}`` from memory would
    otherwise get every title silently dropped and a success report counting the rows.

    ``top`` is the one optional key (M150.2, #361): how far down the page the bookmark should land.
    Left out, the bookmark opens at the top of its page, exactly as every entry did before.
    """
    allowed = {"level", "title", "page", "top"}
    prepared: list[_OutlineIn] = []
    # Numbered from 1, as the core numbers them (M199, #527).
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ValueError(
                f"entry {number} is {type(entry).__name__}, not an object — each entry is "
                '{"level": 1, "title": "...", "page": 1}. Nothing was written.'
            )
        unknown = sorted(set(entry) - allowed)
        if unknown:
            raise ValueError(
                f"entry {number} has unknown key(s) {unknown}; an entry takes level, title and "
                "page, and may take top. Nothing was written."
            )
        missing = sorted(_REQUIRED - set(entry))
        if missing:
            raise ValueError(
                f"entry {number} is missing {missing}; every entry needs level, title and page. "
                "Nothing was written."
            )
        prepared.append({
            "level": entry["level"],
            "title": entry["title"],
            "page": entry["page"],
            "top": entry.get("top"),
        })
    return prepared


def export_images(
    path: str,
    out_dir: str,
    *,
    pages: list[int] | None = None,
    dpi: int = 150,
    fmt: str = "png",
    password: str | None = None,
    overwrite: bool = False,
    clip: list[float] | None = None,
    name: str | None = None,
) -> ExportImagesReply:
    """Rasterise ``pages`` (1-based; ``None`` = all) to image files in ``out_dir``.

    Unlike ``render_page``, which hands one page back inline for the model to look at, this writes
    files — for when the images are the deliverable rather than something to read.

    ``clip`` (M99) narrows every page to the same ``[x0, y0, x1, y1]`` region in page points, and is
    rejected on any page it overhangs — see :func:`model.export.resolve_clip`.

    **Every file carries its page number, and ``name`` replaces the stem** (M104, TC-008 Finding 1).
    The number is zero-padded to the **document's** page count — ``<stem>-03.png`` from a 20-page
    file — so the width does not depend on which pages the call happened to ask for (M108.3).
    The old scheme wrote ``<stem>.png`` for a single page and ``<stem>-3.png`` only when there were
    several, which was non-uniform and — the reason it mattered — meant two *clips* of one page
    wanted the same filename. Cutting several regions out of one page is the use ``clip`` exists
    for, so the naming was at odds with the feature: the second call hit the no-clobber refusal, and
    the workarounds were a directory per region or ``overwrite: true``, which destroys the first.
    The refusal itself was right; the names were wrong.

    ``name`` is the caller's own stem — ``name="pacifica_card"`` writes ``pacifica_card-03.png`` —
    because only the caller knows what a region *is*, and the server never can. It is a filename
    component, not a path: :func:`_safe_stem` rejects separators and ``..`` rather than joining
    them, so ``name`` cannot walk out of ``out_dir`` and around the path policy.
    """
    if fmt.lower() not in {"png", "jpg", "jpeg"}:
        raise ValueError(f"format must be png or jpg, got {fmt!r}")
    if dpi <= 0:
        raise ValueError(f"dpi must be positive, got {dpi}")
    if not os.path.isdir(out_dir):
        raise ValueError(f"the output directory {out_dir!r} does not exist")
    from klarpdf.model.export import export_page_images

    stem = _safe_stem(name) if name is not None else os.path.splitext(os.path.basename(path))[0]
    base = os.path.join(os.path.abspath(out_dir), f"{stem}.{fmt.lower()}")
    with open_document(path, password) as vdoc:
        indices = resolve_pages(vdoc, pages)
        if not overwrite:
            # export_page_images decides the final names itself (it appends page numbers only when
            # there is more than one), so the clobber check has to run against what it will write.
            for existing in _predicted_image_paths(base, indices):
                if os.path.exists(existing):
                    raise ValueError(
                        f"{existing!r} already exists; pass overwrite=true to replace it"
                    )
        written = export_page_images(vdoc, indices, base, dpi=dpi, clip=clip, number_all=True)
        return {
            "files": written,
            "count": len(written),
            "out_dir": os.path.abspath(out_dir),
            "dpi": dpi,
            "clip": None if clip is None else [float(v) for v in clip],
            "source": os.path.abspath(path),
            "source_unchanged": True,
        }


_STEM_FORBIDDEN = set('/\\:*?"<>|')


def _safe_stem(name: str) -> str:
    """``name`` as a filename stem, or refuse it.

    An output name is a *component*, never a path. Left alone, ``name="../../etc/passwd"`` would be
    joined onto ``out_dir`` and walk straight out of it — around ``--allow-root`` and around the
    caller's own expectation that everything lands where they said. So separators, ``..`` and the
    characters Windows forbids in a filename are rejected outright rather than sanitised: silently
    rewriting a name gives back a file under a different one than was asked for, which is its own
    small lie in a tool whose replies are read by a machine.
    """
    stem = name.strip()
    if not stem:
        raise ValueError("name is empty — omit it to use the document's own filename")
    if stem in {".", ".."} or any(char in _STEM_FORBIDDEN for char in stem):
        raise ValueError(
            f"name {name!r} must be a plain filename stem — no directory separators, no '..', "
            "and none of : * ? \" < > |. It is joined onto out_dir, not resolved as a path."
        )
    if os.path.splitext(stem)[1]:
        raise ValueError(
            f"name {name!r} carries an extension — the format comes from `fmt`, so pass the stem "
            "alone (e.g. 'pacifica_card', not 'pacifica_card.png')"
        )
    return stem


def _predicted_image_paths(base: str, indices: list[int]) -> list[str]:
    """The names ``export_page_images`` will write, so the no-clobber check can see them.

    Numbers every entry, matching the ``number_all=True`` this module passes (M104). A predictor
    that disagreed with the writer would let the clobber check pass on a name the writer then
    overwrote — the failure this function exists to prevent, wearing the writer's own clothes.
    """
    root, ext = os.path.splitext(base)
    pad = len(str(max(i + 1 for i in indices)))
    return [f"{root}-{i + 1:0{pad}d}{ext}" for i in indices]
