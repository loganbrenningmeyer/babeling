# Audio First V2

| Variant | Entry | Scope |
| --- | --- | --- |
| V1 | Existing launch.sh and arabic.sh | Production preparation, queues, rehearsal and fleet |
| V2 | pipeline_v2/run | Offline preparation, budgeting and a private retry ledger |

From the repository root, run with the existing offline uv cache.

```sh
services/pronunciation/pipeline_v2/run all
services/pronunciation/pipeline_v2/run pt
```

Choose ar, ja, ko or pt to run one language. Only the V2 output folder is written by the planner. Run does not call Luna, generate readings, prepare V1 queues, start workers, change the production registry or publish. The launcher uses the shared Python modules in services/pronunciation. Future changes to those shared modules can change V2 results. Snapshot summaries include policy fingerprints.

## Architecture

- __main__.py reads the same verified translation plan and roster as V1. It writes a temporary directory and renames it after completing a language. Repeating an identical snapshot checks its files byte for byte.
- policies.py reads existing Arabic vocalizations and numeric decisions, Japanese preview drafts with contextual spans, and Korean and Brazilian Portuguese forms and reviewed prompts. No generic cross-language quarantine blacklist is applied. Missing readings and stale approvals are held.
- plan.py reconciles ownership, checks neighboring rows, compares legacy passage grouping, and holds questionable cases. The Stage 1A baseline separates plain Korean declaratives ending in 다. before a Korean sentence. Stage 1B then applies the paired checks below. A translated row can contain multiple natural sentences. Inspect remaining internal boundaries and neighboring fragments before accepting them. No automatic cross-page merge.

## Evaluate a snapshot

Each run prints outputs/pronunciation-v2/stage1/LANGUAGE/DIGEST.

- summary.json reports input completeness, legacy multipart rows, candidate and held counts, and reasons. Legacy grouping is recomputed from matching local inputs. Multiple parts can be valid. Counts do not measure pronunciation accuracy. Missing pages have no plan rows.
- plan.jsonl keeps one record per available translation row. Spans are half-open Unicode character offsets into text. Arabic reading_span indexes the vocalized evidence. Keep the original reader layout separate. A held row can still have valid independent word proposals. Root holds veto all its units. Unit holds apply individually. Nothing in a snapshot is approved for synthesis.
- review.csv lists individual flags by location, span and target hash. Counts overlap. Start with changed grouping, missing readings and long prompts. The old model limits are screening thresholds only. Compare reviewed exceptions and verify word ownership, especially near dialogue and page boundaries.

V2 has no production launcher. Stage 3 will need playback rehearsals. Do not point V1 workers at these files.

Run tests from services/pronunciation with

```sh
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -B -m unittest pipeline_v2.test_stage1 pipeline_v2.test_refine
```

## Stage 1B comparison

The same run command now emits Stage 1B snapshots. The launcher uses the cached pyopenjtalk-plus 0.4.1.post11 package for the Japanese phonetic check. The optional Nani classifier was unavailable during the first comparison. Check that the concatenated reading exactly matches the frozen draft before accepting a Japanese split.

- evaluate.py recomputes V1 grouping on the available inputs and compares the Stage 1A and 1B decisions within one run. Japanese baseline spans come from the draft. Arabic comparison spans are vocalized string offsets. Unavailable readings have no V1 baseline.
- refine.py distinguishes Portuguese titles and Arabic three-dot pauses from apparent sentence breaks. It can separate unquoted declaratives in Korean, Arabic and Portuguese and Japanese full stops with matching written, primary and alternate boundaries. Existing reviewed fragments, cross-word cuts and incompatible readings stay held. These are proposals for evaluation. Audit samples before promotion.
- comparison.csv lists changed groupings and internal boundary checks. Stage columns describe the entire row. A held row can contain valid units. review.csv remains the inventory of all residual flags. Changes in grouping alone do not establish quality or generation readiness.

Run from services/pronunciation with the four output directories printed by the launcher to regenerate the local chart and combined comparison.csv under outputs/pronunciation-v2/stage1b-report.

```sh
uv run --offline --with matplotlib python pipeline_v2/report.py "$AR" "$JA" "$KO" "$PT"
```

## Stage 2A offline limits

Run `services/pronunciation/pipeline_v2/run all --stage 2a` from the repository root. This refreshes V2 Stage 1B and prints the Stage 2A snapshot directory last. To draw the chart, use `uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/length_report.py "$SNAPSHOT"` on an all-language result. Tests from services/pronunciation use `uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -B -m unittest discover -s pipeline_v2 -t .`.

Each language CSV describes occurrences, not unique generation jobs. Use location, target hash and half-open span to recover a prompt from the matching Stage 1B plan. No-plan rows have no runnable prompt. For these Japanese rows, characters can contain the length of a matching held draft for diagnostics only. The summary separates nonempty prompt lengths from lengths after text holds. Character counts are Unicode code points, including Arabic marks. V1 thresholds are screening references.

