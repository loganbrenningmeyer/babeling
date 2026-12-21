# Babeling pronunciation worker

Build from this directory on a Linux amd64 Docker builder with Buildx. The default preloads the benchmark's pinned Qwen3-TTS 1.7B Base snapshot. Use a private image registry. Reference recordings, tokens and catalog content stay outside the build context.

```sh
./build.sh
docker run --rm --gpus all --network none -e HF_HUB_OFFLINE=1 babeling-pronunciation:0.1.0 python worker.py --gpu-check
```

The build checks imports and offline snapshot discovery. The GPU check loads the checkpoint on a BF16-capable CUDA GPU. Run a real ABC sample before scaling. Check output audio, timing, flags and upload completion. No automatic publication or cloud provisioning occurs. For a different build use a distinct IMAGE tag and PRELOAD=0.6B or PRELOAD=none. Match MODEL at runtime. An uncached model requires network access.

## ABC benchmark

After pushing the verified image to a registry accessible to Salad, set BABELING_TTS_IMAGE to the full repository@sha256 digest in the launcher environment. The local outputs/pronunciation-pilot/optimize/abc/control.py launcher uses the image command when configured. Unset keeps the original inline script. Use fresh group names, tokens, receiver and state directory for each experiment. Reusing the old private markers cannot upgrade existing groups. The launcher is local experiment tooling outside this image.

The container runs python /opt/babeling/worker.py. Supply URL (trusted HTTPS receiver), AUTH (per-worker bearer token), NAME (east or west), SUITE=abc, MODEL=1.7B and SECONDS_LIMIT=5700. Keep the independent controller deadline and cost guard. The worker reserves the last minute before starting another batch.

Defaults are BF16, cached prompts, full non-streaming inference, ATTENTION=sdpa and OMP_NUM_THREADS=3. For matched tests vary one of ATTENTION=eager, ATTENTION=flash-sdpa (PyTorch flash kernel only, may be unsupported) or thread count. Keep the input, seeds and physical worker fixed. A uses 16 original clips per batch, B uses 16 joined clips, C uses 20 joined clips and W uses 24 words. Sorting and sentence joining are done by the input producer. GPU measurements are optional snapshots after generation. Missing nvidia-smi produces an empty object. Batch seconds exclude telemetry and uploads.

## Catalog shards

Use SUITE=catalog with one bounded shard per worker. The authenticated POST /input response must contain refs and batches. Each ref value holds base64 WAV, transcript and language. Each item contains voice ID, clip ID, reference key and text. Supply already segmented and ordered items. Keep the mapping to reader tokens upstream.

```json
{"refs":{"en1":["<base64 WAV>","Reference transcript","English"]},
 "batches":[{"id":"alice_p03","kind":"passage","seed":14713,
 "items":[["en1","p03_s01","en1","Down the Rabbit-Hole"]]}]}
```

Use word or passage with up to 24 clips. POST /event reports benchmark and quality data. POST /audio sends up to four WAVs at once in the existing ABC format. Treat uploaded as transfer completion only. Require all expected clips and quality checks before publication. The example ABC receiver returns the same input to every worker. For parallel catalog use, assign distinct shards outside this worker, persist receipts and requeue incomplete work. A partial catalog run exits nonzero. There is no scheduler, automatic reallocation or catalog publishing in this image.

## Local tests

```sh
uv run --python 3.11 --with numpy==2.2.6 --with soundfile python -m unittest
```

Tests use simulated inference. To refresh the Linux dependency lock use the command in requirements.lock. Rebuild and repeat the GPU check after any lock or checkpoint change.

## Audio First fleet

The fleet stages private, lossless FLAC audio. It does not publish audio, generate forced-alignment timestamps or modify the live reader. Run from services/pronunciation on the controller computer. The SQLite queue must be local to one controller. Only the controller needs access to the private pilot assets, production metadata and cloud credentials.

### Prepare and inspect

The current queue is already prepared. For a new release, run `./run prepare.py` in a fresh workspace or pass a new queue directory. It uses Railway SSH to read publication pins, layouts and spelling edits under a read-only transaction. It requires the local Babeling Catalog mirror, work/story-release/mirror, the Audio First roster, outputs/pronunciation-pilot/manifest.json and the private ABC reference input. Release, voice or reference changes require a fresh queue. `./run rehearsal.py` creates an independent sample from the default queue. Never delete a production queue to restart a run.

