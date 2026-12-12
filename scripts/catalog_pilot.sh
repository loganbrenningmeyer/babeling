#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export MODAL_PROFILE=babelingtestuser PYTHONUTF8=1 BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export PYTHONPATH="$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src:$PWD/work/pilot251deps${PYTHONPATH:+:$PYTHONPATH}"
case "${1:-}" in
  canary|full)
    [ "$(modal profile current)" = babelingtestuser ] || exit 1
    sh scripts/modal_deploy.sh --catalog-batch "$@";;
  check) python scripts/catalog_pilot.py "$@";;
  *) echo 'Usage: bash scripts/catalog_pilot.sh check|canary|full' >&2; exit 2;;
esac
