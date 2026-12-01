"""M179.1 — the bridge reads each tool's text from `klarpdf/mcp_bridge/text/tools/<tool>.md`.

The server reads the files when it starts and refuses to start when one is wrong, so a mistake in a
file shows on the developer's machine and in CI, not in an agent's session. These tests check each
refusal, and that the refusal names the file. What the server sends from the files is checked in
`tests/test_mcp_docs.py`, against the live server.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from klarpdf.mcp_bridge import server as server_module
from klarpdf.mcp_bridge import text_files
from klarpdf.mcp_bridge.config import Config
from klarpdf.mcp_bridge.text_files import ToolText, ToolTextError, load, parse, tool_texts

FOLDER = Path(text_files.__file__).parent / "text" / "tools"


def tool_names(read_only: bool = False) -> set[str]:
    built = server_module.create_server(Config(read_only=read_only))
    return {tool.name for tool in asyncio.run(built.list_tools())}


def test_every_tool_has_a_file_and_every_file_a_tool():
    assert set(tool_texts()) == tool_names()
    assert {path.stem for path in FOLDER.glob("*.md")} == tool_names()


def test_the_registered_description_is_the_files_description():
    for tool in asyncio.run(server_module.server.list_tools()):
        assert tool.description == tool_texts()[tool.name].description


def test_a_file_is_split_at_its_top_level_headings():
    text = parse(
        "\n# Description\n\nWhat it does.\n\nMore.\n\n\n# Reference\n\n## A field\n\nIt means this.\n\n",
        "x.md",
    )
    assert text == ToolText(description="What it does.\n\nMore.", reference="## A field\n\nIt means this.")


def test_a_file_without_a_reference_has_none():
    assert parse("# Description\n\nWhat it does.\n", "x.md").reference is None


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_a_heading_inside_a_code_block_is_text(fence):
    text = parse(
        f"# Description\n\nIt writes this:\n\n{fence}markdown\n# Reference\n{fence}\n\n# Reference\n\nMore.\n",
        "x.md",
    )
    assert f"{fence}markdown\n# Reference\n{fence}" in text.description
    assert text.reference == "More."


def test_a_shorter_fence_does_not_close_a_longer_one():
    text = parse("# Description\n\n````\n```\n# Reference\n````\n", "x.md")
    assert text.reference is None
    assert "# Reference" in text.description


@pytest.mark.parametrize(
    ("content", "says"),
    [
        ("\n\n", "there is no `# Description`"),
        ("# Description\n\n\n", "there is no `# Description`, or it is empty"),
        ("# Reference\n\nMore.\n", "there is no `# Description`"),
        ("# Description\n\nIt.\n\n# Notes\n\nMore.\n", "line 5: the heading `# Notes` is not one of"),
        ("# Description\n\nIt.\n\n#\n\nMore.\n", "line 5: the heading `# ` is not one of"),
        ("# Reference\n\nMore.\n\n# Description\n\nIt.\n", "line 5: `# Description` is out of order"),
        ("# Description\n\nIt.\n\n# Description\n\nAgain.\n", "line 5: `# Description` is out of order"),
        ("Hello.\n\n# Description\n\nIt.\n", "line 1: there is text before the first heading"),
        ("# Description\n\nIt.\n\n```\n# Reference\n", "line 5: this code block is never closed"),
        ("# Description\n\nIt.\n\n# Reference\n\n", "`# Reference` is empty"),
    ],
    ids=[
        "no-description", "empty-description", "reference-only", "unknown-heading", "bare-hash",
        "out-of-order", "twice", "text-before", "unclosed-fence", "empty-reference",
    ],
)
def test_a_wrong_file_is_refused_with_its_name(content, says):
    with pytest.raises(ToolTextError) as refused:
        parse(content, "text/tools/example.md")
    assert str(refused.value).startswith("text/tools/example.md")
    assert says in str(refused.value)


def test_a_second_level_heading_is_text():
    text = parse("# Description\n\nIt.\n\n## Notes\n\nMore.\n", "x.md")
    assert text.description == "It.\n\n## Notes\n\nMore."


def test_only_markdown_files_are_read(tmp_path):
    (tmp_path / "one.md").write_text("# Description\n\nOne.\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a tool", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    assert set(load(tmp_path)) == {"one"}


def test_a_missing_folder_says_the_files_were_not_packaged(tmp_path):
    """What an installed bridge says if a build leaves the text out (`tests/test_mcp_packaging.py`)."""
    with pytest.raises(ToolTextError, match=r"tools is missing.*built without its text files"):
        load(tmp_path / "tools")


def test_windows_line_endings_read_the_same(tmp_path):
    """A Windows checkout may write the files with CRLF. The text the agent gets must not change."""
    (tmp_path / "one.md").write_bytes(b"# Description\r\n\r\nOne.\r\nTwo.\r\n")
    assert load(tmp_path)["one"].description == "One.\nTwo."


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A copy of the real files, which the server reads instead of the package's own."""
    copy = tmp_path / "tools"
    shutil.copytree(FOLDER, copy)
    monkeypatch.setattr(text_files, "tools_folder", lambda: copy)
    tool_texts.cache_clear()
    yield copy
    tool_texts.cache_clear()


def test_the_copy_starts_a_server(folder):
    """The fixture works: with nothing changed, the server starts from the copy."""
    assert tool_names() == {path.stem for path in folder.glob("*.md")}


def test_a_broken_file_stops_the_server(folder):
    (folder / "merge.md").write_text("Concatenate.\n", encoding="utf-8")
    with pytest.raises(ToolTextError, match=r"merge\.md, line 1: there is text before"):
        server_module.create_server()


def test_a_tool_without_a_file_stops_the_server(folder):
    (folder / "merge.md").unlink()
    with pytest.raises(ToolTextError, match=r"the tool `merge` has no file\. Write .*merge\.md"):
        server_module.create_server()


def test_a_file_without_a_tool_stops_the_server(folder):
    (folder / "merge_all.md").write_text("# Description\n\nNothing registers this.\n", encoding="utf-8")
    with pytest.raises(ToolTextError, match=r"tools the server does not have: .*merge_all\.md"):
        server_module.create_server()


def test_the_read_only_build_does_not_count_the_write_tools_files_as_extra(folder):
    """It leaves the write tools out, and their files stay. The default build checks the files."""
    assert "merge" not in tool_names(read_only=True)
