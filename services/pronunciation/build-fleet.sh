#!/bin/sh
set -eu
cd "$(dirname "$0")"
base="${BASE:-babeling-pronunciation:0.1.0}"
target="${TARGET:-babeling-pronunciation:fleet}"
docker image inspect "$base" >/dev/null
docker buildx build --platform linux/amd64 --load --build-arg "BASE=$base" -f Fleet.Dockerfile -t "$target" .
docker run --rm --platform linux/amd64 --network none "$target" python worker.py --check
docker run --rm --platform linux/amd64 --network none "$target" python worker.py --prefetch
