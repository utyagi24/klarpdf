"""The bridge's text about its tools, read from Markdown files in `text/` (M179).

Each tool has one file, `text/tools/<tool>.md`, named after the tool. The file is split into parts by
its top-level headings, which must come in this order:

* `# Description` is what an agent gets as the tool's description. Every file has one. It must stay
  within the 1,900 characters that `tests/test_mcp_docs.py` allows (M105).
* `# Reference` is the rest of the tool's page, `klarpdf://docs/{tool}`. Only a tool that needs one
  has it.

M179.3 adds a `# Summary` part and M179.4 a `# Parameters` part (`docs/milestones/M179.md`).

**The server reads every file once, when it starts, and refuses to start if one is wrong.** A file
with no `# Description`, an unknown heading, a heading out of order, a code block that is never
closed, a tool with no file and a file with no tool are each an error that names the file. Reading
at start-up, rather than when a page is asked for, means a broken file stops the server on the
developer's machine instead of in the middle of an agent's task. It costs well under a millisecond.

A line inside a fenced code block is never a heading, so a reference can show Markdown.

The files are package data: `pyproject.toml` lists them, or the PyPI packages leave them out.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

PARTS = ("Description", "Reference")
"""The top-level headings a tool's file may have, in the order they must come."""

_HEADING = re.compile(r" {0,3}#(?:[ \t]+|$)(.*)")
"""A top-level Markdown heading: one `#`, then a space or the end of the line."""

_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
"""The line that opens or closes a fenced code block."""


class ToolTextError(Exception):
    """A tool's text file is missing, extra or wrong. The message names the file."""


@dataclass(frozen=True)
class ToolText:
    """One tool's text, read from its file."""

    description: str
    """The tool's description, as an agent gets it."""

    reference: str | None
    """The rest of the tool's page, or `None` if the file has no `# Reference`."""


def tools_folder() -> Traversable:
    """The folder that holds one file per tool, inside the installed package."""
    return files("klarpdf.mcp_bridge") / "text" / "tools"


def _parts(text: str, where: str) -> dict[str, str]:
    """Split ``text`` at its top-level headings. ``where`` names the file in an error."""
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    fence: str | None = None
    fence_line = 0
    for number, line in enumerate(text.splitlines(), start=1):
        marker = _FENCE.match(line)
        if fence is not None:
            # A fence closes on a line of the same character, at least as long, and nothing else.
            if marker and marker.group(1).startswith(fence[0]) and len(marker.group(1)) >= len(fence):
                if not line[marker.end():].strip():
                    fence = None
        elif marker:
            fence, fence_line = marker.group(1), number
        elif heading := _HEADING.fullmatch(line):
            name = heading.group(1).strip()
            if name not in PARTS:
                known = ", ".join(f"# {part}" for part in PARTS)
                raise ToolTextError(
                    f"{where}, line {number}: the heading `# {name}` is not one of: {known}"
                )
            if parts and PARTS.index(name) <= PARTS.index(next(reversed(parts))):
                order = ", then ".join(f"# {part}" for part in PARTS)
                raise ToolTextError(
                    f"{where}, line {number}: `# {name}` is out of order. The headings come in "
                    f"this order, each once: {order}"
                )
            current = parts[name] = []
            continue
        if current is None:
            if line.strip():
                raise ToolTextError(
                    f"{where}, line {number}: there is text before the first heading. Put it "
                    f"under `# Description`."
                )
            continue
        current.append(line)
    if fence is not None:
        raise ToolTextError(f"{where}, line {fence_line}: this code block is never closed")
    # A part is its lines without the blank lines around them.
    return {name: "\n".join(lines).strip("\n") for name, lines in parts.items()}


def parse(text: str, where: str) -> ToolText:
    """Read one tool's file. ``where`` names the file in an error."""
    parts = _parts(text, where)
    description = parts.get("Description", "")
    if not description.strip():
        raise ToolTextError(f"{where}: there is no `# Description`, or it is empty")
    reference = parts.get("Reference")
    if reference is not None and not reference.strip():
        raise ToolTextError(f"{where}: `# Reference` is empty. Remove the heading, or write the part")
    return ToolText(description=description, reference=reference)


def load(folder: Traversable) -> dict[str, ToolText]:
    """Every tool's text in ``folder``, by tool name, in name order."""
    if not folder.is_dir():
        raise ToolTextError(
            f"{folder} is missing, so no tool has a description. This copy of the bridge was built "
            f"without its text files: `pyproject.toml` must list them as package data."
        )
    found = sorted(
        (entry for entry in folder.iterdir() if entry.is_file() and entry.name.endswith(".md")),
        key=lambda entry: entry.name,
    )
    return {
        entry.name.removesuffix(".md"): parse(entry.read_text(encoding="utf-8"), str(entry))
        for entry in found
    }


@functools.cache
def tool_texts() -> dict[str, ToolText]:
    """Every tool's text, read once from the installed package."""
    return load(tools_folder())


def check_every_file_has_a_tool(texts: dict[str, ToolText], tools: set[str]) -> None:
    """Refuse a file whose tool the server does not register: its text would reach nobody."""
    extra = sorted(set(texts) - tools)
    if extra:
        folder = tools_folder()
        named = ", ".join(str(folder / f"{name}.md") for name in extra)
        raise ToolTextError(f"these files are for tools the server does not have: {named}")


def text_for(texts: dict[str, ToolText], tool: str) -> ToolText:
    """``tool``'s text, or an error naming the file it needs."""
    if tool not in texts:
        raise ToolTextError(f"the tool `{tool}` has no file. Write {tools_folder() / f'{tool}.md'}")
    return texts[tool]
