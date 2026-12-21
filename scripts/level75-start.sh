#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD:$PWD/packages/binaryalign/src:$PWD/packages/babeling-nlp/src:$PWD/services/api/src"
exec /opt/miniconda3/envs/babeling/bin/python -u -m scripts.lexicon.level75_worker --live >>work/enrichment/level75/worker.log 2>&1
