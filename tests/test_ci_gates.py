"""The test workflow's gates: which pull requests skip which tests (M179.5, M193).

Each test job in `.github/workflows/test.yml`, and the functional tests' jobs in `functional.yml` (M222),
starts by running `.github/scripts/test_gate.sh`.
For the installer jobs, a job of its own runs it (M221). The script decides whether the job's tests
are needed. A job skips when nothing it tests changed in the whole pull request, or when the pull
request changed nothing it tests since its previous commit and the job passed there (M193). Code that
came in with a merge of `main` does not count (M210.2). The bridge's text, `klarpdf/mcp_bridge/text/`,
is Markdown but counts as code: the server reads it and the tests check it (M179.5). When only the
functional tests' case documents or the scope table changed, their job on Linux checks those, and runs no case (M230).

These tests run the script in a small git repository of their own, with a stand-in for `gh`, so they
check what it decides, not how it is written. Then they check that every gated job calls it the
right way.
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
FUNCTIONAL = WORKFLOW.with_name("functional.yml")
GATE = ROOT / ".github" / "scripts" / "test_gate.sh"

BASE = "one\ntwo\nthree\n"
"""What every file holds where the pull request starts."""


class PullRequest:
    """A small git repository with a ``main`` and a pull request's branch, checked out."""

    def __init__(self, folder: Path, in_pr: list[str]):
        self.folder = folder
        self.git("init", "-q", "-b", "main")
        self.commit({**{file: BASE for file in (CODE, DOC, TEXT, APP)}, CASES: BASE + HEADING})
        self.git("switch", "-q", "-c", "feature")
        if in_pr:
            self.commit({file: BASE + "the pull request's\n" for file in in_pr})

    def git(self, *args: str, check: bool = True) -> str:
        return subprocess.run(["git", *args], cwd=self.folder, check=check, capture_output=True,
                              text=True, env=GIT_ENV).stdout.strip()

    def commit(self, files: dict[str, str]) -> None:
        """Write ``files`` and commit them, which also ends a merge. No files is an empty commit."""
        for file, text in files.items():
            path = self.folder / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "a commit")

    def change_main(self, files: dict[str, str]) -> None:
        self.git("switch", "-q", "main")
        self.commit(files)
        self.git("switch", "-q", "feature")

    def skips(self, kind: str, before: str = "", previous: str = "success") -> bool:
        """Whether the gate tells a job of ``kind`` to skip."""
        return self.decision(kind, before, previous) == "skip"

    def decision(self, kind: str, before: str = "", previous: str = "success") -> str:
        """What the gate tells a job of ``kind`` to do: "skip", "run", or "documents" to check only those. ``before``
        is the pull request's previous commit, empty on its first run, and ``previous`` is how this job ended there."""
        output = self.folder / ".git" / "output"
        output.write_text("", encoding="utf-8")
        subprocess.run(
            ["bash", "-c", f"gh() {{ echo '{previous}'; }}; export -f gh; bash '{GATE.as_posix()}' {kind}"],
            cwd=self.folder, check=True, capture_output=True,
            env={**GIT_ENV, "BASE_SHA": self.git("rev-parse", "main"),
                 "HEAD_SHA": self.git("rev-parse", "HEAD"), "BEFORE_SHA": before,
                 "CHECK_NAME": "pytest", "GH_REPO": "owner/repo", "GITHUB_OUTPUT": str(output)},
        )
        result = output.read_text(encoding="utf-8").strip()
        return {"skip=true": "skip", "skip=false": "run", "documents=true\nskip=false": "documents"}[result]


GIT_ENV = {
    **os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
    "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com",
}


needs_bash = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="the gates are bash scripts; on Windows `bash` may be WSL's, which cannot see this folder",
)

