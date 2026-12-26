#!/bin/sh
# Default to a local check. --start runs the resumable worker in the foreground.
set -eu
cd "$(dirname "$0")/.."
case "${1:---check}" in
  --check|--start) ;;
  *) echo "Usage: $0 [--check|--start]" >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
python_bin="${BABELING_PYTHON:-/opt/miniconda3/envs/babeling/bin/python}"
export BABELING_PORTUGUESE_BETA=1 BABELING_PROMPTS_DIR="$PWD/services/api/prompts"
export PYTHONPATH="$PWD/work/portuguese-reader/deps:$PWD/scripts:$PWD/packages/binaryalign/src:$PWD/packages/babeling-nlp/src:$PWD/services/api/src${PYTHONPATH:+:$PYTHONPATH}"
sha=ba2de133678bfd4b928017183b86915bba03fb2176a6e9eb3866fc4a2d6617cd
"$python_bin" - "$sha" <<'PY'
import sys
import finish_catalog_eight as f
base = f.c.PORTUGUESE
rows, expected = f.checked_plan(base, sys.argv[1])
if any(row["targets"] != ["pt"] for row in rows):
    raise SystemExit("Unexpected target language")
with (base / "lock").open() as lock:
    f.fcntl.flock(lock, f.fcntl.LOCK_SH)
    _, count = f.inventory(base, expected)
print(f"Portuguese · {len(expected):,} requests · {count:,} reserved · plan verified offline")
PY
[ "${1:-}" = --start ] || exit 0
: "${OPENAI_API_KEY:?Set OPENAI_API_KEY before starting}"
exec "$python_bin" -u scripts/finish_catalog_eight.py --portuguese --plan-sha "$sha" \
    --submit-remaining >>work/catalog-portuguese/finish.log 2>&1
