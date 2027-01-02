"""What an agent does to sanitize a file, for the bridge's functional tests (M219).

The names of the tool's settings, and of the parts of its reply, are in this file only.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from functional_tests.bridge.conftest import Agent
from functional_tests.bridge.redaction import call, warned
from functional_tests.redact_expected import Warned
from functional_tests.sanitize_expected import KINDS, Found, Says


@dataclass(frozen=True)
class Reply:
    """The reply of ``sanitize``."""

    #: Whether it wrote the file. A call that only looks does not, and nor does one that has to be confirmed first.
    written: bool
    #: The kinds that it found, when it wrote nothing.
    found: list[Found]
    #: What it says first about a signed file.
    warnings: list[Warned]
    #: What it says that it did. With no new file, only its sentence.
    after: Says


def sanitize(agent: Agent, path: Path, out: Path | None = None, remove: Collection[str] | None = None,
             **settings: Any) -> Reply:
    """Call the tool. Without ``remove``, it only looks."""
    wrong = {"remove", "out", "confirm"} - (agent.settings_of("sanitize") if "sanitize" in agent.tools() else set())
    assert not wrong, f"the bridge has no sanitize with the settings {sorted(wrong)}"
    was_there = out is not None and out.exists()
    given = None if remove is None else [kind for kind in KINDS if kind in remove]
    reply = call(agent, "sanitize", path=path, out=out, remove=given, **settings)
    if out is not None and not was_there:
        assert out.exists() == reply["written"], f"the reply says {reply['written']} about whether it wrote the file"
    not_checked = tuple(reply.get("shapes_not_checked", ()))
    about_them = reply["note"].partition("shapes_not_checked")[2]
    assert ("Tell the user" in about_them) == bool(not_checked), reply["note"]
    if not reply["written"]:
        return Reply(False, _kinds(reply["found"]), warned(reply.get("when_sanitized", [])), Says(
            not_checked=not_checked, text=reply["note"]))
    removed, still = _kinds(reply["removed"]), _kinds(reply["still_there"])
    to_flatten = tuple(one["text"] for one in reply["needs_flatten"])
    return Reply(True, [], [], Says(
        {one.kind: one.count for one in removed}, {one.kind: one.count for one in still},
        tuple(reply["signatures_removed"]), to_flatten, not_checked, "\n".join([reply["note"], *to_flatten])))


def _kinds(kinds: list[dict[str, Any]]) -> list[Found]:
    wrong = [one for one in kinds if one["name"] != KINDS.get(one["kind"])]
    assert not wrong, f"these kinds have another name in the window: {wrong}"
    return [Found(one["kind"], one["count"], one["ticked"], tuple((thing["page"], thing["text"])
                                                                  for thing in one["things"])) for one in kinds]
