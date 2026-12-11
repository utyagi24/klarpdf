"""M41 — redaction that is destructive, cross-engine verified, and honest about its limits.

The bar here is set by what already exists in the wild: `redact_mcp`, the one PDF-redaction MCP
server the 2026-08 sweep found, paints a **visual overlay and reports success** — the text is still
in the file. So these tests are not only "does it remove the text", they are "can it ever report
success over a file that still contains the secret", and the answer has to be no.

Fixtures mirror `tests/test_redaction.py` — single-token strings so a word box is exact and a leak
is unambiguous — and the Poppler cross-check is the same one CI asserts must not skip.
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import queries, redaction
from klarpdf.mcp_bridge.redaction import RedactionLeak
from klarpdf.model.hidden_text import all_text
from tests.conftest import covered_doc, write_hidden_text_pdf, write_layered_pdf, write_touching_layers_pdf

SECRET = "SECRETDATA"
PUBLIC = "PUBLICINFO"

needs_poppler = pytest.mark.skipif(
    shutil.which("pdftotext") is None, reason="Poppler pdftotext not installed"
)


@pytest.fixture
def secret_pdf(tmp_path) -> str:
    path = str(tmp_path / "secret.pdf")
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page()
        page.insert_text((72, 100), SECRET, fontsize=14)
        page.insert_text((72, 200), PUBLIC, fontsize=14)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def out(tmp_path) -> str:
    return str(tmp_path / "redacted.pdf")


def _text(path: str, index: int) -> str:
    with fitz.open(path) as doc:
        return doc[index].get_text("text")


def _poppler(path: str, page1: int) -> str:
    return subprocess.run(
        ["pdftotext", "-f", str(page1), "-l", str(page1), path, "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _box_of(path: str, page_index: int, token: str) -> list[float]:
    with fitz.open(path) as doc:
        word = next(w for w in doc[page_index].get_text("words") if w[4] == token)
    return [word[0], word[1], word[2], word[3]]


# ---- redact_text: the content is gone, not covered ----------------------------


def test_redact_text_physically_removes_the_secret(secret_pdf, out):
    redaction.redact_text(secret_pdf, SECRET, out)
    assert SECRET not in _text(out, 0)
    assert SECRET not in _text(out, 1)
    assert PUBLIC in _text(out, 0)  # neighbouring text untouched


def test_the_redaction_annotation_is_consumed(secret_pdf, out):
    """The cover-only trap: an output carrying a deletable annotation over the text is not
    redacted. `apply_redactions` consumes the annotation, leaving nothing to peel off."""
    redaction.redact_text(secret_pdf, SECRET, out)
    with fitz.open(out) as doc:
        assert list(doc[0].annots()) == []


@needs_poppler
def test_a_second_engine_agrees_the_text_is_gone(secret_pdf, out):
    """The claim "the text is gone" must not rest on the library that removed it."""
    redaction.redact_text(secret_pdf, SECRET, out)
    assert SECRET not in _poppler(out, 1)
    assert PUBLIC in _poppler(out, 1)


@needs_poppler
def test_the_result_reports_that_both_engines_ran(secret_pdf, out):
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert result["verified_with"] == ["pymupdf", "poppler"]
    assert result["cross_engine_verified"] is True
    assert result["verified_text"] == {"1": [SECRET], "2": [SECRET]}


def test_the_result_never_claims_a_check_it_did_not_run(secret_pdf, out, monkeypatch):
    """With Poppler absent the tool still works, and says plainly that the cross-engine check did
    not happen — the honesty principle, in the payload rather than only in the docs."""
    monkeypatch.setattr(redaction.shutil, "which", lambda _name: None)
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert result["verified_with"] == ["pymupdf"]
    assert result["cross_engine_verified"] is False
    assert "did NOT run" in result["verification_note"]


def test_redact_text_scopes_to_named_pages(secret_pdf, out):
    result = redaction.redact_text(secret_pdf, SECRET, out, pages=[1])
    assert result["pages_redacted"] == [1]
    assert SECRET not in _text(out, 0)
    assert SECRET in _text(out, 1)  # page 2 was out of scope


def test_redact_text_honours_whole_words(tmp_path, out):
    path = str(tmp_path / "smith.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "Smith and Smithsonian", fontsize=12)
    doc.save(path)
    doc.close()

    redaction.redact_text(path, "Smith", out, whole_words=True)
    remaining = _text(out, 0)
    assert "Smithsonian" in remaining  # the longer word survives
    assert remaining.count("Smith") == 1  # only the one inside Smithsonian


def test_a_query_that_matches_nothing_fails_loudly(secret_pdf, out):
    """A redaction tool reporting success over a file it did not change is how a secret ships."""
    with pytest.raises(ValueError, match="was not found"):
        redaction.redact_text(secret_pdf, "NOT-IN-THIS-FILE", out)
    assert not os.path.exists(out)


def test_an_empty_query_is_refused(secret_pdf, out):
    with pytest.raises(ValueError, match="nothing to redact"):
        redaction.redact_text(secret_pdf, "   ", out)


# ---- redact_regions ------------------------------------------------------------


def test_redact_regions_removes_the_named_box(secret_pdf, out):
    box = _box_of(secret_pdf, 0, SECRET)
    result = redaction.redact_regions(secret_pdf, [{"page": 1, "box": box}], out)
    assert SECRET not in _text(out, 0)
    assert PUBLIC in _text(out, 0)
    assert result["verified_text"] == {"1": [SECRET]}


def test_a_search_hit_can_be_fed_straight_back_as_a_region(secret_pdf, out):
    """The coordinate spaces line up on purpose — find it with `search`, remove it with
    `redact_regions`, which is the review-then-apply workflow the tools are shaped for."""
    hit = queries.search(secret_pdf, SECRET)[0]
    # The whole hit, `boxes` and all — a wrapped match carries more than one, and taking only the
    # first is the mistake the plural key exists to prevent.
    redaction.redact_regions(secret_pdf, [{"page": hit["page"], "boxes": hit["boxes"]}], out)
    assert SECRET not in _text(out, 0)


def test_regions_across_several_pages(secret_pdf, out):
    regions = [
        {"page": 1, "box": _box_of(secret_pdf, 0, SECRET)},
        {"page": 2, "box": _box_of(secret_pdf, 1, PUBLIC)},
    ]
    result = redaction.redact_regions(secret_pdf, regions, out)
    assert result["pages_redacted"] == [1, 2]
    assert SECRET not in _text(out, 0)
    assert PUBLIC not in _text(out, 1)
    assert PUBLIC in _text(out, 0)  # page 1's PUBLIC was not in the region list


@pytest.mark.parametrize(
    "region, match",
    [
        ({"page": 1}, "needs 'page' and 'box'"),
        ({"box": [0, 0, 1, 1]}, "needs 'page' and 'box'"),
        ({"page": 1, "box": [10, 10, 5, 20]}, "empty or inverted"),
        ({"page": 1, "box": [10, 10, 10, 20]}, "empty or inverted"),
        ({"page": 99, "box": [0, 0, 10, 10]}, "out of range"),
    ],
)
def test_malformed_regions_are_rejected(secret_pdf, out, region, match):
    with pytest.raises(ValueError, match=match):
        redaction.redact_regions(secret_pdf, [region], out)
    assert not os.path.exists(out)


def test_a_region_wholly_off_the_page_is_refused(secret_pdf, out):
    """#520. It removed nothing, and the reply listed page 1 under `pages_redacted`, verified by two
    readers."""
    with pytest.raises(ValueError, match="lies wholly outside page 1"):
        redaction.redact_regions(secret_pdf, [{"page": 1, "box": [700, 10, 900, 30]}], out)
    assert not os.path.exists(out)


def _cropped(tmp_path, crop: str) -> str:
    """A 612 x 792 page that shows only the part ``crop`` (a PDF ``/CropBox``), with a line of
    text in the shown part and one left of it, both still in the file."""
    path = str(tmp_path / "cropped.pdf")
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((150, 200), "Shown words", fontsize=11)
    page.insert_text((20, 100), "Hidden words", fontsize=11)
    doc.xref_set_key(page.xref, "CropBox", crop)
    doc.save(path)
    doc.close()
    return path


def _all_text(path: str) -> str:
    """Every word on page 1, the hidden part's too: PyMuPDF reads only the part a viewer shows,
    so the page is first set to show all of itself."""
    with fitz.open(path) as doc:
        page = doc[0]
        page.set_cropbox(page.mediabox)
        return page.get_text()


def test_text_outside_the_part_a_viewer_shows_can_be_redacted(tmp_path, out):
    """TC-045 P1. The page shows its part from (100, 150) to (400, 550), measured from the top. In
    `search`'s coordinates that part starts at (0, 0), so the hidden line at (20, 100) lies at
    negative numbers. #520's check measured only the part shown and refused the box.

    The check after the redaction reads the hidden line too (M200, #526). Before, it could not, so
    `verified_text` was empty and a warning said the text there went unchecked."""
    path = _cropped(tmp_path, "[100 242 400 642]")
    assert "Hidden words" in _all_text(path)
    assert "Hidden words" not in _text(path, 0)        # PyMuPDF's ordinary reading leaves it out
    reply = redaction.redact_regions(path, [{"page": 1, "box": [-85, -62, 0, -45]}], out)
    assert "Hidden words" not in _all_text(out)
    assert "Shown words" in _all_text(out)
    assert reply["verified_text"] == {"1": ["Hidden", "words"]}
    assert "warnings" not in reply


def test_a_box_in_the_part_shown_gives_no_warning(tmp_path, out):
    path = _cropped(tmp_path, "[100 242 400 642]")
    (hit,) = queries.search(path, "Shown words", whole_words=True)
    reply = redaction.redact_regions(path, [hit], out)
    assert reply["verified_text"] == {"1": ["Shown", "words"]}
    assert "warnings" not in reply


def test_a_box_beyond_the_whole_page_is_still_refused(tmp_path, out):
    path = _cropped(tmp_path, "[100 242 400 642]")
    with pytest.raises(ValueError, match=r"page 1, which is \[-100, -150, 512, 642\]"):
        redaction.redact_regions(path, [{"page": 1, "box": [520, 10, 600, 30]}], out)
    # TC-048 N5: a box there is accepted when text lies under it, and the message says so.
    with pytest.raises(ValueError, match=r"accepted only when text lies under it, and none does"):
        redaction.redact_regions(path, [{"page": 1, "box": [520, 10, 600, 30]}], out)
    assert not os.path.exists(out)


def _whole_text(path: str, index: int) -> str:
    """Page ``index``'s text with nothing left out, as PyMuPDF reads it since M200."""
    with fitz.open(path) as doc:
        return all_text(doc[index])


def _pypdf_text(path: str, index: int) -> str:
    """Page ``index``'s text as pypdf reads it: all of it, whatever the page shows (#526).

    The cross-check with a second engine, after each test's own checks. pypdf is deliberately not in
    the bridge's own lock (M115), so under the `bridge` job this skips (M115.1)."""
    pypdf = pytest.importorskip("pypdf", reason="the bridge lock has no pypdf; it is a dev cross-check")
    return pypdf.PdfReader(path).pages[index].extract_text()


def test_the_reported_case_redacts(tmp_path, out):
    """#526's steps: `redact_text` said "'Hidden' was not found" while pypdf read it."""
    path = str(tmp_path / "cropped.pdf")
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 100), "Shown line", fontsize=11)
    page.insert_text((400, 100), "Hidden line", fontsize=11)
    page.set_cropbox(fitz.Rect(0, 0, 300, 400))
    doc.save(path)
    doc.close()
    assert "Hidden" in _whole_text(path, 0)
    reply = redaction.redact_text(path, "Hidden", out)
    assert "Hidden" not in _whole_text(out, 0)
    assert "Shown line" in _whole_text(out, 0)
    assert reply["verified_text"] == {"1": ["Hidden"]}
    assert "Hidden" in _pypdf_text(path, 0)
    assert "Hidden" not in _pypdf_text(out, 0)


