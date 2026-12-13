#!/usr/bin/env bash
# Download a fresh set of Kaikki editions and build an isolated dictionary.
# Usage: bash scripts/rebuild_dictionary.sh [new-build-directory]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
build="${1:-$root/work/dictionary-$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$(dirname "$build")"
mkdir "$build"
base=https://kaikki.org/dictionary
for lang in en fr es it de; do
    url="$base/downloads/$lang/$lang-extract.jsonl.gz"
    if [[ "$lang" == en ]]; then
        url="$base/raw-wiktextract-data.jsonl.gz"
    fi
    echo "Fetching $url"
    file="$build/$lang-extract.jsonl.gz"
    curl --fail --location --retry 3 --output "$file.partial" "$url"
    mv "$file.partial" "$file"
done
(cd "$build" && shasum -a 256 ./*.jsonl.gz > SHA256SUMS)
# Compile into a fresh directory. Keep downloaded inputs separate from V3 output.
build="$(cd "$build" && pwd)"
cd "$root"
python3 -m scripts.lexicon "$build" "$build/v3"
