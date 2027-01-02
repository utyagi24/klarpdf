"""The bridge's ``sanitize``: a copy of a file without what it holds and its pages do not show (M219.2).

``docs/redaction-scope.md`` decides what goes, in its Sanitize column, and the core does it for the app and the bridge
(:mod:`klarpdf.model.sanitized_copy`). This module says it to the agent.

**It takes two calls** (``sanitize-two-calls``). Without ``remove``, a call writes nothing and lists what it found, by
kind. With ``remove``, it writes the new file. The bridge remembers nothing between two calls, so the second one looks
again.

**It asks first about a signed file**, because the signature goes. A call with ``confirm`` writes the file.

**It refuses a file with redaction marks** (``bridge-marks-first``). The agent calls ``apply_redactions`` first.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from klarpdf.mcp_bridge.queries import open_document
from klarpdf.mcp_bridge.redaction import MAX_CHARS, Lists, short, what_it_does
from klarpdf.mcp_bridge.transforms import _resolve_out, _result, _write, refuse_marks
from klarpdf.model.flattened_copy import NotClean
from klarpdf.model.hidden_data import KINDS, NOT_TICKED
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from klarpdf.model.sanitized_copy import Sanitized, SanitizedCopy, StillThere

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable, Sequence

    from klarpdf.mcp_bridge.replies import KindFound, SanitizeReply
    from klarpdf.model.hidden_data import Thing
    from klarpdf.model.virtual_document import VirtualDocument


def sanitize(
    path: str,
    remove: Sequence[str] | None = None,
    out: str | None = None,
    *,
    confirm: bool = False,
    password: str | None = None,
    overwrite: bool = False,
    max_chars: int = MAX_CHARS,
) -> SanitizeReply:
    """List what ``path`` holds and its pages do not show. With ``remove``, write a copy without those kinds to ``out``.
    Without ``confirm``, a signed file gives a warning, and no file is written."""
    if wrong := [kind for kind in remove or () if kind not in KINDS]:
        raise ValueError(f"there is no kind {wrong[0]!r}. The kinds are: {', '.join(KINDS)}. Nothing was written.")
    if remove is not None and not out:
        raise ValueError("`remove` needs `out`, the path of the new file. Nothing was written.")
    target = None if remove is None or not out else _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        refuse_marks(vdoc, "sanitize")
        copy = SanitizedCopy(vdoc)
        try:
            if target is None or copy.asks_first and not confirm:
                return _looked(vdoc, path, copy, max_chars)
            done = Sanitized()

            def write(_vdoc: VirtualDocument, new: str) -> None:
                nonlocal done
                done = copy.write(new, remove or ())

            _write(vdoc, target, writer=write)
        except (NotClean, StillThere) as why:
            raise ValueError(f"KlarPDF checked the new file and removed it again, because it is not right. {why} "
                             "No file was written.") from why
        finally:
            copy.close()
        reply: SanitizeReply = {
            "written": True,
            "note": _note(done),
            **_result(target, vdoc, path),
            "removed": _by_kind(done.removed),
            "still_there": _by_kind(done.still),
            "signatures_removed": [*done.signed_by, *([ADOBES_SEAL] if done.reader_extensions else [])],
            "needs_flatten": [{"kind": one.kind, "text": short(one.text), "pages": [page + 1 for page in one.pages]}
                              for one in done.needs_flatten],
        }
    _add_left_out(reply, done.shapes_left_out)
    lists = Lists(max_chars)
    for kind in (*reply["removed"], *reply["still_there"]):
        lists.add(kind["things"], kind, "not_listed")
    lists.add(reply["needs_flatten"], reply, "needs_flatten_not_listed")
    lists.cut()
    return reply


def _looked(vdoc: VirtualDocument, path: str, copy: SanitizedCopy, max_chars: int) -> SanitizeReply:
    """The reply when no file is written: what was found, and what the user has to agree to."""
    note = ("Nothing to remove was found, and no file was written." if not copy.found else
            "`found` lists what the file holds and its pages do not show, by kind. No file was written.")
    if copy.asks_first:
        note += (" The file is signed, and the new file would not have the signature. Show the user what "
                 "`when_sanitized` says. When they agree, call `sanitize` with `remove`, `out`, and `confirm` as true.")
    elif copy.found:
        note += " To write the new file, call `sanitize` with `remove` and `out`."
    reply: SanitizeReply = {
        "written": False,
        "note": note,
        "out": None,
        "source": os.path.abspath(path),
        "source_unchanged": True,
        "found": _by_kind(copy.found),
    }
    _add_left_out(reply, copy.shapes_left_out)
    lists = Lists(max_chars)
    for kind in reply["found"]:
        lists.add(kind["things"], kind, "not_listed")
    if copy.asks_first:
        reply["when_sanitized"] = what_it_does(copy.applied, (), vdoc.page_count)
        for one in reply["when_sanitized"]:
            lists.add(one["found"], one, "not_listed")
    lists.cut()
    return reply


def _add_left_out(reply: SanitizeReply, pages: Sequence[int]) -> None:
    """Say on which ``pages``, counted from 0, KlarPDF did not look for covered shapes (M249)."""
    if pages:
        reply["shapes_not_checked"] = [page + 1 for page in pages]
        reply["note"] += (" On the pages in `shapes_not_checked`, KlarPDF looked for covered text and pictures, but "
                          "not for covered drawings such as a signature, because too many shapes lie on top of each "
                          "other. Tell the user about it.")


def _note(done: Sanitized) -> str:
    said = "`removed` lists what is not in the new file." if done.removed else "Nothing was removed."
    if done.still:
        said += " `still_there` lists what was found and is still in the new file. Tell the user about it."
    if done.needs_flatten:
        said += (" `needs_flatten` lists fields and text boxes that show something else than they hold. Flatten "
                 "keeps only what shows: call `flatten` first, and then `sanitize` on the file that it writes.")
    return said


def _by_kind(things: Iterable[Thing]) -> list[KindFound]:
    listed: dict[str, KindFound] = {}
    for thing in things:
        kind = listed.setdefault(thing.kind, {"kind": thing.kind, "name": KINDS[thing.kind],
                                              "ticked": thing.kind not in NOT_TICKED, "count": 0, "things": []})
        kind["count"] += 1
        kind["things"].append({"page": None if thing.page is None else thing.page + 1, "text": short(thing.text)})
    return [listed[kind] for kind in KINDS if kind in listed]