- Text holds keep their precedence. The only hold eligible for sizing is long_prompt. Limit holds exclude a prompt from paired rehearsal when either voice cannot fit. Other routes indicate controls, long prompts and stress cases. None imply generation approval.
- SILMA uses arabic_policy.timing on all attempts and reserves the reference in the 4096-frame total from the pinned CFM sampler. The Studio and Omar reference frame counts were measured after reproducing the pinned silence removal and one-second tail at 24 kHz. Revalidate prefix, reference digest, actual frames and sampler clamp on the worker before rehearsal. The 90% edge flag is a conservative sampling heuristic.
- Qwen models a singleton using worker.py and the minimum duration check in fleet.py. Reaching the token ceiling is a stress case. It does not predict whether speech will finish. Check both Japanese variants. A worker or image change requires rechecking these policy assumptions.

benchmark.jsonl is a private non-launchable sample, not a queue. It draws distinct short, middle and long examples per route and length band. Within each language test both voices in step order, one prompt at a time. Stop escalation on truncation, missing or repeated words, endpoint speech, alignment failures or resource errors. Review edge cases explicitly before attempting them. Require transcript checks and listening review including the final words. No automatic splits or joined retries. Qualify batching separately and never infer a safe maximum from this dry run.

## Stage 2B local execution

From the repository root, run `services/pronunciation/pipeline_v2/run all --stage 2b` with the private PostgreSQL registry running. If stopped, start it with `services/pronunciation/registry/local-db start`. The planner refreshes the earlier stages, queries the local registry read-only, then prints the ledger directory under outputs/pronunciation-v2/stage2b. Run `uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/request_report.py "$LEDGER_DIRECTORY"` for a count comparison.

The initial summary counts eligible occurrences and unique requests, including any exact reuse. Query ledger.db for subsequent state changes. The ledger links each request to all sentence locations and half-open character ranges. Unheld word units and baseline passages enter. Arabic narration follows the additional duration policy below. Stage 2A long and edge probes remain in the separate benchmark file. Partial catalogs are for inspection only.

- Reuse requires an audio_choice joined to audio_take on both hashes. The whole-v2-1 lookup in reuse.py binds the exact prompt, language, type, narrator, model, image, reference and contextual reading. Legacy keys stay separate. Approved V2 masters must be mirrored at outputs/pronunciation-v2/masters/aa/bb/<sha>.flac. The resolver checks byte count, SHA, FLAC format and decoding. Missing or inconsistent approved files stop preparation. No approvals are created here.
- For local rehearsal, dispatch(db, request_id) returns a single worker-shaped item. A pending lease resumes unchanged. complete(db, store, job, metrics, wav_bytes) accepts matching single-item receipts only. A failed take gets a new seed, up to three attempts in total. Japanese uses the same full primary prompt throughout. SILMA uses the saved attempt for its duration schedule. Its current worker reports lease and keys without echoed seed or split settings. Reject contradictory telemetry. Keep failures and review candidates distinct from approved reuse.
- A new input, policy, profile or approval set gets its own ledger. Do not edit an existing ledger or connect it to the V1 controller. The ledger has no paid launch path. Use the isolated PC rehearsal below for GPU checks. Listening validation and explicit promotion remain separate.

## Stage 3 local GPU rehearsal

The PC adapter runs one model per process over SSH to the pc alias. It uses the existing 3090 under WSL, bypasses SaladCloud, and never submits the Stage 2B catalog ledger. Each model has a private trial.db under outputs/pronunciation-v2/rehearsal/STAGE_2A_DIGEST. Rehearsal receipts are local tests and do not establish Docker parity, approval or release eligibility.

The prepared PC directory is ~/work/babel-v2-3a. It uses ../audio-first-a2/env/bin/python with the local Qwen snapshot, extra SILMA packages under deps, the SILMA worker image's trimmed import setup, the pinned silma_tts source and the Mac pilot's silma and vocosmodel files. gpu_stdio.py redirects the worker transport to standard input and output. Stage this file and the unchanged worker.py, silma_worker.py and arabic_policy.py in that directory. Only the controller has access to the trial ledger. The controller verifies local policy and remote worker hashes and the SILMA reference frame counts and prefixes.

Run the following from services/pronunciation. Set SNAPSHOT to the absolute Stage 2A output directory. The step limit is inclusive. Start small on a new snapshot. Run one coordinator per model. Repeating an invocation skips completed takes.

```sh
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -B -m pipeline_v2.rehearse "$SNAPSHOT" ar --upto 3
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -B -m pipeline_v2.rehearse "$SNAPSHOT" qwen --upto 3
```

Prose starts at step 2, leaving the single-character heading at step 1 out. The adapter stops before the first review-only step in each language. Both voices must reach review before advancing to the next length. Failures follow the V2 whole-take retry policy. These gates are waveform checks. Transcripts and listening are separate; inspect them before extending a rehearsal or adopting production thresholds. The result state review means eligible for listening only.

Set TRIAL to the matching rehearsal output directory. Use Python with local OpenAI Whisper, ffmpeg and the cached multilingual small.pt file for the first command. Generate the comparison pages and plot after transcription.

