# Bash profile for launch.sh. Sourcing this file never starts a worker.
audio_first_image='ghcr.io/loganbrenningmeyer/babeling-pronunciation@sha256:66dfcf9af290cbead502cfe9cf85a98e7a550c0563e294c0af430672c3afda9c'
audio_first_args=(
  --adaptive --fixed-target --slots 24 --candidates 32
  --priority low --budget 30 --life 43200 --max-launches 0
)
