"""``edit_annotations``: delete, recolour and re-note marks by their ID (M112.2).

What M112's design asks of it, each pinned here:

* an Edge highlight is recoloured and given a new note, and opens editable in the app;
* a deletion removes exactly one mark, and the marks around it keep their IDs, colours and notes;
* another program's mark is left alone until an edit changes it, and then becomes KlarPDF's; what
  that loses is made anyway and reported in the reply (owner, 2026-12-02);
* a mark keeps its ID through every change, so one read serves several calls;
* an ID that matches no mark is refused, and so is an ID on two pages unless the edit names one.

And what M181 asks of a tool that will be a step of its batch: many edits in one call and one file,
a misspelt key refused, all or nothing, and :func:`apply_edits` working on an open document that
earlier steps have already changed.

The core's side, ``degradations`` with a new colour or note, is in ``tests/test_foreign_adopt.py``.
"""

from __future__ import annotations

import asyncio
import os

import pymupdf as fitz
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from klarpdf.mcp_bridge import annotations
from klarpdf.mcp_bridge.annotation_edits import apply_edits, edit_annotations
from klarpdf.mcp_bridge.server import server
from klarpdf.model.edit_engine import PyMuPDFEngine
from klarpdf.model.page_edits import Highlight
from klarpdf.model.virtual_document import VirtualDocument

EDGE_NAME = "4383abe1-a826-4d4c-8981-23cc2eede812"
OTHER_NAME = "9b1d3c2e-5f4a-4e6b-8c7d-0a1b2c3d4e5f"
LINE_ONE = "Alice Smith lives at 12 Elm Street"
LINE_TWO = "Account 220885-1063303 opened in 2020"
LINE_THREE = "Termination requires ninety days notice"


@pytest.fixture
def doc_path(tmp_path) -> str:
    path = str(tmp_path / "in.pdf")
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page(width=612, height=792)
        for y, line in ((115, LINE_ONE), (145, LINE_TWO), (175, LINE_THREE)):
            page.insert_text((72, y), line, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def _boxes(path: str, needle: str, page: int = 0) -> list[list[float]]:
    with fitz.open(path) as doc:
        return [[round(v, 2) for v in r] for r in doc[page].search_for(needle)]


def _foreign(path: str, needle: str, *, kind: str = "highlight", page: int = 0, name: str | None = None,
             note: str = "", opacity: float | None = None, stroke: str | None = None) -> None:
    """Add another program's mark to ``path``, in place: author Reviewer, and ``name`` as its /NM."""
    doc = fitz.open(path)
    target = doc[page]                          # kept in a variable: a mark dies with its page
    rects = target.search_for(needle)
    if kind == "highlight":
        annot = target.add_highlight_annot(rects)
    elif kind == "square":
        annot = target.add_rect_annot(rects[0])
    else:
        annot = target.add_text_annot(rects[0].tl, note or "a sticky note")
    annot.set_info(title="Reviewer", content=note)
    if opacity is not None:
        annot.set_opacity(opacity)
    annot.update()
    if name:
        doc.xref_set_key(annot.xref, "NM", fitz.get_pdf_str(name))
    if stroke is not None:
        doc.xref_set_key(annot.xref, "C", stroke)
    doc.saveIncr()
    doc.close()


def _marks(path: str, page: int | None = None) -> list[dict]:
    return annotations.get_annotations(path, None if page is None else [page])["annotations"]


def _by_id(path: str) -> dict[str, dict]:
    return {mark["id"]: mark for mark in _marks(path)}


def _ours(path: str, needle: str, **mark) -> str:
    """Mark ``needle`` on page 1 of ``path`` with ``annotate``, in place. Returns the mark's ID."""
    out = path + ".marked.pdf"
    reply = annotations.annotate(path, [{"page": 1, "boxes": _boxes(path, needle), **mark}], out)
    os.replace(out, path)
    (written,) = reply["annotations"]
    return written["id"]


# ---- what the design asks -------------------------------------------------------------


def test_an_edge_highlight_is_recoloured_and_renoted_and_opens_editable(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, note="is this right?")
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "color": "green", "note": "approved"}], out)

    assert (reply["adopted"], reply["deleted"], reply["losses"]) == ([EDGE_NAME], [], [])
    (mark,) = _marks(out)                                           # replaced, not left underneath
    assert (mark["id"], mark["mine"], mark["color_name"], mark["note"]) == (EDGE_NAME, True, "Green", "approved")
    vdoc = VirtualDocument.from_path(out)                           # how the app opens it
    try:
        (opened,) = vdoc.page_annotations(0)
        assert isinstance(opened, Highlight)
        assert (opened.id, opened.note) == (EDGE_NAME, "approved")
    finally:
        vdoc.close()
    # Now KlarPDF's, so `annotate` in the same colour merges with it rather than stacking.
    again = str(tmp_path / "again.pdf")
    merged = annotations.annotate(out, [{"page": 1, "boxes": _boxes(out, LINE_ONE), "color": "green"}], again)
    assert merged["marks_added"] == 0
    assert [m["id"] for m in _marks(again)] == [EDGE_NAME]


