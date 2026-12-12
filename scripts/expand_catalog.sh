#!/bin/sh
# Set process-local defaults for the 40-title run and its local Pilot tests.
set -eu
cd "$(dirname "$0")/.."
export MODAL_PROFILE=babelingtestuser BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export BINARYALIGN_CKPT_PATH="$PWD/artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
export PYTHONPATH="$PWD/scripts:$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src${PYTHONPATH:+:$PYTHONPATH}"
case "${1:-preflight}" in
  preflight|run) exec python -u scripts/expand_catalog.py "${1:-preflight}" ;;
  test-pilot) exec python -m unittest discover -s services/api/tests -p test_pilot06.py ;;
  *) echo 'Usage: bash scripts/expand_catalog.sh preflight|test-pilot|run' >&2; exit 2 ;;
esac
