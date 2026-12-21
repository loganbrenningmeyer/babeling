#!/bin/sh
# Local personal readings only. Keep the existing dictionary and catalog pins.
set -eu
cd "$(dirname "$0")/.."
export NEXT_PUBLIC_PORTUGUESE_BETA=1 BABELING_PORTUGUESE_BETA=1
export BINARYALIGN_READER_MODEL=pilot-06 BABELING_ALIGN_BACKEND=local
export BABELING_PROMPTS_DIR="$PWD/services/api/prompts"
export PYTHONPATH="$PWD/work/portuguese-reader/deps:$PWD/packages/binaryalign/src:$PWD/packages/babeling-nlp/src:$PWD/services/api/src${PYTHONPATH:+:$PYTHONPATH}"
export PORT="${PORT:-3119}" BABELING_API_PORT="${BABELING_API_PORT:-8119}"
export CORS_ORIGINS="http://localhost:$PORT" NEXT_PUBLIC_API_URL="http://127.0.0.1:$BABELING_API_PORT"
exec npm run dev