def test_redact_text_removes_text_the_page_does_not_show_and_says_why(tmp_path, out):
    """Outside the part shown, and cut off on the page (M200). Before, `search_for` found neither,
    and Poppler's check then found "Cash" left in the output and deleted it."""
    path = write_hidden_text_pdf(str(tmp_path / "hidden.pdf"))
    reply = redaction.redact_text(path, None, out, queries=["bravo", "Cash"])
    assert "bravo" not in _whole_text(out, 0)
    assert "Cash" not in _whole_text(out, 1)
    assert "equivalents" in _whole_text(out, 1)
    assert reply["verified_text"] == {"1": ["bravo"], "2": ["Cash"]}
    assert reply["invisible_matches"] == 2
    (warning,) = [warning for warning in reply["warnings"] if "invisible" in warning]
    assert "Why they could not be seen: 1 outside the part of the page a viewer shows." in warning
    assert "Text outside the part of the page a viewer shows leaves no mark." in warning   # TC-049 N4
    assert "black box" not in warning
    assert "1 of the redacted occurrence(s) were **partly shown**" in warning   # "sh" of "Cash"
    assert "Part of each could not be seen: 1 cut off on the page." in warning
    if shutil.which("pdftotext"):
        poppler = subprocess.run(["pdftotext", "-f", "2", "-l", "2", out, "-"],
                                 capture_output=True, text=True, check=True).stdout
        assert "Cash" not in poppler
    assert "bravo" not in _pypdf_text(out, 0)
    assert "Cash" not in _pypdf_text(out, 1)


def test_redact_text_removes_text_in_a_layer_that_is_off_and_says_why(tmp_path, out):
    """#564's steps: `redact_text` said "'Lyoff' was not found — nothing was redacted and no file
    was written", while pypdf read the word in a layer that is switched off."""
    path = write_layered_pdf(str(tmp_path / "layers.pdf"))
    assert "Offword" in _pypdf_text(path, 0)
    reply = redaction.redact_text(path, "Offword", out)
    assert "Offword" not in _whole_text(out, 0)
    assert "Onword" in _whole_text(out, 0)
    assert reply["verified_text"] == {"1": ["Offword"]}
    assert reply["invisible_matches"] == 1
    (warning,) = [warning for warning in reply["warnings"] if "invisible" in warning]
    assert "Why they could not be seen: 1 in a layer that is switched off." in warning
    assert "A black box now shows where the text in a layer that is switched off was." in warning
    (hit,) = queries.search(path, "Offword")
    for file, ink in ((path, 255), (out, 0)):   # white before, black after
        with fitz.open(file) as doc:
            assert min(doc[0].get_pixmap(clip=hit["boxes"][0]).samples) == ink
    assert "Offword" not in _pypdf_text(out, 0)


def test_redact_text_removes_shown_text_beside_text_in_a_layer_that_is_off(tmp_path, out):
    """TC-057 P1: with a "DRAFT" watermark in a layer that is off across a letter, `redact_text`
    found one of its account numbers, and its own check refused the file because another was still
    there. Every one is found now."""
    path = write_touching_layers_pdf(str(tmp_path / "touching.pdf"))
    reply = redaction.redact_text(path, "4417-9902-5531", out, whole_words=True)
    assert reply["verified_text"] == {"1": ["4417-9902-5531"]}
    assert reply["boxes_redacted"] == 3
    assert "4417" not in _whole_text(out, 0)
    assert "4417" not in _pypdf_text(out, 0)
    assert _whole_text(out, 0).count("John Smith") == 3


def test_redact_text_quotes_a_word_in_a_layer_that_is_off_over_shown_text(tmp_path, out):
    """TC-057 P2: the warning for "DRAFT", a word nobody can see, said it was partly shown and
    quoted the first shown line under it."""
    path = write_touching_layers_pdf(str(tmp_path / "touching.pdf"))
    reply = redaction.redact_text(path, "DRAFT", out, whole_words=True)
    assert reply["invisible_matches"] == 1
    (warning,) = [warning for warning in reply["warnings"] if "invisible" in warning]
    assert "page 1: 'DRAFT'" in warning
    assert "partly shown" not in warning
    assert "DRAFT" not in _pypdf_text(out, 0)


def test_a_partly_shown_match_is_not_said_to_have_never_shown(tmp_path, out):
    """TC-048 N1. The page showed "sh" of "Cash", and its removal changed the render, but the
    warning said the match never showed in a render."""
    path = write_hidden_text_pdf(str(tmp_path / "hidden.pdf"))
    reply = redaction.redact_text(path, "Cash", out)
    assert reply["invisible_matches"] == 1
    (warning,) = [warning for warning in reply["warnings"] if "partly shown" in warning]
    assert "a render shows the change" in warning
    assert "never showed" not in warning


def test_a_match_partly_drawn_in_white_is_not_said_to_have_never_shown(tmp_path, out):
    """#536. "Visibleword" is black and "Whiteword" white. The warning said the match never showed
    in a render, and "Visibleword" was gone from the page after."""
    path = str(tmp_path / "covered.pdf")
    covered_doc().save(path)
    reply = redaction.redact_text(path, "Visibleword Whiteword", out, whole_words=True)
    assert reply["invisible_matches"] == 1
    (warning,) = reply["warnings"]
    assert "1 of the redacted occurrence(s) were **partly shown**" in warning
    assert "Part of each could not be seen: 1 white on white, dark on dark, transparent, or painted over." in warning
    assert "**invisible**" not in warning


