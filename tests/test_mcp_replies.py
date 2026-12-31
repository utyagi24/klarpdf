"""M179.5 — what each tool sends back, checked against its type in `klarpdf/mcp_bridge/replies.py`.

Two checks meet at the reply types. Each tool's `# Reply` part, in `text/tools/<tool>.md`, must list
the fields its type names. And each type must match what the tool really sends.

The reply types are what each tool's `# Reply` part is compared with, so they have to be right. The
type checker checks most of them where a reply is built. These tests call every tool on a small PDF
and check each reply against its type: no field the type does not name, every field the type says is
always sent, and the same for each entry inside a reply.
"""

from __future__ import annotations

import asyncio
import json
import re
import types
import typing
from pathlib import Path

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import replies
from klarpdf.mcp_bridge.redaction import mark_text
from klarpdf.mcp_bridge.server import create_server, server
from klarpdf.mcp_bridge.text_files import tool_texts

REPLY_TYPES: dict[str, type | None] = {
    "get_info": replies.InfoReply,
    "get_outline": replies.OutlineReply,
    "get_links": replies.LinksReply,
    "search": replies.SearchReply,
    "extract_text": replies.ExtractTextReply,
    "get_tables": replies.TablesReply,
    "get_heading_candidates": replies.HeadingsReply,
    "render_page": None,  # a picture, not fields
    "get_form_fields": replies.FormFieldsReply,
    "get_annotations": replies.AnnotationsReply,
    "get_pictures": replies.PicturesReply,
    "delete_pages": replies.DeleteReply,
    "organize_pages": replies.OrganizeReply,
    "rotate": replies.RotateReply,
    "split": replies.SplitReply,
    "merge": replies.MergeReply,
    "fill_form": replies.FillFormReply,
    "set_outline": replies.SetOutlineReply,
    "flatten": replies.FlattenReply,
    "sanitize": replies.SanitizeReply,
    "export_images": replies.ExportImagesReply,
    "annotate": replies.AnnotateReply,
    "edit_annotations": replies.EditAnnotationsReply,
    "mark_text": replies.MarkTextReply,
    "mark_regions": replies.MarkRegionsReply,
    "apply_redactions": replies.ApplyReply,
}
"""Each tool's reply type. A tool's function says it returns `dict[str, Any]`, for the MCP library's
sake (`replies.py`), so nothing in the code says which type is whose: this table does."""


def fields(reply_type: type) -> dict[str, tuple[object, bool]]:
    """Each field of ``reply_type``: its type, and whether a reply may leave it out."""
    found = {}
    for name, declared in typing.get_type_hints(reply_type, include_extras=True).items():
        marked = typing.get_origin(declared) is typing.NotRequired
        found[name] = (typing.get_args(declared)[0] if marked else declared, marked or not reply_type.__total__)
    return found


def problems(value: object, hint: object, where: str) -> list[str]:
    """Where ``value`` differs from ``hint``: fields it has and the type does not name, and fields
    the type says are always sent that it lacks. Entries of a list are checked the same way."""
    if typing.is_typeddict(hint):
        if not isinstance(value, dict):
            return [f"{where}: not an object"]
        known = fields(hint)
        found = [f"{where}.{key}: sent, but {hint.__name__} does not name it" for key in value.keys() - known.keys()]
        for key, (inner, optional) in known.items():
            if key in value:
                found += problems(value[key], inner, f"{where}.{key}")
            elif not optional:
                found.append(f"{where}.{key}: {hint.__name__} says it is always sent, and it was not")
        return found
    if typing.get_origin(hint) in (typing.Union, types.UnionType):
        options = [option for option in typing.get_args(hint) if option is not type(None)]
        return [] if value is None else problems(value, options[0], where)
    if typing.get_origin(hint) is list and isinstance(value, list):
        (inner,) = typing.get_args(hint)
        return [problem for i, entry in enumerate(value) for problem in problems(entry, inner, f"{where}[{i}]")]
    return []


