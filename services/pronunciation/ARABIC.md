# Arabic Audio First on SaladCloud

Run from `services/pronunciation`. This workflow only stages audio locally. It never publishes, edits translations, or starts automatically.

## Before spending

- Run `./arabic.sh status` at any time. It checks the hashed catalog-eight plan against the Audio First roster and local `editions/<book>/pages/<page>/ar.json` files. Every planned page must exist with matching paragraph and sentence IDs. Confirm editorial corrections have landed before freezing.
- The local Docker image is `babeling-pronunciation:arabic`. Rebuild on a fresh host or after worker edits with `./arabic.sh build`. This downloads pinned assets, checks hashes, builds linux/amd64, and loads the models offline. The Studio reference is bundled. The host must also have the selected Omar WAV at `outputs/arabic-female/refs/omar.wav`. The verified recording is sent to the authenticated worker in the input response. It is not baked into the image. The build uses the pilot cache or `SILMA_CACHE`.
- Run `./arabic.sh plan` to freeze the inputs and write requests under `outputs/audio-first-arabic`. Inspect the request count and sample payloads before submitting. Only the source and Arabic sentence pairs go to Luna. Keep staging files private.

## Vocalize once

1. With `OPENAI_API_KEY` set, `./arabic.sh submit` sends the planned paid Batch. It saves a reservation before creating the job. If creation times out, reconcile the file ID in active.json against the provider before retrying. If a job exists, record its ID under `id` in that receipt.
2. Run `./arabic.sh collect` until terminal. Completed readings are cached by exact source, Arabic, prompt and model. Incomplete responses, unmarked Arabic sentences and changes outside U+064B–U+0652 are held. Use `plan` again to inspect outstanding pairs. Submit only if a retry is warranted. For persistent failures, have a qualified reviewer supply the corrected vocalization in readings.json under the pair's key from `arabic.key(row)`. Rerun plan. Mechanical validation cannot establish vowel accuracy.
3. After vocalization, run `./arabic.sh numbers` and review the proposed readings as described below. Run `./arabic.sh prepare`. It requires complete coverage and produces separate rehearsal and full queues. Keep the snapshot, cache, receipts and queue databases together. A changed edition requires a new snapshot in a fresh output directory after archiving the old one and stopping its workers.

## Rehearse and run

1. After signing in to the existing private GHCR repository, `./arabic.sh push` publishes the worker image there and captures the registry digest. Alternatively set `ARABIC_IMAGE` to an already uploaded private digest. No keys or catalog inputs are built into the image.
2. Set `SALADCLOUD_API_KEY`. The same pull-only Keychain credential as the Qwen controller is used. The default FLAC store is `~/Library/Application Support/Babeling/Audio First Arabic`. Set `ARABIC_STORE` before rehearsal to change it. Use the same mounted location for the full run. `./arabic.sh check` verifies credentials lookup, price and the dedicated HTTPS tunnel on port 57853 without renting a GPU. Set `ARABIC_URL` to use an existing HTTPS receiver forwarding to that port.
3. `./arabic.sh rehearsal` rents batch RTX 3090 capacity with one active slot, two candidates and a $0.50 cumulative GPU budget target. Keep the host awake. Watch in another terminal with `./arabic.sh watch rehearsal`. Use `./arabic.sh review` to verify all 600 paired receipts and build a local listening page with embedded WAV audio. Review passages, names, short words and pauses before proceeding. Run `./arabic.sh audit` to generate `rehearsal/audit/index.html` even with incomplete clips. The audit shows random accepted examples, timing outliers, retries and quarantines. A quarantine blocks the full run. Inspect jobs.reason and the corresponding units.text before deciding whether to retry.
4. Complete the listening checks below. Run `./arabic.sh verify rehearsal` before allocating any more GPUs.
5. `./arabic.sh full` rents up to six initial candidates for three active slots with a separate $3 cumulative GPU budget target. The script requires the matching image, snapshot, readings and intact rehearsal audio. These are controller estimates, not provider billing guarantees. Luna Batch is separate. Use `./arabic.sh watch full` for throughput, spend, pending jobs and quarantine counts. Check real throughput before increasing concurrency or budgets.
6. To drain, create `../../outputs/audio-first-arabic/full/STOP` or the equivalent rehearsal file. After a crash use `./arabic.sh shutdown full` or `./arabic.sh shutdown rehearsal` and verify termination in Salad. Remove the relevant STOP after drain and rerun the same stage to resume. Accepted clips are hash-checked and expired leases are recovered.

## Output contract

The worker caches the reference mel, runs 16 sampling steps, and batches similar lengths with up to eight passages or 24 words per forward pass. Probes use Arabic queue samples and rank workers by the queue's passage characters and word count. The preliminary admission floors are 30 vocalized characters/s and two words/s. Reassess them after rehearsal.

In full/queue.db, join readings.id to occurrences.reading and occurrences.unit to units.id and jobs.unit. Reading offsets are half-open Unicode character positions within readings.vocalized. The original Arabic and source text remain intact. Passages split at whitespace up to 120 vocalized characters. Words share audio only for identical vocalized strings. Punctuation-only spans have no audio. Jobs.sha identifies the FLAC via fleet.clip. Review isolated letters, numbers and foreign insertions separately since number expansion is disabled as in the pilot. Confirm zero pending, leased and quarantined jobs before handoff. Reconcile with the final published reader tokens before serving audio. These offsets are not token indexes.