def test_a_deletion_removes_exactly_one_mark(doc_path, tmp_path):
    ours_one = _ours(doc_path, LINE_ONE, note="mine")
    _foreign(doc_path, LINE_TWO, name=EDGE_NAME, note="theirs")
    ours_three = _ours(doc_path, LINE_THREE, type="underline", color="blue")
    _foreign(doc_path, "Termination", kind="text", note="a sticky note")
    before = _by_id(doc_path)
    assert len(before) == 4

    first, second = str(tmp_path / "first.pdf"), str(tmp_path / "second.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "delete": True}], first)
    assert (reply["deleted"], reply["adopted"]) == ([EDGE_NAME], [])
    assert _by_id(first) == {key: mark for key, mark in before.items() if key != EDGE_NAME}

    edit_annotations(first, [{"id": ours_three, "delete": True}], second)
    assert _by_id(second) == {key: mark for key, mark in before.items() if key not in (EDGE_NAME, ours_three)}
    assert ours_one in _by_id(second)


def test_several_marks_change_in_one_call_and_one_file(doc_path, tmp_path):
    ours = _ours(doc_path, LINE_ONE)
    _foreign(doc_path, LINE_TWO, name=EDGE_NAME)
    _foreign(doc_path, LINE_THREE, name=OTHER_NAME)
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [
        {"id": ours, "note": "checked"},
        {"id": EDGE_NAME, "delete": True},
        {"id": OTHER_NAME, "color": "pink"},
    ], out)
    assert (reply["deleted"], reply["changed"], reply["adopted"]) == ([EDGE_NAME], [ours, OTHER_NAME], [OTHER_NAME])
    after = _by_id(out)
    assert set(after) == {ours, OTHER_NAME}
    assert (after[ours]["note"], after[OTHER_NAME]["mine"]) == ("checked", True)


def test_our_marks_colour_and_note_change_in_place_and_keep_the_id(doc_path, tmp_path):
    held = _ours(doc_path, LINE_ONE, note="first")
    changed, cleared = str(tmp_path / "changed.pdf"), str(tmp_path / "cleared.pdf")
    edit_annotations(doc_path, [{"id": held, "color": "orange", "note": "second"}], changed)
    (mark,) = _marks(changed)
    assert (mark["id"], mark["color_name"], mark["color_exact"], mark["note"]) == (held, "Orange", True, "second")
    assert mark["boxes"] == _marks(doc_path)[0]["boxes"]           # where it was
    edit_annotations(changed, [{"id": held, "note": ""}], cleared)
    (mark,) = _marks(cleared)
    assert (mark["id"], mark["note"], mark["color_name"]) == (held, "", "Orange")