def test_every_tool_has_a_reply_type():
    assert set(REPLY_TYPES) == {tool.name for tool in asyncio.run(server.list_tools())}


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    """A three-page PDF with what the tools read: headings, a link out and a link in, a highlight, a
    form field, an outline, a picture, a line drawn at an angle, and hidden text: drawn invisibly, and
    outside the part of page 3 a viewer shows. Also an encrypted copy, for `get_info` without a password, and a
    marked copy."""
    folder = tmp_path_factory.mktemp("replies")
    doc = fitz.open()
    for number in range(3):
        page = doc.new_page()
        page.insert_text((72, 60), f"Chapter {number + 1}", fontsize=20)
        page.insert_text((72, 100), "Contract for John Smith, Smithsonian annex.", fontsize=11)
    page = doc[0]
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(72, 90, 200, 105), "uri": "https://example.com"})
    page.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(72, 120, 200, 135), "page": 1})
    page.add_highlight_annot(fitz.Rect(72, 90, 200, 105)).update()
    widget = fitz.Widget()
    widget.field_name, widget.field_type = "name", fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect = fitz.Rect(72, 200, 250, 220)
    page.add_widget(widget)
    doc.set_toc([[1, "One", 1], [2, "Two", 2]])
    picture = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
    picture.set_rect(picture.irect, (200, 30, 30))
    doc[1].insert_image(fitz.Rect(300, 300, 400, 400), stream=picture.tobytes("jpeg"))
    doc[2].insert_text((72, 300), "Smith hidden", fontsize=11, render_mode=3)
    doc[2].insert_text((72, 500), "Smith", fontsize=11, morph=(fitz.Point(72, 500), fitz.Matrix(30)))
    doc[2].insert_text((72, 760), "Smith outside", fontsize=11)   # below the part shown (M200)
    doc[2].set_cropbox(fitz.Rect(0, 0, 595, 700))
    doc.save(folder / "sample.pdf")
    doc.save(folder / "locked.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    doc.close()
    mark_text(str(folder / "sample.pdf"), ["Smith"], str(folder / "marked.pdf"))
    for name in ("parts", "images"):
        (folder / name).mkdir()
    return folder


CALLS = [
    ("get_info", lambda f: {"path": f / "sample.pdf"}),
    ("get_info", lambda f: {"path": f / "locked.pdf"}),
    ("get_outline", lambda f: {"path": f / "sample.pdf"}),
    ("get_links", lambda f: {"path": f / "sample.pdf"}),
    ("search", lambda f: {"path": f / "sample.pdf", "query": "Smith"}),
    ("extract_text", lambda f: {"path": f / "sample.pdf"}),
    ("get_tables", lambda f: {"path": f / "sample.pdf", "pages": [1]}),
    ("get_heading_candidates", lambda f: {"path": f / "sample.pdf", "pages": [1, 2], "tables": True}),
    ("get_form_fields", lambda f: {"path": f / "sample.pdf"}),
    ("get_annotations", lambda f: {"path": f / "sample.pdf"}),
    ("get_pictures", lambda f: {"path": f / "sample.pdf"}),
    ("delete_pages", lambda f: {"path": f / "sample.pdf", "pages": [3], "out": f / "deleted.pdf"}),
    ("organize_pages", lambda f: {"path": f / "sample.pdf", "pages": [3, 1, 1], "out": f / "organized.pdf"}),
    ("rotate", lambda f: {"path": f / "sample.pdf", "degrees": 90, "out": f / "rotated.pdf"}),
    ("split", lambda f: {"path": f / "sample.pdf", "out_dir": f / "parts"}),
    ("merge", lambda f: {"paths": [f / "sample.pdf", f / "sample.pdf"], "out": f / "merged.pdf"}),
    ("fill_form", lambda f: {"path": f / "sample.pdf", "values": {"name": "Ada"}, "out": f / "filled.pdf"}),
    ("set_outline", lambda f: {
        "path": f / "sample.pdf", "out": f / "outlined.pdf", "replace_outline": True,
        "entries": [{"level": 1, "title": "A", "page": 1, "top": 900}, {"level": 3, "title": "B", "page": 2}],
    }),
    ("flatten", lambda f: {"path": f / "sample.pdf", "out": f / "flat.pdf"}),
    ("sanitize", lambda f: {"path": f / "sample.pdf"}),
    ("sanitize", lambda f: {"path": f / "sample.pdf", "remove": ["bookmarks"], "out": f / "clean.pdf"}),
    ("export_images", lambda f: {"path": f / "sample.pdf", "out_dir": f / "images", "pages": [1]}),
    ("annotate", lambda f: {
        "path": f / "sample.pdf", "out": f / "annotated.pdf",
        "marks": [{"page": 1, "boxes": [[72, 90, 200, 105]], "color": "orange", "note": "why"}],
    }),
    # The sample's highlight is another program's, so the edit makes it KlarPDF's. It loses nothing,
    # so `losses` is empty here; `tests/test_mcp_edit_annotations.py` checks an entry field by field.
    ("edit_annotations", lambda f: {
        "path": f / "sample.pdf", "out": f / "edited.pdf",
        "edits": [{"id": _first_mark_id(f / "sample.pdf"), "note": "seen"}],
    }),
    ("mark_text", lambda f: {"path": f / "sample.pdf", "texts": ["Smith", "John", "Nobody"], "pages": [1, 3],
                             "whole_words": True, "out": f / "one.pdf"}),
    ("mark_text", lambda f: {"path": f / "sample.pdf", "texts": ["Smith"], "max_chars": 300, "out": f / "cut.pdf"}),
    ("mark_regions", lambda f: {"path": f / "sample.pdf", "regions": [{"page": 1, "box": [72, 90, 250, 230]}],
                                "out": f / "region.pdf"}),
    # These two work on the marked copy that the fixture wrote.
    ("mark_text", lambda f: {"path": f / "marked.pdf", "texts": ["John"], "out": f / "more.pdf"}),
    ("apply_redactions", lambda f: {"path": f / "marked.pdf", "out": f / "redacted.pdf",
                                    "reject": [_first_mark_id(f / "marked.pdf", "redact")]}),
]


def _first_mark_id(path: Path, kind: str = "highlight") -> str:
    from klarpdf.mcp_bridge.annotations import get_annotations

    return next(mark["id"] for mark in get_annotations(str(path))["annotations"] if mark["type"] == kind)


def test_every_tool_with_fields_is_called():
    assert {name for name, _ in CALLS} == {name for name, kind in REPLY_TYPES.items() if kind is not None}


def _plain(value: object) -> object:
    """``value`` as JSON can carry it: a path as text, in a list too."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list):
        return [_plain(entry) for entry in value]
    return value


@pytest.mark.parametrize(("tool", "arguments"), CALLS, ids=[f"{name}-{i}" for i, (name, _) in enumerate(CALLS)])
def test_a_reply_has_the_fields_its_type_names(sample, tool, arguments):
    given = {key: _plain(value) for key, value in arguments(sample).items()}
    result = asyncio.run(create_server().call_tool(tool, given))
    assert not result.is_error, result.content[0].text
    reply = json.loads(result.content[0].text)
    found = problems(reply, REPLY_TYPES[tool], tool)
    assert not found, "\n".join(found)


# ---- each tool's `# Reply` part --------------------------------------------------------

_WORDS: dict[object, str] = {str: "string", int: "integer", float: "number", bool: "boolean", object: "any"}


def _plural(words: str) -> str:
    first, _, rest = words.partition(" ")
    return f"{first}s" + (f" {rest}" if rest else "")


def type_in_words(hint: object) -> tuple[str, object]:
    """``hint`` in the words a `# Reply` line uses, and the type whose fields go under it, if any."""
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        options = [type_in_words(option) for option in typing.get_args(hint) if option is not type(None)]
        words = [words for words, _ in options] + ["null"] * (type(None) in typing.get_args(hint))
        return " or ".join(words), options[0][1]
    if origin is list:
        words, inner = type_in_words(typing.get_args(hint)[0])
        return f"array of {_plural(words)}", inner
    if origin is dict:
        words, inner = type_in_words(typing.get_args(hint)[1])
        return f"object of {_plural(words)}", inner
    if typing.is_typeddict(hint):
        return "object", hint
    if origin is typing.Literal and all(isinstance(value, str) for value in typing.get_args(hint)):
        return "string", None  # one of a few fixed words, which the field's line names
    return _WORDS[hint], None


def from_type(reply_type: type, depth: int = 0) -> list[tuple[int, str, str]]:
    """Each field of ``reply_type`` as (depth, name, type words), the fields of its entries after it."""
    found = []
    for name, (hint, optional) in fields(reply_type).items():
        words, inner = type_in_words(hint)
        found.append((depth, name, words + (", sometimes" if optional else "")))
        if inner is not None:
            found += from_type(inner, depth + 1)
    return found


_ITEM = re.compile(r"(?P<indent>(?:  )*)- `(?P<name>\w+)` \((?P<type>.+?)\): \S")


def from_file(reply: str) -> list[tuple[int, str, str]]:
    """Each field line of a `# Reply` part as (depth, name, type words). A line indented deeper than
    the item above, or blank, belongs to it."""
    found = []
    for line in reply.splitlines():
        item = _ITEM.match(line)
        if item:
            found.append((len(item["indent"]) // 2, item["name"], item["type"]))
        else:
            assert not line.lstrip().startswith("- `"), f"not a field line: {line!r}"
    return found


def test_the_type_words_cover_every_shape_the_replies_use():
    assert type_in_words(dict[str, list[str]])[0] == "object of arrays of strings"
    assert type_in_words(list[list[float]])[0] == "array of arrays of numbers"
    assert type_in_words(str | list[str] | None)[0] == "string or array of strings or null"
    assert type_in_words(replies.StyleInfo | None) == ("object or null", replies.StyleInfo)


@pytest.mark.parametrize("tool", sorted(REPLY_TYPES))
def test_each_tools_reply_part_matches_its_reply_type(tool):
    """The `# Reply` part of the tool's file names every field its reply type does, in the type's
    order, with the type's words, `sometimes` where a reply may leave it out, and the fields of each
    entry indented under it. A field renamed, added or removed in the code fails here until the file
    says the same."""
    reply = tool_texts()[tool].reply
    assert reply, f"{tool}.md has no `# Reply`"
    if REPLY_TYPES[tool] is None:
        assert from_file(reply) == [], f"{tool} replies with a picture, so its `# Reply` lists no fields"
        return
    expected = from_type(REPLY_TYPES[tool])
    lines = "\n".join(f"{'  ' * depth}- `{name}` ({words}): ..." for depth, name, words in expected)
    assert from_file(reply) == expected, (
        f"`# Reply` in {tool}.md does not match {REPLY_TYPES[tool].__name__}. It should list:\n{lines}"
    )
