"""The bridge's redaction tools, ``mark_text``, ``mark_regions`` and ``apply_redactions`` (M217.3).

What an agent sees of them is in ``functional_tests/cases/REDACT.md``. These are the details that no case there
reaches. The core's own tests are in ``test_reports.py``, ``test_marks_in_file.py`` and ``test_redacted_copy.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge.annotations import get_annotations
from klarpdf.mcp_bridge.redaction import _Lists, apply_redactions, mark_regions, mark_text
from klarpdf.mcp_bridge.text_files import tool_texts
from klarpdf.model import redacted_copy
from klarpdf.model.apply_marks import Applied

BOX = [70, 60, 200, 80]


@pytest.fixture
def two_pages(tmp_path):
    """Two pages, each with "WORD" and its number."""
    doc = fitz.open()
    for number in (1, 2):
        doc.new_page().insert_text((72, 72), f"WORD {number}")
    doc.save(tmp_path / "two.pdf")
    return str(tmp_path / "two.pdf")


@pytest.mark.parametrize("in_place", [True, False])
def test_a_redaction_that_fails_its_checks_changes_nothing(two_pages, tmp_path, monkeypatch, in_place):
    marked = tmp_path / "marked.pdf"
    mark_text(two_pages, ["WORD"], str(marked))
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    monkeypatch.setattr(redacted_copy, "apply_marks", lambda _doc, _marks: Applied())   # it removes nothing
    with pytest.raises(ValueError, match=r"checked the new file and removed it again.*still reads text under a mark.*"
                                         "the marks are still there"):
        apply_redactions(str(marked), None if in_place else str(tmp_path / "out.pdf"))
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_a_page_the_second_check_cannot_read_is_named(two_pages, tmp_path):
    with fitz.open(two_pages) as doc:
        doc.xref_set_key(doc[1].xref, "Type", "null")
        doc.save(tmp_path / "odd.pdf")
    reply = mark_text(str(tmp_path / "odd.pdf"), ["WORD", "nothing"], str(tmp_path / "out.pdf"))
    assert reply["texts"][0]["count"] == 2
    assert reply["warnings"] == [
        "The second check could not read page 2. Only KlarPDF looked for the words there."]
    assert "warnings" not in mark_text(two_pages, ["WORD"], str(tmp_path / "out2.pdf"))


@pytest.mark.parametrize(("region", "says"), [
    ({"page": 1, "box": BOX, "pages": [2]}, "'pages': a region has no such key"),   # it marked page 1 alone (#524)
    ({"page": 1, "box": BOX, "boxes": [BOX]}, "Give only one of the two"),
    ({"page": 1, "boxes": "ab"}, "`boxes` is a list"),
    ({"page": 1, "outlines": [[[70, 60], [200, 60], [70, 80], [200, 80]]]}, "in order around it"),   # an hourglass
    ({"page": 1, "outlines": [[70, 60, 200, 80]]}, "four corners, each with two numbers"),
    ({"page": None, "boxes": [], "advice": "Clear it"}, "no place on a page.*The advice for it: Clear it"),
    ({"box": BOX}, "no place on a page"),
    ("page 1", "it is not an object"),
], ids=["unknown key", "two places", "no list", "corners", "no corners", "report", "no page", "text"])
def test_a_region_that_is_not_one_is_refused(two_pages, tmp_path, region, says):
    with pytest.raises(ValueError, match=f"Region 2: .*{says}.* Nothing was written"):
        mark_regions(two_pages, [{"page": 1, "box": BOX}, region], str(tmp_path / "out.pdf"))
    assert [path.name for path in tmp_path.iterdir()] == ["two.pdf"]


def test_a_marked_copy_is_not_its_own_out(two_pages, tmp_path):
    """The file given as ``path`` is never changed, but for a marked copy. So the message for any other file would be
    wrong here."""
    marked = str(tmp_path / "marked.pdf")
    mark_text(two_pages, ["WORD"], marked)
    with pytest.raises(ValueError, match="To change the marked copy, leave `out` out"):
        mark_text(marked, ["2"], marked, overwrite=True)


def test_texts_that_overlap_in_one_call(two_pages, tmp_path):
    """The mark for the longer text is on the shorter one already. A text that is given twice is looked for once."""
    reply = mark_text(two_pages, ["WORD 1", "WORD", "WORD 1"], str(tmp_path / "out.pdf"))
    assert [(one["text"], one["count"], one["already_marked"]) for one in reply["texts"]] == [
        ("WORD 1", 1, 0), ("WORD", 1, 1)]
    assert reply["marks_in_copy"] == 2


def test_a_mark_that_reaches_other_words_names_them(tmp_path):
    """Until another mark is for those words."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((120, 100), "4417", fontsize=12)
    page.insert_text((110, 110), "SECRET", fontsize=24, morph=(fitz.Point(110, 110), fitz.Matrix(30)))   # over it
    doc.save(tmp_path / "a.pdf")

    def also(*texts: str) -> list:
        reply = mark_text(str(tmp_path / "a.pdf"), [*texts], str(tmp_path / "out.pdf"), overwrite=True)
        return [mark.get("also_covers") for one in reply["texts"] for mark in one["marks"]]

    assert also("SECRET") == [["4417"]]
    (tmp_path / "out.pdf").unlink()
    assert also("SECRET", "4417") == [None, None]