def test_redacting_text_under_a_box_says_it_could_not_be_seen(tmp_path, out):
    """#533. The usual shape of a redaction done wrong: a box over text still in the file."""
    path = str(tmp_path / "covered.pdf")
    covered_doc().save(path)
    reply = redaction.redact_text(path, "Whitecovered", out)
    assert "Whitecovered" not in _text(out, 0)
    assert reply["invisible_matches"] == 1
    (warning,) = reply["warnings"]
    assert "Why they could not be seen: 1 white on white, dark on dark, transparent, or painted over." in warning


def test_a_search_hit_beyond_the_whole_page_can_go_to_redact_regions(tmp_path, out):
    """A page can draw text beyond its media box, and `search` finds it there (M200). A box there
    is still refused when nothing lies under it: the test above."""
    path = write_hidden_text_pdf(str(tmp_path / "hidden.pdf"))
    (hit,) = queries.search(path, "delta")
    assert hit["invisible_reason"] == "outside_visible_area"
    reply = redaction.redact_regions(path, [hit], out)
    assert "delta" not in _whole_text(out, 0)
    assert reply["verified_text"] == {"1": ["delta"]}
    assert "delta" not in _pypdf_text(out, 0)


@pytest.mark.parametrize("reads", [
    pytest.param(lambda page: page.get_text(), id="the-visible-area"),   # GitHub's Windows image
    pytest.param(all_text, id="everything"),                             # Poppler 24.02 on WSL
])
def test_every_build_of_poppler_passes_a_correct_redaction_of_hidden_text(tmp_path, out, monkeypatch, reads):
    """Builds of Poppler differ in what they read (M200). The `pdftotext` on GitHub's Windows image
    reads only the visible area, and Poppler 24.02 on WSL reads more. Held to every word under the
    boxes, the first failed each redaction of hidden text as "cannot verify": its count could never
    include words it does not read. A stand-in for each build reads the real files."""

    def poppler(path, page1, password=None):
        with fitz.open(path) as doc:
            return reads(doc[page1 - 1])

    monkeypatch.setattr(redaction, "_poppler_text", poppler)
    monkeypatch.setattr(redaction.shutil, "which", lambda _name: "/usr/bin/pdftotext")
    path = write_hidden_text_pdf(str(tmp_path / "hidden.pdf"))
    reply = redaction.redact_text(path, None, out, queries=["alpha", "bravo", "Cash"])
    assert reply["cross_engine_verified"] is True
    assert reply["verified_text"] == {"1": ["alpha", "bravo"], "2": ["Cash"]}
    assert not {"alpha", "bravo"} & set(_whole_text(out, 0).split())
    assert "Cash" not in _whole_text(out, 1)


def test_a_misspelt_key_in_a_region_is_refused(secret_pdf, out):
    """#524. A region with `pages` beside `page` redacted page 1 only, and said nothing."""
    region = {"page": 1, "box": _box_of(secret_pdf, 0, SECRET), "pages": [2]}
    with pytest.raises(ValueError, match=r"region 1: 'pages' is not a key of a region"):
        redaction.redact_regions(secret_pdf, [region], out)
    assert not os.path.exists(out)


def test_a_search_hit_and_a_get_annotations_entry_go_in_whole(secret_pdf, tmp_path, out):
    """`search`'s and `get_annotations`' text say their results go into `redact_regions` as they
    are, so their other keys are accepted."""
    from klarpdf.mcp_bridge import annotations

    hit = queries.search(secret_pdf, SECRET)[0]
    assert set(hit) > {"page", "boxes"}
    redaction.redact_regions(secret_pdf, [hit], out)
    assert SECRET not in _text(out, 0)

    marked = str(tmp_path / "marked.pdf")
    public_on_2 = queries.search(secret_pdf, PUBLIC)[1]
    annotations.annotate(secret_pdf, [{"page": 2, "boxes": public_on_2["boxes"]}], marked)
    (entry,) = annotations.get_annotations(marked)["annotations"]
    assert {"id", "type", "color", "author"} <= set(entry)
    second = str(tmp_path / "second.pdf")
    redaction.redact_regions(marked, [entry], second)
    assert PUBLIC not in _text(second, 1)


def test_redacting_nothing_is_refused(secret_pdf, out):
    with pytest.raises(ValueError, match="must remove something"):
        redaction.redact_regions(secret_pdf, [], out)


# ---- the part that matters most: a failed verification must not ship a file -------


def test_a_cross_engine_disagreement_deletes_the_output_and_raises(secret_pdf, out, monkeypatch):
    """The reason the second engine exists. PyMuPDF says the text is gone; Poppler still sees it.
    The caller must get an exception and **no file** — never a path to a false-secure PDF.

    The stub answers the "before" call honestly (the real text) and the "after" call with a leak,
    so the count comparison sees an occurrence that should not have survived.
    """
    calls = {"n": 0}

    def poppler(path, page1, password=None):
        calls["n"] += 1
        return f"{SECRET} {PUBLIC}"  # same text before AND after → nothing was removed

    monkeypatch.setattr(redaction, "_poppler_text", poppler)
    monkeypatch.setattr(redaction.shutil, "which", lambda _name: "/usr/bin/pdftotext")

    with pytest.raises(RedactionLeak, match="Poppler"):
        redaction.redact_text(secret_pdf, SECRET, out)
    assert not os.path.exists(out), "a file that failed verification must not be left behind"
    assert calls["n"] >= 2  # measured before and after, not just once


def test_a_pymupdf_detected_leak_also_deletes_the_output(secret_pdf, out, monkeypatch):
    """The first-engine half of the same guard — patched at the removal step so the written file
    genuinely still contains the secret, rather than faking the reader."""
    monkeypatch.setattr("klarpdf.model.page_edits.apply_redactions", lambda page, annotations: None)

    with pytest.raises(RedactionLeak, match="PyMuPDF"):
        redaction.redact_text(secret_pdf, SECRET, out)
    assert not os.path.exists(out)


def test_partial_removal_is_caught_where_a_presence_check_would_pass(tmp_path, out, monkeypatch):
    """Why verification counts occurrences instead of testing for presence.

    Two copies of the secret on one page, both marked for redaction. Break the removal so only one
    actually goes. A presence check sees the word still there and reports a leak by luck; a *count*
    check knows two boxes covered it, so at most zero occurrences may remain — and one did.
    """
    path = str(tmp_path / "twice.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), SECRET, fontsize=12)
    page.insert_text((72, 160), SECRET, fontsize=12)
    doc.save(path)
    doc.close()

    from klarpdf.model import page_edits

    real_apply = page_edits.apply_redactions

    def half(page, annotations):
        """Remove only the first rect of each redaction — a plausible partial-failure mode."""
        trimmed = tuple(
            page_edits.Redaction(a.rects[:1], a.fill)
            if isinstance(a, page_edits.Redaction)
            else a
            for a in annotations
        )
        real_apply(page, trimmed)

    monkeypatch.setattr("klarpdf.model.page_edits.apply_redactions", half)
    with pytest.raises(RedactionLeak, match="still appears"):
        redaction.redact_text(path, SECRET, out)
    assert not os.path.exists(out)


def test_a_legitimate_survivor_is_not_mistaken_for_a_leak(tmp_path, out):
    """The other side of the count rule: redacting page 1's copy while page 2 keeps its own is
    correct, and must not trip the guard."""
    path = str(tmp_path / "two_pages.pdf")
    doc = fitz.open()
    for _ in range(2):
        doc.new_page().insert_text((72, 100), SECRET, fontsize=12)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, SECRET, out, pages=[1])
    assert result["pages_redacted"] == [1]
    assert SECRET not in _text(out, 0)
    assert SECRET in _text(out, 1)


def test_the_leak_guard_is_not_vacuous(secret_pdf, out):
    """A control: with nothing patched, the same call succeeds — so the two tests above are
    detecting an injected fault, not an always-failing path."""
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert os.path.exists(result["out"])


# ---- the source is never touched, same as every other write tool -------------------


def test_redaction_leaves_the_source_byte_identical(secret_pdf, out):
    before = open(secret_pdf, "rb").read()
    redaction.redact_text(secret_pdf, SECRET, out)
    assert open(secret_pdf, "rb").read() == before
    assert SECRET in _text(secret_pdf, 0)  # and the original still has its content


def test_redaction_refuses_to_write_over_its_input(secret_pdf):
    with pytest.raises(ValueError, match="refusing to write over the input"):
        redaction.redact_text(secret_pdf, SECRET, secret_pdf)


# ---- encrypted input, end to end (M41's other half) ---------------------------------


