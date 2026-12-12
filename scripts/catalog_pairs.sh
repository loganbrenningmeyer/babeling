#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export MODAL_PROFILE=babelingtestuser BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export PYTHONPATH="$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src:$PWD/work/pilot251deps${PYTHONPATH:+:$PYTHONPATH}"
unset BABELING_DEPLOY_CHECKPOINT
[ -z "${MODAL_TOKEN_ID:-}${MODAL_TOKEN_SECRET:-}" ] && [ "$(modal profile current)" = babelingtestuser ] || exit 1
case "${1:-check}" in
  check|canary|full|stage) exec sh scripts/modal_deploy.sh --catalog-pairs "${1:-check}" ;;
  *) echo 'Usage: bash scripts/catalog_pairs.sh check|canary|full|stage' >&2; exit 2;;
esac