def test_the_boxes_of_a_reply_cover_the_mark(two_pages, tmp_path):
    """A box rounded to the nearest number can leave a strip of the mark out. The words of a whole page are cut."""
    with fitz.open(two_pages) as doc:
        for line in range(30):
            doc[0].insert_text((72, 100 + 20 * line), f"line {line} of a page with many words")
        doc.save(tmp_path / "long.pdf")
    reply = mark_regions(str(tmp_path / "long.pdf"), [{"page": 1, "box": [10.006, 10.006, 580.004, 780.004]}],
                         str(tmp_path / "out.pdf"))
    (mark,) = reply["marks"]
    assert mark["boxes"] == [[10.0, 10.0, 580.01, 780.01]]
    assert mark["text"].startswith("WORD 1 line 0 of a page") and mark["text"].endswith(" […]")
    assert len(mark["text"]) < 510


def test_get_annotations_lists_a_redaction_mark(tmp_path):
    """One box for each line, and whether KlarPDF wrote it. The rectangle around a mark on two lines covers other
    words of both."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "The quay is let to Northgate")
    page.insert_text((72, 92), "Stone for ten years")
    page.add_redact_annot((300, 300, 400, 320))
    doc.save(tmp_path / "a.pdf")
    out = str(tmp_path / "out.pdf")
    ((marked,),) = (one["marks"] for one in mark_text(str(tmp_path / "a.pdf"), ["Northgate Stone"], out)["texts"])
    other, ours = sorted(get_annotations(out)["annotations"], key=lambda one: one["mine"])
    assert (other["type"], other["mine"], other["boxes"]) == ("redact", False, [[300, 300, 400, 320]])
    assert (ours["id"], ours["type"], ours["mine"], len(ours["boxes"])) == (marked["id"], "redact", True, 2)
    assert ours["boxes"] == [pytest.approx(box, abs=0.02) for box in marked["boxes"]]


def test_one_long_list_leaves_room_for_the_others():
    """60 characters for three lists: the short one stays whole, and the long ones share the rest."""
    reply: dict = {}
    lists = _Lists(60)
    long, short, longer = ["a" * 6] * 9, ["b" * 6], ["c" * 6] * 90   # 10 characters each, with the marks around them
    for entries, name in ((long, "long"), (short, "short"), (longer, "longer")):
        lists.add(entries, reply, name)
    lists.cut()
    assert (len(long), len(short), len(longer)) == (2, 1, 3)
    assert reply == {"long": 7, "longer": 87}


def test_the_description_says_that_the_file_is_clean():
    """``docs/redaction-scope.md``, decision ``clean-file-in-descriptions``."""
    says = " ".join(tool_texts()["apply_redactions"].description.split())
    for rule in ("written whole", "never added to the end of the old one", "no earlier version", "no part that nothing "
                 "uses any more", "nothing after its end"):
        assert rule in says
