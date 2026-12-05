#!/usr/bin/env bash
set -euo pipefail

fetch_if_missing () {
  local url="$1"
  local path="$2"

  if [[ -z "${url}" ]]; then
    echo "No URL set for ${path}, skipping."
    return 0
  fi

  if [[ -f "${path}" ]]; then
    echo "Found ${path} (cached)."
    return 0
  fi

  echo "Downloading ${path}..."
  mkdir -p "$(dirname "${path}")"

  # Publish the cached file only after the download completes.
  local tmp="${path}.tmp"
  rm -f "${tmp}"

  curl -L --fail --retry 5 --retry-delay 5 --progress-bar "${url}" -o "${tmp}"
  mv "${tmp}" "${path}"

  echo "Downloaded ${path}."
}

fetch_if_missing "${DEFINITIONS_DB_URL:-}" "${DEFINITIONS_DB_PATH:-/mnt/data/definitions.sqlite}"

# The API serves the last published snapshot while the updater runs.
(
  while true; do
    python /app/scripts/build_gutenberg_search.py --if-stale || echo "Gutenberg refresh failed; retrying in one hour." >&2
    sleep 3600
  done
) &

exec uvicorn api.main:app --host 0.0.0.0 --port 8000
