"""The bridge's ``flatten`` (M218.2), where no test PDF of the cases in ``functional_tests/cases/FLATTEN.md`` helps."""

from __future__ import annotations

import pytest

from klarpdf.mcp_bridge.flattening import flatten
from klarpdf.model import flattened_copy
from klarpdf.model.redaction_checks import Fault
from tests.built_pdf import PDFS, sealed_pdf

SETTLEMENT, INSPECTION = (str(PDFS / name) for name in ("settlement.pdf", "inspection.pdf"))


def test_the_user_agrees_that_the_seal_for_adobe_reader_goes(tmp_path):
    sealed, out = sealed_pdf(tmp_path), str(tmp_path / "flat.pdf")
    asked = flatten(sealed, out)
    [one] = asked["when_flattened"]
    assert not asked["written"] and one["kind"] == "Signature" and "Adobe" in one["found"][0]["about"]
    assert "signature" in asked["note"] and "mark" not in asked["note"]
    assert flatten(sealed, out, confirm=True)["signatures_removed"] == [one["found"][0]["about"]]


@pytest.mark.parametrize(("path", "lists"), [
    (SETTLEMENT, {"flattened": 9, "unseen": 1, "notes_removed": 4}),
    (INSPECTION, {"flattened": 16, "in_layers_off": 3, "files_moved": 2, "scripts_removed": 1}),
])
def test_a_reply_stays_short(path, lists, tmp_path):
    """Each list says how many of its entries are not there."""
    reply = flatten(path, str(tmp_path / "flat.pdf"), max_chars=0)
    assert {name: reply[f"{name}_not_listed"] for name in lists} == lists
    assert not any(reply[name] for name in lists)


def test_a_file_that_fails_its_check_is_not_written(tmp_path, monkeypatch):
    monkeypatch.setattr(flattened_copy, "faults_in_file", lambda *_file: [Fault("an earlier version")])
    with pytest.raises(ValueError, match=r"earlier version of the document\. No file was written"):
        flatten(SETTLEMENT, str(tmp_path / "flat.pdf"))
    assert not [*tmp_path.iterdir()]
