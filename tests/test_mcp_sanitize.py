"""The bridge's ``sanitize`` (M219.2), where no test PDF of the cases in ``functional_tests/cases/SANITIZE.md``
helps."""

from __future__ import annotations

import pytest

from klarpdf.mcp_bridge.sanitizing import sanitize
from klarpdf.model import sanitized_copy
from klarpdf.model.redaction_warnings import ADOBES_SEAL
from tests.built_pdf import PDFS, sealed_pdf

OFFER, FORM = (str(PDFS / name) for name in ("offer.pdf", "form-fields.pdf"))


def test_the_user_agrees_that_the_seal_for_adobe_reader_goes(tmp_path):
    sealed, out = sealed_pdf(tmp_path), str(tmp_path / "new.pdf")
    asked = sanitize(sealed, ["properties"], out)
    [one] = asked["when_sanitized"]
    assert not asked["written"] and one["kind"] == "Signature" and "Adobe" in one["found"][0]["about"]
    assert "signature" in asked["note"] and "mark" not in asked["note"]
    assert sanitize(sealed, ["properties"], out, confirm=True)["signatures_removed"] == [ADOBES_SEAL]


def test_a_reply_stays_short(tmp_path):
    """Each list says how many of its entries are not there."""
    looked = sanitize(FORM, max_chars=0)
    assert all(kind["not_listed"] == kind["count"] and not kind["things"] for kind in looked["found"])
    kinds = [kind["kind"] for kind in looked["found"]]
    done = sanitize(FORM, kinds[1:], str(tmp_path / "new.pdf"), max_chars=0)
    assert all(kind["not_listed"] == kind["count"] for kind in (*done["removed"], *done["still_there"]))
    assert done["needs_flatten_not_listed"] and not done["needs_flatten"]


def test_a_file_with_something_still_in_it_is_not_written(tmp_path, monkeypatch):
    monkeypatch.setattr(sanitized_copy, "remove", lambda *_all: None)
    with pytest.raises(ValueError, match=r"still in it: Bookmarks: .*\. No file was written"):
        sanitize(OFFER, ["bookmarks"], str(tmp_path / "new.pdf"))
    assert not [*tmp_path.iterdir()]
