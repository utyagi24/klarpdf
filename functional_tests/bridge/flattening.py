"""What an agent does to flatten a file, for the bridge's functional tests (M218).

The names of the tool's settings, and of the parts of its reply, are in this file only.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from functional_tests.bridge.conftest import Agent
from functional_tests.bridge.redaction import call, warned
from functional_tests.flatten_expected import Summary, wrong_words
from functional_tests.redact_expected import Warned


@dataclass(frozen=True)
class Flattened:
    """The reply of ``flatten``."""

    #: Whether it wrote the file. Without ``confirm``, it only warns about some files.
    written: bool
    #: What it says first about such a file.
    warnings: list[Warned]
    #: The numbers of what it changed.
    summary: Summary
    #: Each note that it removed, and each thing that no page showed: its text and its pages.
    notes: list[tuple[str, list[int]]]
    unseen: list[tuple[str, list[int]]]
    #: What it says in a sentence.
    says: str


def flatten(agent: Agent, path: Path, out: Path, **settings: Any) -> Flattened:
    assert "confirm" in agent.settings_of("flatten"), "flatten has no setting named confirm"
    reply = call(agent, "flatten", path=path, out=out, **settings)
    assert out.exists() == reply["written"], f"the reply says {reply['written']} about whether it wrote the file"
    if not reply["written"]:
        return Flattened(False, warned(reply["when_flattened"]), Summary(), [], [], reply["note"])
    kinds = {part: Counter(one["kind"] for one in reply[part]) for part in ("flattened", "unseen", "in_layers_off")}
    summary = Summary(
        kinds["flattened"], kinds["unseen"], kinds["in_layers_off"], marks=reply["applied"],
        notes=len(reply["notes_removed"]), files=len(reply["files_moved"]), scripts=len(reply["scripts_removed"]),
        answers=reply["second_copy_removed"], signed=tuple(reply["signatures_removed"]))
    notes, unseen = ([(one["text"], one["pages"]) for one in reply[part]] for part in ("notes_removed", "unseen"))
    return Flattened(True, [], summary, sorted(notes), sorted(unseen), reply["note"])


def wrong_reply(reply: Flattened, right: Summary | None) -> list[str]:
    """How the reply differs from what the case says."""
    if right is None:
        return []
    return ([] if reply.summary == right else [f"the reply says {reply.summary}, not {right}"]) + wrong_words(
        reply.says, right)