```sh
python pipeline_v2/check_trial.py "$TRIAL"
uv run --offline --python 3.11 --with pyopenjtalk-plus==0.4.1.post11 python -m pipeline_v2.trial_report "$TRIAL"
uv run --offline --with matplotlib python pipeline_v2/trial_plot.py "$TRIAL"
```

The CSV retains both written and Japanese kana-based comparison scores. The latter compares the frozen reading to a phonetic conversion of the transcript. Both are screening signals. The per-language HTML pages include original PCM WAVs, all attempts and their review transcripts. The local benchmark does not measure fleet throughput or GPU rental rates.

## Arabic clause evaluation

Stage 2B uses the longer first-attempt estimate across both narrators. It preserves all text holds, replaces only the long_prompt gate, and keeps eligible passages whole through 12 seconds. For longer passages, clauses.py finds a punctuation path with 2–12 second pieces. It minimizes joins, then weak breaks, then deviation from eight seconds. This is a punctuation heuristic. It does not parse grammar or guarantee natural delivery. Unresolved cases go to arabic-review.jsonl. No model invents or rewrites text.

ar_plan records the parent location, reader span, reading and status. Join ar_piece to request by ID, group by parent and voice and order by ordinal. Each piece has a reader span and pause_ms after it. Keep retries whole per piece. Require every piece for assembly. The listening renderer uses bounded gain adjustment, edge trimming, short fades and punctuation-specific silence. It does not publish reader timing data.

From services/pronunciation, with the prepared SSH PC and absolute LEDGER_DIRECTORY, run the following to generate a bounded comparison and then rebuild the standalone page. This needs an all-language or Arabic ledger with enough examples across the duration bands. The trial uses a separate database and never updates approvals.

```sh
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -m pipeline_v2.clause_trial "$LEDGER_DIRECTORY"
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile python -m pipeline_v2.clause_page "$TRIAL_DIRECTORY"
```

Set TRIAL_DIRECTORY to the printed path. Compare the readings blind, reveal the join replays and export votes before closing listen.html. Check both voices for lost syllables, repeated speech, unnatural pauses, speaker drift and degraded endings before considering promotion.

### Frozen Arabic linguistic fallback

The first punctuation pass stays unchanged. For its 270 unresolved readings, Luna proposed word positions on numbered text. Additional candidate boundaries were selected for difficult cases, including attached em dashes. The final file arabic_pauses.json maps exact SHA-256 hashes of UTF-8 vocalized prompts to one-based token positions after which to pause. Use clauses.TOKEN for numbering, including em dashes attached to preceding words. These are proposed audio plans, pending acoustic evaluation. Local builds make no LLM calls.

Only use this fallback after punctuation planning fails. Reader tokens must match the spoken tokens after removing Arabic marks. Reject invalid positions, out-of-budget fragments and unknown prompts. Keep every existing text hold. Changes to the table invalidate the Stage 2B ledger identity. Use clause_trial with --linguistic after the ledger path to sample this group separately, then clause_page as above.

## Stage 3C — Qwen whole-sentence limits

Use the frozen Stage 2A snapshot and the prepared local PC from Stage 3. Resume ordinary Qwen controls through step 9 first. The separate qwen_limits command explicitly permits a bounded set of review-only probes. It never modifies Stage 2B or releases a held Japanese reading. Japanese uses three draft examples flagged only for passage review, with each draft key and full target saved in probes.json. Korean and Portuguese require both voices to have finished the preceding control. Run from services/pronunciation.

```sh
qwen_trial_python() {
    uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11 python -B "$@"
}
qwen_trial_python -m pipeline_v2.rehearse "$SNAPSHOT" qwen --upto 9
for language in ja ko pt; do
    qwen_trial_python -m pipeline_v2.qwen_limits "$SNAPSHOT" "$language"
done
TRIAL="../../outputs/pronunciation-v2/limits/$(basename "$SNAPSHOT")"
python pipeline_v2/check_trial.py "../../outputs/pronunciation-v2/rehearsal/$(basename "$SNAPSHOT")"
python pipeline_v2/check_trial.py "$TRIAL"
qwen_trial_python -m pipeline_v2.limit_report "$TRIAL"
uv run --offline --with matplotlib python pipeline_v2/limit_plot.py "$TRIAL"
```

Use the Stage 3 Whisper environment for the two transcription commands. Results include earlier controls from step 6 onward and any retries. Each language page embeds PCM recordings. Keep the original rehearsal folder for the CSV's relative source paths. Tail similarity compares the last 20 normalized symbols. The repetition flag checks for a new repeated 14-symbol sequence in the transcript. Both are diagnostics and can be affected by recognition errors. Japanese comparisons use kana readings. The chart compares the returned waveform duration with the prompt-specific V2 rejection point at 0.15 seconds below the nominal token allowance. A single pair per prompt can expose failures but cannot establish a universally safe character count.

