"""M179 — the bridge reads its text from Markdown files in `klarpdf/mcp_bridge/text/`.

Each tool's text is in `text/tools/<tool>.md` (M179.1). The text that is not about one tool is in
`text/server.md` (M179.2). Claude Desktop's text is in both: each tool's `# Summary`, and two parts
of `server.md` (M179.3). The server reads the files when it starts and refuses to start when one
is wrong, so a mistake in a file shows on the developer's machine and in CI, not in an agent's
session. These tests check each refusal, and that the refusal names the file. What the server sends
from the files is checked here and in `tests/test_mcp_docs.py`, against the live server.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from klarpdf.mcp_bridge import server as server_module
from klarpdf.mcp_bridge import text_files
from klarpdf.mcp_bridge.config import Config
from klarpdf.mcp_bridge.text_files import (
    ABOUT,
    SERVER_PARTS,
    TextFileError,
    ToolText,
    load,
    load_server,
    parse,
    parse_server,
    server_text,
    tool_texts,
)

TEXT = Path(text_files.__file__).parent / "text"
FOLDER = TEXT / "tools"


def tool_names(read_only: bool = False) -> set[str]:
    built = server_module.create_server(Config(read_only=read_only))
    return {tool.name for tool in asyncio.run(built.list_tools())}


def test_every_tool_has_a_file_and_every_file_a_tool():
    assert set(tool_texts()) == tool_names()
    assert {path.stem for path in FOLDER.glob("*.md")} == tool_names()


def test_the_registered_description_is_the_files_description():
    for tool in asyncio.run(server_module.server.list_tools()):
        assert tool.description == tool_texts()[tool.name].description


SUMMARY = "# Summary\n\nOne line.\n\n"
"""The start of a tool's file: four lines, so a heading after it is on line 5."""


def test_a_file_is_split_at_its_top_level_headings():
    text = parse(
        "\n# Summary\n\nOne line.\n\n# Description\n\nWhat it does.\n\nMore.\n\n\n"
        "# Reference\n\n## A field\n\nIt means this.\n\n",
        "x.md",
    )
    assert text == ToolText(
        summary="One line.", description="What it does.\n\nMore.", reference="## A field\n\nIt means this."
    )


def test_a_file_without_a_reference_has_none():
    assert parse(SUMMARY + "# Description\n\nWhat it does.\n", "x.md").reference is None


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_a_heading_inside_a_code_block_is_text(fence):
    text = parse(
        SUMMARY
        + f"# Description\n\nIt writes this:\n\n{fence}markdown\n# Reference\n{fence}\n\n# Reference\n\nMore.\n",
        "x.md",
    )
    assert f"{fence}markdown\n# Reference\n{fence}" in text.description
    assert text.reference == "More."


def test_a_shorter_fence_does_not_close_a_longer_one():
    text = parse(SUMMARY + "# Description\n\n````\n```\n# Reference\n````\n", "x.md")
    assert text.reference is None
    assert "# Reference" in text.description


@pytest.mark.parametrize(
    ("content", "says"),
    [
        ("\n\n", "there is no `# Summary`"),
        ("# Description\n\nIt.\n", "there is no `# Summary`, or it is empty"),
        ("# Summary\n\n\n# Description\n\nIt.\n", "there is no `# Summary`, or it is empty"),
        ("# Summary\n\nOne.\nTwo.\n\n# Description\n\nIt.\n", "`# Summary` is more than one line"),
        (SUMMARY + "# Reference\n\nMore.\n", "there is no `# Description`"),
        (SUMMARY + "# Description\n\n\n", "there is no `# Description`, or it is empty"),
        (SUMMARY + "# Description\n\nIt.\n\n# Notes\n\nMore.\n", "line 9: the heading `# Notes` is not one of"),
        (SUMMARY + "# Description\n\nIt.\n\n#\n\nMore.\n", "line 9: the heading `# ` is not one of"),
        (SUMMARY + "# Reference\n\nMore.\n\n# Description\n\nIt.\n", "line 9: `# Description` is out of order"),
        ("# Description\n\nIt.\n\n# Summary\n\nOne.\n", "line 5: `# Summary` is out of order"),
        (SUMMARY + "# Description\n\nIt.\n\n# Description\n\nAgain.\n", "line 9: `# Description` is out of order"),
        ("Hello.\n\n" + SUMMARY + "# Description\n\nIt.\n",
         "line 1: there is text before the first heading. Put it under `# Description`"),
        (SUMMARY + "# Description\n\nIt.\n\n```\n# Reference\n", "line 9: this code block is never closed"),
        (SUMMARY + "# Description\n\nIt.\n\n# Reference\n\n", "`# Reference` is empty"),
    ],
    ids=[
        "empty-file", "no-summary", "empty-summary", "two-line-summary", "no-description",
        "empty-description", "unknown-heading", "bare-hash", "out-of-order", "summary-last", "twice",
        "text-before", "unclosed-fence", "empty-reference",
    ],
)
def test_a_wrong_file_is_refused_with_its_name(content, says):
    with pytest.raises(TextFileError) as refused:
        parse(content, "text/tools/example.md")
    assert str(refused.value).startswith("text/tools/example.md")
    assert says in str(refused.value)


