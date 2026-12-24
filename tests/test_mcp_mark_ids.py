"""Every mark's ID, as the bridge reports it (M112.1).

The core's side is ``tests/test_mark_ids.py``. These pin what an agent sees: ``get_annotations``
reports an ``id`` for every mark, every read gives the same one, and the bridge's own writes keep
it, so an agent can read the marks once and use the IDs across several calls.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import annotations, transforms

EDGE_NAME = "4383abe1-a826-4d4c-8981-23cc2eede812"
LINE_ONE = "Alice Smith lives at 12 Elm Street"
LINE_TWO = "Account 220885-1063303 opened in 2020"


@pytest.fixture
def doc_path(tmp_path) -> str:
    path = str(tmp_path / "in.pdf")
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 115), LINE_ONE, fontsize=11)
        page.insert_text((72, 145), LINE_TWO, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def _boxes(path: str, needle: str, page: int = 0) -> list[list[float]]:
    with fitz.open(path) as doc:
        return [[round(v, 2) for v in r] for r in doc[page].search_for(needle)]


def _marks(path: str) -> list[dict]:
    return annotations.get_annotations(path)["annotations"]


def test_every_mark_has_an_id_and_every_read_gives_the_same_one(doc_path, tmp_path):
    out = str(tmp_path / "out.pdf")
    annotations.annotate(doc_path, [
        {"page": 1, "boxes": _boxes(doc_path, LINE_ONE)},
        {"page": 2, "type": "underline", "boxes": _boxes(doc_path, LINE_TWO, 1)},
    ], out)
    first = [mark["id"] for mark in _marks(out)]
    assert len(first) == 2 and all(first) and len(set(first)) == 2
    assert [mark["id"] for mark in _marks(out)] == first


def test_annotates_reply_carries_the_ids_the_file_has(doc_path, tmp_path):
    out = str(tmp_path / "out.pdf")
    reply = annotations.annotate(doc_path, [{"page": 1, "boxes": _boxes(doc_path, LINE_ONE)}], out)
    assert [mark["id"] for mark in reply["annotations"]] == [mark["id"] for mark in _marks(out)]


def test_another_programs_mark_reports_its_own_name(doc_path):
    doc = fitz.open(doc_path)
    page = doc[0]
    annot = page.add_highlight_annot(page.search_for(LINE_ONE))
    annot.set_info(title="Reviewer")
    annot.update()
    doc.xref_set_key(annot.xref, "NM", fitz.get_pdf_str(EDGE_NAME))
    doc.saveIncr()
    doc.close()
    (mark,) = _marks(doc_path)
    assert (mark["id"], mark["mine"]) == (EDGE_NAME, False)


def test_a_later_call_leaves_the_other_marks_ids_alone(doc_path, tmp_path):
    """The agent reads the marks once and makes several calls, each on the file the last one wrote."""
    first, second = str(tmp_path / "first.pdf"), str(tmp_path / "second.pdf")
    annotations.annotate(doc_path, [{"page": 1, "boxes": _boxes(doc_path, LINE_ONE)}], first)
    (held,) = [mark["id"] for mark in _marks(first)]
    annotations.annotate(first, [{"page": 1, "type": "strikeout", "boxes": _boxes(first, LINE_TWO)}], second)
    assert held in [mark["id"] for mark in _marks(second)]


def test_a_note_or_a_new_colour_on_a_marked_span_keeps_its_id(doc_path, tmp_path):
    """``annotate`` over an existing mark of the same colour joins it, and in another colour covers
    it. Either way the mark keeps its ID (owner, 2026-12-01), so the agent's ID still names it."""
    first, noted, green = (str(tmp_path / f"{n}.pdf") for n in ("first", "noted", "green"))
    annotations.annotate(doc_path, [{"page": 1, "boxes": _boxes(doc_path, LINE_ONE)}], first)
    (held,) = [mark["id"] for mark in _marks(first)]
    annotations.annotate(first, [{"page": 1, "boxes": _boxes(first, LINE_ONE), "note": "check"}], noted)
    (mark,) = _marks(noted)
    assert (mark["id"], mark["note"]) == (held, "check")
    annotations.annotate(noted, [{"page": 1, "boxes": _boxes(noted, LINE_ONE), "color": "green"}], green)
    (mark,) = _marks(green)
    assert (mark["id"], mark["color_name"], mark["note"]) == (held, "Green", "check")


