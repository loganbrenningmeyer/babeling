#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
snapshot=$(mktemp -d)
trap 'rm -rf "$snapshot"' EXIT
db=outputs/audio-first/queue.db
python3 - "$db" "$snapshot/queue.db" <<'PYBACKUP'
import sqlite3, sys
from pathlib import Path
with sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+"?mode=ro",uri=True) as src, sqlite3.connect(sys.argv[2]) as dst:
    src.backup(dst, pages=512)
PYBACKUP
store=$(sqlite3 "$snapshot/queue.db" "select value from meta where key='store'")
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dest=/home/logan/babeling-backups/audio-first
remote='wsl -d Ubuntu -- rsync'
ssh -o BatchMode=yes pc "wsl -d Ubuntu -- install -d -m 700 $dest $dest/masters $dest/snapshots/$stamp"
sqlite3 "$snapshot/queue.db" "select distinct lower(sha)||'  '||substr(sha,1,2)||'/'||substr(sha,3,2)||'/'||sha||'.flac' from jobs where state='accepted' order by 1" > "$snapshot/SHA256SUMS"
cut -c67- "$snapshot/SHA256SUMS" > "$snapshot/files"
rsync -rt --files-from="$snapshot/files" --rsync-path="$remote" "$store/" "pc:$dest/masters/"
cp outputs/audio-first/published.json "$snapshot/"
rsync -rt --rsync-path="$remote" "$snapshot"/{queue.db,published.json,SHA256SUMS} "pc:$dest/snapshots/$stamp/"
ssh pc "wsl -d Ubuntu -- sh -c \"cd $dest/masters && sha256sum --quiet -c ../snapshots/$stamp/SHA256SUMS && touch ../snapshots/$stamp/VERIFIED\""
echo "Verified snapshot $stamp on pc"