@pytest.mark.parametrize("order", [1, -1], ids=["page-order", "reversed"])
def test_marks_given_one_colour_are_not_joined(doc_path, tmp_path, order):
    """Only `annotate` joins marks. An edit changes the one mark it names, even when that leaves
    several overlapping marks of one colour, so no ID goes that the agent did not delete. Both
    orders, because another program's mark overlaps ours only once it has become KlarPDF's."""
    _ours(doc_path, "Alice Smith")
    _foreign(doc_path, "Smith lives", name=EDGE_NAME)
    _ours(doc_path, "12 Elm", color="green")
    held = [mark["id"] for mark in _marks(doc_path)][::order]
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": mark_id, "color": "yellow"} for mark_id in held], out)
    assert reply["deleted"] == []
    after = _marks(out)
    assert sorted(mark["id"] for mark in after) == sorted(held)
    assert {mark["color_name"] for mark in after} == {"Yellow"}


def test_one_id_serves_a_chain_of_calls(doc_path, tmp_path):
    """The agent reads the marks once and edits one mark in three calls, each on the last one's file."""
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME)
    first, second, third = (str(tmp_path / f"{n}.pdf") for n in ("first", "second", "third"))
    edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "first"}], first)
    edit_annotations(first, [{"id": EDGE_NAME, "color": "pink"}], second)
    edit_annotations(second, [{"id": EDGE_NAME, "note": "done"}], third)
    (mark,) = _marks(third)
    assert (mark["id"], mark["mine"], mark["color_name"], mark["note"]) == (EDGE_NAME, True, "Pink", "done")


def test_an_adopted_mark_is_drawn_above_the_other_programs_marks(doc_path, tmp_path):
    """What `klarpdf://docs/edit_annotations` says about where an adopted mark is drawn. Here each mark answers the
    one before it, and stays (M239.3). One that is changed stays too when the mark that it answers is deleted."""
    for line, name in ((LINE_ONE, EDGE_NAME), (LINE_TWO, OTHER_NAME), (LINE_THREE, "third")):
        _foreign(doc_path, line, name=name)
    with fitz.open(doc_path) as doc:
        page = doc[0]
        first, second, third = [annot.xref for annot in page.annots()]
        doc.xref_set_key(second, "IRT", f"{first} 0 R")
        doc.xref_set_key(third, "IRT", f"{second} 0 R")
        doc.saveIncr()
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "seen"}], out)
    assert [m["id"] for m in _marks(out)] == [OTHER_NAME, "third", EDGE_NAME]
    assert reply["deleted"] == []
    last = str(tmp_path / "last.pdf")
    reply = edit_annotations(out, [{"id": EDGE_NAME, "delete": True}, {"id": OTHER_NAME, "note": "seen"}], last)
    assert ([m["id"] for m in _marks(last)], reply["deleted"]) == (["third", OTHER_NAME], [EDGE_NAME])


# ---- losses ----------------------------------------------------------------------------
#
# Owner, 2026-12-02: a loss is reported in the reply, not refused. The input file is never changed,
# so a loss is not a disaster. This replaced the refusal decided on 2026-12-01.


def test_a_loss_is_reported_and_the_edit_is_made(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, opacity=0.4)
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "color": "green"}], out)
    assert reply["losses"] == [{"id": EDGE_NAME, "lost": ["its transparency"]}]
    assert reply["adopted"] == [EDGE_NAME]
    (mark,) = _marks(out)
    assert (mark["id"], mark["color_name"], mark["mine"]) == (EDGE_NAME, "Green", True)


def test_a_mark_that_loses_nothing_reports_nothing(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, note="is this right?")
    out = str(tmp_path / "out.pdf")
    assert edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "yes"}], out)["losses"] == []


def test_deleting_a_mark_reports_no_loss(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, opacity=0.4)
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "delete": True}], out)
    assert (reply["deleted"], reply["changed"], reply["adopted"], reply["losses"]) == ([EDGE_NAME], [], [], [])


