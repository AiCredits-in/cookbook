#!/usr/bin/env bash
# Run the offline tests of every recipe that has a tests/ folder.
# Each recipe is tested on its own, because recipes are standalone projects.
# Needs: python3 with pytest, openai and python-dotenv installed (and PyYAML for the code-review recipe).
# Tests never call the network. Install with: pip install -r recipes/<name>/requirements-dev.txt
set -euo pipefail
PYTHON="${PYTHON:-python3}"
case "$PYTHON" in */*) PYTHON="$(cd "$(dirname "$PYTHON")" && pwd)/$(basename "$PYTHON")" ;; esac  # keep relative paths working after cd
cd "$(dirname "$0")/.."
failed=0
for dir in recipes/*/; do
  [ -d "${dir}tests" ] || continue
  echo "=== ${dir}"
  (cd "$dir" && "$PYTHON" -m pytest -q) || failed=1
done
exit $failed
