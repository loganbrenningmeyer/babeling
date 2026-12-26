#!/bin/sh
# Build the V2 Qwen worker image locally. Publishing is a separate, deliberate step.
set -eu
cd "$(dirname "$0")/.."
base="${BASE:-$(python3 -c 'import json;print(json.load(open("adaptive-image.json"))["image"])')}"
target="${TARGET:-babeling-pronunciation:v2}"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp Fleet.Dockerfile "$stage/"
PYTHONPATH=. uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile \
  --with pyopenjtalk-plus==0.4.1.post11 python -B -c 'import sys
from pipeline_v2.pt_worker import worker_source
sys.stdout.write(worker_source())' > "$stage/worker.py"
docker buildx build --platform linux/amd64 --load --build-arg "BASE=$base" -f "$stage/Fleet.Dockerfile" -t "$target" "$stage"
docker run --rm --platform linux/amd64 --network none "$target" python worker.py --check
shasum -a 256 "$stage/worker.py" | cut -d' ' -f1
