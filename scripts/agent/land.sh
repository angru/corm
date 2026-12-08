#!/bin/sh
# Land an owner-approved, reviewed head from an assistant plan task: re-run the check on the
# exact head, then squash-merge through a GitHub pull request (main keeps the repository
# identity). The owner's local checkout is never touched. Stdout is the runner's JSON result.
#   land.sh <head-sha> <task title>
set -eu
SHA="$1"; TITLE="${2:-Agent task}"
[ "$(git rev-parse HEAD)" = "$SHA" ] || { echo "checkout moved after review" >&2; exit 1; }
RESULT=$(scripts/agent/checks.sh); printf '%s\n' "$RESULT" >&2
case "$RESULT" in *'"passed": true'*) ;; *) echo "checks failed on the reviewed head" >&2; exit 1 ;; esac
# GitHub sometimes fails a request transiently. Every step below is safe to repeat.
retry() { n=0; until "$@"; do n=$((n+1)); [ "$n" -lt 4 ] || return 1; echo "retrying: $1" >&2; sleep $((n*15)); done; }
BRANCH="agent/$(printf '%s' "$SHA" | cut -c1-12)"
retry git push -q origin "$SHA:refs/heads/$BRANCH"
BODY=$(printf '%s\n\n%s\n' "Plan task: implemented and independently reviewed by agents in a Worker Board run, then approved by the owner." "Opened by Worker Board \`task-run\`.")
pr_url() { gh pr view "$BRANCH" --json url --jq .url 2>/dev/null || gh pr create --base master --head "$BRANCH" --title "$TITLE" --body "$BODY"; }
URL=$(retry pr_url)
merge_pr() { gh pr merge "$URL" --match-head-commit "$SHA" --squash --delete-branch >&2 || [ "$(gh pr view "$URL" --json state --jq .state)" = MERGED ]; }
"$(dirname "$0")/wait-ci.sh" "$URL" >&2
retry merge_pr
retry git fetch -q origin master
printf '{"merged": "%s"}\n' "$URL"
