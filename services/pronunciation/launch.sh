#!/bin/bash
# Opt-in cloud launch with a temporary HTTPS receiver. Keep the host awake.
set -eu
cd "$(dirname "$0")"
if [ -z "${BABELING_TTS_IMAGE:-}" ];then export BABELING_TTS_IMAGE="$(cat fleet-image.txt)";fi
: "${BABELING_TTS_IMAGE:?Set the private registry digest}"
: "${SALADCLOUD_API_KEY:?Set Salad credentials in the controller environment}"
AUDIO_STORE="${AUDIO_STORE:-$HOME/Library/Application Support/Babeling/Audio First}"
scope="${1:-}"
action=--launch
case "$scope" in
 check) action=--check-cloud; set -- --folder ../../outputs/audio-first-rehearsal ;;
 rehearsal) set -- --folder ../../outputs/audio-first-rehearsal --budget 1 --life 3600 --candidates 3 --max-launches 5 ;;
 first) set -- --slots 6 --candidates 12 --budget 20 --life 43200 --max-launches 64 ;;
 *) echo 'Expected check, rehearsal or first' >&2;exit 2 ;;
esac
if [ -z "${BABELING_TTS_URL:-}" ]; then
 log=$(mktemp)
 bin="${CLOUDFLARED:-../../outputs/pronunciation-pilot/private/cloudflared}"
 "$bin" tunnel --url http://127.0.0.1:57849 --no-autoupdate >"$log" 2>&1 &
 tunnel=$!
 trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$log"' EXIT
 for i in {1..60}; do
  BABELING_TTS_URL=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$log" |head -1)
  if [ -n "$BABELING_TTS_URL" ];then break;fi
  sleep 1
 done
 # Let the new DNS record propagate before the system caches a negative response.
 sleep 15
 export BABELING_TTS_URL
fi
./run controller.py --store "$AUDIO_STORE" "$@" "$action"
