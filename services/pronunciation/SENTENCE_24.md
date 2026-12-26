# Single-pass regeneration · Phase A.5

This is a separate, private Salad queue using the [saved adaptive profile](AUDIO_FIRST_24.md) and [sentence overrides](profiles/sentence-24.sh). No automatic handoff. A paid launch requires a separate command. Run commands below from the **repository root**.

## Inspect offline

```bash
services/pronunciation/launch.sh show-sentence-24
python3 services/pronunciation/watch_regeneration.py --once
```

The initial selection uses the A.3 plan and A.4 narrator speeds. It includes 7,723 standalone sentence and voice pairs (2,699,731 characters). It holds 4,488 shared-block candidates, 1,480 boundary cases, 108 beyond the pilot lane, 27 additional duration outliers and four standalone abbreviation cases. Refresh after final receipts. Candidates still need boundary and pronunciation review before publication.

## Prepare or refresh locally

Rebuild against the original queue and pinned audit after Audio First stops. Use fresh output directories for each snapshot. Keep the same sentence queue to retain accepted master hashes, attempts and cumulative charges.

```bash
snapshot="outputs/audio-first/refresh-$(date +%Y%m%d-%H%M%S)"
python3 services/pronunciation/reconcile_first.py "$snapshot-source" &&
python3 services/pronunciation/regenerate_first.py "$snapshot-source" "$snapshot-plan" &&
python3 services/pronunciation/sentence_queue.py prepare --plan "$snapshot-plan"
```

To select individual readings, put one A.3 regeneration.jsonl ID per line in a text file. Each ID includes the narrator, language and exact input. Use the same plan you selected from.

```bash
python3 services/pronunciation/sentence_queue.py prepare --plan outputs/audio-first/phase-a3 --ids /path/to/selected-ids.txt
```

Preparation **replaces the pending selection**. Omitted pending jobs become excluded. Accepted jobs are retained and never requeued just because the list changed. Quarantined jobs stay quarantined. Resume the current selection after an interruption without preparing again. Unknown IDs, changed manifests and unresolved or oversized entries fail closed. An explicit ID can opt into a shared block for synthesis only. Preserve the entire atomic block and verify adjacent speech before changing playback. Keep the associated blocks.jsonl and overlay. Resolve boundary holds upstream and regenerate the plan. Keep the A.4 results.csv and private A.2 timing inputs on disk.

## Launch independently, including while Audio First is running

The regeneration controller locks only its own queue. It binds 127.0.0.1:57850 and creates its own temporary HTTPS tunnel. Audio First retains port 57849. To supply a dedicated tunnel set BABELING_SENTENCE_URL, pointing only at port 57850. The sentence launcher ignores the original BABELING_TTS_URL. Regeneration group names start with babel-sent-. Independent launch, monitoring and shutdown use only the sentence database and STOP marker.

Each group requests one replica. The controller reads organization quota before launch, before each group creation and again before starting it. It waits on new starts when two or fewer slots remain. The productive target stays fixed with efficiency rollback disabled. Audio First may use temporary replacements above its target. The check does not reserve provider capacity or stop either fleet's active workers. If the shared quota fills, actual concurrency can fall below target. A stopped import consumes no running replica. Never start the original launch command to resume this queue.

Use the same credentials, private pilot and rehearsal inputs, registry access, Railway publication check and tunnel setup as Audio First. The dedicated master location ignores AUDIO_STORE. Check disk space on this volume. If stopped intentionally, inspect the queue and remove only its own STOP when ready.

```bash
python3 services/pronunciation/sentence_queue.py ready
```

The following **paid** command starts or resumes the selection. No deployment happens during inspection or preparation.

```bash
caffeinate -i services/pronunciation/launch.sh sentence-24
```

Monitor in a second terminal. The conservative controller budget is authoritative for scheduling. A separate lifecycle billing process reads only the regeneration queue. Add `--detail` to include language and book progress or `--once` to print one snapshot.

```bash
python3 services/pronunciation/watch_regeneration.py
```

Stop only the regeneration fleet and wait for the open count to reach zero.

```bash
touch outputs/audio-sentence-24/STOP
```

If the regeneration controller crashed with open groups, use `services/pronunciation/launch.sh shutdown-sentence-24` after that controller exits. This reconciles only groups in the regeneration database. Confirm provider shutdown before resuming. After an intentional pause use `rm -i outputs/audio-sentence-24/STOP` when ready. Keep queue.db, its WAL and the masters folder together. Use SQLite backup for a consistent live database copy.

## Execution and acceptance

- Low-priority RTX 3090, fixed target 24, up to 24 open groups including replacements, 12 concurrent starts. The separate $5 cumulative controller ceiling includes earlier attempts on this queue. It is not a provider guarantee or a fresh allowance on each restart.
- Same rehearsed digest as Audio First. Length-sorted batches of up to seven, individual retries with fresh seeds and identical text and reference. Every lease forces split=false. The receiver checks seed, non-streaming mode and worker split evidence. After three failed attempts the job is quarantined. Normal Audio First retries remain unchanged.
- This image still caps generation at 575 codes. The fleet rejects uploads over 48 seconds. Near-limit takes are rejected. Hold texts over 713 characters or above 46 seconds by either A.3 or A.4 pace estimate. Larger outliers need a separately rehearsed extended-budget image and validator. Never silently splice.
- Private staging lives under outputs/audio-sentence-24. Jobs link via sentences.job to candidate IDs and the full occurrence record. The takes table stores the accepted seed, zero-based retry index, reference, batch and FLAC digest. Join on takes.job = jobs.id and takes.sha = jobs.sha with jobs.state = 'accepted'. Deduplicate using the exact input and voice, never by deleting source units.
- Acceptance means a technical receipt. Check complete endings, omissions, repeats, narrator and postprocessed word timing, using overlapping analysis windows above 30 seconds. No automatic registry promotion. Never use the original manage.py commands to manipulate this separate queue.

### Qualification during regeneration

With vacancies, workers at 65 to under 80 passage characters/s can produce provisional work subject to the same word probe and audio checks. Below half capacity a new candidate scoring 50 to under 65 can repeat the timed plan once. It must reach 65 on that repeat. At capacity the normal 80 floor applies to new challengers. Speed-only rejections do not increment the failed-start cooldown. Errors and validation flags remain protected. The watcher counts provisional workers among active workers. Use the sentence queue's seven-clip full batches for sustained slowdown checks.

## Split-sentence queue

`split_queue.py` queues whole takes for sentences the finished B.4 audit holds as split across recordings. Run it from `registry` in the registry environment. It writes `outputs/audio-split-24`, with takes over the cloud limits or with initials in `local.jsonl` and unqueued cases in `held.jsonl`. No local runner for `local.jsonl` exists yet.

Set `BABELING_SENTENCE_FOLDER` to that folder's absolute path before any sentence-run command. `BABELING_SENTENCE_SLOTS` selects a target of 6, 12 or 24 workers. The default is 24.

```sh
export BABELING_SENTENCE_FOLDER="$PWD/../../outputs/audio-split-24" BABELING_SENTENCE_SLOTS=12
./launch.sh show-sentence-24
./launch.sh sentence-24
```

`BABELING_SENTENCE_GROUPS` caps open groups, including spares and replacements. The last command starts paid workers. Run one controller per queue, on one machine.