- `spans` identifies published page, language and half-open visible token range with sentence IDs before narration normalization. Punctuation-only spans are silent. `titles` links shared units to books. Join jobs by unit and voice. Words use the pilot's lexical extraction and are shared across books.
- `jobs` holds attempts, status and accepted clip SHA-256 receipts. Resolve paths with fleet.clip(store, sha). Use a mounted private directory that stays available. Back up both storage and the local database using SQLite backup or a stopped controller. Don't copy an active database without its WAL.
- `python3 watch.py --detail` monitors the full queue. Add `--folder ../../outputs/audio-first-rehearsal` for rehearsal or `--once` for a snapshot. Timing uses qualified rates and 15% overhead. Cost is a conservative elapsed estimate at the quoted GPU price, not a provider invoice.
- `./run -m unittest` runs the local simulation, recorded sweep replay and interruption tests. Integration fixtures use the local ABC input, adaptive events and an isolated copy of the rehearsal queue.

### Image and access

Use `./build-fleet.sh` on top of the user's `babeling-pronunciation:0.1.0` built by build.sh. The fleet layer changes only the worker and environment. Test its offline imports and pinned model before private push. Set TARGET to a private registry tag when building for deployment. After private push set BABELING_TTS_IMAGE to its full remote repository@sha256 digest. Set SALAD_REGISTRY_AUTH to the provider's registry_authentication JSON for that registry using a pull-only credential. Keep secrets out of source control. SALADCLOUD_API_KEY stays on the controller. Use the existing Babeling organization and default project.

The local default is `~/Library/Application Support/Babeling/Audio First` on Logan’s Mac. Create this directory with private permissions before first use. Override AUDIO_STORE with an existing absolute directory if needed. Use the same folder on resume. For the full job the disk check reserves uncompressed PCM at 14 characters/sec and 1.5 seconds/word plus 2 GiB. Actual FLAC usage varies. BABELING_TTS_URL can specify a stable HTTPS origin forwarding to loopback port 57849. Otherwise launch.sh starts the existing local cloudflared binary for the duration of the run. Prefer a stable tunnel for a multi-day launch. Keep the controller awake and connected throughout.

The current private GHCR digest is pinned in fleet-image.txt. By default launch.sh reads that file and the controller retrieves the pull-only credential from the macOS Keychain item babeling-ghcr-pull for loganbrenningmeyer. BABELING_TTS_IMAGE and SALAD_REGISTRY_AUTH override those defaults. Use `./launch.sh check` for the rehearsal queue, credentials lookup, live price and authenticated tunnel without a GPU allocation. This check does not exercise a cold pull on Salad.

### Paid operations

1. Run `./launch.sh rehearsal` only when ready to rent GPUs. It targets the isolated sample with a $1 cumulative controller budget. Check the Spanish Della passage and listen to each voice. Review flags and verify playback against token spans. Do not approve speech on signal checks alone.
2. After a successful rehearsal use `./launch.sh first` for the full run ($20 cumulative controller budget). The controller checks matching image, source signature and rehearsal receipts. It screens 12 candidates for six active slots, with at most 64 launches per invocation. Qualified workers can start immediately. Each later qualifier competes with the current six on estimated catalog time. Displaced workers finish their leased batch before handing over the slot. After a sweep, each vacancy triggers two more candidates within the same budget and concurrency limits. Screens repeat identical passage and word batches. Workers with flags, under 80 characters/s or under 2 words/s are retired. The ranking estimates Audio First work at a common GPU price. These are starting thresholds.
3. Each new process must qualify before leasing. Four sustained slow full batches trigger requalification. Workers self-limit by time and the controller checks elapsed spend including deployment and stops groups. The estimate cannot enforce a provider-side billing cap during an outage. Check the Salad console independently if control is lost.
4. Touch STOP inside the active queue directory or press Ctrl+C in the controller to drain. After a crash, run `./run controller.py --folder PATH --shutdown` and verify the groups stopped. Clear STOP once ready, then use the same launcher. Resume verifies stored hashes and requeues stale leases. The watcher alone never provisions workers.
5. Failed clips get isolated reseeded retries and a final split where possible. Quarantine after three failed attempts blocks a clean finish. Inspect `select j.id,voice,text,reason from jobs j join units u on j.unit=u.id where state='quarantine'` locally. Treat quarantines and missing coverage as unresolved. No automatic publication occurs.

### Isolated characters

The receiver applies spoken.py when leasing a job. One-letter words take precedence over initials for ambiguous shared keys. Letter names and fractions use language-specific prompts. Retries change punctuation while preserving audio checks. The frozen release contains bound ordinal suffixes and debris from a Spanish passage. Keep those word rows as excluded for audit and omit them from audio totals. Review these exceptions when refreshing the release. For the current queue, prior_letter_attempts preserves earlier failed attempts on requeued letters. Check the watcher and review representative recordings before publication.