def test_a_new_colour_is_not_reported_as_a_lost_colour(doc_path, tmp_path):
    """A highlight with no colour becomes yellow when only its note changes, which is a loss. Given a
    colour in the same edit, it loses nothing."""
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, stroke="[]")
    noted, coloured = str(tmp_path / "noted.pdf"), str(tmp_path / "coloured.pdf")
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "seen"}], noted)
    assert reply["losses"] == [{"id": EDGE_NAME, "lost": ["its lack of colour (it will become yellow)"]}]
    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "color": "blue"}], coloured)
    assert reply["losses"] == []
    assert _marks(coloured)[0]["color_name"] == "Blue"


def test_every_refused_edit_is_named_at_once(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, kind="text", name=EDGE_NAME)
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError) as refused:
        edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "x"}, {"id": "c-nothing", "delete": True}], out)
    message = str(refused.value)
    assert "2 of the 2 edits cannot be made" in message
    assert f"edit 1 ({EDGE_NAME})" in message and "edit 2 (c-nothing)" in message


# ---- which marks ------------------------------------------------------------------------


def test_a_sticky_note_can_be_deleted_but_not_changed(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, kind="text", name=EDGE_NAME, note="see clause 4")
    out = str(tmp_path / "out.pdf")
    for edit in ({"color": "green"}, {"note": "seen"}):
        with pytest.raises(ValueError, match="cannot edit a 'text' mark. It can only delete it"):
            edit_annotations(doc_path, [{"id": EDGE_NAME, **edit}], out)
    assert edit_annotations(doc_path, [{"id": EDGE_NAME, "delete": True}], out)["deleted"] == [EDGE_NAME]
    assert _marks(out) == []


def test_only_text_marks_take_a_colour_or_a_note(doc_path, tmp_path):
    """Owner, 2026-12-02: the three kinds `annotate` writes, whose palettes have names."""
    _foreign(doc_path, LINE_ONE, kind="square", name=EDGE_NAME)
    out = str(tmp_path / "out.pdf")
    for edit in ({"color": [0.0, 0.0, 1.0]}, {"note": "seen"}):
        with pytest.raises(ValueError, match="only a highlight, underline or strikeout takes a color or a note"):
            edit_annotations(doc_path, [{"id": EDGE_NAME, **edit}], out)
    assert edit_annotations(doc_path, [{"id": EDGE_NAME, "delete": True}], out)["deleted"] == [EDGE_NAME]


def test_a_colour_name_comes_from_the_marks_own_palette(doc_path, tmp_path):
    held = _ours(doc_path, LINE_ONE, type="underline")
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError, match="'orange' is not an underline colour"):
        edit_annotations(doc_path, [{"id": held, "color": "orange"}], out)
    edit_annotations(doc_path, [{"id": held, "color": "black"}], out)
    assert _marks(out)[0]["color_name"] == "Black"


# ---- finding the mark --------------------------------------------------------------------


def test_an_id_that_matches_no_mark_is_refused(doc_path, tmp_path):
    _ours(doc_path, LINE_ONE)
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError, match="no mark has this ID"):
        edit_annotations(doc_path, [{"id": "c-00000000000000000000", "delete": True}], out)
    with pytest.raises(ValueError, match="page 2 has no mark with this ID"):
        edit_annotations(doc_path, [{"id": _marks(doc_path)[0]["id"], "page": 2, "delete": True}], out)
    assert not os.path.exists(out)


def test_an_id_on_two_pages_needs_the_page(doc_path, tmp_path):
    """Another program assembled the file from copies of one page, so one name is on two pages."""
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME, note="page one")
    _foreign(doc_path, LINE_ONE, page=1, name=EDGE_NAME, note="page two")
    out, both = str(tmp_path / "out.pdf"), str(tmp_path / "both.pdf")
    with pytest.raises(ValueError, match="this ID is on pages 1, 2") as refused:
        edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "which?"}], out)
    assert "Add 'page'" in str(refused.value)

    edit_annotations(doc_path, [{"id": EDGE_NAME, "page": 2, "note": "this one"}], out)
    one, two = _marks(out)
    assert (one["page"], one["note"], one["mine"]) == (1, "page one", False)
    assert (two["page"], two["note"], two["mine"]) == (2, "this one", True)

    reply = edit_annotations(doc_path, [{"id": EDGE_NAME, "page": 1, "delete": True},
                                        {"id": EDGE_NAME, "page": 2, "delete": True}], both)
    assert (reply["deleted"], _marks(both)) == ([EDGE_NAME, EDGE_NAME], [])


