"""Where a word ends, the case filter, and a phrase over a line break, in the core's search
(:mod:`klarpdf.model.find_text`), which the find bar, ``search`` and ``redact_text`` all use.

Two defects are pinned here, found when `redact_text` was asked for a phrase and left it in the
file (TC-001): a match before a full stop was dropped, because the full stop was read as more word,
and a case-sensitive phrase lost its matches over a line break. So the fixtures are explicit about
*where* a word sits: at a sentence end, before a delimiter, or across a wrap.

The last tests are of :class:`~klarpdf.model.page_text.PageText`, which reads the text under a box.
"""

from __future__ import annotations

import pymupdf as fitz
import pytest

from klarpdf.model.find_text import Search
from klarpdf.model.page_text import PageText

# One line per boundary a whole-word match has to survive. The last is the control: an ordinary
# space, which the geometric test always handled, so a failure there means something else broke.
BOUNDARIES = [
    "the given expression.",
    "the given expression, and more",
    "the given expression; and more",
    "call the given expression)",
    'he said "expression" aloud',
    "the given expression: and more",
    "is it an expression?",
    "what an expression!",
    "the given expression at the end",
]


def _hits(page, query: str, *, match_case: bool = False) -> list[int]:
    """How many lines each whole-word match of ``query`` is on."""
    return [len(found.boxes) for found in Search(query, match_case=match_case, whole_words=True).on(page)]


@pytest.fixture
def boundaries_pdf(tmp_path) -> str:
    path = str(tmp_path / "boundaries.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for i, line in enumerate(BOUNDARIES):
        page.insert_text((60, 100 + i * 20), line, fontsize=11)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def wrapped_pdf(tmp_path) -> str:
    """A phrase broken by a line break, the way a justified paragraph breaks one.

    Both halves end in the trap: ``regular`` ends a line, ``expression`` is followed by a period.
    """
    path = str(tmp_path / "wrapped.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), "Splits this string around matches of the given regular", fontsize=11)
    page.insert_text((60, 120), "expression. Trailing words follow.", fontsize=11)
    doc.save(path)
    doc.close()
    return path


# ---- the boundary itself --------------------------------------------------------


def test_a_whole_word_survives_every_delimiter(boundaries_pdf):
    """The regression TC-001 found: `expression.` matched 2 of 5 times, never at a sentence end."""
    with fitz.open(boundaries_pdf) as doc:
        assert _hits(doc[0], "expression") == [1] * len(BOUNDARIES)


def test_a_substring_is_still_rejected(tmp_path):
    """The whole point of the toggle — widening the boundary must not widen the match."""
    path = str(tmp_path / "decoy.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((60, 100), "the expressionless face said Smithsonian", fontsize=11)
    doc.save(path)
    doc.close()
    with fitz.open(path) as opened:
        assert _hits(opened[0], "expression") == []      # inside "expressionless"
        assert _hits(opened[0], "Smith") == []           # inside "Smithsonian"
        assert _hits(opened[0], "face") == [1]           # a real whole word on the same line


def test_a_neighbouring_word_is_not_mistaken_for_an_overhang(boundaries_pdf):
    """``given`` sits immediately left of ``expression``, and its ``n`` must not count against it."""
    with fitz.open(boundaries_pdf) as doc:
        assert _hits(doc[0], "given") == [1] * 6


def test_a_hyphen_ends_a_word_and_an_underscore_does_not(tmp_path):
    """The owner, 2026-12-22: a search for "ZX4471" with Whole words must find "ZX4471-old" (M213). Until
    then a word ended only at a space."""
    path = str(tmp_path / "compound.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((60, 100), "ALPHA-zero-A0, ALPHA_one and <ALPHA:2>", fontsize=11)
    doc.save(path)
    doc.close()
    with fitz.open(path) as opened:
        assert _hits(opened[0], "ALPHA") == [1, 1]
        assert _hits(opened[0], "zero") == [1]
        assert _hits(opened[0], "one") == []


# ---- phrases that wrap ----------------------------------------------------------


def test_a_wrapped_phrase_yields_a_box_per_line_fragment(wrapped_pdf):
    """One match, with a box on each line. Keeping only the first is what left a legible `expression.`
    under the black box in TC-001.
    """
    with fitz.open(wrapped_pdf) as doc:
        assert _hits(doc[0], "regular expression") == [2]


def test_a_wrapped_phrase_survives_the_case_filter(tmp_path):
    path = str(tmp_path / "wrapped_case.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), "matches of the given Regular", fontsize=11)
    page.insert_text((60, 120), "Expression. Trailing words follow.", fontsize=11)
    doc.save(path)
    doc.close()
    with fitz.open(path) as opened:
        assert _hits(opened[0], "Regular Expression", match_case=True) == [2]
        # …and the filter still filters: the document does not carry a lowercase phrase.
        assert _hits(opened[0], "regular expression", match_case=True) == []


def test_the_case_filter_still_rejects_a_wrong_case_word(boundaries_pdf):
    with fitz.open(boundaries_pdf) as doc:
        assert _hits(doc[0], "EXPRESSION", match_case=True) == []
        assert len(_hits(doc[0], "expression", match_case=True)) == len(BOUNDARIES)


# ---- M97 / TC-005: a box covering two lines must not weld them together ----------------------


@pytest.fixture
def stacked_pdf(tmp_path) -> str:
    """A mailing block — three stacked lines, the shape region redaction exists for."""
    path = str(tmp_path / "stacked.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for row, line in enumerate(["UMESH TYAGI", "1703 PORCELLANO WAY", "DUBLIN, CA 94568"]):
        page.insert_text((72, 100 + row * 14), line, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def test_text_under_separates_lines_instead_of_welding_them(stacked_pdf):
    """TC-005. `"".join` over every character in a tall box ran the end of one line into the start
    of the next, inventing `TYAGI1703` — a string in no document, and therefore one nothing could
    ever find. Splitting on whitespace must give back the words that are really there."""
    doc = fitz.open(stacked_pdf)
    try:
        text = PageText(doc[0])
        words = doc[0].get_text("words")
        top = min(w[1] for w in words)
        two_lines = (70, top - 1, 200, min(w[3] for w in words if w[1] > top + 5) + 1)
        under = text.text_under(two_lines)
        assert "TYAGI1703" not in under
        assert {"TYAGI", "1703"} <= set(under.split())
    finally:
        doc.close()


def test_a_single_line_box_is_unchanged_by_the_separator(boundaries_pdf):
    """The separator must not leak into the common case: a one-line box gains nothing."""
    doc = fitz.open(boundaries_pdf)
    try:
        text = PageText(doc[0])
        for rect in doc[0].search_for("expression"):
            under = text.text_under((rect.x0, rect.y0, rect.x1, rect.y1))
            assert "\n" not in under
    finally:
        doc.close()
