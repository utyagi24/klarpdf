"""M196 (#501) through the bridge: ``annotate`` and ``set_outline`` work on a file whose
cross-reference table leaves an object number out.

Both tools append to the file they are given, and both failed on such a file with "cannot find
object in xref (3 0 R)". The fix is in the core (``append_options``); ``test_xref_gaps.py`` has
the reasoning and the app's side.
"""

from __future__ import annotations

import pathlib

import pymupdf as fitz
import pytest

from klarpdf.mcp_bridge import annotations, transforms
from tests.conftest import GAPPED_XREF_TEXT, write_gapped_xref_pdf


@pytest.fixture(params=["plain", "stream"])
def gapped_pdf(request, tmp_path) -> str:
    return write_gapped_xref_pdf(str(tmp_path / "gapped.pdf"), request.param)


@pytest.fixture
def out(tmp_path) -> str:
    return str(tmp_path / "out.pdf")


def test_annotate_adds_the_mark(gapped_pdf, out):
    source = pathlib.Path(gapped_pdf).read_bytes()
    with fitz.open(gapped_pdf) as doc:
        boxes = [list(rect) for rect in doc[0].search_for(GAPPED_XREF_TEXT)]
    assert boxes, "the fixture's text was not found, so there is nothing to mark"

    annotations.annotate(gapped_pdf, [{"type": "highlight", "page": 1, "boxes": boxes}], out)

    assert pathlib.Path(out).read_bytes()[: len(source)] == source
    with fitz.open(out) as doc:
        page = doc[0]
        assert [annot.type[1] for annot in page.annots()] == ["Highlight"]


def test_set_outline_adds_the_outline(gapped_pdf, out):
    source = pathlib.Path(gapped_pdf).read_bytes()

    transforms.set_outline(gapped_pdf, [{"level": 1, "title": "Fees", "page": 1}], out)

    assert pathlib.Path(out).read_bytes()[: len(source)] == source
    with fitz.open(out) as doc:
        assert [entry[:3] for entry in doc.get_toc()] == [[1, "Fees", 1]]