def test_identical_marks_are_told_apart(doc_path, tmp_path):
    """Two marks with no name, identical in everything the code reads, end in -1 and -2 (M112.1).
    Every ID is found before anything changes, so deleting one does not rename the other first."""
    _foreign(doc_path, LINE_ONE)
    _foreign(doc_path, LINE_ONE)
    first, second = (mark["id"] for mark in _marks(doc_path))
    assert (first[-2:], second[-2:]) == ("-1", "-2")
    out = str(tmp_path / "out.pdf")
    reply = edit_annotations(doc_path, [{"id": first, "delete": True}, {"id": second, "note": "kept"}], out)
    assert (reply["deleted"], reply["adopted"]) == ([first], [second])
    (mark,) = _marks(out)
    assert (mark["id"], mark["note"], mark["mine"]) == (second, "kept", True)


# ---- the shape of an edit -------------------------------------------------------------------


@pytest.mark.parametrize(("edit", "says"), [
    ({"id": EDGE_NAME, "colour": "green"}, "'colour' is not a key of an edit"),
    ({"delete": True}, "'id' must be a mark's ID"),
    ({"id": EDGE_NAME}, "it changes nothing"),
    ({"id": EDGE_NAME, "delete": False}, "it changes nothing"),
    ({"id": EDGE_NAME, "delete": True, "note": "x"}, "a deletion takes only 'id' and 'page'"),
    ({"id": EDGE_NAME, "adopt": True}, "'adopt' is not a key of an edit"),
    ({"id": EDGE_NAME, "note": "x", "accept_loss": True}, "'accept_loss' is not a key of an edit"),
    ({"id": EDGE_NAME, "delete": "yes"}, "'delete' must be true or false"),
    ({"id": EDGE_NAME, "note": 5}, "'note' must be text"),
    ({"id": EDGE_NAME, "page": 9, "delete": True}, "page 9 is out of range"),
    ("delete it", "an edit must be an object"),
])
def test_the_shape_of_an_edit_is_checked(doc_path, tmp_path, edit, says):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME)
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError, match=f"edit 1: .*{says}" if not says.startswith("page") else says):
        edit_annotations(doc_path, [edit], out)
    assert not os.path.exists(out)


def test_one_mark_in_two_edits_is_refused(doc_path, tmp_path):
    _foreign(doc_path, LINE_ONE, name=EDGE_NAME)
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError, match="is in more than one edit"):
        edit_annotations(doc_path, [{"id": EDGE_NAME, "note": "a"}, {"id": EDGE_NAME, "color": "green"}], out)
    with pytest.raises(ValueError, match="is in more than one edit"):
        edit_annotations(doc_path, [{"id": EDGE_NAME, "page": 1, "note": "a"}, {"id": EDGE_NAME, "delete": True}], out)


def test_no_edits_is_refused(doc_path, tmp_path):
    with pytest.raises(ValueError, match="no edits given"):
        edit_annotations(doc_path, [], str(tmp_path / "out.pdf"))


def test_one_refused_edit_stops_the_others(doc_path, tmp_path):
    held = _ours(doc_path, LINE_ONE)
    out = str(tmp_path / "out.pdf")
    with pytest.raises(ValueError, match="1 of the 2 edits cannot be made, so none was made"):
        edit_annotations(doc_path, [{"id": held, "delete": True}, {"id": "c-nothing", "delete": True}], out)
    assert not os.path.exists(out)


