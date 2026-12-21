#!/bin/sh
set -eu
cd "$(dirname "$0")"
image="${IMAGE:-babeling-pronunciation:0.1.0}"
docker buildx build --platform linux/amd64 --load --build-arg "PRELOAD=${PRELOAD:-1.7B}" -t "$image" .
docker run --rm --platform linux/amd64 --network none "$image" python worker.py --check
if [ "${PRELOAD:-1.7B}" != none ]; then
  docker run --rm --platform linux/amd64 --network none -e HF_HUB_OFFLINE=1 -e "MODEL=${PRELOAD:-1.7B}" "$image" python worker.py --prefetch
fi
