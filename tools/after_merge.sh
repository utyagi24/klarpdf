#!/usr/bin/env bash
# Cleans up after pull requests were merged. Run it from any folder:
#     bash ~/pdfproj/tools/after_merge.sh
# It brings main up to date. It then deletes each local branch that GitHub merged into main, with its worktree, also
# those that an earlier run missed. It says what it removed and what it left.
#
# A branch stays when a commit of it is not in the merged pull request, and when its folder has unsaved work. GitHub says
# what was merged. Git cannot: a squashed pull request is a new commit, so "git branch -d" calls its branch unmerged.
set -uo pipefail
export GIT_TERMINAL_PROMPT=0

cd "$(dirname "$0")" || exit 1
root=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
cd "$root" || exit 1   # the folder that this was started in may go
if ! git fetch --quiet --prune origin || ! gh pr list --limit 1 >/dev/null; then
    echo "Could not read from GitHub, so nothing was changed. If gh is logged out, run: gh auth login"
    exit 1
fi

# Prints the number of the pull request that brought all of branch $1 into main.
merged_by() {
    local number base head
    while read -r number base head; do
        git fetch --quiet origin "refs/pull/$number/head" || continue   # it can have commits that are not here
        git merge-base --is-ancestor "$1" "$head" || continue
        [ "$base" = main ] || git merge-base --is-ancestor "$1" origin/main || continue   # merged into another branch
        echo "$number"
        return 0
    done < <(gh pr list --state merged --head "$1" --json number,baseRefName,headRefOid \
                 --jq '.[] | "\(.number) \(.baseRefName) \(.headRefOid)"')
    return 1
}

current=$(git branch --show-current)
if [ "$current" != main ] && [ -z "$(git status --porcelain)" ] && merged_by "$current" >/dev/null; then
    git switch --quiet main
    current=main
fi
if [ "$current" = main ]; then
    git merge --quiet --ff-only origin/main
else
    git fetch --quiet origin main:main   # another session's branch is open here, so leave it
fi || echo "main could not be brought up to date. Git says why, above."

git worktree prune
while read -r branch folder; do
    [ "$branch" = main ] && continue
    if ! number=$(merged_by "$branch"); then
        about=$(gh pr list --state all --head "$branch" --limit 1 --json number,state \
                    --jq '.[] | "#\(.number) is \(.state | ascii_downcase)"')
        [[ $about == *merged ]] && about+=", but not all of the branch is in main"
        echo "Left: $branch (${about:-it has no pull request})"
    elif [ "$folder" = "$root" ]; then
        echo "Left: $branch (#$number is merged), because $root is on it and has unsaved work"
    elif [ -n "$folder" ] && ! why=$(git worktree remove "$folder" 2>&1); then
        echo "Left: $branch (#$number is merged), because of its folder. $why"
    else
        git branch --quiet -D "$branch" && echo "Removed: $branch (#$number is merged)${folder:+, and its folder $folder}"
    fi
done < <(git for-each-ref --format='%(refname:short) %(worktreepath)' refs/heads)
echo "$root is on ${current:-no branch}. main is at $(git log -1 --format='%h, %s' main)"
