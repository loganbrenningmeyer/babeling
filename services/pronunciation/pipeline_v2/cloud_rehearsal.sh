#!/bin/bash
# Render one rehearsal folder on SaladCloud behind a temporary tunnel, then word-check it.
# Usage: pipeline_v2/cloud_rehearsal.sh FOLDER [BUDGET_DOLLARS]
set -eu
# Resolve the folder from the caller's directory before moving.
folder=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
budget="${2:-0.50}"
if [ -z "${SALADCLOUD_API_KEY:-}" ]; then
  SALADCLOUD_API_KEY=$(security find-generic-password -s babeling-salad-api -w 2>/dev/null) ||
    { echo "Set SALADCLOUD_API_KEY, or store it: security add-generic-password -a \"\$USER\" -s babeling-salad-api -w"; exit 1; }
fi
export SALADCLOUD_API_KEY
# UV_FLAGS="" lets a new machine download packages.
py=(uv run ${UV_FLAGS---offline} --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11)
port="${PORT:-57860}"  # give each run its own port to rehearse several at once
log=$(mktemp)
"${CLOUDFLARED:-../../outputs/pronunciation-pilot/private/cloudflared}" tunnel --url "http://127.0.0.1:$port" --no-autoupdate >"$log" 2>&1 &
tunnel=$!
trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$log"' EXIT
url=""
for _ in $(seq 60); do
  url=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$log" | head -1 || true)
  [ -n "$url" ] && break
  sleep 1
done
: "${url:?Tunnel failed}"
# Let the new DNS name propagate before anything caches a failed lookup.
sleep 20
"${py[@]}" python -B -m pipeline_v2.cloud run "$folder" --url "$url" --port "$port" --budget "$budget" ${RUN_ARGS:-} "${LAUNCH_FLAG:---launch}"
if [ -z "${SKIP_CHECK:-}" ]; then
  "${py[@]}" --with openai-whisper --with num2words==0.5.14 python -B -m pipeline_v2.cloud check "$folder" --device "${WHISPER_DEVICE:-cpu}"
fi
"${py[@]}" python -B -m pipeline_v2.cloud status "$folder"
