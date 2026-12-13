#!/bin/bash
# This profile only applies to the expansion subprocesses.
set -euo pipefail
cd "$(dirname "$0")/.."
export MODAL_PROFILE="${BABELING_EXPANSION_PROFILE:?Set BABELING_EXPANSION_PROFILE to the dedicated expansion workspace}" BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export BINARYALIGN_CKPT_PATH="$PWD/artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
export PYTHONPATH="$PWD/scripts:$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src${PYTHONPATH:+:$PYTHONPATH}"
unset BABELING_DEPLOY_CHECKPOINT
[[ -z "${MODAL_TOKEN_ID:-}${MODAL_TOKEN_SECRET:-}" && "$(modal profile current)" == "$MODAL_PROFILE" ]] || exit 1
case "${1:-preflight}" in
  watch) exec python scripts/watch_catalog.py --second20 ;;
  preflight|canary) exec sh scripts/modal_deploy.sh --expansion-resume "${1:-preflight}" ;;
  run) sh scripts/modal_deploy.sh --expansion-resume run 2>&1 | tee -a work/expansion20b/run.log ;;
  *) echo 'Usage: bash scripts/expand_catalog20b.sh preflight|canary|run|watch' >&2; exit 2 ;;
esac
