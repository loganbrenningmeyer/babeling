#!/bin/bash
# Run the full V2 pass on the PC (inside WSL). It keeps going after you disconnect.
#   pc_run.sh start LANG BUDGET   start or resume one language (ar, ja, ko or pt)
#   pc_run.sh start all           all four at once, sharing 36 containers
#   pc_run.sh watch [--once]      progress for all four
#   pc_run.sh log LANG            last lines of the controller log
#   pc_run.sh stop LANG           stop workers cleanly; `start` resumes later
#   pc_run.sh shutdown LANG       close leftover workers after a crash or reboot
#   pc_run.sh check LANG          skipped-words check on this GPU
set -eu
[ -f "$HOME/.config/babeling/env" ] && . "$HOME/.config/babeling/env"
cd "$(dirname "$0")/.."
cloud="$(cd ../.. && pwd)/outputs/pronunciation-v2/cloud/${QUEUE:-065fe21a}"
py=(uv run --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11)
action="${1:-}"
if [ "$action" = watch ]; then
  shift
  exec pipeline_v2/watch-cloud "$@" "$cloud"/{ar,ja,ko,pt}/full
fi
lang="${2:-}"
if [ "$action $lang" = "start all" ]; then
  # language:workers kept:containers at most:dollar limit. 36 of the account's 50.
  for plan in ar:4:5:4 ja:10:11:8 ko:9:10:8 pt:9:10:8; do
    IFS=: read -r l slots candidates budget <<<"$plan"
    SLOTS=$slots CANDIDATES=$candidates pipeline_v2/pc_run.sh start "$l" "$budget" </dev/null
  done
  exit
fi
case "$lang" in ar|ja|ko|pt) ;; *) sed -n '2,10p' pipeline_v2/pc_run.sh; exit 2 ;; esac
folder="$cloud/$lang/full"
test -f "$folder/queue.db" || { echo "No queue in $folder"; exit 1; }
mkdir -p "$cloud/logs"
case "$action" in
  start)
    budget="${3:?Give the approved dollar limit}"
    if tmux has-session -t "babel-$lang" 2>/dev/null; then echo "$lang is already running"; exit 1; fi
    # Without this Windows task, Linux shuts down when the last window closes.
    schtasks.exe /run /tn BabelingKeepLinux >/dev/null </dev/null
    rm -f "$folder/STOP"
    tmux new -d -s "babel-$lang" \
      "SLOTS=${SLOTS:-} CANDIDATES=${CANDIDATES:-} LAUNCH_FLAG=${LAUNCH_FLAG:---launch} pipeline_v2/cloud_full.sh '$folder' '$budget' >>'$cloud/logs/$lang-full.log' 2>&1"
    echo "Started $lang with a \$$budget limit. Watch with: $0 watch" ;;
  log) grep -vi onnx "$cloud/logs/$lang-full.log" | grep -v '^ *$' | tail -20 ;;
  stop) touch "$folder/STOP"; echo "Stopping $lang. Workers close within a minute or so." ;;
  shutdown) "${py[@]}" python -B -m pipeline_v2.cloud run "$folder" --shutdown ;;
  check) "${py[@]}" --with openai-whisper --with num2words==0.5.14 python -B -m pipeline_v2.cloud check "$folder" --device cuda ;;
  *) sed -n '2,10p' pipeline_v2/pc_run.sh; exit 2 ;;
esac
