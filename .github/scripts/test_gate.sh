#!/usr/bin/env bash
# Does this test job need to run on this pull request? (M193)
#
# Each test job in .github/workflows/test.yml and functional.yml calls this in its first step, as
#     bash .github/scripts/test_gate.sh full      # the full suites: `pytest` and `windows`
#     bash .github/scripts/test_gate.sh bridge    # the bridge jobs
#     bash .github/scripts/test_gate.sh installer # the installer jobs, asked from `installer-gate` (M221)
#     bash .github/scripts/test_gate.sh functional # the functional tests (M222)
#     bash .github/scripts/test_gate.sh functional-windows # the same on Windows
# and skips its tests when it writes `skip=true` to $GITHUB_OUTPUT. A skipped job still reports
# success, so the required checks are satisfied (PLAN.md §Public-release readiness, G7).
#
# The job skips in two cases:
#   1. Nothing in the whole pull request is something this job tests.
#   2. Something is, but the pull request changed nothing of it since its previous commit, and this
#      same job passed on that commit. Because a skip reports success, a run of such commits always
#      leads back to a commit where the tests really ran and passed.
# In every other case it runs: the first run of a pull request, a failed or unfinished previous
# run, a previous commit that a force-push removed, or a commit that changes no file.
#
# Code that is in the new commit only because `main` was merged in is not the pull request's change
# (M210.2, #569). So the gate has git merge that same `main` into the previous commit, and compares
# the result with the new commit. What differs is what the pull request changed, and that includes
# how a conflict was resolved.
#
# What this job tests:
#   full    every file except Markdown, and the bridge's text, which is Markdown that the server
#           reads when it starts and the tests check (M179).
#   bridge  the files that could change what the bridge does; see the `bridge` job for why each.
#   installer  install.py, and what goes into the wheel it installs.
#   functional  every file except Markdown and the unit tests in tests/, and the bridge's text.
#
# The functional tests also read two kinds of Markdown: the case documents and the scope table (M230). A change
# to them can break the tie between a case, its test and the rules it names. Finding that takes a second and runs
# no case. So when nothing else changed, `functional` writes `documents=true`, and the job does only that check.
# Windows skips, because the documents read the same there. A heading that was there before and has changed is
# different: its marks, such as "known defect #633", decide what a failing case means. Then every case runs.
#
# A previous run on an older `main` counts as a pass (owner, 2026-12-01): a pull request is tested
# merged into the current `main`, but `main` runs the full tests itself after every merge.
#
# Environment: BASE_SHA and HEAD_SHA (the pull request's base and head), BEFORE_SHA (the head before
# this push, empty on the first run), CHECK_NAME (this job's check, as GitHub names it), GH_REPO and
# GH_TOKEN (to read that check on the previous commit), GITHUB_OUTPUT.
# tests/test_ci_gates.py runs this script.

set -u

kind=${1:?usage: test_gate.sh full|bridge|installer|functional|functional-windows}
BRIDGE_FILES='^(klarpdf/|packaging/mcp/mcpb/|tests/(test_mcp_|conftest\.py$)|requirements-(core|mcp)\.(in|txt)$|pyproject\.toml$|\.github/workflows/test\.yml$|\.github/scripts/test_gate\.sh$)'
INSTALLER_FILES='^(klarpdf/|packaging/mcp/installer/|pyproject\.toml$|LICENSE$|THIRD_PARTY_LICENSES$|\.github/workflows/test\.yml$|\.github/scripts/test_gate\.sh$)'
CASE_DOCUMENTS='^(functional_tests/cases/|docs/redaction-scope\.md$)'

