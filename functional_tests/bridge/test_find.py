"""The bridge's cases in functional_tests/cases/FIND.md: finding text with ``search``."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz
import pytest

from functional_tests import find_expected as expected
from functional_tests.bridge.conftest import Agent
from functional_tests.conftest import fingerprint, only
from functional_tests.find_expected import FORM_FIELD, MATCH_CASE, NO_LETTERS, WHOLE_WORDS, Matches, Row
from functional_tests.letters import (
    Shape,
    box,
    drawings,
    in_column,
    letters_under,
    line_at,
    pictures,
    plain,
    same_place,
    tilted_word,
)

CopyPdf = Callable[..., Path]
BOTH = (MATCH_CASE, WHOLE_WORDS)


@dataclass(frozen=True)
class Hit:
    """One hit of the ``search`` tool, as the agent reads it."""

    page: int
    text: str
    #: Its labels, such as "Text box, Covered text", as List All in the app writes them.
    label: str | None
    boxes: list[fitz.Rect]
    #: The corners of each tilted shape, if the hit gives any.
    outlines: list[Shape]
    #: The letters its boxes cover, without spaces.
    covers: str


def find(agent: Agent, path: Path, search: str, ticked: tuple[str, ...] = ()) -> list[Hit]:
    """Call ``search``, and give its hits. An option is sent only when it is ticked."""
    options = {}
    if MATCH_CASE in ticked:
        options["match_case"] = True
    if WHOLE_WORDS in ticked:
        options["whole_words"] = True
    reply = agent.call("search", path=str(path), query=search, **options)
    hits = []
    for hit in reply["hits"]:
        covers = letters_under(path, hit["page"], [box(*b) for b in hit["boxes"]])
        hits.append(Hit(hit["page"], hit["snippet"], ", ".join(hit["labels"]) or None,
                        [fitz.Rect(b) for b in hit["boxes"]], hit.get("outlines", []), covers))
    assert reply["count"] == len(hits)
    return hits


def differences(agent: Agent, path: Path, rows: Sequence[Row]) -> list[str]:
    """Search for each row, and say how the reply differs from it."""
    wrong = []
    for row in rows:
        hits = find(agent, path, row.search, row.ticked)
        if len(hits) != row.matches:
            wrong.append(f"{row}: {len(hits)} hits, not {row.matches}")
        for hit in hits if row.matches else ():
            if hit.label != row.label:
                wrong.append(f"{row}: the label is {hit.label!r}, not {row.label!r}")
            if row.text is not None and hit.text != row.text:
                wrong.append(f"{row}: the snippet is {hit.text!r}, not {row.text!r}")
            if row.covers != NO_LETTERS and hit.covers != plain(row.covers or row.search):
                wrong.append(f"{row}: the boxes cover {hit.covers!r}, not {plain(row.covers or row.search)!r}")
            if not hit.boxes:
                wrong.append(f"{row}: the hit has no box")
    return wrong


def no_differences(agent: Agent, path: Path, rows: Sequence[Row]) -> None:
    wrong = differences(agent, path, rows)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-01")
def test_one_phrase_with_each_option(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("phrases.pdf")
    for search, ticked, found in expected.FIND_01:
        hits = find(agent, path, search, ticked)
        texts = [hit.text for hit in hits]
        right = [expected.FAST_CARS[n - 1] for n in found]
        assert len(texts) == len(right), f"{search}, {ticked}: {texts}"
        assert all(piece in text for piece, text in zip(right, texts, strict=True)), f"{search}, {ticked}: {texts}"
        assert {hit.covers.lower() for hit in hits} == {"fastcar"}, f"{search}, {ticked}"
        assert {hit.label for hit in hits} == {None}
    assert len(find(agent, path, "car fast")) == 1
    assert [len(hit.boxes) for hit in find(agent, path, "fast car")] == [1, 1, 1, 2, 1], "the fourth has two boxes"


@pytest.mark.case("FIND-02")
def test_extra_spaces_make_no_difference(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("phrases.pdf")
    counts = [len(find(agent, path, row.search, row.ticked)) for row in expected.FIND_02]
    assert counts == [row.matches for row in expected.FIND_02], "with Whole words off, then on"


@pytest.mark.case("FIND-03")
def test_split_words_and_joined_letters(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("words.pdf")
    wrong = []
    for row in expected.FIND_03_WORDS:
        hits = find(agent, path, row.search, row.ticked)
        if len(hits) != row.matches:
            wrong.append(f"{row}: {len(hits)} hits, not {row.matches}")
        for hit in hits:
            if hit.covers.replace("-", "") != (row.covers or row.search).replace("-", ""):
                wrong.append(f"{row}: the boxes cover {hit.covers!r}")
            if row.search in expected.ON_TWO_LINES and len(hit.boxes) != 2:
                wrong.append(f"{row}: the hit has {len(hit.boxes)} boxes, not one on each line")
    wrong += differences(agent, copy_pdf("phrases.pdf"), expected.FIND_03_PHRASES)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-04")
def test_a_match_in_two_sizes_shows_its_line_once(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("phrases.pdf"), expected.FIND_04)


@pytest.mark.case("FIND-05")
def test_letters_that_do_not_show_do_not_make_a_word_longer(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = differences(agent, copy_pdf("phrases.pdf"), expected.FIND_05_PHRASES)
    wrong += differences(agent, copy_pdf("page-content.pdf"), expected.FIND_05_PAGE_CONTENT)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-06")
def test_a_word_at_an_angle_on_a_turned_page(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("phrases.pdf")
    before = fingerprint(path)
    names = find(agent, path, "John Smith", BOTH)
    assert [(hit.page, hit.covers) for hit in names] == [(3, "JohnSmith")] * 3
    assert len({round(hit.boxes[0].x0) for hit in names}) == 3, "one on each line"

    sample = only(find(agent, path, "SAMPLE", BOTH), "a hit for SAMPLE")
    assert (sample.page, sample.text) == (3, "SAMPLE")
    outline = only(sample.outlines, "a tilted shape in the hit")
    assert same_place(outline, tilted_word(path, 3, "SAMPLE")), "the tilted shape covers only the word"
    assert fingerprint(path) == before, "the file is unchanged"


@pytest.mark.case("FIND-14")
def test_a_header_every_page_shares(agent: Agent, copy_pdf: CopyPdf) -> None:
    hits = find(agent, copy_pdf("long-report.pdf"), "Meridian")
    assert [(hit.page, hit.covers) for hit in hits] == [(n, "Meridian") for n in range(1, 31)]


@pytest.mark.case("FIND-15")
def test_text_hidden_by_how_it_is_drawn(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("page-content.pdf")
    wrong = differences(agent, path, expected.FIND_15)
    for word, beside in expected.FIND_15_NO_SIZE:
        line = line_at(path, 1, beside)
        for hit in find(agent, path, word):
            if hit.page != 1 or not line.y0 - 4 <= (hit.boxes[0].y0 + hit.boxes[0].y1) / 2 <= line.y1 + 4:
                wrong.append(f"{word}: its box is not on its line")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-16")
def test_invisible_characters_inside_a_word(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("page-content.pdf"), expected.FIND_16)


@pytest.mark.case("FIND-17")
def test_covered_text(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("page-content.pdf"), expected.FIND_17)


@pytest.mark.case("FIND-18")
def test_text_cut_off_and_text_that_runs_off_the_page(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("page-content.pdf"), expected.FIND_18)


@pytest.mark.case("FIND-20")
def test_scans_pictures_and_drawn_shapes(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("page-content.pdf"), expected.FIND_20)


@pytest.mark.case("FIND-21")
def test_layers_that_are_on_and_off(agent: Agent, copy_pdf: CopyPdf) -> None:
    hits = find(agent, copy_pdf("layers.pdf"), "WORD")
    assert {hit.text: hit.label for hit in hits} == expected.FIND_21
    assert [hit.covers for hit in hits] == ["WORD"] * 5


@pytest.mark.case("FIND-22")
def test_text_given_to_screen_readers(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("screen-reader.pdf")
    wrong = differences(agent, path, expected.FIND_22)
    signature = drawings(path)[0]
    if not any((b + (-1, -1, 1, 1)).contains(signature) for hit in find(agent, path, "Smith") for b in hit.boxes):
        wrong.append("Smith: no box covers the whole signature")
    found = [(hit.covers, hit.label) for hit in find(agent, path, "WORD")]
    if sorted(found, key=str) != sorted(expected.FIND_22_WORD, key=str):
        wrong.append(f"WORD: {found}")

    path = copy_pdf("settlement.pdf")
    signature = box(*pictures(path, page=4)[-1])
    last = find(agent, path, "Imogen Harkness")[-1]
    places = [same_place(box(*b), signature) for b in last.boxes]
    if (last.page, last.label, places) != (4, "Screen-reader text", [True]):
        wrong.append(f"Imogen Harkness: the last match is {last}, and the signature is {signature}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-23")
def test_comments_and_the_notes_of_highlights(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("annotations.pdf")
    wrong = differences(agent, path, expected.FIND_23)
    icon = fitz.Rect(330, 98, 346, 114)  # where the page shows the sticky note
    for word in ("NOTEWORD", "REPLYWORD"):
        for hit in find(agent, path, word):
            if max(abs(a - b) for a, b in zip(hit.boxes[0], icon, strict=True)) > 1:
                wrong.append(f"{word}: its box is {hit.boxes[0]}, not the note's icon")
    echoes = [(hit.covers, hit.label) for hit in find(agent, path, "ECHOWORD")]
    if echoes != [("ECHOWORD", label) for label in expected.FIND_23_ECHO]:
        wrong.append(f"ECHOWORD: {echoes}")
    wrong += differences(agent, copy_pdf("inspection.pdf"), expected.FIND_23_RING)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-24")
def test_text_boxes_stamps_and_marks_that_cover_text(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("annotations.pdf"), expected.FIND_24)


@pytest.mark.case("FIND-25")
def test_form_fields(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("form-fields.pdf")
    hits = find(agent, path, "WORD")
    assert sorted((hit.page, hit.text) for hit in hits) == expected.FIND_25_WORD
    assert {hit.label for hit in hits} == {FORM_FIELD}
    no_differences(agent, path, expected.FIND_25)


@pytest.mark.case("FIND-27")
def test_the_options_work_on_every_kind_of_match(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = []
    for name, rows in expected.FIND_27.items():
        wrong += differences(agent, copy_pdf(name), rows)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-29")
def test_words_in_the_file_that_find_leaves_alone(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = differences(agent, copy_pdf("whole-file.pdf"), expected.FIND_29_WHOLE_FILE)
    wrong += differences(agent, copy_pdf("screen-reader.pdf"), expected.FIND_29_SCREEN_READER)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-30")
def test_more_matches_than_one_reply_holds(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = str(copy_pdf("long-report.pdf"))
    settings = agent.settings_of("search")
    wrong = []
    for query, whole_words, total in (("e", False, 14095), ("the", True, 4017)):
        reply = agent.call("search", path=path, query=query, whole_words=whole_words)
        assert (reply["count"], len(reply["hits"])) == (500, 500), query
        assert (reply["truncated"], reply["total_matches"]) == (True, total), query
        note = reply["note"]
        assert "narrow" in note.lower(), f"{query}: it says how to narrow the search: {note}"
        named = set(re.findall(r"`(\w+)`", note)) - {"search"}
        if "pages" in note:
            named.add("pages")
        if named - settings:
            wrong.append(f"{query}: it names {sorted(named - settings)}, which search does not have: {note}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-31")
def test_where_a_word_ends(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("words.pdf")
    assert [hit.text for hit in find(agent, path, "ZX4471")] == list(expected.FIND_31), "without whole_words"
    hits = find(agent, path, "ZX4471", (WHOLE_WORDS,))
    assert [hit.text for hit in hits] == [form for form, whole in expected.FIND_31.items() if whole]
    assert [hit.covers for hit in hits] == ["ZX4471"] * 8, "each covers ZX4471 only"
    smiths = find(agent, path, "Smith", (WHOLE_WORDS,))
    assert [(hit.page, "Smith-" in hit.text) for hit in smiths] == [(1, True)] * 2


@pytest.mark.case("FIND-32")
def test_straight_quotes_and_curly_ones(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("words.pdf")
    wrong = []
    for ticked, searches in expected.FIND_32_STEPS:
        for search, lines in searches.items():
            hits = find(agent, path, search, ticked)
            if [hit.text for hit in hits] != list(lines):
                wrong.append(f"{search!r} with {ticked}: it finds {[hit.text for hit in hits]}, not {list(lines)}")
            covers = {hit.covers.translate(expected.STRAIGHT) for hit in hits}
            if covers != ({search.translate(expected.STRAIGHT)} if lines else set()):
                wrong.append(f"{search!r} with {ticked}: the boxes cover {covers}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-33")
def test_paragraphs_columns_and_backgrounds(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("annual-report.pdf")
    no_differences(agent, path, expected.FIND_33)
    over_both = find(agent, path, "tidal barrier commission")[1].boxes
    assert len(over_both) > 1 and over_both[0].x1 < min(b.x0 for b in over_both[1:]), "it covers both columns"


@pytest.mark.case("FIND-34")
def test_pictures_over_part_of_the_words(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("annual-report.pdf"), expected.FIND_34)


@pytest.mark.case("FIND-35")
def test_tables(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("tables.pdf")
    no_differences(agent, path, expected.FIND_35)
    for search, lines in expected.FIND_35_LINES.items():
        hit = only(find(agent, path, search), f"a hit for {search}")
        assert len(hit.boxes) == lines, f"{search} has a box on each of its lines"
    [heading] = only(find(agent, path, "Waiting list"), "a hit for Waiting list").boxes
    assert heading.height > heading.width, "its heading is turned on its side"
    for row in (expected.FIND_35_ROW, expected.FIND_35_HEADINGS):
        hit = only(find(agent, path, "\n".join(row)), f"a hit for the row of {row[0]}")
        assert hit.covers == plain("".join(row)) and len(hit.boxes) == len(row)
    assert [b.height > b.width for b in hit.boxes] == expected.FIND_35_TURNED


@pytest.mark.case("FIND-36")
def test_a_scanned_letter(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("scanned-letter.pdf")
    for search, found in expected.FIND_36.items():
        hits = find(agent, path, search)
        assert [(hit.page, hit.label) for hit in hits] == list(found.items()), search
        assert {hit.covers for hit in hits} == {plain(search)}, search


@pytest.mark.case("FIND-37")
def test_accents_dashes_and_other_alphabets(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("annual-report.pdf"), expected.FIND_37 + expected.FIND_37_MATCH_CASE)


@pytest.mark.case("FIND-38")
def test_a_heading_with_its_letters_spaced_out(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("annual-report.pdf"), expected.FIND_38)


@pytest.mark.case("FIND-39")
def test_text_that_runs_on_from_a_drawing(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("lease.pdf")
    wrong = differences(agent, path, expected.FIND_39)
    capital, _ring, signature, *_seal = drawings(path)
    for search, drawing in (("Once a year", capital), ("landlord: John Smith", signature)):
        if not any((b + (-1, -1, 1, 1)).contains(drawing) for hit in find(agent, path, search) for b in hit.boxes):
            wrong.append(f"{search}: no box covers the whole drawing")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-40")
def test_a_word_that_starts_with_a_large_letter(agent: Agent, copy_pdf: CopyPdf) -> None:
    for name, rows in expected.FIND_40.items():
        path = copy_pdf(name)
        no_differences(agent, path, rows)
        (hit,) = find(agent, path, rows[0].search, rows[0].ticked)
        assert len(hit.boxes) == 2, "one for the large letter, and one for the rest"


@pytest.mark.case("FIND-41")
def test_a_spaced_out_heading_with_two_letters_close_together(agent: Agent, copy_pdf: CopyPdf) -> None:
    no_differences(agent, copy_pdf("settlement.pdf"), expected.FIND_41)


def not_as_expected(agent: Agent, path: Path, right: Matches, *ticked: tuple[str, ...]) -> list[str]:
    """Search for each of ``right``, with each set of options, and say where the text and the labels differ."""
    wrong = []
    for options in ticked:
        for search, matches in right.items():
            hits = [(hit.text, hit.label) for hit in find(agent, path, search, options)]
            if hits != matches:
                wrong.append(f"{search!r} with {options}: {hits}, not {matches}")
    return wrong


@pytest.mark.case("FIND-42")
def test_text_over_text_of_the_same_size(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(agent, copy_pdf("overlaps.pdf"), expected.FIND_42, ())
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-43")
def test_large_and_small_text_over_each_other(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("overlaps.pdf")
    wrong = not_as_expected(agent, path, expected.FIND_43, (MATCH_CASE,), BOTH)
    for search in expected.FIND_43:
        for hit in find(agent, path, search, (MATCH_CASE,)):
            if not same_place(box(*only(hit.boxes, f"a box for {search}")), box(*line_at(path, 2, search))):
                wrong.append(f"{search!r}: its box is {hit.boxes}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-44")
def test_text_over_text_in_another_direction(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("overlaps.pdf")
    wrong = not_as_expected(agent, path, expected.FIND_44, BOTH)
    for search in ("CHECKED", "UPWARD"):
        hit = only(find(agent, path, search, BOTH), search)
        if hit.outlines or not same_place(box(*hit.boxes[0]), box(*line_at(path, 3, search))):
            wrong.append(f"{search}: its box is {hit.boxes}, and its outlines {hit.outlines}")
    received = only(find(agent, path, "RECEIVED", BOTH), "RECEIVED")
    if not same_place(only(received.outlines, "a slanted shape"), tilted_word(path, 3, "RECEIVED")):
        wrong.append(f"RECEIVED: its outlines are {received.outlines}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-45")
def test_a_word_printed_twice_to_look_bold(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(agent, copy_pdf("overlaps.pdf"), expected.FIND_45, (MATCH_CASE,), BOTH)
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-46")
def test_a_line_drawn_in_pieces(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("pieces.pdf")
    wrong = not_as_expected(agent, path, expected.FIND_46, BOTH)
    for search in expected.FIND_46:
        for hit in find(agent, path, search, BOTH):   # the letters are in the order the file draws them
            if len(hit.boxes) != 1 or sorted(hit.covers) != sorted(plain(search)):
                wrong.append(f"{search!r}: its boxes {hit.boxes} cover {hit.covers!r}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-47")
def test_a_short_word_drawn_backwards(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(agent, copy_pdf("pieces.pdf"), expected.FIND_47, ())
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-48")
def test_text_written_from_top_to_bottom(agent: Agent, copy_pdf: CopyPdf) -> None:
    path = copy_pdf("downwards.pdf")
    wrong = not_as_expected(agent, path, expected.FIND_48, (MATCH_CASE,))
    for search, place in expected.FIND_48_PLACES.items():
        boxes = find(agent, path, search, (MATCH_CASE,))[0].boxes
        if len(boxes) != 1 or not in_column(box(*boxes[0]), place):
            wrong.append(f"{search!r}: its boxes are {boxes}")
    assert not wrong, "\n" + "\n".join(wrong)


@pytest.mark.case("FIND-50")
def test_text_boxes_stamps_and_fields_that_do_not_show(agent: Agent, copy_pdf: CopyPdf) -> None:
    wrong = not_as_expected(agent, copy_pdf("two-labels.pdf"), expected.FIND_50, ())
    assert not wrong, "\n" + "\n".join(wrong)
