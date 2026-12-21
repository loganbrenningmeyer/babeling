#!/bin/sh
set -eu
export NEXT_PUBLIC_ARABIC_BETA=1 BABELING_ARABIC_BETA=1
export BINARYALIGN_READER_MODEL=pilot-06 BABELING_ALIGN_BACKEND=local
export BINARYALIGN_CKPT_PATH="$PWD/artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
export BABELING_PROMPTS_DIR="$PWD/services/api/prompts"
export PYTHONPATH="$PWD/packages/binaryalign/src:$PWD/packages/babeling-nlp/src:$PWD/services/api/src${PYTHONPATH:+:$PYTHONPATH}"
export PORT="${PORT:-3117}" BABELING_API_PORT="${BABELING_API_PORT:-8117}"
export CORS_ORIGINS="http://localhost:$PORT" NEXT_PUBLIC_API_URL="http://127.0.0.1:$BABELING_API_PORT"
exec npm run dev
