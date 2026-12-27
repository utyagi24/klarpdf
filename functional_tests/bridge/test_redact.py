"""The bridge's cases in functional_tests/cases/REDACT.md: marking words and areas, and applying the marks."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf as fitz
import pytest

from functional_tests import redact_expected as expected
from functional_tests.bridge.conftest import Agent
from functional_tests.bridge.redaction import (
    Marked,
    apply,
    call,
    files_in,
    mark_regions,
    mark_text,
    pictures,
    redaction_marks,
    refused,
    shapes_of,
)
from functional_tests.conftest import fingerprint, only
from functional_tests.letters import PASSWORD, Shape
from functional_tests.letters import pictures as pictures_on
from functional_tests.other_readers import add_redaction_mark
from functional_tests.redact_expected import FLATTENED, INSIDE, REMOVED, SIGNATURE, WITH_ITS_NOTE, Removal, Search
from functional_tests.redacted_file import black_all_over, check_the_rest, every_part, wrong_in
from functional_tests.saved_file import page_reads

CopyPdf = Callable[..., Path]
HARKNESS, ACCOUNT, CLAIM = "Harkness", "5520-1187-0346", "44179902"


def by_case(cases: dict[str, tuple[Search, ...]] | dict[str, tuple[Removal, ...]]) -> list[object]:
    """Each search or removal as a test of its own, tied to its case."""
    return [pytest.param(name, one, marks=pytest.mark.case(name), id=f"{name} {one}")
            for name, several in cases.items() for one in several]


# ---- what a search finds ----------------------------------------------------------------------------


def differences(agent: Agent, path: Path, search: Search, **settings: Any) -> list[str]:
    """Mark the words in a copy, and say how the reply differs from what the search should give."""
    wrong = []

    def check(what: str, got: object, right: object) -> None:
        if got != right:
            wrong.append(f"{search}: {what}: {got!r}, not {right!r}")

    out = path.with_name(f"searched-{len(files_in(path.parent))}.pdf")
    marked = mark_text(agent, path, search.words, out=out, ticked=search.ticked, **settings)
    found = marked.texts[search.words]
    check("how many marks", found.count, sum(search.marks))
    check("the marks in the copy", marked.in_copy - marked.before, sum(search.marks))
    check("whether a file was written", out.exists(), bool(sum(search.marks)))
    if len(found.marks) == found.count and len(search.marks) > 1:
        check("the marks on each page", [mark.page for mark in found.marks],
              [page for page, count in enumerate(search.marks, start=1) for _match in range(count)])
    if len(found.marks) == found.count and search.labels is not None:
        check("the labels", tuple(mark.label for mark in found.marks if mark.label), search.labels)
    if isinstance(search.reports, int):
        check("how many reports", len(found.reports), search.reports)
    elif search.reports is not None:
        check("the reports", [(one["page"], one["kind"], one["advice"], bool(one["boxes"])) for one in found.reports],
              [(right.page, right.kind, expected.ADVICE[right.kind], right.placed) for right in search.reports])
        for one, right in zip(found.reports, search.reports, strict=False):
            if right.text not in one["text"]:
                check("the text of a report", one["text"], right.text)
    left_out, words, pages = found.left_out
    check("what is not included", (left_out, words[:10]), (search.left_out, search.names))
    check("whether it gives the pages of what is not included", bool(pages), bool(left_out))
    check("what the file does not hold", marked.not_found,
          [] if search.marks or search.reports or search.left_out else [search.words])
    return wrong


@pytest.mark.parametrize(("name", "search"), by_case(expected.CASES))
def test_what_a_search_finds(agent: Agent, copy_pdf: CopyPdf, name: str, search: Search) -> None:
    path = copy_pdf(search.pdf)
    before = fingerprint(path)
    wrong = differences(agent, path, search)
    assert not wrong, "\n" + "\n".join(wrong)
    assert fingerprint(path) == before, "the file given changed"
    if name == "REDACT-10":
        found = mark_text(agent, path, search.words, out=path.with_name("again.pdf"), ticked=search.ticked)
        assert len(found.texts[search.words].left_out[1]) == 44, "the reply names all the words"


# ---- what is said before, and what is left after ----------------------------------------------------


def mark(agent: Agent, path: Path, removal: Removal, out: Path) -> Marked:
    """Mark all that the removal has: its texts in one call, and its areas in another."""
    if not removal.finds:
        return mark_regions(agent, path, *removal.regions, out=out)
    words = mark_text(agent, path, *removal.finds, out=out)
    if not removal.regions:
        return words
    areas = mark_regions(agent, out, *removal.regions)
    return Marked(words.texts, words.marks + areas.marks, areas.in_copy, words.before, areas.warnings, [], [], "")


@pytest.mark.parametrize(("name", "removal"), by_case(expected.REMOVALS))
def test_what_the_marks_remove(agent: Agent, copy_pdf: CopyPdf, name: str, removal: Removal) -> None:
    path = copy_pdf(removal.pdf)
    before, out = fingerprint(path), path.with_name("redacted.pdf")
    marked = mark(agent, path, removal, out)
    applied = apply(agent, out)
    wrong = expected.wrong_warnings(marked.warnings, removal)
    if applied.count != marked.in_copy:
        wrong.append(f"{applied.count} marks were applied, and the marked copy had {marked.in_copy}")
    if removal.left_whole is not None and applied.left_whole != removal.left_whole:
        wrong.append(f"{applied.left_whole} shapes were left whole, not {removal.left_whole}")
    wrong += wrong_in(removal, path, out, marked.shapes())
    for search in removal.again:
        wrong += differences(agent, out, search)
    check_the_rest(name, removal, path, out)
    assert not wrong, "\n" + "\n".join(wrong)
    assert applied.checked_with == ["KlarPDF", "PDFium"]
    assert fingerprint(path) == before, "the file given changed"


# ---- the three tools together -----------------------------------------------------------------------


def of_kind(marked: Marked, kind: str) -> list[tuple[str, tuple[int, ...], int]]:
    """What KlarPDF says of one kind: the words, the pages and how many marks."""
    return [(one.names[0], one.pages, one.marks) for one in marked.warnings if one.kind == kind]


def says_claimant(marked: Marked) -> bool:
    """Whether KlarPDF says that the form field "claimant" will be flattened, and no other."""
    said = of_kind(marked, FLATTENED)
    return len(said) == 1 and "claimant" in said[0][0] and said[0][1] == (3,)


def answers(path: Path) -> dict[str, str]:
    """The answers in a form, by the names of the fields."""
    with fitz.open(path) as doc:
        return {field.field_name: field.field_value for page in doc.pages() for field in page.widgets()}


def outline_wrong(agent: Agent, marked: Path, given: Path, page: int, shape: Shape) -> list[str]:
    """Whether a mark is a red outline in the picture of a page, with the words in it as easy to read as before."""
    zoom = 3
    shown, plain_page = (fitz.Pixmap(agent.picture("render_page", path=str(path), page=page, dpi=72 * zoom))
                         for path in (marked, given))
    xs, ys = [x * zoom for x, _y in shape], [y * zoom for _x, y in shape]
    left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)

    def red_near(x: float, y: float) -> bool:
        near = [shown.pixel(int(x) + i, int(y) + j)[:3] for i in range(-zoom, zoom + 1) for j in range(-zoom, zoom + 1)]
        return any(r > 180 and g < 110 and b < 110 for r, g, b in near)

    edges = [(left + (right - left) * step / 10, y) for step in range(11) for y in (top, bottom)]
    edges += [(x, top + (bottom - top) * step / 4) for step in range(5) for x in (left, right)]
    wrong = [f"no red line at {x / zoom:.0f}, {y / zoom:.0f}" for x, y in edges if not red_near(x, y)]
    ink = [(x, y) for x in range(int(left) + 2 * zoom, int(right) - 2 * zoom)
           for y in range(int(top) + zoom, int(bottom) - zoom) if max(plain_page.pixel(x, y)[:3]) < 100]
    kept = [(x, y) for x, y in ink if max(shown.pixel(x, y)[:3]) < 130]
    if len(kept) < 0.9 * len(ink) or not ink:
        wrong.append(f"only {len(kept)} of {len(ink)} dark points of the words still show")
    return wrong


@pytest.mark.case("REDACT-47")
def test_mark_reject_apply_and_look_again(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("settlement.pdf"), tmp_path / "marked.pdf"
    before = fingerprint(path)
    marked = mark_text(agent, path, HARKNESS, out=copy)
    found = marked.texts[HARKNESS]
    assert (found.count, len(found.reports), marked.in_copy, marked.before) == (12, 24, 12, 0)
    assert of_kind(marked, INSIDE) == [("Harknesses", (1,), 1)] and says_claimant(marked)
    assert re.search(r"[Nn]othing (is|has been) removed yet", marked.says) and "apply_redactions" in marked.says

    on_page_1 = [mark for mark in found.marks if mark.page == 1]
    assert len(on_page_1) == 5 == len({mark.id for mark in on_page_1})
    wrong = [said for mark in on_page_1 for said in outline_wrong(agent, copy, path, 1, only(mark.shapes, "shapes"))]
    assert not wrong, "\n" + "\n".join(wrong)

    alone = [only([mark for mark in found.marks if mark.inside == "Harknesses"], "marks in Harknesses"),
             only([mark for mark in found.marks if mark.page == 3], "marks on page 3")]
    applied = apply(agent, copy, reject=[mark.id for mark in alone])
    assert applied.count == 10 and {*applied.rejected} == {mark.id for mark in alone} and not applied.flattened
    assert all(HARKNESS in words for words in applied.rejected.values())
    assert files_in(tmp_path).keys() == {"settlement.pdf", "marked.pdf"} and fingerprint(path) == before

    others = shapes_of(mark for mark in found.marks if mark not in alone)
    wrong = wrong_in(Removal("settlement.pdf", reads=((1, "Neither the Trust nor the Harknesses will speak"),
                                                      (3, "Imogen Harkness"))), path, copy, others)
    assert not wrong, "\n" + "\n".join(wrong)
    assert answers(copy)["claimant"] == "Imogen Harkness" and not redaction_marks(agent, copy)

    again = mark_text(agent, copy, HARKNESS, out=tmp_path / "again.pdf").texts[HARKNESS]
    assert [(mark.page, mark.shapes) for mark in again.marks] == [(mark.page, mark.shapes) for mark in alone]
    assert len(again.reports) == 24


@pytest.mark.case("REDACT-48")
def test_words_and_areas_in_one_marked_copy(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("settlement.pdf"), tmp_path / "marked.pdf"

    def ids() -> list[str]:
        return [mark["id"] for mark in redaction_marks(agent, copy)]

    first = mark_text(agent, path, HARKNESS, CLAIM, out=copy)
    assert [(one.count, len(one.reports)) for one in first.texts.values()] == [(12, 24), (0, 1)]
    [report] = first.texts[CLAIM].reports
    assert (report["kind"], report["page"]) == ("Second check", 3)

    area = mark_regions(agent, copy, report)
    assert only(area.marks, "marks").text == "4 4 1 7 9 9 0 2" and (area.in_copy, area.before) == (13, 12)
    assert files_in(tmp_path).keys() == {"settlement.pdf", "marked.pdf"}
    before = ids()
    assert len(before) == 13 and {mark.id for mark in (*first.marks, *area.marks)} == {*before}

    third = mark_text(agent, copy, ACCOUNT)
    assert (third.texts[ACCOUNT].count, third.in_copy, third.before) == (1, 14, 13) and says_claimant(third)
    assert {*ids()} == {*before, third.marks[0].id}

    fourth = mark_text(agent, copy, HARKNESS, CLAIM)
    of_name, of_claim = fourth.texts[HARKNESS], fourth.texts[CLAIM]
    assert (of_name.count, of_name.already, of_claim.count, len(of_claim.reports)) == (0, 12, 0, 0)
    assert fourth.in_copy == 14 == len(ids())

    assert apply(agent, copy).count == 14
    last = mark_text(agent, copy, HARKNESS, CLAIM, ACCOUNT, out=tmp_path / "again.pdf")
    assert [(one.count, len(one.reports)) for one in last.texts.values()] == [(0, 24), (0, 0), (0, 0)]
    assert not (tmp_path / "again.pdf").exists()


@pytest.mark.case("REDACT-49")
def test_which_file_a_call_may_write(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("settlement.pdf"), tmp_path / "marked.pdf"
    theirs, second, third = copy_pdf("released.pdf"), tmp_path / "second.pdf", tmp_path / "third.pdf"
    mark_text(agent, path, HARKNESS, out=copy)

    refused(tmp_path, r"\bout\b", mark_text, agent, path, HARKNESS)
    refused(tmp_path, r"\bout\b", mark_regions, agent, path, (1, (60, 60, 200, 80)))
    refused(tmp_path, r"never (changed|replaced|overwritten)|the (input|file) itself", mark_text, agent, path, HARKNESS,
            out=path)
    refused(tmp_path, r"never (changed|replaced|overwritten)|the (input|file) itself", mark_text, agent, path, HARKNESS,
            out=path, overwrite=True)
    refused(tmp_path, r"marked copy.*`?path`?.*(no|without) `?out", mark_text, agent, path, "Trust", out=copy)
    refused(tmp_path, r"no (redaction )?marks", apply, agent, path)
    refused(tmp_path, r"another program.*\bout\b", apply, agent, theirs)

    marked, before = fingerprint(copy), fingerprint(path)
    both = mark_text(agent, copy, "Trust", out=second)
    assert both.before == 12 and both.in_copy == 12 + both.texts["Trust"].count > 12
    assert fingerprint(copy) == marked and len(redaction_marks(agent, copy)) == 12

    marked = fingerprint(second)
    assert apply(agent, second, out=third).count == both.in_copy
    assert fingerprint(second) == marked and not redaction_marks(agent, third)
    assert "Trust" not in page_reads(third, 1) and HARKNESS not in page_reads(third, 1)

    assert apply(agent, copy).count == 12
    assert HARKNESS not in page_reads(copy, 1) and "Trust" in page_reads(copy, 1)
    refused(tmp_path, r"\bout\b", mark_text, agent, copy, "Trust")
    assert fingerprint(path) == before


@pytest.mark.case("REDACT-50")
def test_leave_a_mark_of_another_program_alone(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("released.pdf"), tmp_path / "marked.pdf"
    before = fingerprint(path)
    theirs = redaction_marks(agent, path)
    assert len(theirs) == 9 == len({mark["id"] for mark in theirs})
    licence = only([mark for mark in theirs if "417" in mark["snippet"]], "marks on 417")

    marked = mark_text(agent, path, "Holm", out=copy)
    found = marked.texts["Holm"]
    assert (found.count, len(found.reports), marked.in_copy, marked.before) == (1, 1, 10, 9)
    applied = apply(agent, copy, reject=[licence["id"]])
    assert applied.count == 9 and {*applied.rejected} == {licence["id"]} and "417" in applied.rejected[licence["id"]]
    assert re.search(r"licence\D{0,12}417", page_reads(copy, 1)) and not redaction_marks(agent, copy)
    wrong = [f"{words} is still there" for words in ("Varn", "Quay", "Brandt", "DearMrHolm")
             if words in page_reads(copy, 1) + page_reads(copy, 2)]
    assert not wrong and "(b)(6)" in page_reads(copy, 1)

    out = tmp_path / "all.pdf"
    assert apply(agent, path, out=out).count == 9 and fingerprint(path) == before
    assert not redaction_marks(agent, out) and "417" not in page_reads(out, 1)


@pytest.mark.case("REDACT-51")
def test_calls_that_cannot_be_right(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, page_3, out = copy_pdf("settlement.pdf"), copy_pdf("page-content.pdf"), tmp_path / "out.pdf"
    refused(tmp_path, r"text", mark_text, agent, path, out=out)
    refused(tmp_path, r"\b2\b|second", mark_text, agent, path, HARKNESS, "", out=out)
    refused(tmp_path, r"\b1\b|first", mark_text, agent, path, "   ", HARKNESS, out=out)
    refused(tmp_path, r"\b4 pages", mark_text, agent, path, HARKNESS, out=out, pages=[9])
    good = (1, (60, 60, 200, 80))
    refused(tmp_path, r"(\b2\b|second).*\b4 pages", mark_regions, agent, path, good, (9, good[1]), good, out=out)
    refused(tmp_path, r"empty", mark_regions, agent, path, (1, (200, 60, 60, 80)), out=out)
    refused(tmp_path, r"empty", mark_regions, agent, path, (1, (60, 60, 60, 80)), out=out)
    refused(tmp_path, r"four numbers|4 numbers", mark_regions, agent, path, {"page": 1, "box": [60, 60, 200]}, out=out)
    refused(tmp_path, r"outside the page.*Sanitize", mark_regions, agent, page_3, (3, (620, 100, 780, 200)), out=out)

    copy = tmp_path / "marked.pdf"
    marks = mark_text(agent, path, HARKNESS, out=copy).marks
    refused(tmp_path, r"no-such-mark", apply, agent, copy, reject=[marks[0].id, "no-such-mark"])
    refused(tmp_path, r"nothing.*redacted", apply, agent, copy, reject=[mark.id for mark in marks])
    refused(tmp_path, r"redaction marks.*not applied.*apply_redactions", call, agent, "flatten", path=copy, out=out)


@pytest.mark.case("REDACT-52")
def test_thousands_of_marks(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("long-report.pdf"), tmp_path / "marked.pdf"
    marked = mark_text(agent, path, "the", out=copy)
    found = marked.texts["the"]
    assert found.count == 4164 == marked.in_copy and 0 < len(found.marks) < 4164
    assert "get_annotations" in marked.says, "the reply says how to read the others"
    assert [(words, marks) for words, _pages, marks in of_kind(marked, INSIDE)] == [("weather", 147)]

    on_19 = redaction_marks(agent, copy, pages=[19])
    assert len(on_19) == 150
    assert apply(agent, copy, reject=[on_19[0]["id"]]).count == 4163
    left = mark_text(agent, copy, "the", out=tmp_path / "again.pdf")
    assert [mark.page for mark in left.marks] == [19] and left.in_copy == 1
    with fitz.open(path) as old, fitz.open(copy) as new:
        said, says = ([len(re.findall(word, page.get_text())) for page in doc.pages()]
                      for doc, word in ((old, "weather"), (new, r"wea\s*r\b")))
    assert said == says and sum(said) == 147


# ---- pictures ----------------------------------------------------------------------------------------


@pytest.mark.case("REDACT-53")
def test_where_each_picture_is(agent: Agent, copy_pdf: CopyPdf) -> None:
    for name, pages in (("survey.pdf", [2, 3]), ("annual-report.pdf", [2] * 4), ("settlement.pdf", [4, 4]),
                        ("scanned-letter.pdf", [1, 2, 3, 4])):
        path = copy_pdf(name)
        found = pictures(agent, path)
        assert [one["page"] for one in found] == pages, name
        for one in found:
            assert [place for place in pictures_on(path, one["page"]) if place in fitz.Rect(one["box"])
                    and fitz.Rect(one["box"]) in place + (-1, -1, 1, 1)], f"{name}: no picture is at {one}"
        assert [one["same_picture_on"] for one in found] == ([[3], [2]] if name == "survey.pdf" else [[]] * len(pages))


@pytest.mark.case("REDACT-53")
def test_a_whole_picture_goes(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("survey.pdf"), tmp_path / "one.pdf"
    second, third = pictures(agent, path)
    marked = mark_regions(agent, path, second, out=copy)
    assert of_kind(marked, expected.OTHER_PAGES) == [("also on page 3", (2,), 1)] and of_kind(marked, SIGNATURE)
    apply(agent, copy)
    wrong = wrong_in(Removal("survey.pdf"), path, copy, marked.shapes())
    assert not wrong, "\n" + "\n".join(wrong)
    assert black_all_over(copy, 2, second["box"]), "a strip of the photograph still shows"
    left = only(pictures(agent, copy), "pictures")
    assert (left["page"], left["box"]) == (3, third["box"])

    both = tmp_path / "both.pdf"
    mark_regions(agent, path, second, third, out=both)
    apply(agent, both)
    assert not pictures(agent, both)
    held = every_part(both)
    assert not [part for part in (b"/Subtype/Image", b"Exif", b"LM 417") if part in held.replace(b" /", b"/")]
    assert not differences(agent, both, Search("both.pdf", "LM 417"))

    letter, page_4 = copy_pdf("scanned-letter.pdf"), tmp_path / "letter.pdf"
    entry = pictures(agent, letter)[3]
    marked = mark_regions(agent, letter, entry, out=page_4)
    apply(agent, page_4)
    wrong = wrong_in(Removal("scanned-letter.pdf", gone=("5520-9",)), letter, page_4, marked.shapes())
    assert not wrong, "\n" + "\n".join(wrong)
    assert black_all_over(page_4, 4, entry["box"]) and not page_reads(page_4, 4)


# ---- the marked copy is changed ----------------------------------------------------------------------


@pytest.mark.case("REDACT-54")
def test_pages_are_moved_before_the_marks_are_applied(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path = copy_pdf("long-report.pdf")
    copy, moved, turned = (tmp_path / name for name in ("marked.pdf", "moved.pdf", "turned.pdf"))
    marked = mark_text(agent, path, "heron", out=copy)
    assert [mark.page for mark in marked.marks] == [4, 9, 9, 17, 21, 28]
    call(agent, "organize_pages", path=copy, pages=[21, "1-9", "9-20", "22-27", "29-30"], out=moved)
    call(agent, "rotate", path=moved, degrees=90, pages=[19], out=turned)
    assert [mark["page"] for mark in redaction_marks(agent, turned)] == [1, 5, 10, 10, 11, 11, 19]
    assert apply(agent, turned).count == 7
    assert not differences(agent, turned, Search("turned.pdf", "heron"))


@pytest.mark.case("REDACT-54")
def test_a_field_under_a_mark_cannot_be_filled_in(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    out, filled = tmp_path / "out.pdf", tmp_path / "filled.pdf"

    def fill(path: Path, to: Path, **values: str) -> None:
        call(agent, "fill_form", path=path, values=values, out=to)

    copy = tmp_path / "marked.pdf"
    mark_text(agent, copy_pdf("settlement.pdf"), HARKNESS, out=copy)
    refused(tmp_path, r"claimant.*redaction mark", fill, copy, out, claimant="Imogen Alexandra Harkness")
    fill(copy, filled, payee="The solicitor")
    shown = {field["name"]: field["value"] for field in call(agent, "get_form_fields", path=filled)["fields"]}
    assert shown["payee"] == "The solicitor" and len(redaction_marks(agent, filled)) == 12

    form = copy_pdf("berth-form.pdf")
    fields = call(agent, "get_form_fields", path=form)["fields"]
    on_2 = only([field for field in fields if (field["name"], field["page"]) == ("applicant", 2)], "fields on page 2")
    copy = tmp_path / "berth.pdf"
    mark_regions(agent, form, on_2, out=copy)
    refused(tmp_path, r"applicant.*redaction mark.*page 2", fill, copy, out, applicant="Imogen Harkness")

    boat, theirs = only([field for field in fields if field["name"] == "boat"], "boat"), tmp_path / "theirs.pdf"
    add_redaction_mark(form, theirs, page=boat["page"], at=boat["rect"])
    refused(tmp_path, r"boat.*redaction mark", fill, theirs, out, boat="Meridian Dawn")
    without = tmp_path / "without.pdf"
    mark = only(redaction_marks(agent, theirs), "marks")
    call(agent, "edit_annotations", path=theirs, edits=[{"id": mark["id"], "delete": True}], out=without)
    fill(without, out, boat="Meridian Dawn")
    assert answers(out)["boat"] == "Meridian Dawn"


@pytest.mark.case("REDACT-55")
def test_a_file_with_a_password(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = tmp_path / "locked.pdf", tmp_path / "marked.pdf"
    with fitz.open(copy_pdf("settlement.pdf")) as doc:
        doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="the owner's", user_pw=PASSWORD,
                 permissions=~fitz.PDF_PERM_COPY)
    refused(tmp_path, "password", mark_text, agent, path, HARKNESS, out=copy)
    marked = mark_text(agent, path, HARKNESS, CLAIM, out=copy, password=PASSWORD)
    assert marked.texts[HARKNESS].count == 12
    assert [one["kind"] for one in marked.texts[CLAIM].reports] == ["Second check"]
    refused(tmp_path, "password", apply, agent, copy)
    assert apply(agent, copy, password=PASSWORD).count == 12
    with fitz.open(copy) as doc:
        assert doc.needs_pass and doc.authenticate(PASSWORD)
        assert not doc.permissions & fitz.PDF_PERM_COPY and doc.permissions & fitz.PDF_PERM_PRINT
    assert not differences(agent, copy, Search("marked.pdf", HARKNESS, reports=24), password=PASSWORD)


@pytest.mark.case("REDACT-56")
def test_several_texts_on_one_page(agent: Agent, copy_pdf: CopyPdf, tmp_path: Path) -> None:
    path, copy = copy_pdf("settlement.pdf"), tmp_path / "marked.pdf"
    marked = mark_text(agent, path, HARKNESS, ACCOUNT, "Rosalind", out=copy, pages=[2])
    assert marked.pages == [2] and marked.not_found == ["Rosalind"]
    assert [(words, one.count, len(one.reports)) for words, one in marked.texts.items()] == [
        (HARKNESS, 4, 8), (ACCOUNT, 1, 0), ("Rosalind", 0, 0)]
    assert [one["page"] for one in marked.texts[HARKNESS].reports] == [2] + [None] * 7
    assert {mark.page for mark in marked.marks} == {2}

    assert apply(agent, copy).count == 5
    wrong = wrong_in(Removal("settlement.pdf"), path, copy, marked.shapes())
    assert not wrong, "\n" + "\n".join(wrong)
    again = mark_text(agent, copy, HARKNESS, ACCOUNT, out=tmp_path / "again.pdf", pages=[2])
    assert not again.marks and all(HARKNESS in page_reads(copy, page) for page in (1, 3, 4))


# ---- what other tools give ---------------------------------------------------------------------------


def region_from(agent: Agent, path: Path, tool: str, words: str) -> dict[str, Any]:
    """The one thing in a tool's reply that has these words, just as it is."""
    if tool == "search":
        return only(call(agent, tool, path=path, query=words)["hits"], words)
    several = {"get_annotations": "annotations", "get_form_fields": "fields", "get_links": "links"}[tool]
    return only([one for one in call(agent, tool, path=path)[several]
                 if words in (one.get("name"), one.get("note"), one.get("text"))], words)


