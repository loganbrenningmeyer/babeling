#!/usr/bin/env sh
set -eu

if [ "$#" -eq 0 ]; then
  echo "Usage: sh scripts/delete_document.sh <document_id> [<document_id> ...] [--execute]"
  exit 1
fi

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
API_DIR="$REPO_DIR/services/api"

if [ ! -d "$API_DIR" ]; then
  echo "Could not find services/api at: $API_DIR"
  exit 1
fi

cd "$API_DIR"
# Forward --execute only when supplied / the Python command otherwise reports a dry run.
PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}" python -m api.database.delete_document "$@"
