"""The test workflow's gates: which pull requests skip which tests (M179.5, M193).

Each test job in `.github/workflows/test.yml` starts by running `.github/scripts/test_gate.sh`,
which decides whether the job's tests are needed. A job skips when nothing it tests changed in the
whole pull request, or when nothing it tests changed since the previous commit and the job passed
there (M193). The bridge's text, `klarpdf/mcp_bridge/text/`, is Markdown but counts as code: the
server reads it and the tests check it (M179.5).

These tests run the script with stand-ins for `git` and `gh`, so they check what it decides, not how
it is written. Then they check that every gated job calls it the right way.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"
GATE = ROOT / ".github" / "scripts" / "test_gate.sh"

STAND_INS = r"""
git() {
    case "$1 $3" in
        "diff "*...*) if [ -n "$FILES_IN_PR" ]; then printf '%s\n' "$FILES_IN_PR"; fi ;;
        "diff "*) if [ -n "$FILES_SINCE" ]; then printf '%s\n' "$FILES_SINCE"; fi ;;
        "cat-file "*) [ "$BEFORE_IS_HERE" = yes ] ;;
    esac
}
gh() { printf '%s\n' "$PREVIOUS"; }
export -f git gh
"""


def gate(tmp_path: Path, kind: str, in_pr: list[str], since: list[str] | None = None, *,
         before: str = "before", before_is_here: bool = True, previous: str = "success") -> bool:
    """Whether the gate tells a job of ``kind`` to skip. ``since`` is what changed since the
    previous commit; ``None`` means this is the pull request's first run."""
    output = tmp_path / "output"
    output.write_text("", encoding="utf-8")
    subprocess.run(
        ["bash", "-c", STAND_INS + f'bash "{GATE.as_posix()}" {kind}'],
        env={
            **os.environ,
            "FILES_IN_PR": "\n".join(in_pr), "FILES_SINCE": "\n".join(since or []),
            "BEFORE_SHA": "" if since is None else before, "BEFORE_IS_HERE": "yes" if before_is_here else "no",
            "PREVIOUS": previous, "BASE_SHA": "base", "HEAD_SHA": "head", "CHECK_NAME": "pytest",
            "GH_REPO": "owner/repo", "GITHUB_OUTPUT": str(output),
        },
        check=True,
        capture_output=True,
    )
    result = output.read_text(encoding="utf-8").strip()
    assert result in ("skip=true", "skip=false"), result
    return result == "skip=true"


needs_bash = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="the gates are bash scripts; on Windows `bash` may be WSL's, which cannot see this folder",
)

CODE, DOC, TEXT = "klarpdf/mcp_bridge/server.py", "README.md", "klarpdf/mcp_bridge/text/tools/merge.md"
APP = "main_window.py"


@needs_bash
@pytest.mark.parametrize(
    ("kind", "in_pr", "since", "options", "skips"),
    [
        # The whole pull request (M179.5): Markdown is skipped, except the bridge's text.
        ("full", [DOC], None, {}, True),
        ("full", ["PLAN.md", "docs/milestones/M179.md"], None, {}, True),
        ("full", ["klarpdf/mcp_bridge/README.md"], None, {}, True),
        ("full", [TEXT], None, {}, False),
        ("full", ["klarpdf/mcp_bridge/text/server.md"], None, {}, False),
        ("full", [DOC, TEXT], None, {}, False),
        ("full", [CODE], None, {}, False),
        ("full", [], None, {}, False),
        ("bridge", [APP, DOC], None, {}, True),
        ("bridge", [CODE], None, {}, False),
        ("bridge", [".github/scripts/test_gate.sh"], None, {}, False),
        # A later commit (M193): skip only when nothing tested changed since a commit that passed.
        ("full", [CODE, DOC], [DOC], {}, True),
        ("full", [CODE, DOC], [DOC], {"previous": "failure"}, False),
        ("full", [CODE, DOC], [DOC], {"previous": ""}, False),
        ("full", [CODE, DOC], [DOC], {"previous": "cancelled"}, False),
        ("full", [CODE, DOC], [CODE], {}, False),
        ("full", [CODE, DOC], [TEXT], {}, False),
        ("full", [CODE, DOC], [DOC], {"before_is_here": False}, False),
        ("full", [CODE, DOC], [], {}, False),
        ("bridge", [CODE, APP], [APP], {}, True),
        ("bridge", [CODE, APP], [APP], {"previous": "failure"}, False),
        ("bridge", [CODE, APP], [CODE], {}, False),
        ("bridge", [CODE, APP], [], {}, False),
    ],
    ids=[
        "readme", "plan-and-milestone", "bridge-readme", "tool-text", "server-text", "readme-and-text",
        "code", "nothing", "bridge-untouched", "bridge-code", "bridge-gate-script",
        "docs-since-a-pass", "docs-since-a-failure", "docs-since-no-result", "docs-since-a-cancel",
        "code-since", "text-since", "previous-commit-gone", "nothing-since",
        "bridge-app-since-a-pass", "bridge-app-since-a-failure", "bridge-code-since", "bridge-nothing-since",
    ],
)
def test_the_gate_skips_only_what_it_should(tmp_path, kind, in_pr, since, options, skips):
    assert gate(tmp_path, kind, in_pr, since, **options) is skips


GATED_JOBS = {
    "pytest": ("pytest", "full"),
    "windows": ("windows", "full"),
    "bridge": ("bridge", "bridge"),
    "bridge-windows": ("bridge-windows", "bridge"),
    "bridge-pyver": ('"bridge-pyver (${{ matrix.python-version }})"', "bridge"),
}
"""Each gated job, the name GitHub gives its check, and what it tests. A job's gate reads that check
on the previous commit, so a wrong name would never find a pass and would only run more often."""


def test_every_gated_job_runs_the_gate_with_its_own_check_name():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    found = {}
    for job in re.finditer(r"^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)", workflow, re.M | re.S):
        step = re.search(r"- name: Does this job need to run\?\n(.*?)\n        run: (.*?)\n", job.group(2), re.S)
        if step:
            check = re.search(r"CHECK_NAME: (.*)", step.group(1))
            kind = re.fullmatch(r"bash \.github/scripts/test_gate\.sh (\w+)", step.group(2))
            assert check and kind, job.group(1)
            assert "BEFORE_SHA: ${{ github.event.before }}" in step.group(1), job.group(1)
            found[job.group(1)] = (check.group(1).strip(), kind.group(1))
    assert found == GATED_JOBS


def test_the_gates_may_read_check_results():
    assert re.search(r"^permissions:\n(?:  .*\n)*?  checks: read", WORKFLOW.read_text(encoding="utf-8"), re.M)


def test_a_push_to_main_runs_for_the_bridges_text():
    """GitHub applies the patterns in order, and a later one overrides an earlier one: run for
    everything, drop Markdown, then take the bridge's text back."""
    workflow = WORKFLOW.read_text(encoding="utf-8")
    push = re.search(r"\n  push:\n(.*?)\n  pull_request:", workflow, re.S)
    assert push, "no push trigger before pull_request in test.yml"
    assert not re.search(r"^\s+paths-ignore:", push.group(1), re.M), "paths-ignore cannot bring the text back"
    assert re.findall(r'^\s+- "([^"]+)"', push.group(1), re.M) == ["**", "!**.md", "klarpdf/mcp_bridge/text/**"]