CODE, DOC, TEXT = "klarpdf/mcp_bridge/server.py", "README.md", "klarpdf/mcp_bridge/text/tools/merge.md"
APP = "main_window.py"
CASES, SCOPE = "functional_tests/cases/PAGES.md", "docs/redaction-scope.md"
HEADING = "## PAGES-01: Turning a page (app, known defect #633)\n"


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
        ("bridge", ["tests/conftest.py"], None, {}, False),     # its tests use the fixtures there
        ("installer", [APP, DOC, "requirements-dev.txt"], None, {}, True),
        ("installer", [CODE], None, {}, False),                 # it goes into the wheel
        ("installer", ["packaging/mcp/installer/install.py"], None, {}, False),
        ("functional", [DOC, "tests/test_editing.py"], None, {}, True),
        ("functional", [APP], None, {}, False),
        ("functional", [TEXT], None, {}, False),
        # A later commit (M193): skip only when nothing tested changed since a commit that passed.
        ("full", [CODE, DOC], [DOC], {}, True),
        ("full", [CODE, DOC], [DOC], {"previous": "failure"}, False),
        ("full", [CODE, DOC], [DOC], {"previous": ""}, False),
        ("full", [CODE, DOC], [DOC], {"previous": "cancelled"}, False),
        ("full", [CODE, DOC], [CODE], {}, False),
        ("full", [CODE, DOC], [TEXT], {}, False),
        ("full", [CODE, DOC], [DOC], {"before": "0" * 40}, False),
        ("full", [CODE, DOC], [], {}, False),
        ("bridge", [CODE, APP], [APP], {}, True),
        ("bridge", [CODE, APP], [APP], {"previous": "failure"}, False),
        ("bridge", [CODE, APP], [CODE], {}, False),
        ("bridge", [CODE, APP], [], {}, False),
    ],
    ids=[
        "readme", "plan-and-milestone", "bridge-readme", "tool-text", "server-text", "readme-and-text",
        "code", "nothing", "bridge-untouched", "bridge-code", "bridge-gate-script",
        "bridge-fixtures", "installer-untouched", "installer-wheel", "installer-itself",
        "functional-untouched", "functional-code", "functional-bridge-text",
        "docs-since-a-pass", "docs-since-a-failure", "docs-since-no-result", "docs-since-a-cancel",
        "code-since", "text-since", "previous-commit-gone", "nothing-since",
        "bridge-app-since-a-pass", "bridge-app-since-a-failure", "bridge-code-since", "bridge-nothing-since",
    ],
)
def test_the_gate_skips_only_what_it_should(tmp_path, kind, in_pr, since, options, skips):
    pr = PullRequest(tmp_path, in_pr)
    if since is not None:
        options = {"before": pr.git("rev-parse", "HEAD"), **options}
        pr.commit({file: BASE + "a later commit's\n" for file in since})
    assert pr.skips(kind, **options) is skips


@needs_bash
@pytest.mark.parametrize(("in_pr", "since", "previous", "linux", "windows"), [
    ({CASES: BASE + HEADING + "## PAGES-02: A new case (app)\n"}, None, "", "documents", "skip"),
    ({SCOPE: "a rule\n"}, None, "", "documents", "skip"),
    ({CASES: BASE + HEADING.replace(", known defect #633", "")}, None, "", "run", "run"),
    ({APP: "code\n"}, {CASES: "another line\n" + HEADING}, "success", "documents", "skip"),
    ({APP: "code\n"}, {CASES: "another line\n" + HEADING}, "failure", "run", "run"),
    ({APP: "code\n"}, {CASES: BASE}, "success", "run", "run"),
], ids=["new-case", "scope", "mark-taken-off", "cases-since-a-pass", "cases-since-a-failure", "case-removed-since"])
def test_the_functional_job_checks_the_documents_alone(tmp_path, in_pr, since, previous, linux, windows):
    """The case documents and the scope table need no case to run, unless a heading that was there has changed: its
    marks say what a failing case means."""
    pr = PullRequest(tmp_path, [])
    pr.commit(in_pr)
    before = ""
    if since is not None:
        before = pr.git("rev-parse", "HEAD")
        pr.commit(since)
    assert [pr.decision(kind, before, previous) for kind in ("functional", "functional-windows")] == [linux, windows]


def _merge_main(pr: PullRequest, resolved: dict[str, str]) -> str:
    """Merge ``main`` into the pull request, with ``resolved`` as the merged text of those files.
    Returns the commit before the merge."""
    before = pr.git("rev-parse", "HEAD")
    pr.git("merge", "--no-ff", "--no-commit", "main", check=False)   # a conflict is an error to git
    pr.commit(resolved)
    return before


@needs_bash
def test_code_that_came_from_main_is_not_the_pull_requests(tmp_path):
    """#569. `main` brought code, and only a Markdown file conflicted."""
    pr = PullRequest(tmp_path, [APP, DOC])
    pr.change_main({CODE: "main's\n" + BASE, DOC: BASE + "main's\n"})
    before = _merge_main(pr, {DOC: BASE + "main's\nthe pull request's\n"})
    assert pr.skips("full", before)


@needs_bash
@pytest.mark.parametrize("previous", ["success", "failure"])
def test_a_merge_of_main_without_a_conflict_skips_after_a_pass(tmp_path, previous):
    """GitHub's Update branch button. Both sides changed the same code file, in different places. The
    pull request changed nothing at all here, and a failure before it must still run."""
    pr = PullRequest(tmp_path, [CODE])
    pr.change_main({CODE: "main's\n" + BASE})
    assert pr.skips("full", _merge_main(pr, {}), previous) is (previous == "success")


@needs_bash
def test_code_changed_while_merging_main_runs(tmp_path):
    pr = PullRequest(tmp_path, [APP, DOC])
    pr.change_main({CODE: "main's\n" + BASE})
    assert not pr.skips("full", _merge_main(pr, {APP: BASE + "changed with the merge\n"}))


