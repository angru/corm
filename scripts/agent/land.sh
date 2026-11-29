#!/bin/sh
# Land an owner-approved, reviewed head from an assistant plan task: re-run the check on the
# exact head, then squash-merge through a GitHub pull request (main keeps the repository
# identity). The owner's local checkout is never touched. Stdout is the runner's JSON result.
#   land.sh <head-sha> <task title>
set -eu
SHA="$1"; TITLE="${2:-Agent task}"
[ "$(git rev-parse HEAD)" = "$SHA" ] || { echo "checkout moved after review" >&2; exit 1; }
scripts/agent/checks.sh >&2
BRANCH="agent/$(printf '%s' "$SHA" | cut -c1-12)"
git push -q origin "$SHA:refs/heads/$BRANCH"
BODY=$(printf '%s\n\n%s\n' "Plan task: implemented and independently reviewed by agents in a Worker Board run, then approved by the owner." "Opened by Worker Board \`task-run\`.")
URL=$(gh pr view "$BRANCH" --json url --jq .url 2>/dev/null || gh pr create --base master --head "$BRANCH" --title "$TITLE" --body "$BODY")
gh pr merge "$URL" --match-head-commit "$SHA" --squash --delete-branch >&2
git fetch -q origin master
printf '{"merged": "%s"}\n' "$URL"