@pytest.mark.case("REDACT-57")
@pytest.mark.parametrize(("pdf", "tool", "words"), [
    ("annotations.pdf", "get_annotations", "Ask Priya about the NOTEWORD figure."),
    ("annotations.pdf", "search", "REMARKWORD"),
    ("settlement.pdf", "get_form_fields", "witness"),
    ("whole-file.pdf", "get_links", "click here"),
    ("phrases.pdf", "search", "SAMPLE"),
], ids=("a comment", "a highlight", "a form field", "a link", "a slanted word"))
def test_what_other_tools_give(agent: Agent, copy_pdf: CopyPdf, pdf: str, tool: str, words: str) -> None:
    path = copy_pdf(pdf)
    out = path.with_name("marked.pdf")
    region = region_from(agent, path, tool, words)
    marked = mark_regions(agent, path, region, out=out)
    assert only(marked.marks, "marks").page == region["page"]
    applied = apply(agent, out)
    held = every_part(out)
    if tool == "get_annotations":
        said = [about for about, _pages, _marks in of_kind(marked, REMOVED)]
        assert len(said) == 2 and words in said[0] and "The REPLYWORD figure is right." in said[1], said
        assert len(applied.removed) == 2 and not [word for word in (b"NOTEWORD", b"REPLYWORD") if word in held]
    elif words == "REMARKWORD":
        assert "REMARKWORD" in only(of_kind(marked, WITH_ITS_NOTE), "highlights")[0]
        assert b"REMARKWORD" not in held and "MARKEDWORD" not in page_reads(out, region["page"])
    elif tool == "get_form_fields":
        assert len(applied.flattened) == 1 and "witness" not in answers(out)
        assert b"Priya Nair" not in held and "PriyaNair" not in page_reads(out, region["page"])
    elif tool == "get_links":
        assert b"LINKWORD" not in held and "clickhere" not in page_reads(out, region["page"])
    else:
        removal = Removal(pdf, gone=("SAMPLE",), reads=(
            (3, "John Smith, account 441\u2587"), (3, "John Smith, \u2587"), (3, "Joh\u2587-5531")))
        wrong = wrong_in(removal, path, out, marked.shapes())
        assert not wrong, "\n" + "\n".join(wrong)
