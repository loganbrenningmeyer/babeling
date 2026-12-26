# Offline configuration. Use the rehearsed fleet image and its existing split flag.
source ./profiles/audio-first-24.sh
sentence_folder="${BABELING_SENTENCE_FOLDER:-../../outputs/audio-sentence-24}"
sentence_port=57850
sentence_args=(
  --sentence --folder "$sentence_folder" --port "$sentence_port"
  --adaptive --fixed-target --slots "${BABELING_SENTENCE_SLOTS:-24}" --candidates 24
  --priority low --budget 5 --life 43200 --max-launches 0
)