For the last Portuguese stress pair, run `qwen_trial_python -m pipeline_v2.qwen_limits "$SNAPSHOT" pt --edge` after both 618-character probes pass waveform checks and before transcription. It tests a single 747-character prompt with both voices. The separate pt-edge directory shares the same report. The longest_unmatched field measures the longest contiguous reference gap or substitution in a sequence alignment of the transcript. It is sensitive to ASR errors.

## Stage 4 catalog reconciliation

Run from the repository root with the local registry available. Set CATALOG to the last directory printed. The ledger is private and launchable stays false.

```sh
services/pronunciation/pipeline_v2/run all --stage 4
uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/reports/catalog.py "$CATALOG"
python3 services/pronunciation/pipeline_v2/reports/triage.py "$CATALOG"
```

Stage 4 refreshes the input snapshots. Repeating it with identical policy, approvals and inputs validates and reuses the existing ledger. Rerun after Portuguese pages arrive. Do not append new translations to an old snapshot. A partial run can support review. A four-language freeze requires complete page coverage and no unresolved holds. Check summary.json for freeze_ready. Even a complete plan needs separate acoustic checks and production rehearsal.

- Preserve the text and original half-open reader offsets. Split at matching sentence terminators only when word ownership, punctuation and reading constraints agree. Retain unresolved neighboring boundaries. Arabic uses the existing number policy on full prompts, grouped number words, and exact paired offsets for additional long passages after number expansion. Paired offsets are keyed by the hash of reader text, a zero byte and the spoken prompt.
- Ordinary Qwen passages use the Stage 3C trial bounds of 224 Japanese, 274 Korean and 618 Portuguese characters. Longer passages go to monitored_whole review. Keep spoken reading conflicts out of the routine ledger. Japanese uses the cached Luna evidence on matching spans, independently verified katakana name readings, and numeric gaps backed by the full reading. The optional Nani classifier may be absent in the offline environment.
- Each language's catalog folder contains plan.jsonl, changes.jsonl and review.jsonl. A hold can apply just to narration while independently valid word requests remain candidates. Check all flags before clearing a row. reports/triage.csv assigns one primary cause per held row and includes neighbor text. reports/books.csv and missing-pages.csv separate unavailable translations from present rows. The coverage plot recomputes Stage 2B eligibility on these same inputs and excludes silent rows from its denominator.

### Stage 4B automated reconciliation

Run from the repository root. Set BASE to the original Stage 4 directory and CATALOG to the Stage 4B directory printed by the first command.

```sh
services/pronunciation/pipeline_v2/run all --stage 4b
uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/reports/catalog.py "$CATALOG"
python3 services/pronunciation/pipeline_v2/reports/triage.py "$CATALOG"
uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/reports/reconciliation.py "$BASE" "$CATALOG"
```

The build replays cached Luna proposals in catalog_decisions.json offline. The initial proposals and prompts are in the local outputs/pronunciation-v2/4b-review folder. Hashes bind decisions to exact location, language, text and source, plus the passage span or both adjacent rows where applicable. Changed inputs need fresh evidence. Only P (independent pause) across every flagged continuation clears a neighbor check. S (split) and K (keep) require matching punctuation and safe offsets. Unknown labels stay held. Japanese kana suggestions must pass lexical or reading checks and a fresh aligned reading build. These checks cannot establish linguistic accuracy or audio quality.

Compare reports/reconciliation.json and reconciliation.png for transitions from Stage 4. Comparison rejects changed or missing baseline rows and any regression, counting additions separately. For a changed edition build a matching Stage 4 baseline. Use triage.csv as a routing list. Retry missing or malformed Japanese responses first, evaluate unresolved words with passage context, and inspect linked boundaries together. Reserve listening for monitored whole takes. Correct source corruption upstream and refresh accepted pages before freezing. This command never dispatches synthesis.

### Stage 4C indexed retries

Stage 4C replays 4B first. It uses retries.json only for unresolved cases. Each Japanese reading has an explicit span within a source-bound row. Check lexical evidence, preserve unaffected readings, and rebuild playback groups before accepting it. A missing answer cannot clear a required span. Retry boundary decisions use individual punctuation positions. A conflicting prior join decision stays held. In Korean and Portuguese an indexed sentence break after !... or ?... must match across reader and speech text. The original local requests, responses and freeze script are under outputs/pronunciation-v2/4c-review. Normal builds run offline.

From the repository root, set BASE to the Stage 4B directory and CATALOG to the Stage 4C result. Run the same three reports listed above after the build, followed by packets.py.

```sh
services/pronunciation/pipeline_v2/run all --stage 4c
# Run the catalog, triage and reconciliation reports with the updated paths.
python3 services/pronunciation/pipeline_v2/reports/packets.py "$CATALOG"
```

The comparison also checks exact word and passage plans for previously planned rows. Reports/review-packets.csv groups related issues for inspection. Use triage.csv for individual evidence. Packet notes are for review only. Never apply a word choice across contexts without checking each source. Rebuild when more Portuguese translations are accepted, and check the new rows separately from the baseline. The ledger remains private and cannot launch synthesis.

