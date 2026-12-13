#!/usr/bin/env bash
set -euo pipefail

python /app/services/api/scripts/restore_dictionary.py

# The API serves the last published snapshot while the updater runs.
(
  while true; do
    python /app/scripts/build_gutenberg_search.py --if-stale || echo "Gutenberg refresh failed; retrying in one hour." >&2
    sleep 3600
  done
) &

exec uvicorn api.main:app --host 0.0.0.0 --port 8000
