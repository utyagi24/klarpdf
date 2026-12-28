"""The bridge's ``flatten``: a final copy of a file, which nobody can change any more (M218.2).

``docs/redaction-scope.md`` decides what it does, in its Flatten column, and the core does it for the app and the bridge
(:mod:`klarpdf.model.flattened_copy`). This module says it to the agent.

**It asks first about some files.** Applying the redaction marks of a file removes words for good, and the signature of
a signed file goes. So the first call on such a file writes nothing, and says what would happen. A call with ``confirm``
writes the file. The bridge remembers nothing between two calls.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from klarpdf.mcp_bridge.queries import _file_of, open_document
from klarpdf.mcp_bridge.redaction import MAX_CHARS, Lists, outward, short, what_it_does
from klarpdf.mcp_bridge.transforms import _resolve_out, _result, _write
from klarpdf.model.flattened_copy import Flattened, FlattenedCopy, NotClean
from klarpdf.model.marks_in_file import flags_in, marks_in
from klarpdf.model.page_letters import box_outline
from klarpdf.model.redacted_copy import NotRedacted
from klarpdf.model.redaction_warnings import ADOBES_SEAL

if TYPE_CHECKING:  # named in annotations only
    from collections.abc import Iterable

    from klarpdf.mcp_bridge.replies import FlattenReply, ThingFlattened
    from klarpdf.model.apply_marks import Applied
    from klarpdf.model.flattened_copy import Thing
    from klarpdf.model.virtual_document import VirtualDocument


def flatten(
    path: str,
    out: str,
    *,
    confirm: bool = False,
    password: str | None = None,
    overwrite: bool = False,
    max_chars: int = MAX_CHARS,
) -> FlattenReply:
    """Write a flattened copy of ``path`` to ``out``. Without ``confirm``, a file with redaction marks or a signature
    gives a warning, and no file is written."""
    target = _resolve_out(out, sources=[path], overwrite=overwrite)
    with open_document(path, password) as vdoc:
        copy = FlattenedCopy(vdoc)
        try:
            if copy.asks_first and not confirm:
                return _asks(vdoc, path, copy, max_chars)
            done = Flattened()

            def write(_vdoc: VirtualDocument, new: str) -> None:
                nonlocal done
                done = copy.write(new)

            _write(vdoc, target, writer=write)
        except (NotClean, NotRedacted) as why:
            raise ValueError(f"KlarPDF checked the new file and removed it again, because it is not right. {why} "
                             "No file was written.") from why
        finally:
            copy.close()
        reply: FlattenReply = {
            "written": True,
            "note": _note(done),
            **_result(target, vdoc, path),
            "flattened": _listed(done.shown),
            "unseen": _listed(done.unseen),
            "in_layers_off": _listed(done.in_layers_off),
            "notes_removed": _listed(done.notes),
            "files_moved": _listed(done.files),
            "scripts_removed": _listed(done.scripts),
            "second_copy_removed": done.second_copy,
            "signatures_removed": [*done.signed_by, *([ADOBES_SEAL] if done.reader_extensions else [])],
            "applied": done.marks,
            "left_whole": [{"page": page + 1, "box": outward(box_outline(box))} for page, box in done.left_whole],
        }
    lists = Lists(max_chars)
    lists.add(reply["flattened"], reply, "flattened_not_listed")
    lists.add(reply["unseen"], reply, "unseen_not_listed")
    lists.add(reply["in_layers_off"], reply, "in_layers_off_not_listed")
    lists.add(reply["notes_removed"], reply, "notes_removed_not_listed")
    lists.add(reply["files_moved"], reply, "files_moved_not_listed")
    lists.add(reply["scripts_removed"], reply, "scripts_removed_not_listed")
    lists.add(reply["left_whole"], reply, "left_whole_not_listed")
    lists.cut()
    return reply


def _asks(vdoc: VirtualDocument, path: str, copy: FlattenedCopy, max_chars: int) -> FlattenReply:
    """The reply when the user has to agree first."""
    file = _file_of(vdoc)
    flags = flags_in(file, marks_in(file)) if copy.marks else []
    warned = what_it_does(copy.applied, flags, vdoc.page_count)
    lists = Lists(max_chars)
    for one in warned:
        lists.add(one["found"], one, "not_listed")
    lists.cut()
    return {
        "written": False,
        "note": f"Nothing was written yet. {_why(copy.applied, copy.marks)} Show the user what `when_flattened` says. "
                "When they agree, call `flatten` again, with `confirm` as true.",
        "out": None,
        "source": os.path.abspath(path),
        "source_unchanged": True,
        "when_flattened": warned,
    }


def _why(applied: Applied, marks: int) -> str:
    said = []
    if marks:
        said.append(f"The file has {marks} redaction mark{'' if marks == 1 else 's'} that would be applied. Everything "
                    "under them would be gone from the new file.")
    if applied.signed_by or applied.reader_extensions:
        said.append("The file is signed, and the new file would not have the signature.")
    return " ".join(said)


def _note(done: Flattened) -> str:
    said = ("Nothing in the file had to be flattened." if done.nothing else
            "`flattened` lists what is a part of the pages now. No one can edit it any more.")
    if done.in_layers_off:
        said += (" What `in_layers_off` lists was left as it was, because its layer is off and no page shows it. A "
                 "reader who turns the layer on sees it. Sanitize removes it, which KlarPDF does not have yet.")
    return said


def _listed(things: Iterable[Thing]) -> list[ThingFlattened]:
    return [{"kind": thing.kind, "text": short(thing.text), "pages": [page + 1 for page in thing.pages]}
            for thing in things]
