#!/bin/sh
# Repository checks for an agent task run. Always exits 0 and prints
# {"passed": bool, "tail": "<last lines>"}; failures go back through the review loop.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
mkdir -p .cache; OUT=.cache/checks.log
run() { uv run --frozen ruff check . && uv run --frozen ruff format --check . && uv run --frozen mypy corm && uv run --frozen pytest -q; }
if run >"$OUT" 2>&1; then
  printf '{"passed": true, "tail": ""}\n'
else
  TAIL=$(tail -n 30 "$OUT" | cut -c1-240 | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\t' ' ' | awk 'BEGIN{ORS="\\n"} {print}')
  printf '{"passed": false, "tail": "%s"}\n' "$TAIL"
fi
rm -f "$OUT"
exit 0
