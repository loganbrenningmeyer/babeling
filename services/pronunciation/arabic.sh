#!/bin/bash
# Arabic-only staging. Never use the Qwen queue, digest or tunnel.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
out=../../outputs/audio-first-arabic
mkdir -p "$out"
store="${ARABIC_STORE:-$HOME/Library/Application Support/Babeling/Audio First Arabic}"
scope=rehearsal
action=--launch
case "${1:-status}" in
 qc|finalize|verify)
   scope="${2:-rehearsal}"
   [[ "$scope" == full || "$scope" == rehearsal ]] || exit 2
   folder="$out/$scope"
   if [[ "$1" == qc ]]; then
     ./run arabic_qc.py prepare "$folder"
     ./arabic.sh retakes "$folder/qc"
     exec ./run arabic_qc.py report "$folder"
   fi
   exec ./run arabic_qc.py "$1" "$folder" "${@:3}" ;;
 screen|retakes)
   audit="${2:-$out/rehearsal/audit}"
   if [[ ! -f "$audit/results.csv" ]]; then
     ./run arabic_audit.py "$out/rehearsal" "$audit"
   fi
   asr="${ARABIC_ASR_PYTHON:-../../outputs/arabic-tts/.venv/bin/python}"
   "$asr" arabic_recheck.py decode "$audit"
   ./run arabic_recheck.py plan "$audit"
   if [[ "$1" == retakes ]]; then
     "${ARABIC_SILMA_PYTHON:-../../outputs/silma-pilot/.venv/bin/python}" arabic_recheck.py render "$audit"
     "$asr" arabic_recheck.py rescore "$audit"
     ./run arabic_recheck.py select "$audit"
   fi
   exit ;;
 audit) exec ./run arabic_audit.py "$out/rehearsal" "$out/rehearsal/audit" ;;
 status|plan|numbers|prepare|review) exec ./run arabic.py "${1:-status}" ;;
 submit|collect) exec uv run -q --python 3.11 --with openai --with sqlalchemy --with numpy==2.2.6 --with soundfile python -u arabic.py "$1" ;;
 build) exec ./build-arabic.sh ;;
 push)
   repo=ghcr.io/loganbrenningmeyer/babeling-pronunciation
   id=$(docker image inspect -f '{{.Id}}' babeling-pronunciation:arabic)
   tag="$repo:arabic-${id:7:12}"
   docker tag "$id" "$tag"
   docker push "$tag" | tee "$out/push.log"
   sha=$(grep -Eo 'digest: sha256:[a-f0-9]{64}' "$out/push.log"|tail -1|cut -d' ' -f2)
   echo "$repo@$sha" > "$out/paired-image.txt"
   exit ;;
 watch|shutdown)
   scope="${2:-full}"
   [[ "$scope" == full || "$scope" == rehearsal ]] || exit 2
   if [[ "$1" == watch ]]; then exec ./run watch.py --folder "$out/$scope" --detail; fi
   exec ./run controller.py --arabic --folder "$out/$scope" --shutdown ;;
 check) action=--check-cloud; set -- ;;
 rehearsal) set -- --slots 1 --candidates 2 --budget 0.50 --life 3600 --max-launches 4 ;;
 full) scope=full; set -- --slots 3 --candidates 6 --budget 3 --life 21600 --max-launches 16 ;;
 *) echo "Expected status, plan, submit, collect, numbers, prepare, audit, screen, retakes, qc, finalize, verify, build, push, check, rehearsal, review, full, watch or shutdown"; exit 2 ;;
esac
test -f "$out/$scope/queue.db" || { echo "Run prepare first"; exit 1; }
export BABELING_TTS_IMAGE="${ARABIC_IMAGE:-$(cat "$out/paired-image.txt")}"
: "${SALADCLOUD_API_KEY:?Set Salad credentials}"
mkdir -p "$store"
export BABELING_TTS_URL="${ARABIC_URL:-}"
if [[ -z "$BABELING_TTS_URL" ]]; then
 log=$(mktemp)
 bin="${CLOUDFLARED:-../../outputs/pronunciation-pilot/private/cloudflared}"
 "$bin" tunnel --url http://127.0.0.1:57853 --no-autoupdate >"$log" 2>&1 &
 tunnel=$!
 trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$log"' EXIT
 for i in {1..60}; do
  BABELING_TTS_URL=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$log" |head -1 || true)
  [[ -z "$BABELING_TTS_URL" ]] || break
  sleep 1
 done
 sleep 15
fi
./run controller.py --arabic --folder "$out/$scope" --port 57853 --store "$store" "$@" "$action"