### Stage 4D contextual readings and rehearsal preparation

Run from the repository root. Save the printed directory as CATALOG and use the previous 4C directory as BASE. Run the verification reports from 4B and packets.py from 4C. Generate the review files from services/pronunciation using the same offline environment as the build.

```sh
services/pronunciation/pipeline_v2/run all --stage 4d
cd services/pronunciation
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11 python -B -m pipeline_v2.reports.preparation "$CATALOG"
```

The extra pass revisits held Japanese readings. It checks Roman headings against the source and location, recognizes isolated initials and katakana names, and tests selected numeric readings against local phonetics. Rebuilding a draft must preserve word readings outside the approved spans. The optional Nani model is absent in the default offline environment.

- reports/source-patches.json contains proposed edition corrections keyed by location and the original UTF-8 target digest. Confirm the source and target before applying upstream. Rebuild alignments, reader spans, readings and the catalog after the edit. Both passages remain blocked until then.
- reports/linked-boundaries.json records both prior boundary votes and the original excerpts. Only matching join votes within the same paragraph can produce a joint prompt for review. Check overlapping chains together, preserve each reader span and require timing validation before using shared audio.
- reports/monitored.json holds single-item whole-passage rehearsal plans with per-voice identifiers. Check the primary and alternate budgets, actual duration, transcript ending and repetition for each narrator before promotion. reports/over-budget.json isolates prompts exceeding the configured budget. These lists have no dispatch side effects.

Compare the same accepted pages after refreshing Portuguese. An empty over-budget file only establishes that the static checks passed.

### Stage 4E targeted contextual assessment

From the repo root run `services/pronunciation/pipeline_v2/run all --stage 4e`. Set BASE to the 4D directory and CATALOG to the resulting 4E directory. Run the catalog, triage and packet checks as above. Run preparation before comparing. The ordinary 4B comparison rejects all regressions. The 4E report checks every previously planned word and passage and explicitly accounts for newly quarantined source suffixes.

```sh
cd services/pronunciation
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11 python -B -m pipeline_v2.reports.preparation "$CATALOG"
uv run --offline --with matplotlib python pipeline_v2/reports/assessment.py "$BASE" "$CATALOG"
```

The local 4e-review directory retains request inputs, original responses and the freeze script. The normal build replays assessments.json offline. Readings and boundary classifications require the original text, source, location and neighboring excerpts. A Japanese change to the phonetic target also needs an explicit preference for the exact locally computed split reading. A new pause decision must agree with the second review. Never promote a candidate on model output alone. Planning checks do not measure pronunciation accuracy.

Review reports/source-patches.json before updating editions. The blocked field distinguishes source holds from editorial suggestions. Text after an unexpected closing brace following a quote can leak into speech. A lone trailing brace is listed for editorial cleanup. Matched or source-authored braces are excluded. Recheck target hashes before applying any changes and rebuild affected mappings and readings afterwards. No catalog source or recording is changed by the assessment.

### Stage 4F focused repairs

Run `services/pronunciation/pipeline_v2/run all --stage 4f` from the root. The focused.json rules match a specific language, location, target, and source after replaying 4E. They cover text corrections, Japanese reading overrides, explicit boundary decisions and non-spoken markers. Changes are confined to the V2 snapshot. Previous plans, live translations and existing recordings are untouched.

Set BASE to the matching 4E snapshot and CATALOG to the resulting 4F directory. Use a 4E snapshot with identical page coverage. Run the usual catalog, triage, packet and preparation reports and the focused comparison below. The latter exports complete corrected copies of affected pages under the snapshot's editions directory and a change list in reports/repairs.json.

```sh
uv run --offline --with matplotlib python services/pronunciation/pipeline_v2/reports/focused.py "$BASE" "$CATALOG"
```

The report checks the rule digest, unchanged row identities and exact source texts, validates unchanged plans outside the selected cases and limits edits to previously ready prompts to punctuation cleanup. Never overwrite newer editions with the page copies. Before publishing, merge only matching targets, rebuild affected reader alignments and regenerate the plan against the updated edition. Test stand-alone word readings against the matching sentence audio and verify the monitored whole passages with both narrators.

### Stage 4G neighboring sentences

Run from the repository root with BASE set to a frozen Stage 4F folder. Use the printed folder as CATALOG. This keeps the same page inventory during the comparison.

```sh
services/pronunciation/pipeline_v2/run all --stage 4g --base "$BASE"
cd services/pronunciation
uv run --offline --with matplotlib python -m pipeline_v2.reports.boundaries "$CATALOG"
uv run --offline --with matplotlib python pipeline_v2/reports/catalog.py "$CATALOG"
python3 pipeline_v2/reports/triage.py "$CATALOG"
python3 pipeline_v2/reports/packets.py "$CATALOG"
uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11 python -B -m pipeline_v2.reports.preparation "$CATALOG"
```

