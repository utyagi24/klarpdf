"""``export_images`` lists a limited number of the files it wrote, and names them all alike (M108, TC-011)."""

from __future__ import annotations

import os

import pymupdf

from klarpdf.mcp_bridge.config import Config
from klarpdf.mcp_bridge.server import create_server


def _blank(tmp_path, pages: int) -> str:
    path = str(tmp_path / "many.pdf")
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    doc.save(path)
    doc.close()
    return path


def _export(tmp_path, pages: int, **extra):
    import asyncio
    import json

    source = _blank(tmp_path, pages)
    out_dir = tmp_path / "img"
    out_dir.mkdir()
    server = create_server(Config())
    reply = asyncio.run(
        server.call_tool(
            "export_images", {"path": source, "out_dir": str(out_dir), "dpi": 20, **extra}
        )
    )
    return json.loads(reply.content[0].text), out_dir


def test_export_images_caps_the_listing_and_says_so(tmp_path):
    """The one bulk tool that returned N paths for any N, with no `truncated` (TC-011)."""
    result, out_dir = _export(tmp_path, 40)

    assert result["count"] == 40
    assert len(result["files"]) == 25
    assert result["truncated"] is True
    assert len(list(out_dir.iterdir())) == 40, "every file is still written — only the list is cut"


def test_the_cap_note_says_where_the_files_are_and_how_they_are_named(tmp_path):
    """What the reply is actually for. A caller who wants all 320 paths can list the directory;
    what they cannot reconstruct is the naming pattern or the destination."""
    result, out_dir = _export(tmp_path, 40)

    assert str(out_dir) in result["note"]
    assert result["out_dir"] == str(out_dir)
    assert "many-01.png" in result["note"] and "many-40.png" in result["note"]


def test_a_small_export_is_listed_in_full_with_no_truncation(tmp_path):
    result, _ = _export(tmp_path, 5)

    assert len(result["files"]) == 5
    assert "truncated" not in result
    assert "note" not in result


def test_export_filenames_pad_to_the_document_not_the_request(tmp_path):
    """M108.3 — two exports from one document into one directory must agree on width.

    Padding came from the highest page number *in the request*, so `pages: [1..60]` gave `-01` and
    `pages: [5, 72, 500]` gave `-005` from the same file — and `-005` then sorts before `-01`
    (TC-011 retest). On the bridge the filename is derived rather than chosen, so the document's
    page count is the stable basis.
    """
    import asyncio
    import json

    source = _blank(tmp_path, 200)
    out_dir = tmp_path / "img"
    out_dir.mkdir()
    server = create_server(Config())

    def names(pages):
        reply = server.call_tool(
            "export_images",
            {"path": source, "out_dir": str(out_dir), "dpi": 15, "pages": pages,
             "overwrite": True},
        )
        result = json.loads(asyncio.run(reply).content[0].text)
        return [os.path.basename(f) for f in result["files"]]

    few, scattered = names([1, 2, 3]), names([5, 72, 150])
    assert few == ["many-001.png", "many-002.png", "many-003.png"]
    assert scattered == ["many-005.png", "many-072.png", "many-150.png"]
    # The property that matters: one width, so a directory listing sorts by page.
    assert len({len(name) for name in few + scattered}) == 1


def test_the_app_export_still_pads_to_the_request(tmp_path):
    """The same helper serves the app's Export, where the user typed the filename and picked the
    pages. A width derived from a page count they never mentioned would be the surprising choice,
    so only the bridge path (`number_all`) changed."""
    from klarpdf.mcp_bridge.queries import open_document
    from klarpdf.model.export import export_page_images

    source = _blank(tmp_path, 200)
    with open_document(source, None) as vdoc:
        written = export_page_images(
            vdoc, [4, 5, 6], str(tmp_path / "app.png"), dpi=15, number_all=False
        )
    assert [os.path.basename(f) for f in written] == ["app-5.png", "app-6.png", "app-7.png"]


def test_the_documented_naming_example_is_what_the_code_produces(tmp_path):
    """The description promises `<stem>-03.png` from a 20-page file. That example is the whole
    value of M108.3 — a caller can predict a filename only if the documented width is the real one,
    and the previous example (`<stem>-3.png`) was accurate only for documents of nine pages or
    fewer (TC-011 retest d). Tying the claim to the behaviour is what stops it drifting again.
    """
    import asyncio
    import json

    source = _blank(tmp_path, 20)
    out_dir = tmp_path / "img"
    out_dir.mkdir()
    server = create_server(Config())
    reply = server.call_tool(
        "export_images", {"path": source, "out_dir": str(out_dir), "dpi": 15, "pages": [3]}
    )
    result = json.loads(asyncio.run(reply).content[0].text)

    assert os.path.basename(result["files"][0]) == "many-03.png"
    tools = asyncio.run(server.list_tools())
    description = next(t.description for t in tools if t.name == "export_images")
    assert "`<stem>-03.png` from a 20-page file" in description
