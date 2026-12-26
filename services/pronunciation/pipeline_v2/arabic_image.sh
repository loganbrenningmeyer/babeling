#!/bin/sh
# Build the V2 SILMA worker image locally. Publishing is a separate, deliberate step.
set -eu
cd "$(dirname "$0")/.."
base="${BASE:-$(cat ../../outputs/audio-first-arabic/paired-image.txt)}"
target="${TARGET:-babeling-pronunciation:v2-arabic}"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp pipeline_v2/Arabic.Dockerfile "$stage/"
PYTHONPATH=. python3 -B -m pipeline_v2.arabic_image > "$stage/arabic_policy.py"
docker buildx build --platform linux/amd64 --load --build-arg "BASE=$base" -f "$stage/Arabic.Dockerfile" -t "$target" "$stage"
docker run --rm --platform linux/amd64 --network none "$target" \
  python -c 'from silma_worker import Renderer; Renderer("cpu"); print("Offline model ready")'
shasum -a 256 "$stage/arabic_policy.py" | cut -d' ' -f1
