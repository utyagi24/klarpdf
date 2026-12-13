"""Search and extract_text read the letters the page shows (M209, #579). The bridge's side, and the
core's.

Each page of ``replaced_doc`` is a shape from the owner's test folder: a tag's replacement text for
letters the page shows, a letter whose font says nothing about it, a look-alike letter, a joined
"fi", an invisible copy of a drawn line, and a scan's recognised text. The app's side is
``test_search_shown_letters.py``.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge.queries import extract_text, search
from klarpdf.model.page_text import PageText
from klarpdf.model.shown_letters import read_page, read_replacement, shown_text, shown_words
from tests.conftest import LETTER_FOR_LETTER, NOTICE, SCAN_LINES, copy_rule_doc, replaced_doc, tagged_replacement_doc


@pytest.fixture(scope="module")
def replaced_pdf(tmp_path_factory) -> str:
    path = str(tmp_path_factory.mktemp("m209") / "replaced.pdf")
    replaced_doc().save(path)
    return path


@pytest.fixture(scope="module")
def copy_rule_pdf(tmp_path_factory) -> str:
    path = str(tmp_path_factory.mktemp("m209") / "copy_rule.pdf")
    copy_rule_doc().save(path)
    return path


def _found(path: str, query: str, **options: bool) -> list[tuple[int, bool, str | None, bool, str]]:
    """Each hit's page, whether it is invisible and why, whether it partly shows, and its snippet."""
    return [(hit["page"], hit["invisible"], hit["invisible_reason"], hit["partly_shown"], hit["snippet"])
            for hit in search(path, query, **options)]


def test_search_finds_the_letters_the_page_shows(replaced_pdf):
    """#579: "No. US" was not found, because the reading held "Number United States" instead."""
    assert _found(replaced_pdf, "No. US", whole_words=True) == [
        (1, False, None, False, "Patent No. US 8,301,530B2.")]


def test_a_match_only_the_replacement_text_holds_is_not_drawn(replaced_pdf):
    """#579: "United States" was found as shown, with a blank snippet and a box of no width. It is in
    the file, so search still finds it, and calls it not drawn. Its snippet is its line as the page
    shows it, the owner's choice (2026-12-12)."""
    expected = [(1, True, "not_drawn", False, "Patent No. US 8,301,530B2.")]
    assert _found(replaced_pdf, "United States", whole_words=True) == expected
    # Its letters have no width, so all of them sit at one point: Match case reads them there.
    assert _found(replaced_pdf, "States", match_case=True) == expected
    assert _found(replaced_pdf, "states", match_case=True) == []


def test_replacement_text_kept_in_a_named_resource_is_found(replaced_pdf):
    """Page 1 of the bank's file keeps the replacement text "F D I C" in a resource the page names,
    not in its content."""
    assert _found(replaced_pdf, "FDIC") == [(8, False, None, False, "Member FDIC.")]
    assert _found(replaced_pdf, "F D I C", whole_words=True) == [(8, True, "not_drawn", False, "Member FDIC.")]


def test_replacement_text_kept_in_the_files_tags_is_found(tmp_path):
    """#579's own page: the bank's file marks "No. US" with a tag number alone, and its tags hold
    "Number United States"."""
    path = str(tmp_path / "tagged.pdf")
    tagged_replacement_doc().save(path)
    assert _found(path, "No. US", whole_words=True) == [(1, False, None, False, "Patent No. US 8,301,530B2.")]
    assert _found(path, "United States", whole_words=True) == [
        (1, True, "not_drawn", False, "Patent No. US 8,301,530B2.")]
    assert extract_text(path)["pages"][0]["text"].strip() == "Patent No. US 8,301,530B2."


def test_a_replacement_that_touches_the_word_the_page_shows_is_its_own_match(replaced_pdf):
    """The bank's "ATM" has the replacement text "A T M (ATM)". Both are in the file: the bridge
    gives both, and only the one the page shows is shown. The find bar shows one of them."""
    assert _found(replaced_pdf, "ATM") == [
        (2, False, None, False, "make withdrawals at an ATM or financial"),
        (2, True, "not_drawn", False, "make withdrawals at an ATM or financial"),
    ]


def test_a_letter_with_no_text_of_its_own_reads_as_its_replacement(replaced_pdf):
    """The owner's choice (2026-12-12): the invoice's hyphen is a shape its font says nothing about,
    and its replacement text says "-". Read from the drawn letters alone, the number was not
    found."""
    assert _found(replaced_pdf, "6KNSJA3E-0001") == [
        (3, False, None, False, "Invoice number 6KNSJA3E-0001")]


def test_a_look_alike_letter_reads_as_its_replacement_only_where_it_has_one(replaced_pdf):
    """The owner's choice (2026-12-12): the Sony manual draws "音" with the look-alike symbol "⾳",
    and its replacement text says "音". The second "⾳" on the page has no replacement text, and is
    read as drawn."""
    assert _found(replaced_pdf, "音") == [(4, False, None, False, "Chinese: 音 and ⾳")]
    assert [hit["page"] for hit in search(replaced_pdf, "⾳")] == [4]


def test_a_joined_shape_reads_as_its_letters(replaced_pdf):
    """The owner's choice (2026-12-12): "specified" with "fi" drawn as one shape was not found."""
    assert _found(replaced_pdf, "specified") == [(5, False, None, False, "specified")]


