#!/bin/bash
# This profile only applies to the expansion subprocesses.
set -euo pipefail
cd "$(dirname "$0")/.."
export MODAL_PROFILE=s7maestrobroccoli BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export BINARYALIGN_CKPT_PATH="$PWD/artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
export PYTHONPATH="$PWD/scripts:$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src${PYTHONPATH:+:$PYTHONPATH}"
case "${1:-preflight}" in
  watch) exec python scripts/watch_catalog.py --expansion20 ;;
  preflight) exec python -u scripts/expand_catalog.py --first20 preflight ;;
  run) python -u scripts/expand_catalog.py --first20 run 2>&1 | tee -a work/expansion20/run.log ;;
  *) echo 'Usage: bash scripts/expand_catalog20.sh preflight|run|watch' >&2; exit 2 ;;
esac