@pytest.fixture
def locked_pdf(tmp_path) -> str:
    path = str(tmp_path / "locked.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), SECRET, fontsize=14)
    page.insert_text((72, 200), PUBLIC, fontsize=14)
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
    doc.close()
    return path


def test_an_encrypted_document_can_be_redacted_with_its_password(locked_pdf, out):
    result = redaction.redact_text(locked_pdf, SECRET, out, password="secret")
    assert result["matches"] == 1
    with fitz.open(out) as doc:
        assert doc.authenticate("secret")
        assert SECRET not in doc[0].get_text("text")
        assert PUBLIC in doc[0].get_text("text")


def test_the_redacted_copy_of_an_encrypted_file_is_still_encrypted(locked_pdf, out):
    """M54 carry-through: a document opened with a password saves back with that password. A
    redacted copy that silently lost its encryption would be a second leak."""
    redaction.redact_text(locked_pdf, SECRET, out, password="secret")
    with fitz.open(out) as doc:
        assert doc.needs_pass  # PyMuPDF returns 1, not True


def test_redacting_an_encrypted_document_without_the_password_fails(locked_pdf, out):
    from klarpdf.model.virtual_document import PasswordRequired

    with pytest.raises(PasswordRequired):
        redaction.redact_text(locked_pdf, SECRET, out)
    assert not os.path.exists(out)


def test_transforms_carry_encryption_through_too(locked_pdf, tmp_path):
    """The write half of encrypted support, which M41 owns: a transform on an encrypted input
    produces an encrypted output, not a quietly decrypted one."""
    from klarpdf.mcp_bridge import transforms

    target = str(tmp_path / "rotated.pdf")
    transforms.rotate(locked_pdf, 90, target, password="secret")
    with fitz.open(target) as doc:
        assert doc.needs_pass  # PyMuPDF returns 1, not True
        assert doc.authenticate("secret")
        assert doc[0].rotation == 90


# ---- coverage: the query is gone, not merely the boxes -------------------------
#
# TC-001, the defect M44's verification pass found. `redact_text "regular expression"` with
# `whole_words: true` redacted 2 of 5 occurrences and reported success, because both checks in
# place at the time were box-scoped: they confirmed the regions chosen for redaction had lost
# their text, which they had. An occurrence the matcher never found was never a region, so it
# was never checked — and it widened the count budget by exactly the amount it leaked.

PHRASE = "regular expression"


@pytest.fixture
def phrase_pdf(tmp_path) -> str:
    """The three layouts the phrase takes in the javadoc extract that produced TC-001.

    Line 1 ends the sentence — the trailing-period boundary. Lines 2–3 wrap the phrase across a
    break, so MuPDF returns it as one box per fragment and *both* have to be cleared. Line 4 is
    the plain mid-line case that always worked, kept so a failure localises.
    """
    path = str(tmp_path / "phrases.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), "matches the given regular expression.", fontsize=11)
    page.insert_text((60, 130), "around matches of the given regular", fontsize=11)
    page.insert_text((60, 150), "expression. Trailing words follow.", fontsize=11)
    page.insert_text((60, 180), f"the given {PHRASE} with the given", fontsize=11)
    page.insert_text((60, 210), PUBLIC, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def test_a_phrase_is_redacted_wherever_it_wraps_or_ends_a_sentence(phrase_pdf, out):
    """The end-to-end TC-001 assertion: nothing the caller searched for survives."""
    redaction.redact_text(phrase_pdf, PHRASE, out, whole_words=True)
    assert queries.search(out, PHRASE, whole_words=True) == []
    assert queries.search(out, "regular") == []
    assert queries.search(out, "expression") == []
    assert PUBLIC in _text(out, 0)  # neighbouring text untouched


def test_the_result_reports_the_residual_count_it_verified(phrase_pdf, out):
    result = redaction.redact_text(phrase_pdf, PHRASE, out, whole_words=True)
    assert result["residual_matches"] == 0


def test_a_matching_gap_is_caught_and_the_output_deleted(phrase_pdf, out, monkeypatch):
    """The check that would have failed TC-001 instead of passing it.

    The pre-fix boundary test is restored here — purely geometric, so a word box carrying a
    trailing period reads as a longer word and the match is dropped. The redaction then covers
    2 of 5 occurrences, and every box-scoped check still passes, exactly as it did in the report.
    The textual scan is what catches it: it owes the matcher nothing, so a match the matcher
    cannot see is still visible to it.
    """
    from klarpdf.model.page_text import PageText

    def geometric_only(self, box, tol=0.5):
        struck = self.struck(box)
        if not struck:
            return True
        return struck[0][1][0] >= box[0] - tol and struck[-1][1][2] <= box[2] + tol

    monkeypatch.setattr(PageText, "is_whole_word", geometric_only)
    with pytest.raises(RedactionLeak, match="still reads back"):
        redaction.redact_text(phrase_pdf, PHRASE, out, whole_words=True)
    assert not os.path.exists(out)


def test_the_residual_check_respects_the_page_scope(secret_pdf, out):
    """An occurrence outside the requested pages is out of scope, not a leak — otherwise every
    scoped redaction of a repeated string would delete its own output."""
    result = redaction.redact_text(secret_pdf, SECRET, out, pages=[1])
    assert result["residual_matches"] == 0
    assert SECRET in _text(out, 1)  # page 2 still has it, and that is correct


def test_a_substring_of_a_longer_word_is_not_reported_as_a_leak(tmp_path, out):
    """The false-positive `_verify` was built to avoid, which the new check must not reintroduce:
    redacting the standalone "Smith" leaves "Smithsonian", and that is a clean output."""
    path = str(tmp_path / "names.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((60, 100), "Smith met Smithsonian staff.", fontsize=11)
    doc.save(path)
    doc.close()
    result = redaction.redact_text(path, "Smith", out, whole_words=True)
    assert result["residual_matches"] == 0
    assert "Smithsonian" in _text(out, 0)


def test_redact_regions_makes_no_residual_claim(secret_pdf, out):
    """There is no query to re-run, so the payload must not imply the wider check happened."""
    box = _box_of(secret_pdf, 0, SECRET)
    result = redaction.redact_regions(secret_pdf, [{"page": 1, "box": box}], out)
    assert "residual_matches" not in result


def test_a_wrapped_phrase_is_one_match_carrying_both_boxes(phrase_pdf, out):
    """`search` counts occurrences; `redact_text` clears every rectangle each one occupies.

    The two numbers differ exactly when a match wraps, and conflating them is what made the tool
    report "hits: 4" for a phrase occurring 5 times in TC-001.
    """
    hits = queries.search(phrase_pdf, PHRASE, whole_words=True)
    assert len(hits) == 3                                    # three occurrences on the page
    assert sorted(len(hit["boxes"]) for hit in hits) == [1, 1, 2]   # one of them wraps
    result = redaction.redact_text(phrase_pdf, PHRASE, out, whole_words=True)
    assert result["matches"] == 3
    assert result["boxes_redacted"] == 4                     # …and all four rectangles are cleared


def test_a_wrapped_hit_snippet_reads_as_the_whole_phrase(phrase_pdf):
    wrapped = next(h for h in queries.search(phrase_pdf, PHRASE, whole_words=True)
                   if len(h["boxes"]) == 2)
    assert "regular" in wrapped["snippet"] and "expression" in wrapped["snippet"]


def test_a_whole_search_hit_can_be_redacted_as_one_region(phrase_pdf, out):
    """The interop the plural key exists for: hand the hit back untouched and both halves go."""
    wrapped = next(h for h in queries.search(phrase_pdf, PHRASE, whole_words=True)
                   if len(h["boxes"]) == 2)
    redaction.redact_regions(phrase_pdf, [{"page": wrapped["page"], "boxes": wrapped["boxes"]}], out)
    left = queries.search(out, PHRASE, whole_words=True)
    assert len(left) == 2                             # the other two occurrences, untouched
    assert all(len(hit["boxes"]) == 1 for hit in left)  # the wrapped one is wholly gone


def test_a_region_cannot_carry_both_box_and_boxes(secret_pdf, out):
    box = _box_of(secret_pdf, 0, SECRET)
    with pytest.raises(ValueError, match="not both"):
        redaction.redact_regions(secret_pdf, [{"page": 1, "box": box, "boxes": [box]}], out)
    assert not os.path.exists(out)


# A box sent as text was read one character per number, and "1234" redacted the box (1, 2, 3, 4).
# The other two came back as Python's own errors (M174.2).
@pytest.mark.parametrize("box", ["1234", 5, ["a", 1, 2, 3]])
def test_a_box_that_is_not_four_numbers_is_refused(secret_pdf, out, box):
    with pytest.raises(ValueError, match="box must be four numbers"):
        redaction.redact_regions(secret_pdf, [{"page": 1, "box": box}], out)
    assert not os.path.exists(out)


def test_boxes_that_are_not_a_list_are_refused(secret_pdf, out):
    with pytest.raises(ValueError, match="'boxes' must be a list"):
        redaction.redact_regions(secret_pdf, [{"page": 1, "boxes": "ab"}], out)
    assert not os.path.exists(out)


# ---- M95 / TC-003: the checks that can fail when the matcher is wrong ----------------
#
# The fixture is the shape TC-003 found in a real utility bill: the value appears twice as ordinary
# visible text and twice more inside a machine-readable tag, in white-on-white 10 pt at the page
# margins. Both properties matter and neither is decoration — the tag is what `whole_words: true`
# cannot see, and the white ink is what a human approving the redaction cannot see.

TAGGED = "220885-1063303"


@pytest.fixture
def tagged_pdf(tmp_path) -> str:
    path = str(tmp_path / "tagged.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), TAGGED, fontsize=12)                       # plain, visible
    page.insert_text((72, 200), f"Account {TAGGED} due", fontsize=12)      # plain, visible
    for y, tag in ((16, f"<AccountNumber:{TAGGED}>"), (760, f"</AccountNumber:{TAGGED}>")):
        page.insert_text((72, y), tag, fontsize=10, color=(1, 1, 1))       # white on white
    doc.save(path)
    doc.close()
    return path


def test_the_fixture_reproduces_the_shape_the_report_found(tagged_pdf):
    """Guard the fixture itself: if these two counts ever agree, the tests below prove nothing."""
    assert len(queries.search(tagged_pdf, TAGGED, whole_words=True)) == 2
    assert len(queries.search(tagged_pdf, TAGGED, whole_words=False)) == 4


def test_a_value_hidden_inside_a_tag_is_reported_not_silently_left(tagged_pdf, out):
    """TC-003 ISSUE 1 — the defect this milestone exists for.

    `whole_words: true` is the documented, natural choice for an account number, and it matches
    only the two plain occurrences: a "word" ends at a space, so the whole `<AccountNumber:…>` tag
    is one word and the value inside it is not a match. That much is by design. What was not is
    that the verification then agreed — it re-checked with the same whole-word rule, found nothing,
    and reported `residual_matches: 0` with two engines behind it, over a file that still contained
    the account number twice.
    """
    result = redaction.redact_text(tagged_pdf, TAGGED, out, whole_words=True)

    assert result["matches"] == 2                  # the matcher still behaves as designed…
    assert result["residual_matches"] == 0         # …and the strict re-check still agrees…
    assert result["residual_literal"] == 2         # …but the literal scan does not, and says so.

    warning = "\n".join(result["warnings"])
    assert f"<AccountNumber:{TAGGED}>" in warning  # named, so the caller can judge it
    assert "whole_words: false" in warning         # and told what to do about it


def test_the_literal_scan_warns_rather_than_destroying_a_good_output(tmp_path, out):
    """It must never be wired to the delete. Redacting whole-word "Smith" correctly leaves
    "Smithsonian", which literally contains the query — failing on that would throw away a correct
    result, which is why this reports a token instead of a verdict."""
    path = str(tmp_path / "smith.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), "Smith and Smithsonian", fontsize=12)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, "Smith", out, whole_words=True)
    assert os.path.exists(result["out"])           # not deleted
    assert result["residual_literal"] == 1
    assert "'Smithsonian'" in "\n".join(result["warnings"])   # the token is what makes it benign


def test_the_loose_mode_removes_the_tagged_value_and_reports_nothing_left(tagged_pdf, out):
    """The correct call, and the one the report had to reach by distrusting the tool."""
    result = redaction.redact_text(tagged_pdf, TAGGED, out, whole_words=False)
    assert result["matches"] == 4
    assert result["residual_literal"] == 0
    assert TAGGED not in _text(out, 0)


def test_a_matcher_that_cannot_see_an_occurrence_no_longer_passes_verification(
    tagged_pdf, out, monkeypatch
):
    """The invariant TC-003 asked for by name: *"assert that the post-write check is not the same
    code path as the matcher — a deliberately-broken matcher should fail the verification, not pass
    it."*

    So break the matcher outright — make every box look like part of a longer word, which is what
    the tag did on the real document — and require the report to disagree with it. Before M95 both
    checks consulted the same rule and this came back clean.
    """
    from klarpdf.model.page_text import PageText

    monkeypatch.setattr(PageText, "is_whole_word", lambda self, box, tol=0.5: False)
    with pytest.raises(ValueError, match="was not found"):
        redaction.redact_text(tagged_pdf, TAGGED, out, whole_words=True)
    assert not os.path.exists(out)

    # And a matcher broken by *degree* rather than outright — it finds one occurrence and misses an
    # identical one beside it — fails verification instead of certifying its own gap. This is the
    # textual pass doing its job: it does not consult `is_whole_word` at all, so patching the
    # matcher cannot patch the check.
    first = queries.search(tagged_pdf, TAGGED, whole_words=False)[0]
    boxes = {tuple(round(v, 1) for v in box) for box in first["boxes"]}
    monkeypatch.setattr(
        PageText, "is_whole_word",
        lambda self, box, tol=0.5: tuple(round(v, 1) for v in box) in boxes,
    )
    with pytest.raises(RedactionLeak, match="still reads back"):
        redaction.redact_text(tagged_pdf, TAGGED, out, whole_words=True)
    assert not os.path.exists(out)          # and no false-secure file is left behind


# ---- invisible text (TC-003 ISSUE 2) -------------------------------------------------


def test_invisible_text_is_flagged_on_a_search_hit(tagged_pdf):
    """A caller has no other way to learn this: the hit, the snippet and the box are identical to
    visible text, and `render_page` shows nothing there."""
    hits = queries.search(tagged_pdf, TAGGED, whole_words=False)
    assert [hit["invisible"] for hit in hits] == [False, False, True, True]


def test_visible_text_is_not_flagged_merely_for_being_white(tmp_path):
    """The rule is "was anything drawn", not "is it white" — and that distinction is the whole
    reason this renders instead of reading the colour. The bill this came from had 21 white spans,
    19 of them ordinary table headers on dark banners; flagging those would have made the flag
    worthless on the two that mattered."""
    path = str(tmp_path / "banner.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(60, 80, 300, 110), fill=(0, 0, 0))       # a dark banner…
    page.insert_text((72, 100), "HEADERWORD", fontsize=12, color=(1, 1, 1))  # …with white text on it
    doc.save(path)
    doc.close()

    hit = queries.search(path, "HEADERWORD")[0]
    assert hit["invisible"] is False


def test_redacting_invisible_text_says_so(tagged_pdf, out):
    """It was removed — and the caller is told, because the render they would check it against
    never showed it in the first place."""
    result = redaction.redact_text(tagged_pdf, TAGGED, out, whole_words=False)
    assert result["invisible_matches"] == 2
    assert "invisible" in "\n".join(result["warnings"])
    # TC-049 N4: its removal leaves a black box where nothing showed, and the warning says so.
    assert "A black box now shows where the text drawn with no visible ink was." in "\n".join(result["warnings"])


def test_an_ordinary_redaction_carries_no_warnings(secret_pdf, out):
    """The quiet case stays quiet, or the noisy one stops being read."""
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert result["residual_literal"] == 0
    assert "warnings" not in result
    assert result.get("invisible_matches", 0) == 0


def test_both_warnings_survive_together(tmp_path, out):
    """The two checks emit into the same key from different places, and a plain dict merge would
    keep whichever ran last. A dropped warning is the defect this milestone is about.

    Needs a document that triggers both at once: one invisible occurrence the matcher *does* reach
    (so it is redacted and reported), and one inside a tag that it does not (so it survives and is
    reported).
    """
    path = str(tmp_path / "both.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), TAGGED, fontsize=12, color=(1, 1, 1))     # invisible, matchable
    page.insert_text((72, 300), f"<Account:{TAGGED}>", fontsize=12)       # visible, unmatchable
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, TAGGED, out, whole_words=True)
    assert result["invisible_matches"] == 1
    assert result["residual_literal"] == 1
    assert len(result["warnings"]) == 2
    assert any("invisible" in w for w in result["warnings"])
    assert any("whole_words: false" in w for w in result["warnings"])


# ---- M97 / TC-005: a region box spanning several text lines ----------------------------------


@pytest.fixture
def block_pdf(tmp_path) -> str:
    """Three stacked lines — the "signature block, letterhead, table cell" case the tool's own
    docs recommend region redaction for, and the one that always failed."""
    path = str(tmp_path / "block.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for row, line in enumerate(["UMESH TYAGI", "1703 PORCELLANO WAY", "DUBLIN CA 94568"]):
        page.insert_text((72, 100 + row * 14), line, fontsize=11)
    page.insert_text((72, 300), "UMESH TYAGI appears again lower down", fontsize=11)
    doc.save(path)
    doc.close()
    return path


def _line_boxes(path: str) -> list[list[float]]:
    """One tight box per line of the block, top to bottom."""
    with fitz.open(path) as doc:
        words = [w for w in doc[0].get_text("words") if w[1] < 200]
    rows: dict = {}
    for w in words:
        rows.setdefault(round(w[1], 1), []).append(w)
    return [[min(w[0] for w in ws), min(w[1] for w in ws),
             max(w[2] for w in ws), max(w[3] for w in ws)]
            for _y, ws in sorted(rows.items())]


@pytest.mark.parametrize("lines", [1, 2, 3])
def test_a_region_box_covering_several_lines_succeeds(block_pdf, out, lines):
    """TC-005, the whole of it. A single `box` over one line worked; the same box extended to touch
    a second always failed and deleted its own correct output. The threshold was exactly one line,
    because the verification derived its needle by concatenating the characters in the box —
    welding `TYAGI` to `1703` into a token the document never had, whose budget was therefore
    impossible to satisfy.
    """
    boxes = _line_boxes(block_pdf)
    span = [boxes[0][0], boxes[0][1], max(b[2] for b in boxes[:lines]), boxes[lines - 1][3]]

    result = redaction.redact_regions(block_pdf, [{"page": 1, "box": span}], out)
    assert os.path.exists(result["out"])
    assert "TYAGI1703" not in " ".join(result["verified_text"]["1"])
    assert "TYAGI" in result["verified_text"]["1"]


def test_one_tall_box_and_one_box_per_line_agree(block_pdf, tmp_path):
    """The plural form was the workaround, so the fix is only complete when the two paths produce
    the same answer — that is what says the tall box is now processed correctly rather than merely
    not failing."""
    boxes = _line_boxes(block_pdf)
    span = [min(b[0] for b in boxes), boxes[0][1], max(b[2] for b in boxes), boxes[-1][3]]

    tall = redaction.redact_regions(block_pdf, [{"page": 1, "box": span}], str(tmp_path / "1.pdf"))
    each = redaction.redact_regions(block_pdf, [{"page": 1, "boxes": boxes}],
                                    str(tmp_path / "2.pdf"))
    assert tall["verified_text"] == each["verified_text"]


def test_the_block_really_is_gone_and_the_copy_elsewhere_is_not(block_pdf, out):
    """The contract the tool actually promises: these boxes are empty, nothing wider. The same name
    lower down survives — which is correct, and is the gap the tool doc now points at."""
    boxes = _line_boxes(block_pdf)
    span = [min(b[0] for b in boxes), boxes[0][1], max(b[2] for b in boxes), boxes[-1][3]]
    redaction.redact_regions(block_pdf, [{"page": 1, "box": span}], out)

    text = _text(out, 0)
    assert "94568" not in text                      # only ever appeared in the block
    assert "appears again lower down" in text       # outside the boxes, untouched


def test_an_impossible_budget_is_reported_as_such_not_as_a_contradiction(monkeypatch):
    """The second half of TC-005's error. When more boxes claim a token than the source ever had,
    the budget goes negative — and the message printed `max(allowed, 0)`, so an impossible -1 was
    rendered as `at most 0 expected` beside `still appears 0 time(s)`. That reads as a
    contradiction and sent the reporter hunting for a comparison bug that did not exist."""
    from klarpdf.mcp_bridge.redaction import _shortfall

    impossible = _shortfall(1, "TYAGI1703", "/tmp/x.pdf", found=0, allowed=-1,
                            before=0, covered=1, engine="PyMuPDF")
    assert "at most 0 expected" not in impossible
    assert "no output could satisfy" in impossible
    assert "not a leak" in impossible

    ordinary = _shortfall(1, "SECRET", "/tmp/x.pdf", found=2, allowed=1,
                          before=3, covered=2, engine="PyMuPDF")
    assert "still appears 2 time(s)" in ordinary and "at most 1 expected" in ordinary


# ---- M98 / TC-007: the two silent failures redaction had no counterweight for ------------------


@pytest.fixture
def policy_pdf(tmp_path) -> str:
    """A policy number written two ways, plus a page full of standalone digits — the two halves of
    TC-007 in one document."""
    path = str(tmp_path / "policy.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 90), "Policy Number: 607347469 203 1", fontsize=10)
    page.insert_text((60, 110), "Reference 6073474692031 on file", fontsize=10)
    page.insert_text((60, 130), "item 1 of 1, line 1, note 1, page 1", fontsize=10)
    page.insert_text((60, 150), "row 1 col 1 total 1 sum 1 count 1", fontsize=10)
    doc.save(path)
    doc.close()
    return path


def test_a_variant_spelling_left_in_the_file_is_reported(policy_pdf, out):
    """TC-007 FINDING 2. `607347469 203 1` and `6073474692031` are one policy number written two
    ways, and a literal scan sees neither in the other — so redacting one form reported the file
    clean while the other was still in it. Nothing is deleted here: the tool reports the spelling
    and the caller decides, because whether two spellings mean one value is a fact about the
    document."""
    result = redaction.redact_text(policy_pdf, "607347469 203 1", out, whole_words=True)

    assert result["residual_literal"] == 0            # the literal scan is genuinely blind to it
    assert result["residual_normalized"] == [
        {"as_written": "6073474692031", "pages": [1], "count": 1}
    ]
    assert "written differently" in "\n".join(result["warnings"])


def test_an_identifier_broken_by_a_line_wrap_is_reported(tmp_path, out):
    """Found while measuring the corpus rather than in the report: a number split across a line
    break (`526-\\n5999`) is invisible to every literal check, because the newline is a character
    the query does not have. Normalising separators is what makes it visible."""
    path = str(tmp_path / "wrapped.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 90), "Call 526-5999 for support", fontsize=10)
    page.insert_text((60, 130), "or dial 526-", fontsize=10)
    page.insert_text((60, 145), "5999 after hours", fontsize=10)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, "526-5999", out, whole_words=True)
    assert result["residual_normalized"], "the wrapped copy was not reported"


def test_no_variant_no_warning(secret_pdf, out):
    """The quiet case stays quiet, or the noisy one stops being read.

    Changed deliberately at M98.1: this used to assert the *key* was absent when nothing was found.
    That is the contract the TC-007 retest asked to change, and rightly — omitting the field made
    "looked and found none" indistinguishable from "never looked", and the second reads as the
    first. The list is now always present; what stays quiet is the warning.
    """
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert result["residual_normalized"] == []
    assert "warnings" not in result


@pytest.mark.parametrize("query", ["1 2", "000000", "CA 1"])
def test_a_short_or_degenerate_query_never_triggers_a_variant_scan(tmp_path, out, query):
    """The floor is set by measurement, not taste: over 49 documents every false positive came from
    a query like these — `000000` matched across `708.000 0.00`, digits welded from two unrelated
    numbers. Nothing below the floor is scanned."""
    from klarpdf.mcp_bridge.redaction import _variant_residuals

    assert _variant_residuals("708.000 0.00 and 1-2 and CA-1", query, match_case=False) == []


def test_the_boundary_test_reads_the_source_not_the_normalised_stream():
    """TC-007 proposed requiring that the match "not sit inside a longer alphanumeric run", which
    is vacuous applied to the normalised form — stripping separators makes the whole stream
    alphanumeric, so every interior match is inside a longer run. Judged against the source, a
    query embedded in a longer identifier is correctly not a variant."""
    from klarpdf.mcp_bridge.redaction import _variant_residuals

    assert _variant_residuals("ref 1234567 here", "123-4567", match_case=False) == ["1234567"]
    assert _variant_residuals("ref 99123456789 here", "123-4567", match_case=False) == []


def test_over_redaction_is_reported_against_the_phrase_the_caller_meant(policy_pdf, out):
    """TC-007 FINDING 1. Default mode is a word list, so this query became three words — one of
    them `1` — and every standalone digit in the document was destroyed while the call reported
    zero residuals and cross-engine verification. Under-redaction had two checks; over-redaction
    had none, and it is the harder one to notice: a missed occurrence survives in the output and
    can be looked for, while destroyed content leaves no trace there at all."""
    result = redaction.redact_text(policy_pdf, "607347469 203 1", out)

    assert result["matches"] > 10
    terms = {entry["term"]: entry["matches"] for entry in result["query_terms"]}
    assert terms["1"] > terms["607347469"]
    warning = "\n".join(result["warnings"])
    assert "whole_words" in warning and "more than the phrase" in warning


def test_a_deliberate_word_list_is_not_warned_about(tmp_path, out):
    """The signal is "did you mean the phrase?", not "is one term commoner?" — share alone would
    fire on any two-word query whose second word happens to be more frequent. A query whose phrase
    never occurs is unambiguously a word list, and must stay quiet."""
    path = str(tmp_path / "names.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 90), "Smith reported and Jones agreed", fontsize=10)
    page.insert_text((60, 110), "Smith again, and Smith once more", fontsize=10)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, "Smith Jones", out)
    assert result["matches"] == 4                       # it did redact both words everywhere…
    assert "warnings" not in result                     # …and that is what was asked for


def test_phrase_mode_is_never_warned_about_for_over_redaction(policy_pdf, out):
    result = redaction.redact_text(policy_pdf, "607347469 203 1", out, whole_words=True)
    assert "query_terms" not in result                  # one term; nothing was split
    assert not any("whole_words` was not set" in w for w in result.get("warnings", []))


# ---- M98.1 / TC-007 retest: the floor was blunter than the risk ------------------------------


@pytest.fixture
def variants_pdf(tmp_path) -> str:
    """Structured identifiers a person would type, each present in two or three spellings."""
    path = str(tmp_path / "variants.pdf")
    doc = fitz.open()
    page = doc.new_page()
    for row, line in enumerate([
        "SSN 999 99 9999 on record", "also 999-99-9999 and 999999999",
        "code AB 12 CD here", "also AB-12-CD there",
        "card 4444 5555 issued", "also 4444-5555 noted",
    ]):
        page.insert_text((50, 70 + row * 18), line, fontsize=10)
    doc.save(path)
    doc.close()
    return path


@pytest.mark.parametrize("query, expected", [
    ("999 99 9999", ["999-99-9999", "999999999"]),   # one repeated digit — was skipped
    ("AB 12 CD", ["AB-12-CD"]),                      # six normalised characters — was skipped
    ("4444 5555", ["4444-5555"]),                    # two distinct digits — was skipped
])
def test_a_punctuated_query_is_scanned_however_short_or_repetitive(
    variants_pdf, out, query, expected
):
    """TC-007 retest. The first floor applied to every query and silently skipped three obviously
    structured identifiers — two for repeating a character, one for being six characters long.

    Separators are the caller saying *this is a structured value*: `999 99 9999` has already
    declared what it is, while a bare `000000` could be anything and has to earn the scan. Measured
    over the same 49 documents, scanning 36 more queries produced exactly the same 41 hits, so the
    relaxation costs no precision.
    """
    result = redaction.redact_text(variants_pdf, query, out, whole_words=True)
    assert [v["as_written"] for v in result["residual_normalized"]] == expected


def test_a_bare_repetitive_run_is_still_not_scanned(tmp_path, out):
    """The other side of the same rule, and the reason there is a floor at all: `000000` matched
    across `708.000 0.00` in the corpus — digits from two unrelated numbers welded by dropping the
    separators. An unpunctuated query has declared nothing and still has to earn it."""
    path = str(tmp_path / "bare.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((50, 70), "value 000000 and 708.000 0.00 here", fontsize=10)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, "000000", out)
    assert result["residual_normalized"] is None


def test_scanned_and_found_nothing_is_not_spelled_the_same_way_as_never_scanned(
    variants_pdf, secret_pdf, out, tmp_path
):
    """TC-007 retest's own suggested minimum, and the sharpest point in it: the feature exists to
    close an *invisible* failure, so when it declines it must not look like a clean result. A list
    means it looked; `null` means it did not, and the `null` says why."""
    looked = redaction.redact_text(secret_pdf, SECRET, out)
    assert looked["residual_normalized"] == []          # looked, found none
    assert not any("NOT scanned" in w for w in looked.get("warnings", []))

    did_not_look = redaction.redact_text(variants_pdf, "AB", str(tmp_path / "b.pdf"))
    assert did_not_look["residual_normalized"] is None  # did not look…
    assert any("NOT scanned" in w for w in did_not_look["warnings"])   # …and says so


def test_the_key_is_always_present(secret_pdf, out):
    """Absence of the key must never be a third answer."""
    assert "residual_normalized" in redaction.redact_text(secret_pdf, SECRET, out)


# ---- M102: the coverage-gap report crashed instead of firing ----------------------------------


def test_a_coverage_gap_raises_redaction_leak_and_not_a_key_error(secret_pdf):
    """The **type** is the contract, because that is what deletes the output.

    `_no_residual_match` pass 1 is the check that catches a matching bug — an occurrence the matcher
    never boxed, which is the failure with teeth (TC-001). Building its message read `hit['box']`,
    but a hit has carried `boxes` (one per line) since #250, so the line raised `KeyError` before it
    could raise `RedactionLeak`. `_finish` catches only `RedactionLeak`, so the wrong exception
    escaped **past the delete**: a file that had just failed verification stayed on disk, and the
    "never leave a false-secure file behind" invariant was broken by its own error handler.

    Asserted here against an un-redacted file, which is the honest way to make pass 1 find something
    — no monkeypatching of the thing under test.
    """
    with pytest.raises(RedactionLeak, match="coverage gap"):
        redaction._no_residual_match(
            secret_pdf, "SECRET", match_case=False, whole_words=False,
            scope={1}, password=None,
        )


def test_the_leak_message_names_where_it_found_them(secret_pdf):
    """A message that cannot be built is worse than a vague one, so pin that it carries coordinates
    a caller can act on rather than merely not crashing."""
    with pytest.raises(RedactionLeak) as caught:
        redaction._no_residual_match(
            secret_pdf, "SECRET", match_case=False, whole_words=False,
            scope={1}, password=None,
        )
    assert "page 1 at [[" in str(caught.value)
    assert "has been deleted" in str(caught.value)


# ---- M100: one call, several queries ---------------------------------------------------------


@pytest.fixture
def overlapping_pdf(tmp_path) -> str:
    """The TC-007 shape: an identifier that also occurs inside a longer spelling of itself.

    `607347469 203 1` on line 1 contains `607347469`, which also stands alone on line 2. Redacting
    both is the *motivating* case for multi-query, so it cannot be rejected as an edge case — and it
    is exactly what drives the coverage budget negative if boxes are counted rather than characters.
    """
    path = str(tmp_path / "policy.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 100), "Policy 607347469 203 1 issued", fontsize=12)
    page.insert_text((40, 130), "Ref 607347469 on file", fontsize=12)
    doc.save(path)
    doc.close()
    return path


def test_overlapping_queries_verify_in_one_pass(overlapping_pdf, out):
    """The case that could not work before: two terms where one match contains the other.

    Counting box-hits gave `covered=3` against a page containing the token twice, so the budget was
    `2 - 3 = -1` — an expectation no output can satisfy — and M97's impossible-budget path deleted a
    redaction that was entirely correct. Counting characters once fixes it without merging any
    rectangles, which matters: a union across two lines would have widened the deletion.
    """
    result = redaction.redact_text(
        overlapping_pdf, None, out, queries=["607347469 203 1", "607347469"], whole_words=True
    )
    assert "607347469" not in _text(out, 0)
    assert result["queries"][0]["matches"] == 1
    assert result["queries"][1]["matches"] == 2   # inside the phrase, and standalone
    assert all(entry["residual_matches"] == 0 for entry in result["queries"])


def test_the_result_is_the_same_whichever_order_the_queries_come_in(overlapping_pdf, tmp_path):
    """The ordering hazard M100 retires. Chained calls had to run longest-query-first or the short
    one ate the long one's text and left fragments; here every box is computed against the intact
    source before anything is applied, so order cannot matter."""
    long_first = str(tmp_path / "long.pdf")
    short_first = str(tmp_path / "short.pdf")
    redaction.redact_text(overlapping_pdf, None, long_first,
                          queries=["607347469 203 1", "607347469"], whole_words=True)
    redaction.redact_text(overlapping_pdf, None, short_first,
                          queries=["607347469", "607347469 203 1"], whole_words=True)
    assert _text(long_first, 0) == _text(short_first, 0)


def test_one_call_removes_what_the_chain_removes(secret_pdf, tmp_path):
    """The equivalence that makes this a convenience rather than a second behaviour."""
    chained_a = str(tmp_path / "chain-a.pdf")
    chained_b = str(tmp_path / "chain-b.pdf")
    redaction.redact_text(secret_pdf, SECRET, chained_a)
    redaction.redact_text(chained_a, PUBLIC, chained_b)

    at_once = str(tmp_path / "once.pdf")
    redaction.redact_text(secret_pdf, None, at_once, queries=[SECRET, PUBLIC])

    assert _text(at_once, 0) == _text(chained_b, 0)
    assert _text(at_once, 1) == _text(chained_b, 1)


def test_every_query_is_verified_not_just_the_first(secret_pdf, out, monkeypatch):
    """Each query gets the same residual check it would get alone — the guarantee that makes one
    call as safe as the chain. Faked by making the *second* query's check find a leak, since a real
    coverage gap needs a matcher bug to arrange."""
    real = redaction._no_residual_match

    def fail_on_public(written, query, **kwargs):
        if query == PUBLIC:
            raise redaction.RedactionLeak("planted: PUBLIC was not fully removed")
        return real(written, query, **kwargs)

    monkeypatch.setattr(redaction, "_no_residual_match", fail_on_public)
    with pytest.raises(redaction.RedactionLeak, match="planted"):
        redaction.redact_text(secret_pdf, None, out, queries=[SECRET, PUBLIC])
    assert not os.path.exists(out)   # and the output is still deleted


def test_a_query_that_matches_nothing_warns_instead_of_failing_the_call(overlapping_pdf, out):
    """Failing the whole call would delete a verified output that correctly removed the others,
    leaving the caller worse off than the warning does."""
    result = redaction.redact_text(
        overlapping_pdf, None, out, queries=["607347469", "NOT-IN-THIS-FILE"], whole_words=True
    )
    found, missing = result["queries"]
    assert found["matches"] == 2 and missing["matches"] == 0
    assert any("matched nothing" in w and "NOT-IN-THIS-FILE" in w for w in result["warnings"])
    assert os.path.exists(out)


def test_no_query_matching_anything_still_fails(overlapping_pdf, out):
    """The rule that a redaction reporting success over a file it did not change is how a secret
    ships — unchanged, just now applying to the whole set."""
    with pytest.raises(ValueError, match="was not found"):
        redaction.redact_text(overlapping_pdf, None, out, queries=["NOPE", "ALSO-NOPE"])
    assert not os.path.exists(out)


def test_a_single_query_still_returns_exactly_the_old_shape(secret_pdf, out):
    """`queries` must not change what a one-query call replies, or every existing caller has to
    learn a new shape to keep doing what it was doing."""
    result = redaction.redact_text(secret_pdf, SECRET, out)
    assert result["query"] == SECRET
    assert "queries" not in result
    assert result["residual_matches"] == 0
    assert "residual_literal" in result and "residual_normalized" in result


def test_one_query_given_as_a_list_reports_as_a_list(secret_pdf, out):
    """The shape follows which parameter was used, not how many queries happened to be in it — a
    caller that always passes `queries` gets one stable shape to parse."""
    result = redaction.redact_text(secret_pdf, None, out, queries=[SECRET])
    assert "query" not in result
    assert [entry["query"] for entry in result["queries"]] == [SECRET]


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"query": "x", "queries": ["y"]}, "not both/neither"),
        ({"query": None, "queries": None}, "not both/neither"),
        ({"query": None, "queries": []}, "must remove something"),
        ({"query": None, "queries": ["ok", "   "]}, "is empty"),
        ({"query": None, "queries": ["ok", 7]}, "must be a string"),
    ],
)
def test_the_one_or_many_pair_is_validated(secret_pdf, out, kwargs, expected):
    """A call carrying both has two readings, and neither is safe to guess at in a tool that
    deletes."""
    query = kwargs.pop("query")
    with pytest.raises(ValueError, match=expected):
        redaction.redact_text(secret_pdf, query, out, **kwargs)
    assert not os.path.exists(out)


def test_a_repeated_query_is_not_reported_twice(secret_pdf, out):
    """Asking twice is not an error, but reporting it twice would suggest the tool did it twice."""
    result = redaction.redact_text(secret_pdf, None, out, queries=[SECRET, SECRET])
    assert len(result["queries"]) == 1


def test_per_query_warnings_survive_together(tmp_path, out):
    """Two queries each producing their own warning must both arrive — `_merged` concatenates, and
    a dropped warning is the failure this module exists to prevent."""
    path = str(tmp_path / "two.pdf")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 100), "Smith and Smithsonian", fontsize=12)
    page.insert_text((40, 130), "Jones and Jonestown", fontsize=12)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, None, out, queries=["Smith", "Jones"], whole_words=True)
    warnings = " ".join(result["warnings"])
    assert "'Smith'" in warnings and "'Jones'" in warnings
    assert [entry["residual_literal"] for entry in result["queries"]] == [1, 1]


# ---- M103 / TC-007+008: what the reply says about what it did not look at --------------------


@pytest.fixture
def three_page_pdf(tmp_path) -> str:
    """The same value on every page — so `pages` genuinely leaves copies behind."""
    path = str(tmp_path / "policy.pdf")
    doc = fitz.open()
    for _ in range(3):
        doc.new_page().insert_text((40, 100), "policy 607347469 203 1 here", fontsize=12)
    doc.save(path)
    doc.close()
    return path


# --- Finding B: a single-character redaction was verified by nothing -------------------------


def test_a_single_character_token_is_reported_and_verified(tmp_path, out):
    """`verified_text: {}` beside `boxes_redacted: 2` was a contradiction in one reply — and worse
    than cosmetic, because that dict *is* what `_verify` checks, so the box-level cross-engine
    check ran zero assertions for the redaction (TC-008 Finding B)."""
    path = str(tmp_path / "one.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((40, 100), "Item 1 and item 1 again, ref 2031", fontsize=12)
    doc.save(path)
    doc.close()

    result = redaction.redact_text(path, "1", out, whole_words=True)
    assert result["boxes_redacted"] == 2
    assert result["verified_text"] == {"1": ["1"]}


def test_the_one_character_budget_can_actually_fail(tmp_path):
    """The check has to be able to *fail*, or admitting the token is decoration.

    Driven through `_verify` directly against an un-redacted file, claiming both occurrences of `1`
    were covered. Monkeypatching `_count` — the first thing I tried — proves nothing: it inflates
    the `before` and the `after` equally, the budget shifts by the same amount on both sides, and
    the assertion passes exactly as it did before.
    """
    path = str(tmp_path / "one.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((40, 100), "Item 1 and item 1 again", fontsize=12)
    doc.save(path)
    doc.close()

    expectations = {1: {"boxes": {"1": 2},
                        "fitz_before": {"1": 2},
                        "poppler_before": {"1": 2}}}
    with pytest.raises(redaction.RedactionLeak, match="'1'"):
        redaction._verify(path, expectations, None)


# --- Finding A: one warning per miss buried the one that mattered ----------------------------


def test_many_misses_collapse_into_one_warning(secret_pdf, out):
    """59 near-identical ~330-character warnings is not a size problem, it is a **dilution**
    problem: a genuine over-redaction warning among them arrives as line 37 of 59 (TC-007 Finding
    A). Uses `residual_literal`'s established `(+N more)` idiom."""
    misses = [f"ZZ{i:03}NOTHERE" for i in range(8)]
    result = redaction.redact_text(secret_pdf, None, out, queries=[SECRET, *misses])

    zero = [w for w in result["warnings"] if "matched nothing" in w]
    assert len(zero) == 1
    assert "8 of 9 queries matched nothing" in zero[0]
    assert "+5 more" in zero[0]
    assert [e["matches"] for e in result["queries"]].count(0) == 8   # still per-query in `queries[]`


def test_a_few_misses_are_still_named_individually(secret_pdf, out):
    """Aggregation must not start so early that the useful case loses its detail."""
    result = redaction.redact_text(secret_pdf, None, out, queries=[SECRET, "ZZNOPE", "ZZALSONOPE"])
    (zero,) = [w for w in result["warnings"] if "matched nothing" in w]
    assert "'ZZNOPE'" in zero and "'ZZALSONOPE'" in zero
    assert "more" not in zero


# --- Findings D and E: the reply never said which pages it read ------------------------------


def test_the_reply_states_which_pages_the_scans_read(three_page_pdf, out):
    """`residual_literal: 0` and `residual_normalized: []` are documented as "the scan ran and
    found nothing". Under `pages` they described a document the scans read one page of, and
    `pages_redacted` is not a substitute — it lists where boxes landed, a strictly smaller set."""
    result = redaction.redact_text(three_page_pdf, "607347469 203 1", out,
                                   whole_words=True, pages=[1, 2])
    assert result["residual_scope"] == [1, 2]
    assert any("covered pages [1, 2] only" in w for w in result["warnings"])


def test_an_unscoped_call_reports_the_whole_document_and_does_not_warn(three_page_pdf, out):
    """Omitting `pages` must stay exactly as it was — the scope is every page and there is nothing
    to disclose, so no warning appears."""
    result = redaction.redact_text(three_page_pdf, "607347469 203 1", out, whole_words=True)
    assert result["residual_scope"] == [1, 2, 3]
    assert not any("only" in w and "residual scans" in w for w in result.get("warnings", []))


def test_a_zero_match_under_pages_blames_the_page_filter_not_the_spelling(three_page_pdf, out):
    """It sent the caller to audit their query when the cause was their own page restriction — which
    the response already knew about (TC-007 Finding E)."""
    result = redaction.redact_text(three_page_pdf, None, out, whole_words=True, pages=[1],
                                   queries=["607347469 203 1", "ABSENT-TERM"])
    (zero,) = [w for w in result["warnings"] if "matched nothing" in w]
    assert "restricted to pages [1]" in zero
    assert "spelled in a way" not in zero


def test_without_pages_the_zero_match_advice_is_unchanged(secret_pdf, out):
    result = redaction.redact_text(secret_pdf, None, out, queries=[SECRET, "ZZNOPE"])
    (zero,) = [w for w in result["warnings"] if "matched nothing" in w]
    assert "spelled in a way" in zero
    assert "restricted to pages" not in zero