# Does a newline-separated list of files hold something this job tests? The files are those that changed between
# the two commits (or trees) that follow.
tested() {
    case "$kind" in
        full) printf '%s\n' "$1" | grep -qvE '\.md$' || printf '%s\n' "$1" | grep -qE '^klarpdf/mcp_bridge/text/' ;;
        bridge) printf '%s\n' "$1" | grep -qE "$BRIDGE_FILES" ;;
        installer) printf '%s\n' "$1" | grep -qE "$INSTALLER_FILES" ;;
        functional|functional-windows)
            printf '%s\n' "$1" | grep -qvE '\.md$|^tests/' || printf '%s\n' "$1" | grep -qE '^klarpdf/mcp_bridge/text/' \
                || git diff -U0 --no-renames "$2" "$3" -- functional_tests/cases | grep -qE '^-## ' ;;
        *) echo "unknown kind: $kind" >&2; exit 2 ;;
    esac
}

decide() {
    echo "skip=$1" >> "$GITHUB_OUTPUT"
    echo "-> $2"
    exit 0
}

# None of these files is something this job tests. The case documents still get their check.
not_needed() {
    if [ "$kind" = functional ] && printf '%s\n' "$1" | grep -qE "$CASE_DOCUMENTS"; then
        echo "documents=true" >> "$GITHUB_OUTPUT"
        decide false "only the case documents or the scope table changed: checking them, and running no case."
    fi
    decide true "$2"
}

changed=$(git diff --name-only "${BASE_SHA}...${HEAD_SHA}")   # 3 dots = diff vs the merge base
echo "Changed in this pull request:"; printf '%s\n' "$changed"
if [ -z "$changed" ]; then
    decide false "no changed files, which is unexpected: running."
fi
if ! tested "$changed" "$(git merge-base "${BASE_SHA}" "${HEAD_SHA}")" "${HEAD_SHA}"; then
    not_needed "$changed" "nothing in this pull request is something this job tests: reporting it as evaluated."
fi

if [ -z "${BEFORE_SHA:-}" ]; then
    decide false "the first run for this pull request: running."
fi
if ! git cat-file -e "${BEFORE_SHA}^{commit}" 2>/dev/null; then
    decide false "the previous commit, ${BEFORE_SHA}, is not here (a force-push?): running."
fi
if git diff --quiet "${BEFORE_SHA}" "${HEAD_SHA}"; then
    decide false "this commit changes no file, so it was pushed to run the tests again: running."
fi
# The first line is the merged files, as a tree. The rest are the files git could not merge, and they
# count as changed whatever the new commit holds. When one side deleted a file and the other edited
# it, git leaves the edited file in the tree, so a pull request that gives up its deletion would
# show no difference. The exit code is 0 for a clean merge, 1 for a conflict, and more when git
# could not do it.
merged=$(git merge-tree --write-tree --name-only --no-messages \
    "${BEFORE_SHA}" "$(git merge-base "${BASE_SHA}" "${HEAD_SHA}")")
if [ $? -gt 1 ]; then
    decide false "git could not compare this commit with the previous one: running."
fi
since=$({ git diff --name-only "${merged%%$'\n'*}" "${HEAD_SHA}"; printf '%s\n' "$merged" | tail -n +2; } | sort -u)
echo "Changed by the pull request since its previous commit, ${BEFORE_SHA}:"; printf '%s\n' "${since:-nothing}"
if [ -n "$since" ] && tested "$since" "${merged%%$'\n'*}" "${HEAD_SHA}"; then
    decide false "something this job tests changed since the previous commit: running."
fi

previous=$(gh api -X GET "repos/${GH_REPO}/commits/${BEFORE_SHA}/check-runs" \
    -f check_name="${CHECK_NAME}" -f filter=latest \
    --jq '[.check_runs[] | select(.app.slug == "github-actions")][0].conclusion // ""' 2>/dev/null)
echo "\"${CHECK_NAME}\" on the previous commit: ${previous:-no result}"
if [ "$previous" != success ]; then
    decide false "this job did not pass on the previous commit: running."
fi
not_needed "$since" "the pull request changed nothing this job tests since its previous commit, where this job passed: reporting it as evaluated."
