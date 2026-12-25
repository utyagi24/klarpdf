"""The mark on a functional case that KlarPDF gets wrong today: ``functional_tests/known_defects.py`` (M226)."""

from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError

import pytest

from functional_tests import known_defects
from functional_tests.known_defects import check


@pytest.mark.parametrize(("answer", "says"), [
    ({"state": "open"}, None),
    ({"state": "closed"}, "that issue is closed"),
    ({"state": "open", "pull_request": {}}, "there is no issue"),
    (HTTPError("", 404, "", None, None), "there is no issue"),
    (HTTPError("", 403, "", None, None), "no answer"),   # asked too often
    (URLError("no connection"), "no answer"),
], ids=["open", "closed", "a pull request", "none", "refused", "no connection"])
def test_a_mark_is_right_only_while_its_issue_is_open(monkeypatch, answer, says):
    def urlopen(_request, timeout):
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(known_defects, "urlopen", urlopen)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    wrong, silent = check([("cases/TEXT.md:9", "TEXT-07", 582)])
    assert silent == ([582] if says == "no answer" else [])
    if says in (None, "no answer"):
        assert not wrong
    else:
        assert len(wrong) == 1
        assert says in wrong[0]