@needs_bash
def test_giving_up_a_deletion_while_merging_main_runs(tmp_path):
    """The pull request deleted a file that `main` edited, and the merge keeps `main`'s. Git's own merge
    leaves the same file there, so comparing the two finds no change."""
    pr = PullRequest(tmp_path, [APP])
    pr.git("rm", "-q", CODE)
    pr.commit({})
    pr.change_main({CODE: BASE + "main's\n"})
    before = _merge_main(pr, {})
    assert (tmp_path / CODE).exists()
    assert not pr.skips("full", before)


@needs_bash
def test_a_previous_commit_git_cannot_merge_runs(tmp_path):
    """Here it shares no history with `main`. Git gives no answer, which must not read as no change."""
    pr = PullRequest(tmp_path, [CODE])
    before = pr.git("commit-tree", "-m", "a commit", "HEAD^{tree}")
    pr.commit({DOC: "a later commit's\n"})
    assert not pr.skips("full", before)


GATED_JOBS = {
    "pytest": ("pytest", "full"),
    "windows": ("windows", "full"),
    "bridge": ("bridge", "bridge"),
    "bridge-windows": ("bridge-windows", "bridge"),
    "bridge-pyver": ('"bridge-pyver (${{ matrix.python-version }})"', "bridge"),
    "functional-parts": ("functional", "functional"),
    "functional-windows-parts": ("functional-windows", "functional-windows"),
}
"""Each gated job, the name GitHub gives its check, and what it tests. A job's gate reads that check
on the previous commit, so a wrong name would never find a pass and would only run more often. The
functional tests run in parts, and the check is that of the job that reports for them (M247)."""


def test_every_gated_job_runs_the_gate_with_its_own_check_name():
    workflow = WORKFLOW.read_text(encoding="utf-8") + FUNCTIONAL.read_text(encoding="utf-8")
    found = {}
    for job in re.finditer(r"^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)", workflow, re.M | re.S):
        step = re.search(r"- name: Does this job need to run\?\n(.*?)\n        run: (.*?)\n", job.group(2), re.S)
        if step:
            check = re.search(r"CHECK_NAME: (.*)", step.group(1))
            kind = re.fullmatch(r"bash \.github/scripts/test_gate\.sh ([\w-]+)", step.group(2))
            assert check and kind, job.group(1)
            assert "BEFORE_SHA: ${{ github.event.before }}" in step.group(1), job.group(1)
            found[job.group(1)] = (check.group(1).strip(), kind.group(1))
    assert found == GATED_JOBS


@pytest.mark.parametrize("check", ["functional", "functional-windows"])
def test_a_functional_check_reports_for_its_own_parts(check):
    """Without ``always()``, GitHub skips the check when a part fails, and a skipped check lets the merge through.
    Started by hand, a run can be for one group. Under the check's own name, its pass would count as the whole run's."""
    job = re.search(rf"^  {check}:\n(.*?)(?=^  [a-z-]+:\n|\Z)", FUNCTIONAL.read_text(encoding="utf-8"), re.M | re.S)
    assert job
    keys = dict(re.findall(r"^    ([a-z-]+): (.+)$", job[1], re.M))
    assert keys["name"] == check + "${{ github.event_name == 'workflow_dispatch' && ' (by hand)' || '' }}"
    assert (keys["needs"], keys["if"]) == (f"{check}-parts", "always()")
    assert f'[ "${{{{ needs.{check}-parts.result }}}}" = success ]' in job[1]


@pytest.mark.parametrize("path", [WORKFLOW, FUNCTIONAL], ids=["test", "functional"])
def test_the_gates_may_read_check_results(path):
    assert re.search(r"^permissions:\n(?:  .*\n)*?  checks: read", path.read_text(encoding="utf-8"), re.M)


@pytest.mark.parametrize(("path", "brought_back"), [
    (WORKFLOW, ["klarpdf/mcp_bridge/text/**"]),
    (FUNCTIONAL, ["klarpdf/mcp_bridge/text/**"]),
], ids=["test", "functional"])
def test_a_push_to_main_runs_for_the_markdown_its_tests_read(path, brought_back):
    """GitHub applies the patterns in order, and a later one overrides an earlier one: run for
    everything, drop Markdown, then take back what the tests read."""
    workflow = path.read_text(encoding="utf-8")
    push = re.search(r"\n  push:\n(.*?)\n  pull_request:", workflow, re.S)
    assert push, f"no push trigger before pull_request in {path.name}"
    assert not re.search(r"^\s+paths-ignore:", push.group(1), re.M), "paths-ignore cannot bring the text back"
    assert re.findall(r'^\s+- "([^"]+)"', push.group(1), re.M) == ["**", "!**.md", *brought_back]
