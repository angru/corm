#!/bin/sh
# Wait for the pull request's CI and fail unless it is green. Run from the repository root.
#   wait-ci.sh <pull request url>
set -eu
grep -qs pull_request .github/workflows/* || exit 0
# CI switched off for the whole repository leaves nothing to wait for.
ACTIVE=$(gh workflow list --json state --jq '.[] | select(.state == "active")')
[ -n "$ACTIVE" ] || exit 0
n=0
until [ "$(gh pr view "$1" --json statusCheckRollup --jq '.statusCheckRollup | length')" -gt 0 ]; do
  n=$((n + 1)); [ "$n" -lt 18 ] || { echo "CI did not start" >&2; exit 1; }
  sleep 10
done
sleep 20  # other workflows can register a moment after the first
gh pr checks "$1" --watch --fail-fast >&2
