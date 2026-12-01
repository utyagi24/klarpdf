"""The bridge's text for agents and for Claude Desktop, read from Markdown files in `text/` (M179).

There are two kinds of file. Each is split into parts by its top-level headings, which must come in
a fixed order.

**`text/tools/<tool>.md`**, one per tool, named after the tool:

* `# Summary` is one line that Claude Desktop shows in its list of tools. Every file has one. The
  server never sends it: `packaging/mcp/mcpb/build_mcpb.py` copies it into the bundle's
  `manifest.json`, because Claude Desktop reads that before the server starts.
* `# Description` is what an agent gets as the tool's description. Every file has one. It must stay
  within the 1,900 characters that `tests/test_mcp_docs.py` allows (M105).
* `# Parameters` lists the tool's parameters, one line each: its name, its type, whether it is
  required or its default, and what it means. The tool's page shows it after the description, under
  the heading `server.md` gives. It is not part of the description, so the agent does not get it
  when it connects: the input schema already gives each parameter's name, type and default.
  `tests/test_mcp_text_files.py` checks the list against the schema.
* `# Reply` describes what the tool sends back, one line for each field: its name, its type, whether
  it is always sent, and what it means. A field that holds entries lists the entries' fields under
  it, indented. The tool's page shows it after the parameters. `tests/test_mcp_replies.py` checks it
  against the tool's reply type in `replies.py`, and checks real replies against the same types.
* `# Reference` is the rest of the tool's page, `klarpdf://docs/{tool}`. Only a tool that needs one
  has it.

**`text/server.md`**, the text that is not about one tool. It may start with `# About this file`,
which tells a person reading the file what each part is. The server never sends it. Then come all
the parts in `SERVER_PARTS`:

* The four parts of the instructions an agent gets when it connects. The normal build sends
  *start*, *writing* and *end*. The read-only build sends *start*, *end* and *read-only*.
* The title, note and summary of the page of a tool that has a `# Reference`. `{tool}` stands for
  the tool's name, and only these three parts may use it. The title is also the page's heading.
* The headings over the parameters and over the reply, on every tool's page.
* The title and summary of the page template and of the environment page, as the list of resources
  shows them.
* Claude Desktop's short and long description of the bridge. The server never sends them. The
  bundle build copies them into `manifest.json`, like the tools' summaries.

**The server reads every file once, when it starts, and refuses to start if one is wrong.** A
missing part, an unknown heading, a heading out of order, a code block that is never closed, a tool
with no file and a file with no tool are each an error that names the file. Reading at start-up,
rather than when a page is asked for, means a broken file stops the server on the developer's
machine instead of in the middle of an agent's task. It costs well under a millisecond.

A line inside a fenced code block is never a heading, so a reference can show Markdown.

The files are package data: `pyproject.toml` lists them, or the PyPI packages leave them out.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

TOOL_PARTS = ("Summary", "Description", "Parameters", "Reply", "Reference")
"""The top-level headings a tool's file may have, in the order they must come."""

SERVER_PARTS = {
    "Instructions: start": "instructions_start",
    "Instructions: writing": "instructions_writing",
    "Instructions: end": "instructions_end",
    "Instructions: read-only": "instructions_read_only",
    "Tool page: title": "tool_page_title",
    "Tool page: note": "tool_page_note",
    "Tool page: summary": "tool_page_summary",
    "Tool page: parameters heading": "tool_page_parameters_heading",
    "Tool page: reply heading": "tool_page_reply_heading",
    "Page template: title": "template_title",
    "Page template: summary": "template_summary",
    "Environment page: title": "environment_title",
    "Environment page: summary": "environment_summary",
    "Claude Desktop: description": "desktop_description",
    "Claude Desktop: long description": "desktop_long_description",
}
"""The top-level headings `server.md` has, in the order they must come, and the field of
:class:`ServerText` each one fills."""

ABOUT = "About this file"
"""The first heading of `server.md`. Its part is for people reading the file, and is never sent.
`tests/test_mcp_text_files.py` checks that it names every other part."""

_SERVER_HEADINGS = (ABOUT, *SERVER_PARTS)
"""Every heading `server.md` may have, in order."""

TOOL_NAME = "{tool}"
"""What a tool page's text writes where the server puts the tool's name."""

_NAMES_A_TOOL = ("Tool page: title", "Tool page: note", "Tool page: summary")
"""The parts of `server.md` where `{tool}` is filled in. Anywhere else it would reach the agent as
it is written."""

_HEADING = re.compile(r" {0,3}#(?:[ \t]+|$)(.*)")
"""A top-level Markdown heading: one `#`, then a space or the end of the line."""

_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
"""The line that opens or closes a fenced code block."""


class TextFileError(Exception):
    """A text file is missing, extra or wrong. The message names the file."""


@dataclass(frozen=True)
class ToolText:
    """One tool's text, read from its file."""

    summary: str
    """One line for Claude Desktop's list of tools. The server never sends it."""

    description: str
    """The tool's description, as an agent gets it."""

    parameters: str | None
    """The list of the tool's parameters, or `None` if the file has no `# Parameters`."""

    reply: str | None
    """What the tool sends back, or `None` if the file has no `# Reply`."""

    reference: str | None
    """The rest of the tool's page, or `None` if the file has no `# Reference`."""


@dataclass(frozen=True)
class ServerText:
    """The text in `server.md`. Each field is the part `SERVER_PARTS` names."""

    instructions_start: str
    instructions_writing: str
    instructions_end: str
    instructions_read_only: str
    tool_page_title: str
    tool_page_note: str
    tool_page_summary: str
    tool_page_parameters_heading: str
    tool_page_reply_heading: str
    template_title: str
    template_summary: str
    environment_title: str
    environment_summary: str
    desktop_description: str
    desktop_long_description: str


