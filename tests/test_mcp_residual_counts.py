"""M108 — the residual fields count occurrences, and `export_images` caps its listing (TC-011).

Found at scale: on a 320-page document `redact_text` reported `residual_literal: 2` where **12**
residual occurrences remained, because the field counted distinct *spellings* and then called them
"place(s)". It is the field the tool's own docs single out as "the check that catches the matcher
being wrong, so it is the one worth reading", and small documents hid it — with one occurrence per
spelling, spellings and places coincide.

**The reported fix was to adopt `residual_normalized`'s shape. That shape had the same bug**: its
`count` was `len(pages)`, so three occurrences on one page reported as `1`. Both are fixed here, or
the fix would have propagated a second undercount into the field it was copied from.

**And the obvious repair is wrong in the other direction.** `residual_literal` reads text extracted
by *both* PyMuPDF and Poppler, so counting every occurrence across `extracted` double-reports: 12
where 6 remain. Occurrences are maxed per page across engines, never summed — which also keeps a
spelling only one extractor can see.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from klarpdf.mcp_bridge import redaction
from klarpdf.mcp_bridge.config import Config
from klarpdf.mcp_bridge.server import create_server


@pytest.fixture
def out(tmp_path):
    return str(tmp_path / "out.pdf")


@pytest.fixture
def pages_of(tmp_path):
    def build(*pages: tuple[str, ...]) -> str:
        path = str(tmp_path / "doc.pdf")
        doc = pymupdf.open()
        for lines in pages:
            page = doc.new_page()
            y = 100
            for line in lines:
                page.insert_text((72, y), line)
                y += 30
        doc.save(path)
        doc.close()
        return path

    return build


def occurrences_in(path: str, needle: str) -> int:
    doc = pymupdf.open(path)
    try:
        return sum(page.get_text().count(needle) for page in doc)
    finally:
        doc.close()


# ---- residual_literal --------------------------------------------------------


def test_residual_literal_counts_occurrences_not_spellings(pages_of, out):
    """The TC-011 case, shrunk. Two spellings, three occurrences each: the answer is 6, not 2."""
    path = pages_of(
        ("Starship flies", "the Starships engines", "a Starship_enabled mission"),
        ("Starship again", "the Starships crew", "a Starship_enabled flight"),
        ("Starship thrice", "the Starships tanks", "a Starship_enabled test"),
    )
    result = redaction.redact_text(path, "Starship", out, whole_words=True)

    assert result["residual_literal"] == 6
    assert occurrences_in(out, "Starships") + occurrences_in(out, "Starship_enabled") == 6


def test_residual_literal_names_each_spelling_with_its_own_count_and_pages(pages_of, out):
    path = pages_of(
        ("Starship flies", "the Starships engines"),
        ("Starship again", "the Starships crew", "the Starships deck"),
        ("Starship thrice", "a Starship_enabled test"),
    )
    result = redaction.redact_text(path, "Starship", out, whole_words=True)
    forms = {entry["as_written"]: entry for entry in result["residual_literal_forms"]}

    assert forms["Starships"]["count"] == 3
    assert forms["Starships"]["pages"] == [1, 2]
    assert forms["Starship_enabled"]["count"] == 1
    assert forms["Starship_enabled"]["pages"] == [3]


def test_the_warning_reports_times_and_spellings_as_different_numbers(pages_of, out):
    """The old wording said "in 2 place(s)" for two spellings. Both numbers are now stated, and
    labelled as what they are."""
    path = pages_of(("Starship one", "the Starships a", "the Starships b"))
    result = redaction.redact_text(path, "Starship", out, whole_words=True)
    warning = next(w for w in result["warnings"] if "literally" in w)

    assert "2 time(s)" in warning
    assert "1 spelling(s)" in warning
    assert "(2x)" in warning


def test_two_extraction_engines_do_not_double_count(pages_of, out):
    """The literal scan reads PyMuPDF *and* Poppler when Poppler is installed, so the same page is
    extracted twice. Summing across `extracted` would report 4 where 2 remain — the same defect
    this milestone fixes, pointing the other way."""
    path = pages_of(("Starship one", "the Starships a", "the Starships b"))
    result = redaction.redact_text(path, "Starship", out, whole_words=True)

    assert result["residual_literal"] == occurrences_in(out, "Starships") == 2


def test_a_clean_redaction_still_reports_zero_and_no_forms(pages_of, out):
    path = pages_of(("Starship one", "Starship two"))
    result = redaction.redact_text(path, "Starship", out, whole_words=True)

    assert result["residual_literal"] == 0
    assert "residual_literal_forms" not in result


# ---- residual_normalized -----------------------------------------------------


def test_residual_normalized_counts_occurrences_not_pages(pages_of, out):
    """Its `count` was `len(pages)`, so three variants on one page reported as `1` — the shape the
    TC-011 report proposed copying."""
    path = pages_of(
        (
            "ref 607347469 2031 here",
            "also 607347469 203 1 one",
            "also 607347469 203 1 two",
            "also 607347469 203 1 three",
        )
    )
    result = redaction.redact_text(path, "607347469 2031", out, whole_words=True)
    variant = result["residual_normalized"][0]

    assert variant["as_written"] == "607347469 203 1"
    assert variant["pages"] == [1]
    assert variant["count"] == 3
    assert occurrences_in(out, "607347469 203 1") == 3


def test_a_scan_that_ran_and_found_nothing_is_still_an_empty_list(pages_of, out):
    """The `[]` vs `null` contract (M103) is untouched by the counting change."""
    path = pages_of(("ref 607347469 2031 here", "nothing else"))
    result = redaction.redact_text(path, "607347469 2031", out, whole_words=True)
    assert result["residual_normalized"] == []


# ---- export_images listing cap (M108.1) --------------------------------------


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