## Paired v2 policy

Both narrators share the SILMA model with separate cached conditioning. The rehearsal draws matching samples per voice of 100 short words (up to five Unicode characters including marks), 100 longer words, 50 passages through 60 characters and 50 longer passages. The renderer preserves final written marks including tāʾ marbūṭa. It groups similar predicted frame counts within each lease and uses the maximum within each group. Studio receives 19 extra frames on short words. Both voices use a five-character calibration floor for very short words.

In addition to the ordinary waveform checks, a last 20 ms RMS above −30 dBFS is a retry reason. Attempts two and three add 10 and 19 frames to the per-item estimate and use new seeds. The third failure goes to quarantine. The duration fit in arabic_audit.py only prompts review. Neither that fit nor a clean end certifies the last vowel. Confirm pronunciation and usage rights before release.

The separate paired-sample rehearsal is limited to one slot and $0.50. It uses the existing vocalized sample. It never satisfies the final production snapshot gate. A full queue needs a matching rehearsal with the final snapshot and image. Old single-voice queues are incompatible with this pipeline.

## Numeric readings

After vocalization, `./arabic.sh numbers` writes `numbers.csv` with the source context and `numeric-draft.json` with the proposed prompts. Review times, dates, addresses, amounts, footnotes and grammatical agreement before saving the reviewed map as `numeric-forms.json`. The draft command leaves existing decisions alone. The number rules cover the current catalog. Review new formats separately. Version 4 preserves grouped numbers as single units and checks passage lengths after spoken expansion. The original character spans still refer to the vocalized edition.

Numeric forms such as 7 and وَ20 passed waveform checks while producing unrelated speech. During preparation, unresolved units containing a digit are placed in quarantine without a GPU attempt. `numeric-review.json` lists the missing keys. Supply reviewed readings in `numeric-forms.json` as a JSON object keyed by the entire listed string (including `word|` or `passage|`). Each value is the spoken Arabic for that entire unit. Passage readings must respect number agreement and the surrounding context. The queue stores the original vocalized text, IDs and offsets. Only the worker prompt changes. Forms are part of the queue signature, so prepare a fresh queue after changing them. Check their audio separately. The original single-voice digest remains in image.txt. Paired runs use paired-image.txt.

## Required listening checks

Run after generation has drained and every job in the requested queue is accepted. From this directory use the following local commands, which do not allocate cloud GPUs.

```sh
./arabic.sh qc rehearsal
open ../../outputs/audio-first-arabic/rehearsal/qc/index.html
# After listening, export decisions in the page. Use the actual download path.
./arabic.sh finalize rehearsal "$HOME/Downloads/arabic-decisions.json"
./arabic.sh verify rehearsal
```

Repeat with `full` in place of `rehearsal` after full generation. Use separate decision files. The controller requires the matching rehearsal release before starting full generation. It also checks for unresolved numeric units in the full queue. The historical paired sample is diagnostic only.

- The host checks stored FLAC hashes, job states and both narrators for each unit. It reads the original store in place. Keep it mounted for playback. The local Whisper Small and Base decoders receive no target text. They share a model family and can make correlated mistakes. Normalized comparisons ignore vowel marks. Missing speech, repetition and unexpected consonants can trigger two isolated local SILMA takes. A single punctuated token with an extra consonant gets a word-mode first take. The second attempt uses a different seed and ten more frames. Repeated PCM blocks, disagreement on very short passages and uncertain evidence prompt review. Exact duplicate detection cannot detect every re-spoken phrase.
- A suggested take must pass waveform, endpoint, repetition and speech-span checks, reduce Small edits, avoid increasing Base edits and pass the targeted text check. For extra final consonants a reviewer can also hear and explicitly select a signal-safe alternative without a score improvement. Compare the complete recording against the prompt. Keep uncertain items on hold. Listen to the separate random sample and all flagged words. Word checks use signal, duration and numeric evidence only. A fluent listener still needs to judge pronunciation, vowels and prosody.
- Export progress and resume from that JSON file. Stale choices are ignored in the page and rejected at finalization. Hold blocks finalization. A faulty numeric reading needs a reviewed form and new queue. If no safe recording exists, keep it held and correct the source or synthesize a fresh reviewed queue. Never mark a known bad original as correct to bypass a hold.
- Finalization stages selected takes as content-addressed FLACs and writes `qc/release.json`. Use each entry's `sha` for playback/export after verification. `original` preserves the queue hash. The database still points at the original. No automatic publication or change to the reader registry occurs. Verification recomputes decisions and checks the stored audio. Do not distribute an old manifest after any change to inputs or review decisions.
- Run one QC process per scope. Rerun the same command to resume after interruption. Transcripts are cached by audio hash with a per-batch journal. Archive the qc directory and start clean after changing local models. The default interpreters are `outputs/arabic-tts/.venv/bin/python` for Whisper and `outputs/silma-pilot/.venv/bin/python` for Apple Silicon SILMA. Override with `ARABIC_ASR_PYTHON` and `ARABIC_SILMA_PYTHON`. Local checkpoints are required.
- For offline experiments, `./arabic.sh screen` and `./arabic.sh retakes` still accept an existing audit directory as a second argument. These experiments cannot satisfy the release check.
