#!/bin/bash
# Opt-in cloud launch with a temporary HTTPS receiver. Keep the host awake.
set -eu
cd "$(dirname "$0")"
receiver_port=57849
runner=./run
case "${1:-}" in
 ar)
   shift
   exec ./arabic.sh "$@" ;;
 ja|ko|pt)
   umask 077
   lang="$1"
   home_dir="../../outputs/audio-first-expansion/$lang"
   if [ "$lang" = ja ]; then runner="${JA_PYTHON:-../../outputs/ja-pilot/.venv/bin/python}"; fi
   case "${2:-status}" in
     status|preview|prepare|review|approve|verify) exec "$runner" expansion.py "$lang" "${2:-status}" ;;
     screen|retry|restore) [ "$lang" = ja ] || exit 2; exec "$runner" ja_queue_qc.py "$2" "${3:-rehearsal}" ;;
     watch|shutdown) stage="${3:-rehearsal}" ;;
     rehearsal|full) stage="$2" ;;
     *) echo 'Expected status, preview, prepare, rehearsal, review, approve, verify, full, watch or shutdown'; exit 2 ;;
   esac
   [[ "$stage" = rehearsal || "$stage" = full || ( "$2" = watch && "$stage" = preview ) ]] || exit 2
   folder="$home_dir/$stage"
   test -f "$folder/queue.db" || { echo 'Prepare complete editions first'; exit 1; }
   AUDIO_STORE="$home_dir/masters"
   if [ "$2" = watch ]; then exec "$runner" watch.py --folder "$folder" --detail "${@:4}"; fi
   if [ "$2" = shutdown ]; then
     exec "$runner" controller.py --expansion "$lang" --folder "$folder" --store "$AUDIO_STORE" --shutdown
   fi
   if [ "$lang" = ja ]; then receiver_port=57854; export BABELING_TTS_URL="${BABELING_JA_URL:-}"
   elif [ "$lang" = ko ]; then receiver_port=57851; export BABELING_TTS_URL="${BABELING_KO_URL:-}"
   else receiver_port=57852; export BABELING_TTS_URL="${BABELING_PT_URL:-}"; fi
   mkdir -p "$AUDIO_STORE"
   if [ "$lang" = ja ]; then
     BABELING_TTS_IMAGE=$("$runner" -c 'from ja_expansion import image; print(image())')
     export BABELING_TTS_IMAGE
   else
     BABELING_TTS_IMAGE=$(./run -c 'import expansion; print(expansion.worker_image("pt"))')
     export BABELING_TTS_IMAGE
   fi
   expansion_args=(--expansion "$lang" --port "$receiver_port" --folder "$folder" --priority low)
   if [ "$stage" = rehearsal ]; then
     expansion_args+=(--slots 1 --candidates 2 --budget 0.50 --life 3600 --max-launches 4)
   else
     : "${EXPANSION_BUDGET:?Set the approved cumulative GPU limit in dollars}"
     expansion_args+=(--slots 6 --candidates 8 --budget "$EXPANSION_BUDGET" --max-launches 48)
   fi
   ;;
 show-sentence-24|sentence-24|shutdown-sentence-24)
   [ "$#" -eq 1 ] || exit 2
   source ./profiles/sentence-24.sh
   export BABELING_TTS_IMAGE="$audio_first_image"
   AUDIO_STORE="$sentence_folder/masters"
   receiver_port="$sentence_port"
   # Never inherit Audio First's endpoint. Default to a fresh tunnel.
   export BABELING_TTS_URL="${BABELING_SENTENCE_URL:-}"
   if [ "$1" = show-sentence-24 ]; then
     printf 'Image %s\nController %s\nStore %s\n' "$audio_first_image" "${sentence_args[*]}" "$AUDIO_STORE"
     exec python3 sentence_queue.py show
   fi
   if [ "$1" = shutdown-sentence-24 ]; then
     exec ./run controller.py --store "$AUDIO_STORE" "${sentence_args[@]}" --shutdown
   fi
   python3 sentence_queue.py ready
   ;;
 adaptive|audio-first-24|show-audio-first-24)
   source ./profiles/audio-first-24.sh
   if [ "$1" = show-audio-first-24 ]; then
     printf 'Image %s\nController %s\n' "$audio_first_image" "${audio_first_args[*]}"
     exit 0
   fi
   if [ "$1" = audio-first-24 ]; then export BABELING_TTS_IMAGE="$audio_first_image"; fi
   ;;
esac
if [ -z "${BABELING_TTS_IMAGE:-}" ];then export BABELING_TTS_IMAGE="$(cat fleet-image.txt)";fi
: "${BABELING_TTS_IMAGE:?Set the private registry digest}"
: "${SALADCLOUD_API_KEY:?Set Salad credentials in the controller environment}"
AUDIO_STORE="${AUDIO_STORE:-$HOME/Library/Application Support/Babeling/Audio First}"
scope="${1:-}"
action=--launch
case "$scope" in
 ja|ko|pt) set -- "${expansion_args[@]}" ;;
 sentence-24) set -- "${sentence_args[@]}" ;;
 check) action=--check-cloud; set -- --folder ../../outputs/audio-first-rehearsal ;;
 rehearsal) set -- --folder ../../outputs/audio-first-rehearsal --budget 1 --life 3600 --candidates 3 --max-launches 5 ;;
 adaptive|audio-first-24) scope=first; set -- "${audio_first_args[@]}" ;;
 first) set -- --slots 6 --candidates 12 --priority low --budget 25 --life 43200 --max-launches 64 ;;
 *) echo 'Expected check, rehearsal, first, adaptive, audio-first-24, show-audio-first-24, sentence-24, show-sentence-24 or shutdown-sentence-24' >&2;exit 2 ;;
esac
if [ -z "${BABELING_TTS_URL:-}" ]; then
 log=$(mktemp)
 bin="${CLOUDFLARED:-../../outputs/pronunciation-pilot/private/cloudflared}"
 for attempt in 1 2 3 4 5; do
 "$bin" tunnel --url "http://127.0.0.1:$receiver_port" --no-autoupdate >"$log" 2>&1 &
 tunnel=$!
 trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$log"' EXIT
 for i in {1..60}; do
  BABELING_TTS_URL=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$log" |head -1)
  if [ -n "$BABELING_TTS_URL" ];then break;fi
  sleep 1
 done
 # Let the new DNS record propagate before the system caches a negative response.
 sleep 20
 for dns in {1..18}; do
 if python3 -c 'import socket,sys; socket.getaddrinfo(sys.argv[1],443)' "${BABELING_TTS_URL#https://}" 2>/dev/null; then
   break 2
 fi
 sleep 10
 done
 echo "Tunnel DNS unavailable. Retrying before allocation."
 kill "$tunnel" 2>/dev/null || true
 wait "$tunnel" 2>/dev/null || true
 : >"$log"
 BABELING_TTS_URL=""
 done
 : "${BABELING_TTS_URL:?Tunnel failed}"
 export BABELING_TTS_URL
fi
if [ "$scope" = sentence-24 ]; then
 ./run billing_first.py --sentence >>"$sentence_folder/billing.log" 2>&1 &
elif [ "$scope" = first ]; then
 ./run billing_first.py >>../../outputs/audio-first/billing.log 2>&1 &
fi
"$runner" controller.py --store "$AUDIO_STORE" "$@" "$action"
