#!/usr/bin/env bash
# Runs when a Claude Code session starts. Claude reads what this prints.
# A session loads CLAUDE.md from its own folder, and that folder can be behind GitHub. This prints
# what CLAUDE.md gained on origin/main since. It changes no file and no branch. It always exits 0,
# so it never stops a session.
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
export GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=5"

if ! timeout 12 git fetch --quiet origin main 2>/dev/null; then
    echo "Could not get the latest main from GitHub, so the CLAUDE.md in this folder may be old."
    echo "Before starting work, run: git fetch origin && git diff HEAD...origin/main -- CLAUDE.md"
fi

# Three dots: only what main gained, not this branch's own edits.
new=$(git diff HEAD...origin/main -- CLAUDE.md 2>/dev/null)
[ -n "$new" ] || exit 0
echo "The CLAUDE.md in this folder is old: main has newer rules. Follow the newer ones, below."
echo "If the text is cut off, run: git diff HEAD...origin/main -- CLAUDE.md"
echo
printf '%s\n' "$new"
exit 0
