"""What an agent does to redact a file, for the bridge's functional tests (M217).

A test marks words and areas, applies the marks, and reads what the replies say. ``cases/REDACT.md`` says what each
tool does ("What the bridge shows"). The names of the tools' settings, and of the parts of their replies, are in this
file only.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from functional_tests.bridge.conftest import Agent, Refused
from functional_tests.conftest import fingerprint
from functional_tests.find_expected import MATCH_CASE, WHOLE_WORDS
from functional_tests.letters import Shape, box
from functional_tests.redact_expected import Region, Warned

_OPTIONS = {MATCH_CASE: "match_case", WHOLE_WORDS: "whole_words"}


@dataclass(frozen=True)
class Listed:
    """One mark that a reply lists."""

    id: str
    #: Its page, counting from 1.
    page: int
    #: The words it is on. For a match, with a few around them.
    text: str
    #: The labels of the match, such as "Text box, Covered text".
    label: str | None
    #: The longer word that the match is only a part of.
    inside: str | None
    #: Its shape on each line, in points on the unturned page.
    shapes: list[Shape]


@dataclass(frozen=True)
class OfText:
    """What the reply of ``mark_text`` has for one of the texts."""

    #: How many matches got a mark. A long reply does not list them all.
    count: int
    marks: list[Listed]
    #: How many matches were under a mark already.
    already: int
    reports: list[dict[str, Any]]
    #: What the options leave out: how many places, the words they are in, and their pages.
    left_out: tuple[int, tuple[str, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Marked:
    """The reply of a marking tool."""

    #: What it has for each text. ``mark_regions`` has none.
    texts: dict[str, OfText]
    #: All the marks it lists.
    marks: list[Listed]
    #: How many marks the marked copy holds, and how many of them were there before.
    in_copy: int
    before: int
    #: What KlarPDF says before anything is removed, about the whole marked copy.
    warnings: list[Warned]
    #: The texts that the file does not hold.
    not_found: list[str]
    #: The pages that were looked at for matches.
    pages: list[int]
    #: What it says in a sentence.
    says: str

    def shapes(self) -> dict[int, list[Shape]]:
        """The shapes of the marks, by page."""
        return shapes_of(self.marks)


@dataclass(frozen=True)
class Applied:
    """The reply of ``apply_redactions``."""

    count: int
    #: The words of each mark that was rejected, by its ID.
    rejected: dict[str, str]
    #: How many drawn shapes were left whole.
    left_whole: int
    #: What was made a part of the page, and what was removed: the kind, the text and the pages of each.
    flattened: list[dict[str, Any]]
    removed: list[dict[str, Any]]
    #: The programs that checked the new file.
    checked_with: list[str]


def shapes_of(marks: Iterable[Listed]) -> dict[int, list[Shape]]:
    found: dict[int, list[Shape]] = {}
    for mark in marks:
        found.setdefault(mark.page, []).extend(mark.shapes)
    return found


# ---- calling the tools ------------------------------------------------------------------------------


def call(agent: Agent, tool: str, **settings: Any) -> dict[str, Any]:
    """Call a tool, and leave out the settings that are None. A bridge without the tool fails the check, so its case
    can be marked "not built yet"."""
    assert tool in agent.tools(), f"the bridge has no tool {tool}"
    return agent.call(tool, **{name: str(value) if isinstance(value, Path) else value
                               for name, value in settings.items() if value is not None})


def mark_text(agent: Agent, path: Path, *texts: str, out: Path | None = None, ticked: Sequence[str] = (),
              **settings: Any) -> Marked:
    """Mark every match of the texts."""
    options = {_OPTIONS[name]: True for name in ticked}
    return _marked(call(agent, "mark_text", path=path, texts=[*texts], out=out, **options, **settings))


def mark_regions(agent: Agent, path: Path, *regions: Region | dict[str, Any], out: Path | None = None,
                 **settings: Any) -> Marked:
    """Mark areas. Each is a page and a box, or what another tool gave, just as it is."""
    given = [region if isinstance(region, dict) else {"page": region[0], "box": [*region[1]]} for region in regions]
    return _marked(call(agent, "mark_regions", path=path, regions=given, out=out, **settings))


def apply(agent: Agent, path: Path, out: Path | None = None, reject: Sequence[str] = (), **settings: Any) -> Applied:
    """Apply the marks. With no ``out``, the marked copy becomes the redacted file."""
    reply = call(agent, "apply_redactions", path=path, out=out, reject=[*reject] or None, **settings)
    assert Path(reply["out"]) == (out or path), f"the reply says that it wrote {reply['out']}"
    return Applied(reply["applied"], {mark["id"]: mark["text"] for mark in reply["rejected"]}, len(reply["left_whole"]),
                   reply["flattened"], reply["removed"], reply["checked_with"])


def pictures(agent: Agent, path: Path) -> list[dict[str, Any]]:
    """The pictures that ``get_pictures`` gives."""
    reply = call(agent, "get_pictures", path=path)
    assert reply["count"] == len(reply["pictures"])
    found: list[dict[str, Any]] = reply["pictures"]
    return found


def redaction_marks(agent: Agent, path: Path, pages: list[int] | None = None) -> list[dict[str, Any]]:
    """The redaction marks in a file that are not applied, as ``get_annotations`` gives them."""
    reply = call(agent, "get_annotations", path=path, pages=pages)
    assert not reply["more_available"]
    return [mark for mark in reply["annotations"] if mark["type"] == "redact"]


# ---- reading the replies ----------------------------------------------------------------------------


def _marked(reply: dict[str, Any]) -> Marked:
    texts = {one["text"]: OfText(one["count"], [_listed(mark) for mark in one["marks"]], one["already_marked"],
                                 one["reports"], _left_out(one.get("left_out")))
             for one in reply.get("texts", [])}
    marks = [mark for one in texts.values() for mark in one.marks] or [_listed(mark) for mark in reply.get("marks", [])]
    return Marked(texts, marks, reply["marks_in_copy"], reply["marks_before"], warned(reply["when_applied"]),
                  reply.get("not_found", []), reply.get("pages_searched", []), reply["note"])


def warned(kinds: list[dict[str, Any]]) -> list[Warned]:
    """What KlarPDF says before anything is removed, as a reply lists it."""
    return [Warned(kind["kind"], (one["about"],), tuple(one["pages"]), one["marks"])
            for kind in kinds for one in kind["found"]]


def _listed(mark: dict[str, Any]) -> Listed:
    shapes = mark.get("outlines") or [box(*edges) for edges in mark["boxes"]]
    label = ", ".join(mark.get("labels", [])) or None
    return Listed(mark["id"], mark["page"], mark["text"], label, mark.get("inside"), shapes)


def _left_out(said: dict[str, Any] | None) -> tuple[int, tuple[str, ...], tuple[int, ...]]:
    return (said["count"], tuple(said["words"]), tuple(said["pages"])) if said else (0, (), ())


# ---- calls that are refused -------------------------------------------------------------------------


def files_in(folder: Path) -> dict[str, str]:
    """The files in a folder, each with its checksum."""
    return {path.name: fingerprint(path) for path in folder.iterdir() if path.is_file()}


def refused(folder: Path, says: str, tool: Callable[..., object], *given: Any, **settings: Any) -> None:
    """Make a call that has to be refused, with a message that says ``says``. No file in the folder may be new, and none
    may change."""
    before = files_in(folder)
    try:
        tool(*given, **settings)
    except Refused as refusal:
        message = str(refusal)
    else:
        raise AssertionError(f"this call was not refused: {given[1:]} {settings}")
    assert re.search(says, message, re.IGNORECASE | re.DOTALL), f"the message says {message!r}, and not {says!r}"
    assert files_in(folder) == before, "a refused call changed a file, or left a new one"