def test_a_second_level_heading_is_text():
    text = parse(SUMMARY + "# Description\n\nIt.\n\n## Notes\n\nMore.\n", "x.md")
    assert text.description == "It.\n\n## Notes\n\nMore."


def test_only_markdown_files_are_read(tmp_path):
    (tmp_path / "one.md").write_text(SUMMARY + "# Description\n\nOne.\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a tool", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    assert set(load(tmp_path)) == {"one"}


def test_a_missing_folder_says_the_files_were_not_packaged(tmp_path):
    """What an installed bridge says if a build leaves the text out (`tests/test_mcp_packaging.py`)."""
    with pytest.raises(TextFileError, match=r"tools is missing.*built without its text files"):
        load(tmp_path / "tools")


def test_windows_line_endings_read_the_same(tmp_path):
    """A Windows checkout may write the files with CRLF. The text the agent gets must not change."""
    (tmp_path / "one.md").write_bytes(b"# Summary\r\n\r\nOne line.\r\n\r\n# Description\r\n\r\nOne.\r\nTwo.\r\n")
    assert load(tmp_path)["one"] == ToolText(summary="One line.", description="One.\nTwo.", reference=None)


@pytest.fixture
def text_copy(tmp_path, monkeypatch):
    """A copy of the real `text/` folder, which the server reads instead of the package's own."""
    copy = tmp_path / "text"
    shutil.copytree(TEXT, copy)
    monkeypatch.setattr(text_files, "text_folder", lambda: copy)
    tool_texts.cache_clear()
    server_text.cache_clear()
    yield copy
    tool_texts.cache_clear()
    server_text.cache_clear()


@pytest.fixture
def folder(text_copy):
    """The copy's folder of tool files."""
    return text_copy / "tools"


def test_the_copy_starts_a_server(folder):
    """The fixture works: with nothing changed, the server starts from the copy."""
    assert tool_names() == {path.stem for path in folder.glob("*.md")}


def test_a_broken_file_stops_the_server(folder):
    (folder / "merge.md").write_text("Concatenate.\n", encoding="utf-8")
    with pytest.raises(TextFileError, match=r"merge\.md, line 1: there is text before"):
        server_module.create_server()


def test_a_tool_without_a_file_stops_the_server(folder):
    (folder / "merge.md").unlink()
    with pytest.raises(TextFileError, match=r"the tool `merge` has no file\. Write .*merge\.md"):
        server_module.create_server()


def test_a_file_without_a_tool_stops_the_server(folder):
    (folder / "merge_all.md").write_text(SUMMARY + "# Description\n\nNothing registers this.\n", encoding="utf-8")
    with pytest.raises(TextFileError, match=r"tools the server does not have: .*merge_all\.md"):
        server_module.create_server()


def test_the_read_only_build_does_not_count_the_write_tools_files_as_extra(folder):
    """It leaves the write tools out, and their files stay. The default build checks the files."""
    assert "merge" not in tool_names(read_only=True)


# ---- text/server.md (M179.2) ----------------------------------------------------------

SERVER_FILE = (
    "# Instructions: start\n\nStart.\n\n# Instructions: writing\n\nWriting.\n\n"
    "# Instructions: end\n\nEnd.\n\n# Instructions: read-only\n\nRead-only.\n\n"
    "# Tool page: title\n\n{tool}, the page\n\n# Tool page: note\n\nYou are on {tool}.\n\n"
    "# Tool page: summary\n\nAll of {tool}.\n\n"
    "# Page template: title\n\nAny page\n\n# Page template: summary\n\nAny tool's page.\n\n"
    "# Environment page: title\n\nVersions\n\n# Environment page: summary\n\nThe versions.\n\n"
    "# Claude Desktop: description\n\nA bridge.\n\n"
    "# Claude Desktop: long description\n\nA bridge to PDFs.\n"
)


def test_the_server_file_is_read_into_its_parts():
    text = parse_server(SERVER_FILE, "server.md")
    assert text.instructions_start == "Start."
    assert text.tool_page_title == "{tool}, the page"
    assert text.environment_summary == "The versions."


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (SERVER_FILE.replace("# Tool page: note\n\nYou are on {tool}.\n\n", ""),
         "these parts are missing: `# Tool page: note`"),
        (SERVER_FILE.replace("Writing.", ""), "`# Instructions: writing` is empty"),
        (SERVER_FILE.replace("End.", "End of {tool}."),
         "`# Instructions: end` has `{tool}`, but only the tool page's parts"),
        (SERVER_FILE.replace("Any page", "Any page for {tool}"),
         "`# Page template: title` has `{tool}`"),
        (SERVER_FILE + "\n# Notes\n\nMore.\n", "the heading `# Notes` is not one of"),
        ("# Instructions: end\n\nEnd.\n\n# Instructions: start\n\nStart.\n",
         "line 5: `# Instructions: start` is out of order"),
        ("Hello.\n\n" + SERVER_FILE, "line 1: there is text before the first heading. Put it under "
         "`# About this file`"),
        (SERVER_FILE + "\n# About this file\n\nFor readers.\n",
         "`# About this file` is out of order"),
    ],
    ids=["missing", "empty", "tool-in-instructions", "tool-in-template", "unknown-heading",
         "out-of-order", "text-before", "about-last"],
)
def test_a_wrong_server_file_is_refused_with_its_name(content, says):
    with pytest.raises(TextFileError) as refused:
        parse_server(content, "text/server.md")
    assert str(refused.value).startswith("text/server.md")
    assert says in str(refused.value)