def test_a_restricted_document_is_edited_but_says_so(tmp_path):
    path, out = str(tmp_path / "restricted.pdf"), str(tmp_path / "out.pdf")
    doc = fitz.open()
    doc.new_page(width=612, height=792).insert_text((72, 115), LINE_ONE, fontsize=11)
    doc.save(path)
    doc.close()
    _foreign(path, LINE_ONE, name=EDGE_NAME)
    with fitz.open(path) as doc:
        keep = fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY          # ANNOTATE deliberately absent
        doc.save(path + ".locked", encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="owner", permissions=keep)
    reply = edit_annotations(path + ".locked", [{"id": EDGE_NAME, "delete": True}], out)
    assert reply["deleted"] == [EDGE_NAME]
    assert any("not to annotate" in warning for warning in reply["warnings"])


# ---- a step of M181's batch ---------------------------------------------------------------


def test_apply_edits_sees_what_earlier_steps_did(doc_path, tmp_path):
    """M181 will run several steps on one open document and write once. A later step must find a
    mark as the earlier steps left it: an adopted mark as ours, a deleted one gone."""
    ours = _ours(doc_path, LINE_ONE)
    _foreign(doc_path, LINE_TWO, name=EDGE_NAME)
    vdoc = VirtualDocument.from_path(doc_path)
    try:
        apply_edits(vdoc, [{"id": EDGE_NAME, "note": "first step"}, {"id": ours, "delete": True}])
        outcome = apply_edits(vdoc, [{"id": EDGE_NAME, "color": "pink", "note": "second step"}])
        assert (outcome.adopted, outcome.changed) == ([], [(0, EDGE_NAME)])   # found as ours now
        with pytest.raises(ValueError, match="no mark has this ID"):
            apply_edits(vdoc, [{"id": ours, "note": "gone"}])
        out = str(tmp_path / "out.pdf")
        PyMuPDFEngine().materialize(vdoc, out)
    finally:
        vdoc.close()
    (mark,) = _marks(out)
    assert (mark["id"], mark["color_name"], mark["note"], mark["mine"]) == (EDGE_NAME, "Pink", "second step", True)


def test_a_refused_step_leaves_the_open_document_as_it_was(doc_path):
    """In a batch, a refused step must not leave half its edits in the document the next step sees."""
    ours = _ours(doc_path, LINE_ONE)
    vdoc = VirtualDocument.from_path(doc_path)
    try:
        before = vdoc.page_annotations(0)
        with pytest.raises(ValueError, match="no mark has this ID"):
            apply_edits(vdoc, [{"id": ours, "delete": True}, {"id": "c-nothing", "delete": True}])
        assert vdoc.page_annotations(0) is before
    finally:
        vdoc.close()


def test_a_changed_mark_missing_from_the_written_file_removes_the_file(doc_path, tmp_path, monkeypatch):
    """The read-back is what an agent relies on to edit the same mark again. If it ever fails, the
    file must not be left behind looking like a success."""
    from klarpdf.mcp_bridge import annotation_edits

    held = _ours(doc_path, LINE_ONE)
    out = str(tmp_path / "out.pdf")
    real = annotation_edits.get_annotations

    def without_marks(*args, **kwargs):
        return {**real(*args, **kwargs), "annotations": []}

    monkeypatch.setattr(annotation_edits, "get_annotations", without_marks)
    with pytest.raises(RuntimeError, match="lost the ID of a changed mark"):
        edit_annotations(doc_path, [{"id": held, "note": "x"}], out)
    assert not os.path.exists(out)


# ---- through the server ------------------------------------------------------------------


def test_a_refusal_reaches_the_agent_with_its_reason(doc_path, tmp_path):
    with pytest.raises(ToolError, match="no mark has this ID"):
        asyncio.run(server.call_tool("edit_annotations", {
            "path": doc_path, "out": str(tmp_path / "out.pdf"), "edits": [{"id": "c-nothing", "delete": True}],
        }))