def text_folder() -> Traversable:
    """The folder that holds the text files, inside the installed package."""
    return files("klarpdf.mcp_bridge") / "text"


def tools_folder() -> Traversable:
    """The folder that holds one file per tool."""
    return text_folder() / "tools"


def server_file() -> Traversable:
    """The file that holds the text that is not about one tool."""
    return text_folder() / "server.md"


def with_tool(text: str, tool: str) -> str:
    """``text`` with the tool's name where it says `{tool}`."""
    return text.replace(TOOL_NAME, tool)


def _parts(text: str, where: str, names: tuple[str, ...], home: str) -> dict[str, str]:
    """Split ``text`` at its top-level headings, which must be ``names``, in that order.

    ``where`` names the file in an error. ``home`` is the part an error suggests for text that comes
    before the first heading.
    """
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
            if name not in names:
                known = ", ".join(f"# {part}" for part in names)
                raise TextFileError(
                    f"{where}, line {number}: the heading `# {name}` is not one of: {known}"
                )
            if parts and names.index(name) <= names.index(next(reversed(parts))):
                order = ", then ".join(f"# {part}" for part in names)
                raise TextFileError(
                    f"{where}, line {number}: `# {name}` is out of order. The headings come in "
                    f"this order, each once: {order}"
                )
            current = parts[name] = []
            continue
        if current is None:
            if line.strip():
                raise TextFileError(
                    f"{where}, line {number}: there is text before the first heading. Put it "
                    f"under `# {home}`."
                )
            continue
        current.append(line)
    if fence is not None:
        raise TextFileError(f"{where}, line {fence_line}: this code block is never closed")
    # A part is its lines without the blank lines around them.
    return {name: "\n".join(lines).strip("\n") for name, lines in parts.items()}


def parse(text: str, where: str) -> ToolText:
    """Read one tool's file. ``where`` names the file in an error."""
    parts = _parts(text, where, TOOL_PARTS, home="Description")
    summary = parts.get("Summary", "")
    if not summary.strip():
        raise TextFileError(f"{where}: there is no `# Summary`, or it is empty")
    if "\n" in summary:
        raise TextFileError(
            f"{where}: `# Summary` is more than one line. Claude Desktop shows it as one line in "
            f"its list of tools."
        )
    description = parts.get("Description", "")
    if not description.strip():
        raise TextFileError(f"{where}: there is no `# Description`, or it is empty")
    for optional in ("Parameters", "Reply", "Reference"):
        if optional in parts and not parts[optional].strip():
            raise TextFileError(
                f"{where}: `# {optional}` is empty. Remove the heading, or write the part"
            )
    return ToolText(
        summary=summary,
        description=description,
        parameters=parts.get("Parameters"),
        reply=parts.get("Reply"),
        reference=parts.get("Reference"),
    )


def parse_server(text: str, where: str) -> ServerText:
    """Read `server.md`. ``where`` names the file in an error."""
    parts = _parts(text, where, _SERVER_HEADINGS, home=ABOUT)
    missing = [name for name in SERVER_PARTS if name not in parts]
    if missing:
        named = ", ".join(f"`# {name}`" for name in missing)
        raise TextFileError(f"{where}: these parts are missing: {named}")
    for name, part in parts.items():
        if not part.strip():
            raise TextFileError(f"{where}: `# {name}` is empty")
        if TOOL_NAME in part and name not in (*_NAMES_A_TOOL, ABOUT):
            raise TextFileError(
                f"{where}: `# {name}` has `{TOOL_NAME}`, but only the tool page's parts have the "
                f"tool's name filled in. Anywhere else the agent would read `{TOOL_NAME}`."
            )
    return ServerText(**{field: parts[name] for name, field in SERVER_PARTS.items()})


def _not_packaged(missing: Traversable) -> TextFileError:
    """The error for a text file or folder that is not there."""
    return TextFileError(
        f"{missing} is missing, so the server has no text to send. This copy of the bridge was "
        f"built without its text files: `pyproject.toml` must list them as package data."
    )


def load(folder: Traversable) -> dict[str, ToolText]:
    """Every tool's text in ``folder``, by tool name, in name order."""
    if not folder.is_dir():
        raise _not_packaged(folder)
    found = sorted(
        (entry for entry in folder.iterdir() if entry.is_file() and entry.name.endswith(".md")),
        key=lambda entry: entry.name,
    )
    return {
        entry.name.removesuffix(".md"): parse(entry.read_text(encoding="utf-8"), str(entry))
        for entry in found
    }


def load_server(file: Traversable) -> ServerText:
    """The text in ``file``, which is `server.md` or a copy of it."""
    if not file.is_file():
        raise _not_packaged(file)
    return parse_server(file.read_text(encoding="utf-8"), str(file))


@functools.cache
def tool_texts() -> dict[str, ToolText]:
    """Every tool's text, read once from the installed package."""
    return load(tools_folder())


@functools.cache
def server_text() -> ServerText:
    """The text that is not about one tool, read once from the installed package."""
    return load_server(server_file())


def check_every_file_has_a_tool(texts: dict[str, ToolText], tools: set[str]) -> None:
    """Refuse a file whose tool the server does not register: its text would reach nobody."""
    extra = sorted(set(texts) - tools)
    if extra:
        folder = tools_folder()
        named = ", ".join(str(folder / f"{name}.md") for name in extra)
        raise TextFileError(f"these files are for tools the server does not have: {named}")


def text_for(texts: dict[str, ToolText], tool: str) -> ToolText:
    """``tool``'s text, or an error naming the file it needs."""
    if tool not in texts:
        raise TextFileError(f"the tool `{tool}` has no file. Write {tools_folder() / f'{tool}.md'}")
    return texts[tool]
