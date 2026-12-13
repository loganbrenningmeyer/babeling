#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."
checkpoint=${BABELING_DEPLOY_CHECKPOINT:-artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt}
model_dir=$(mktemp -d)
trap 'rm -rf "$model_dir"' EXIT
# BinaryAlign restores only the model. Omit optimizer and scheduler state from the upload.
python - "$checkpoint" "$model_dir/align.ckpt" <<'PY'
import sys
import torch

checkpoint = torch.load(sys.argv[1], map_location="cpu", weights_only=True, mmap=True)
payload = {"model": checkpoint["model"]}
if checkpoint.get("architecture") != "word_pair_student":
    raise SystemExit("Expected a word_pair_student checkpoint for the T4 deployment")
for key in ("architecture", "projection_dim", "threshold"):
    payload[key] = checkpoint[key]
print(f"Packaging word-pair student at cutoff {payload['threshold']}")
torch.save(payload, sys.argv[2])
PY
if [ "${1:-}" = --expansion-resume ]; then
    shift
    BINARYALIGN_CKPT_PATH="$model_dir/align.ckpt" python -u scripts/resume_expansion20b.py "$@"
    exit 0
fi
if [ "${1:-}" = --catalog-pairs ]; then
    shift
    BINARYALIGN_CKPT_PATH="$model_dir/align.ckpt" python scripts/catalog_pairs.py "$@"
    exit 0
fi
if [ "${1:-}" = --catalog-batch ]; then
    shift
    BINARYALIGN_CKPT_PATH="$model_dir/align.ckpt" python scripts/catalog_pilot.py "$@"
    exit 0
fi
cd services/api/src
BINARYALIGN_CKPT_PATH="$model_dir/align.ckpt" modal deploy -m api.modal_align "$@"