def test_the_about_section_is_never_sent():
    """It may use `{tool}`, because it explains it. The file reads the same with it or without it."""
    with_about = f"# {ABOUT}\n\nFor readers. `{{tool}}` is the tool's name.\n\n{SERVER_FILE}"
    assert parse_server(with_about, "server.md") == parse_server(SERVER_FILE, "server.md")


def test_the_about_section_names_every_other_section():
    """A person reading `server.md` learns what each section is from its first section."""
    content = (TEXT / "server.md").read_text(encoding="utf-8")
    assert content.startswith(f"# {ABOUT}\n")
    about = content.split("\n# ", 1)[0]
    unnamed = [name for name in SERVER_PARTS if f"`# {name}`" not in about]
    assert not unnamed, f"`# {ABOUT}` in server.md does not explain: {unnamed}"


def test_a_tool_page_starts_with_the_files_title_and_note():
    """The page of a tool with a `# Reference`. A page without one is headed by the tool's name."""
    text = server_text()
    for tool, own in tool_texts().items():
        body = asyncio.run(server_module.server.read_resource(f"klarpdf://docs/{tool}"))[0].content
        if own.reference is None:
            assert body == f"# {tool}\n\n{own.description}"
            continue
        title = text.tool_page_title.replace("{tool}", tool)
        note = text.tool_page_note.replace("{tool}", tool)
        assert body.startswith(f"# {title}\n\n{note}\n\n{own.description}\n\n"), tool


def test_a_missing_server_file_says_the_files_were_not_packaged(tmp_path):
    with pytest.raises(TextFileError, match=r"server\.md is missing.*built without its text files"):
        load_server(tmp_path / "server.md")


@pytest.mark.parametrize("read_only", [False, True], ids=["default", "read-only"])
def test_the_instructions_are_the_parts_this_build_sends(read_only):
    """The normal build sends start, writing and end. The read-only build sends start, end and
    read-only. Each part is in the build that sends it, and not in the other."""
    text = server_text()
    sent = server_module.create_server(Config(read_only=read_only)).instructions or ""
    assert text.instructions_start in sent
    assert text.instructions_end in sent
    assert (text.instructions_writing in sent) is not read_only
    assert (text.instructions_read_only in sent) is read_only
    assert sent.startswith(text.instructions_start)


def test_the_list_of_resources_takes_its_titles_and_summaries_from_the_file():
    text = server_text()
    built = server_module.server
    (template,) = asyncio.run(built.list_resource_templates())
    assert (template.title, template.description) == (text.template_title, text.template_summary)
    for resource in asyncio.run(built.list_resources()):
        uri = str(resource.uri)
        if uri == server_module.ENV_URI:
            expected = (text.environment_title, text.environment_summary)
        else:
            tool = uri.rsplit("/", 1)[-1]
            expected = (
                text.tool_page_title.replace("{tool}", tool),
                text.tool_page_summary.replace("{tool}", tool),
            )
        assert (resource.title, resource.description) == expected, uri


def test_a_broken_server_file_stops_the_server(text_copy):
    path = text_copy / "server.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("\n# Tool page: note\n", "\n# Note\n"),
        encoding="utf-8",
    )
    with pytest.raises(TextFileError, match=r"server\.md, line \d+: the heading `# Note`"):
        server_module.create_server()


def test_a_broken_server_file_stops_the_read_only_build_too(text_copy):
    """The read-only build does not send `# Instructions: writing`, but it reads the whole file."""
    path = text_copy / "server.md"
    text = path.read_text(encoding="utf-8")
    start = text.index("\n# Instructions: writing\n")
    path.write_text(text[:start] + text[text.index("\n# Instructions: end\n"):], encoding="utf-8")
    with pytest.raises(TextFileError, match=r"missing: `# Instructions: writing`"):
        server_module.create_server(Config(read_only=True))