boundaries.json binds each pair to both original sources, reader targets and locations. Stale or nonadjacent pairs fail the build. Internal sentence cuts happen before joining the relevant ends. The paragraph break after the Portuguese advertisement remains independent. In the Portuguese Pinocchio stammer the two middle fragments share a take while the surrounding previously approved pauses remain intact. The Japanese footnote stays on screen but is excluded from synthesis.

groups.json and the playback_group, playback_member and playback_take tables describe the affected passages. Reader offsets are half-open character spans. The same group ID can occur under several locations. For sentence playback use group_playback.at with the original location and reader offset. For sequential playback collect group IDs in reading order and use group_playback.sequence once per contiguous selection. Use each group's complete ordered take list and apply each pause once. Do not concatenate per-row occurrence records. Arabic clause boundaries can differ from the original row boundary. For ordinary ungrouped passages retain the existing fallback. Word lookup remains separate.

The boundary report verifies each word against both narrator lookups. This does not establish audible continuity or word timing. Rebuild from the refreshed 4F snapshot after accepting new pages. Inspect new holds and listen to the actual speech before publication.

### Stage 4G GPU rehearsal

From services/pronunciation set G to the absolute frozen stage4g digest directory.
Use the staged PC worker from the earlier GPU rehearsal and the cached Whisper small model.
These commands produce private review files and never submit production jobs.

```sh
H="$(dirname "$(dirname "$G")")/rehearsal-4g/$(basename "$G")"
trial_python() {
    PYTHONPATH=. uv run --offline --python 3.11 --with numpy==2.4.6 --with soundfile --with pyopenjtalk-plus==0.4.1.post11 python -B "$@"
}
trial_python -m pipeline_v2.catalog_trial "$G"
uv run --offline --python 3.11 --with numpy==2.4.6 --with openai-whisper python -B pipeline_v2/check_trial.py "$H"
trial_python -m pipeline_v2.catalog_results "$H"
uv run --offline --with matplotlib python pipeline_v2/reports/catalog_trial.py "$H"
open "$H/index.html"
```

Rerunning the same frozen plan skips terminal requests. Independent review passages can continue after a quarantine. The original increasing-length rehearsal still stops escalation on a failure.
Inspect attempts.csv for retries and results.csv for final passage/voice outcomes.
Arabic multi-part playback uses the approved clause pauses. A flag on any part carries through to the full passage.
Review means the waveform passed intake. Verify flagged transcripts against the audio, especially names, and listen for omissions near the end before promotion.

### Portuguese cap comparison

Use H and trial_python from the Stage 4G rehearsal above. Run only against the completed 4G rehearsal with its eight quarantined Portuguese passage requests (all over 800 characters). The PC runs a temporary worker copy for this comparison. The trial reuses the last failed seed and keeps the original receipts untouched.

```sh
trial_python -m pipeline_v2.pt_retry "$H"
uv run --offline --python 3.11 --with numpy==2.4.6 --with openai-whisper python -B pipeline_v2/pt_retry_asr.py "$H"
trial_python -m pipeline_v2.pt_retry_report "$H"
uv run --offline --with matplotlib python pipeline_v2/reports/pt_retry.py "$H/pt-1280"
```

Compare pt-1280/pt-1.html and pt-2.html. The .end files contain a separate transcription of the last ten seconds. Playback uses the raw WAVs. This private test has its own waveform checks because production intake has a 48-second ceiling. No master or release is created.

### V2 long Portuguese passages

