"""The test workflow's docs-only gates must not skip a change to the bridge's text (M179).

`.github/workflows/test.yml` skips the full suite on a pull request that changes only Markdown, and
does not run at all on a push to `main` that does. Since M179 some Markdown is not documentation:
`klarpdf/mcp_bridge/text/` holds every tool's description, parameters and reply, which the server
reads when it starts and the tests check. A change there must run the tests like a code change.

The gates are shell scripts inside the workflow. These tests take each script from the file and run
it, with a `git` that reports a chosen list of changed files, so they check what the gate does and
not how it is written.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "test.yml"


def gate_scripts() -> list[str]:
    """The `run:` script of every step named "Is this a docs-only change?"."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    scripts = []
    for number, line in enumerate(lines):
        if line.strip() != "- name: Is this a docs-only change?":
            continue
        start = next(n for n in range(number, len(lines)) if lines[n].strip() == "run: |") + 1
        indent = len(lines[start]) - len(lines[start].lstrip())
        end = start
        while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) >= indent):
            end += 1
        scripts.append(textwrap.dedent("\n".join(lines[start:end])))
    return scripts


def test_both_full_suites_have_a_docs_only_gate():
    """The Linux `pytest` job and the `windows` job. If one is renamed, the test below would check
    only the other without saying so."""
    assert len(gate_scripts()) == 2


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="the gates are bash scripts; on Windows `bash` may be WSL's, which cannot see this folder",
)
@pytest.mark.parametrize(
    ("changed", "docs_only"),
    [
        (["README.md"], True),
        (["PLAN.md", "docs/milestones/M179.md"], True),
        (["klarpdf/mcp_bridge/README.md"], True),
        (["klarpdf/mcp_bridge/text/tools/merge.md"], False),
        (["klarpdf/mcp_bridge/text/server.md"], False),
        (["README.md", "klarpdf/mcp_bridge/text/tools/annotate.md"], False),
        (["klarpdf/mcp_bridge/server.py"], False),
        ([], False),
    ],
    ids=["readme", "plan-and-milestone", "bridge-readme", "tool-text", "server-text", "readme-and-tool-text",
         "code", "nothing"],
)
def test_a_gate_skips_only_documentation(tmp_path, changed, docs_only):
    """An empty list counts as a change to run: the gate's own rule for an unexpected state."""
    for script in gate_scripts():
        output = tmp_path / "output"
        output.write_text("", encoding="utf-8")
        fake_git = 'git() { [ -n "$FILES" ] && printf "%s\\n" "$FILES"; }\n'
        subprocess.run(
            ["bash", "-c", fake_git + script],
            env={**os.environ, "FILES": "\n".join(changed), "GITHUB_OUTPUT": str(output),
                 "BASE_SHA": "base", "HEAD_SHA": "head"},
            check=True,
            capture_output=True,
        )
        assert output.read_text(encoding="utf-8").strip() == f"docs_only={str(docs_only).lower()}", script


def test_a_push_to_main_runs_for_the_bridges_text():
    """GitHub applies the patterns in order, and a later one overrides an earlier one: run for
    everything, drop Markdown, then take the bridge's text back."""
    workflow = WORKFLOW.read_text(encoding="utf-8")
    push = re.search(r"\n  push:\n(.*?)\n  pull_request:", workflow, re.S)
    assert push, "no push trigger before pull_request in test.yml"
    assert not re.search(r"^\s+paths-ignore:", push.group(1), re.M), "paths-ignore cannot bring the text back"
    assert re.findall(r'^\s+- "([^"]+)"', push.group(1), re.M) == ["**", "!**.md", "klarpdf/mcp_bridge/text/**"]