def test_an_invisible_copy_of_drawn_text_is_not_drawn(replaced_pdf):
    """SpaceX's prospectus draws each line, then holds a copy of it set to draw nothing, about a
    point away. Both were found as shown, so every word was found twice. The bridge still gives
    both, and the copy is not drawn."""
    assert _found(replaced_pdf, "Registration") == [
        (6, False, None, False, "SEC Registration Fee 10,357,500"),
        (6, True, "not_drawn", False, "SEC Registration Fee 10,357,500"),
    ]


def test_a_scans_recognised_text_is_shown(replaced_pdf):
    """The owner's choice (2026-12-12): text set to draw nothing is hidden only when it repeats
    drawn text. A scan's recognised text lies over a picture, and is the only text there."""
    assert _found(replaced_pdf, "Stoneridge") == [(7, False, None, False, "Stoneridge Customer")]


def test_extract_text_gives_what_the_page_shows_once(replaced_pdf):
    """The owner's choice (2026-12-12): extract_text gives what selecting the page's text in the app
    and copying it gives. Neither the replacement text nor the invisible copy is listed as hidden."""
    pages = extract_text(replaced_pdf)["pages"]
    assert [page["text"].strip() for page in pages] == [
        "Patent No. US 8,301,530B2.",
        "make withdrawals at an ATM or financial",
        "Invoice number 6KNSJA3E-0001",
        "Chinese: 音 and ⾳",
        "specified",
        "SEC Registration Fee 10,357,500",
        "Stoneridge Customer",
        "Member FDIC.",
    ]
    assert not any("hidden_text" in page for page in pages)


def test_every_reading_gives_the_same_words():
    """Copy reads words, extract_text reads text: both give the same words on every page."""
    for page in replaced_doc().pages():
        assert [word[4] for word in shown_words(page)] == shown_text(page).split()


def test_the_replacement_reading_holds_what_the_page_does_not_show():
    """The second reading, with the replacement text, is made only for a page whose replacement
    text holds more than spaces."""
    doc = replaced_doc()
    for number in (0, 1, 2, 3, 7):
        assert read_replacement(doc[number], fitz.TEXTFLAGS_TEXT) is not None
    for number in (4, 5, 6):
        assert read_replacement(doc[number], fitz.TEXTFLAGS_TEXT) is None
    page = doc[0]
    assert page.search_for("United States", textpage=read_replacement(page, fitz.TEXTFLAGS_TEXT))
    assert not page.search_for("United States", textpage=read_page(page, fitz.TEXTFLAGS_TEXT))


def test_replacement_text_of_spaces_alone_needs_no_second_reading():
    """203 of the Cisco 10-K's pages have replacement text, all of it no-break spaces where the page
    draws a space. Such text changes nothing a reader searches or copies."""
    doc = fitz.open()
    page = doc.new_page()
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, b"BT /F1 12 Tf 72 700 Td (Section) Tj /Span <</ActualText <FEFF00A0>>> BDC ( ) Tj "
                               b"EMC (13) Tj ET")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    page = fitz.open("pdf", doc.tobytes())[0]
    assert read_replacement(page, fitz.TEXTFLAGS_TEXT) is None
    assert page.search_for("Section 13", textpage=read_page(page, fitz.TEXTFLAGS_TEXT))


def test_a_match_in_pieces_on_one_line_quotes_the_line_once():
    """SpaceX's prospectus gives "of the" as two boxes on one line, "of" and "the". Once each box's
    own line was found (M209), the two were one match, and its snippet quoted the line twice."""
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "the quick brown fox jumps over", fontsize=12)
    page = doc[0]
    text = PageText(page, hidden=True)
    boxes = [page.search_for(word)[0] for word in ("quick", "brown")]
    ((first, second),) = text.group_matches([(b.x0, b.y0, b.x1, b.y1) for b in boxes], "quick brown")
    assert text.snippet_for((first, second)) == "the quick brown fox jumps over"


def test_a_scans_text_near_drawn_text_is_kept(copy_rule_pdf):
    """TC-060 P1: the recognised text of a scan with a stamp across it, or a footer just below it,
    left extract_text and copy, and search called it not drawn. Its letters lie under other letters
    of the stamp and the footer, not under the same letters."""
    pages = extract_text(copy_rule_pdf, pages=[1, 2])["pages"]
    for page, drawn in zip(pages, ("PAID", "Signed in Dublin, California"), strict=True):
        assert all(line in page["text"] for line in [*SCAN_LINES, drawn])
    assert [(hit["page"], hit["invisible"]) for hit in search(copy_rule_pdf, "Balance")] == [(1, False), (2, False)]


def test_invisible_text_that_says_something_else_is_kept(copy_rule_pdf):
    """TC-060 P2: invisible text over drawn text that says something else is not a copy of it."""
    assert extract_text(copy_rule_pdf, pages=[3])["pages"][0]["text"] == (
        "The quarterly notice is enclosed.\nPIN 7731 wire to 5500-1234\n")
    assert [hit["page"] for hit in search(copy_rule_pdf, "5500-1234")] == [3]
    # Each letter at the place of a drawn letter, and none the same: still not a copy.
    assert extract_text(copy_rule_pdf, pages=[5])["pages"][0]["text"] == f"{NOTICE}\n{LETTER_FOR_LETTER}\n"


def test_a_copy_may_write_other_punctuation(copy_rule_pdf):
    """SpaceX's copy writes a straight quote where the page draws a curly one, and is still a copy."""
    assert extract_text(copy_rule_pdf, pages=[4])["pages"][0]["text"] == "the Company\u2019s shares\n"
    assert [(hit["invisible"], hit["invisible_reason"]) for hit in search(copy_rule_pdf, "Company")] == [
        (False, None), (True, "not_drawn")]