**Historical trial setting, superseded by the [2,048-token passage budget](#passage-budget).** Apply the 1,280-token cap only to single Portuguese passages of 801–1,499 characters. This is the monitored range used for the trial, with the upper bound set to the longest successful prompt. Longer prompts need another trial. Keep the default cap for shorter prompts. The V2 worker adapter uses a temporary copy on the PC, verifies the base worker digest and reports the actual token budget. Intake checks the reported cap, batch size, seed, split policy and PCM, rejecting durations at or above 102.25 seconds. Extended requests have a distinct lookup key.

Run `trial_python -m pipeline_v2.reports.remaining "$G"` and `uv run --offline --with matplotlib python pipeline_v2/reports/holds_plot.py "$H/remaining"` to reconcile the original 4G evidence. The approval file binds the eight listened retries to their exact WAV digests. Review means screened, Listened means approved by ear. Next lookup and cap describe future planning only. The reports do not modify the frozen ledger or approve other voices. Rebuild from fresh inputs for the next campaign, including the changed Stage 2A policy pins. A cloud launcher and pinned V2 image are still required.

### Stage 4H targeted decisions

Run from services/pronunciation using the Stage 4G variables above.

```sh
D=$(trial_python -m pipeline_v2.stage4h "$G")
trial_python -m pipeline_v2.reports.targeted "$D"
trial_python -m pipeline_v2.new_york "$H"
```

The input-bound rules in targeted.json resolve the Japanese readings, internal boundaries and Arabic clause starts. Both the reader text and offsets remain anchored in the original edition. Blank footnote references are silent in narration. Japanese missing years use an unspecified year in the 1800s. The private ledger keeps the rehearsed monitored rows separate. reports/resolved.csv lists each repaired row with its synthesis prompts. The verifier compares every word and passage against both narrator mappings. This does not verify synthesized quality. The standalone New York check uses the original Stage 4G audio, including both the isolated first clause and the assembled passage.

## Stage 4I — independent reader sentences

Use this path for new sentence-first work. The older 4G/4H artifacts supply reviewed pronunciations, never authority to join neighboring reader IDs. From services/pronunciation, set D to the frozen Stage 4H digest directory. Its 4G and 4F ancestors must remain available for restoring the original local prompts.

```sh
I=$(pipeline_v2/run sentences build "$D")
trial_python -m pipeline_v2.reports.independent "$I"
uv run --offline --with matplotlib python pipeline_v2/reports/independent_plot.py "$I/reports"
```

Without panes this builds a provisional SQLite queue from translated reader slots. The report checks those slots against the source translation plans, records source coverage and lists out-of-rehearsal lengths in reports/probes.csv. It does not establish final token coordinates. Rebuild from refreshed upstream translations and readings when the catalog changes.

For a bound queue, export one final reader pane per JSONL record with edition, build, book, lang, page, words, spaces, sentIds and parIds. Use the final projected arrays. Only supplied pages are selected. The reader block below is an illustrative input shape.

```json
{"edition":"ed","build":"b","book":"example","lang":"pt","page":2,"words":["Olá","!"],"spaces":["",""],"sentIds":[0,0],"parIds":[0,0]}
```

```sh
BOUND=$(pipeline_v2/run sentences build "$D" --panes "$PANE_FILE")
trial_python -m pipeline_v2.reports.independent "$BOUND"
pipeline_v2/run sentences render "$BOUND" --lang pt --location siddhartha:101:7:14
```

Render uses the private PC worker for one location and its configured voices. Add --probe only for an intentional unbound rehearsal or out-of-range length test. No fleet, database promotion or alignment runs here. Dispatch is resumable, uses fixed references, and disables automatic split retries. Completed requests stay in review. Run one renderer per queue at a time.

The sentence binding contains the migration 021 unit hash, pane hash, text hash, edition, build and half-open page token range. Location is book:page:paragraph:sentence. Mismatched or missing readings for supplied reader slots abort the build. The occurrence table retains sentence-local character ranges for synthesis and standalone words, never page token indexes. Ordered member rows identify the exact generation requests and pauses per voice. Repeated prompts share a request but keep distinct reader occurrences. Paragraph order comes from the reader, never from database request order. Silent rows remain explicit. No paragraph synthesis or MFA dependency is introduced.

The previous Japanese and Korean trial maxima (288 and 321 characters) are screening thresholds, not guaranteed model limits. Keep longer prompts whole for testing. Block unsafe hard budgets. Portuguese prompts over 1,499 characters need another trial. SILMA may use internal clauses under the same sentence. Never promote provisional, unverified or partial results.

### Reader binding for unpublished translations

Japanese, Korean, Arabic and Portuguese have no published reader edition yet. panes.py builds their panes with the publisher's new_pane function from the accepted translations. From services/pronunciation, with the babeling environment active and QUEUE pointing at a provisional Stage 4I queue,

```sh
PANES=$(PYTHONPATH=$PWD/../../work/portuguese-reader/deps python -B -m pipeline_v2.panes "$QUEUE" | tail -1)
pipeline_v2/run sentences build "$D" --panes "$PANES"
```

- Sentences and words carry migration 021 unit hashes and page token ranges. The word table records a reason wherever a word could not bind.
- A sentence whose prepared text differs from the reader, beyond trailing space, stays queued but unbound, so the normal renderer refuses it. reader-panes/report.json lists each one with both texts. The differences include stray braces and leftover model output in the translation files. Fix those before publishing.
- A page whose tokenizer drops text binds nothing. One Portuguese verse page does this.
- Edition and build are prepublication labels. Publishing must produce the same words and sentence IDs and re-key unit hashes. Request keys do not depend on them, so finished audio stays reusable.
- The publisher's new_pane covers Japanese, Korean and Arabic. No Portuguese publishing path was found, so verify Portuguese positions against it once it exists.
- Paragraph units are not yet emitted.

### Passage budget

Every Japanese, Korean and Portuguese passage uses max_new_tokens=2048, about 164 seconds. Words, warmups and SILMA are unchanged. The setting is PASSAGE_CAP in limits.py.

- The cap only provides headroom. Intake separately rejects a take longer than twice the V1 length allowance as implausibly long, so a short sentence that runs on goes to retry. No earlier rehearsal take reached this limit.
- Passage lookup keys start with whole-v2-qwen-2048. Takes made under the previous caps never match. Change PASSAGE_CAP to version a new budget.
- pt_worker.py patches a temporary copy of the pinned worker. The published cloud image and fleet.py still use the V1 caps and the 48 or 58 second intake ceiling. Build and qualify a V2 image and intake before any fleet launch.
- A 12-take PC test (one short and one longest sentence per Qwen language, both voices) finished under the cap at 2.8–113.9 seconds. Results are in reports/budget-2048 under queue 70f37cb7. Korean and Portuguese transcripts covered the long sentences.
- Both 674-character Japanese takes ended properly but skipped a phrase mid-sentence, confirmed in overlapping Whisper windows. Intake accepted them, since it checks signal and duration only. Do not promote Japanese passages over 288 characters without a transcript coverage check.

## SaladCloud, word check and database import

V2 runs on the existing scheduler through `cloud.py`. V1 queues, workers and
`controller.py` are unchanged. Run these from `services/pronunciation` with the
`pipeline_v2/run` dependencies (`python -m pipeline_v2.cloud ...`).

1. `export QUEUE LANG --sample 150` makes a rehearsal folder, and without
   `--sample` the full one, under `outputs/pronunciation-v2/cloud/`. Held, long
   and unbound sentences are left out.
2. `cloud_image.sh` builds the Qwen image from the pinned V1 image with the
   2,048-token worker. Push it, then write `pipeline_v2/qwen-image.json` with
   `image` (registry digest) and `worker_sha256` (printed by the script). Arabic
   limits are unchanged, so SILMA keeps its pinned image. The image digest in
   each request key stays the base narrator profile. The image that rendered a
   take is stored with its receipt.
3. `run FOLDER --url https://...` is a preflight. Add `--check-cloud` to test the
   price, credential and tunnel, or `--launch --budget N` to spend. Words finish
   first with fixed `--slots`; rerun with `--adaptive --life 43200` for passages.
`cloud_rehearsal.sh FOLDER 0.50` opens a temporary tunnel, launches, then runs
   the check. It reads the Salad key from `SALADCLOUD_API_KEY` or the
   `babeling-salad-api` Keychain item.
4. `check FOLDER` transcribes each accepted sentence take and returns those with
   a missing stretch to the queue. It needs `openai-whisper`. Run `run` again
   for anything it requeues. Sentences without a passing check are not imported.
5. `python -m pipeline_v2.import_takes QUEUE PANES FOLDER... --database NAME`
   files units, requests, takes and playback plans under migration 021.

The word check thresholds were set on the 12-take trial (skips scored 32 and 54
normalized characters, complete takes 0 to 3). Arabic has no real-audio test.
Words are not transcribed. Rehearse all four languages and listen before a full
run.

A new GPU qualifies on seconds of audio per GPU second: at least 2.0 for Qwen and
8 for SILMA. Each speed test converts its letter count into expected audio, so
Arabic vowel marks are not counted. The per-letter durations are in
`cloud_queue.py` and come from the cloud rehearsals.
Japanese and Portuguese allow one flagged word per speed-test batch and record
it; sentences must still be clean.
Japanese also lowers the speed-test word floor from 2 to 1.2 words per second.
For a quick rehearsal only, `V2_QUICK_FLOOR=1` lowers the audio floor to that
value and allows one flagged test word in any language.

Arabic uses its own SILMA image. It is the V1 image with one change: a word
counts as short by its letters, not its characters, so vocalized short words get
the extra generation time. Build it with `pipeline_v2/arabic_image.sh`. After
publishing it, save `{"image": <registry digest>, "policy_sha256": <printed>}` as
`pipeline_v2/arabic-image.json`, rebuild the queue and export Arabic again. The
new image digest gives every Arabic request a new ID. Arabic runs refuse to
start without this pin.

## Reviewed letter and numeral readings

`pipeline_v2/readings.csv` gives the voice a spoken form for letters and
numerals at specific locations, such as "II" read as "dois". Reader text and
positions do not change. The queue build refuses a row whose `queued` text no
longer matches, and any row it did not use. Rebuild and export after editing.

### Full-run profile

`pipeline_v2/cloud_full.sh FOLDER BUDGET_DOLLARS` runs one language folder at low priority with a 12-hour worker lifetime and up to 96 launches: 24 workers (28 candidates) for Japanese, Korean and Portuguese, 8 (10) for Arabic. Each language has its own port, so Arabic can run beside one Qwen language inside the 50-replica quota. The budget is required. Run the skipped-words check separately with `cloud check FOLDER`.

The Qwen image uploads sentence clips in groups of up to eight, flushing at about 4 MB. Multi-worker receiver throughput has not been measured.

### Running from the PC

`pipeline_v2/pc_run.sh` starts, watches, stops and checks a full run inside WSL, in a tmux session per language. The PC keeps its copy under `~/babeling`, with the Salad key and registry sign-in in `~/.config/babeling/env` (mode 600). `uv`, `cloudflared` and `ffmpeg` are in `~/.local/bin`.

WSL shuts down seconds after its last Windows-side process exits, even with tmux running. `start` runs the `BabelingKeepLinux` scheduled task to hold it open. End it with `schtasks /end /tn BabelingKeepLinux` when no run remains. The task has Windows' default 72-hour limit.

Run each language from one machine only. Copy `masters/` and `queue.db` back to the Mac before importing into the database.