def test_moving_and_rotating_pages_keeps_the_ids(doc_path, tmp_path):
    """Page tools rebuild the file from its pages, and every mark of ours is drawn again on the way."""
    marked, moved, turned = (str(tmp_path / f"{n}.pdf") for n in ("marked", "moved", "turned"))
    annotations.annotate(doc_path, [
        {"page": 1, "boxes": _boxes(doc_path, LINE_ONE)},
        {"page": 2, "type": "underline", "boxes": _boxes(doc_path, LINE_TWO, 1)},
    ], marked)
    before = {mark["type"]: mark["id"] for mark in _marks(marked)}
    transforms.organize_pages(marked, [2, 1], moved)
    assert {mark["type"]: mark["id"] for mark in _marks(moved)} == before
    transforms.rotate(moved, 90, turned)
    assert {mark["type"]: mark["id"] for mark in _marks(turned)} == before


@pytest.mark.parametrize("twice", [
    lambda src, out: transforms.merge([src, src], out),
    lambda src, out: transforms.organize_pages(src, [1, 2, 1, 2], out),
], ids=["merge", "organize_pages"])
def test_the_second_copy_of_a_page_has_marks_with_new_ids(doc_path, tmp_path, twice):
    """Another program's marks come along with their names. Twice, the second set needs its own."""
    doc = fitz.open(doc_path)
    page = doc[0]
    annot = page.add_highlight_annot(page.search_for(LINE_ONE))
    annot.set_info(title="Reviewer")
    annot.update()
    doc.xref_set_key(annot.xref, "NM", fitz.get_pdf_str(EDGE_NAME))
    doc.saveIncr()
    doc.close()
    out = str(tmp_path / "twice.pdf")
    twice(doc_path, out)
    ids = [(mark["page"], mark["id"]) for mark in _marks(out)]
    assert ids[0] == (1, EDGE_NAME)
    assert [page for page, _ in ids] == [1, 3] and ids[1][1] != EDGE_NAME


# ---- the IDs a merge removes (M112.2) ------------------------------------------------------
#
# `annotate` merges: it joins marks of one colour, and a new colour covering a mark whole replaces
# it. The mark that remains keeps the first mark's ID, and the reply's `removed` names the others,
# so an agent holding one of them learns it now matches no mark.


def _two_yellow(doc_path: str, out: str) -> tuple[str, str]:
    annotations.annotate(doc_path, [
        {"page": 1, "boxes": _boxes(doc_path, "Alice Smith")},
        {"page": 1, "boxes": _boxes(doc_path, "12 Elm Street")},
    ], out)
    first, second = (mark["id"] for mark in _marks(out))
    return first, second


def test_a_join_names_the_id_it_removed(doc_path, tmp_path):
    marked, joined = str(tmp_path / "marked.pdf"), str(tmp_path / "joined.pdf")
    first, second = _two_yellow(doc_path, marked)
    reply = annotations.annotate(marked, [{"page": 1, "boxes": _boxes(marked, LINE_ONE)}], joined)
    assert (reply["marks_added"], reply["removed"]) == (-1, [second])
    assert [mark["id"] for mark in _marks(joined)] == [first]


def test_a_new_colour_over_two_marks_names_the_id_it_removed(doc_path, tmp_path):
    marked, green = str(tmp_path / "marked.pdf"), str(tmp_path / "green.pdf")
    first, second = _two_yellow(doc_path, marked)
    reply = annotations.annotate(marked, [{"page": 1, "boxes": _boxes(marked, LINE_ONE), "color": "green"}], green)
    assert reply["removed"] == [second]
    (mark,) = _marks(green)
    assert (mark["id"], mark["color_name"]) == (first, "Green")


def test_a_trim_or_a_new_mark_removes_nothing(doc_path, tmp_path):
    marked, trimmed = str(tmp_path / "marked.pdf"), str(tmp_path / "trimmed.pdf")
    first, second = _two_yellow(doc_path, marked)
    reply = annotations.annotate(marked, [
        {"page": 1, "boxes": _boxes(marked, "Smith"), "color": "green"},
        {"page": 2, "boxes": _boxes(marked, LINE_TWO, 1)},
    ], trimmed)
    assert reply["removed"] == []
    assert {first, second} <= {mark["id"] for mark in _marks(trimmed)}


def test_a_trimmed_mark_is_in_the_reply(doc_path, tmp_path):
    """TC-041 F4: a new colour over part of a mark trims it, and it keeps its ID. It lies beside the
    new mark rather than under it, so the reply missed it. The untouched mark stays out."""
    marked, trimmed = str(tmp_path / "marked.pdf"), str(tmp_path / "trimmed.pdf")
    first, second = _two_yellow(doc_path, marked)
    before = {mark["id"]: mark["boxes"] for mark in _marks(marked)}
    reply = annotations.annotate(marked, [{"page": 1, "boxes": _boxes(marked, "Smith"), "color": "green"}], trimmed)
    listed = {mark["id"]: mark for mark in reply["annotations"]}
    assert first in listed and second not in listed
    assert listed[first]["boxes"] != before[first]
    (new,) = set(listed) - {first}
    assert listed[new]["color_name"] == "Green"
