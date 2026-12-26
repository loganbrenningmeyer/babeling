#!/bin/bash
# Full-run profile for one language folder: low priority, many workers, resumable.
# Usage: pipeline_v2/cloud_full.sh FOLDER BUDGET_DOLLARS
# SLOTS, CANDIDATES, MAX_LAUNCHES and PORT override the defaults.
# The skipped-words check is not run here. Run `cloud check FOLDER` separately.
set -eu
# A Linux run host keeps its keys and settings here (mode 600).
[ -f "$HOME/.config/babeling/env" ] && . "$HOME/.config/babeling/env"
folder=$(cd "$1" && pwd)
budget="${2:?Give the approved dollar limit}"
here=$(cd "$(dirname "$0")" && pwd)
lang=$(python3 -c 'import sqlite3,sys;print(sqlite3.connect(f"file:{sys.argv[1]}?mode=ro",uri=True).execute("select value from meta where key=?",("lang",)).fetchone()[0])' "$folder/queue.db")
# One port per language so two can run together. SILMA is fast and needs few workers.
case "$lang" in
  ar) slots=8; candidates=10; port=57871 ;;
  ja) slots=24; candidates=28; port=57872 ;;
  ko) slots=24; candidates=28; port=57873 ;;
  pt) slots=24; candidates=28; port=57874 ;;
  *) echo "Unknown language in $folder"; exit 1 ;;
esac
export PORT="${PORT:-$port}" SKIP_CHECK=1
export RUN_ARGS="--slots ${SLOTS:-$slots} --candidates ${CANDIDATES:-$candidates} --max-launches ${MAX_LAUNCHES:-96} --life 43200 --priority low"
# Rehearsal-only shortcut. A full run keeps the real speed floors.
[ "${MAX_LAUNCHES:-96}" -lt 96 ] || unset V2_QUICK_FLOOR
awake=$(command -v caffeinate >/dev/null && echo "caffeinate -i" || true)
exec $awake "$here/cloud_rehearsal.sh" "$folder" "$budget"
