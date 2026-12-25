"""The issues of the known defects: does GitHub still have each of them open? (M226)

A case that KlarPDF gets wrong today is marked with its issue, as in ``(app, known defect #582)``. Such a case may fail,
so the mark is only right while the issue is open. This asks GitHub, once for each issue, and sends it nothing but the
issue's number.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

_ISSUES = "https://api.github.com/repos/utyagi24/klarpdf/issues"
#: Seconds to wait for an answer.
_PATIENCE_S = 5
#: On GitHub the answer is needed, so it is asked for this many times.
_TRIES = 3

#: What GitHub says of an issue.
OPEN, CLOSED, NOT_AN_ISSUE = "open", "closed", "not an issue"


def on_github() -> bool:
    """Is this a run on GitHub? There the answer must come: a check that quietly stops working checks nothing."""
    return os.environ.get("GITHUB_ACTIONS") == "true"


def state_of(issue: int) -> str | None:
    """What GitHub says of ``issue``, or ``None`` when it does not answer, as with no connection."""
    request = Request(f"{_ISSUES}/{issue}", headers={"Accept": "application/vnd.github+json"})
    if token := os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {token}")
    tries = _TRIES if on_github() else 1
    for n in range(tries):
        try:
            with urlopen(request, timeout=_PATIENCE_S) as reply:
                found = json.load(reply)
            return NOT_AN_ISSUE if "pull_request" in found else str(found["state"])
        except HTTPError as error:
            if error.code in (404, 410):   # there is none, or it was deleted
                return NOT_AN_ISSUE
        except (OSError, ValueError):   # no connection, or no answer in time, or not a whole one
            pass
        if n + 1 < tries:
            time.sleep(2 * (n + 1))
    return None


def check(marked: Iterable[tuple[str, str, int]],
          ask: Callable[[int], str | None] = state_of) -> tuple[list[str], list[int]]:
    """Ask about the issue of each case in ``marked``: where the case is, its name, and its issue. What is wrong with
    the marks, and the issues that GitHub said nothing about."""
    cases = list(marked)
    issues = sorted({issue for _where, _name, issue in cases})
    if not issues:
        return [], []
    with ThreadPoolExecutor(max_workers=8) as several:
        states = dict(zip(issues, several.map(ask, issues), strict=True))
    wrong = []
    for where, name, issue in cases:
        if states[issue] == CLOSED:
            wrong.append(f"{where}: {name} is marked as known defect #{issue}, and that issue is closed. If the case "
                         "passes, take the mark off. If it fails, open the issue again")
        elif states[issue] == NOT_AN_ISSUE:
            wrong.append(f"{where}: {name} is marked as known defect #{issue}, and there is no issue with that number")
    return wrong, [issue for issue in issues if states[issue] is None]
