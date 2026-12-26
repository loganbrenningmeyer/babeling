# Catalog audio delivery

## Shared V1 and V2 contract

[Migration 021](../services/api/migrations/021_audio_playback_contract.sql) defines the shared staging interface. This section takes precedence over the historical pilot and selection procedures below for new work. It is additive. Installing it does not migrate decisions, enqueue synthesis, authorize playback in a published release, or change the active MFA worker.

### Reader and generation inputs

* Import a complete reader pane before verifying plans. Use the reader's actual edition, build, book, language, page, pane digest, paragraph and sentence ID. Preserve identifier values and use page-relative half-open token intervals throughout. Include every sentence once, with precisely its reader tokens. Keep clickable word ranges inside their sentence. A paragraph has no sentence ID. Preserve punctuation and spaces from the original token arrays. Report segmentation defects upstream. Never merge reader sentences or change their limits in V2.
* Store SHA-256 digests as 32 raw bytes and export lowercase hex. For new reader keys use UTF-8 JSON arrays with no extra whitespace, literal Unicode and no normalization, as in Python json.dumps(values,ensure_ascii=False,separators=(',',':')). Hash [words,spaces,sentIds,paragraphIds] for the pane, using the full page arrays in reader order. Hash [words[lo:hi],spaces[lo:hi]] for text. Hash ["reader-unit-v1",edition,build,book,lang,page,paneHex,par,sentenceIdOrNull,kind,lo,hi,textHex] for unit_sha. Occurrences never depend on narrator, pronunciation spelling or timestamps. Preserve the original legacy pane digest in provenance if its algorithm differs.
* Store a reusable generation identity in audio_request. Use the existing lookup_sha from each original take for imports. For V2 use pipeline_v2.reuse.lookup with the frozen voice profile, request kind, exact spoken text, contextual target and alternate. Preserve these inputs and the model image, reference and budget policy in profile. A whole V2 sentence can use the existing passage request kind. Reader kind and synthesis kind are separate. Never infer an exact legacy retry prompt from requested_text alone.
* A batch is a frozen plan revision. Hash the canonical ordered input manifest, including pane digests, narrator profiles, ordered mappings, selected receipts, cuts and gap policy. Store its locator and legacy selection identifiers in provenance. Create new batches for changed mappings. Never repoint rendered plans. Plan IDs are local surrogate keys. Exchange batch_sha, unit_sha and voice between services.

### Mapping and eligibility

| Mode | What the plan references |
| --- | --- |
| direct | One full independent sentence, word or verified continuous paragraph |
| extract | One reader sentence isolated from a shared legacy passage |
| pieces | Ordered full takes generated within one reader sentence for a documented model limit |
| sequence | All sentence plans in the same paragraph, batch and voice, ordered by reader token start |
| silent | Nothing. A punctuation-only sentence with no parts. Paragraphs skip it in playback (migration 022) |

A pending plan may have unfulfilled parts. Each part uses zero-based ordinal, a request key and eventually an exact audio_source receipt. Register original FLACs through audio_take and audio_source. Existing audio_choice approval remains separate. Require a valid audio_take_status for that exact request and master. Check the bytes, source association, voice, silence, truncation and confirmed omissions. A bad association can fail one plan without invalidating an otherwise good take.

Record [start_sample,end_sample) in original decoded master frames at audio_source.sample_rate. A full take uses [0,frames), whole and unnecessary. A legacy extraction requires a verified range, method, version, alignment source, [word_lo,word_hi) in the master transcript and token_map entries [pageTokenLo,pageTokenHi,masterWordLo,masterWordHi]. Bind the transcript, normalization and alignment digests in part diagnostics. Resolve repeated text by ordered positions. Never reinterpret processed coordinates as raw frames. Reuse compatible alignments, retry missing MFA, then use Whisper Base. Prefer a suitable pause, otherwise use the aligned inter-word midpoint. Preserve verified adjacent cuts. If isolation fails, block only the affected extraction and request an independent replacement.

The importer owns semantic checks before setting association to verified. Check complete pane coverage, actual text and prompt correspondence, ordered token ownership, neighboring cut safety, and internal piece coverage. SQL cannot inspect the reader arrays, FLACs or JSON coordinate semantics. A verified sequence requires every reader sentence, including any explicit treatment of silent content. Never omit an unavailable sentence. Apply pause_ms between pieces and gap_after_ms between sentences only. Ignore the final sentence gap.

### Delivery and highlighting

Read audio_playback_readiness for source eligibility. Use audio_sequence_members ordered by lo for paragraph composition. audio_plan_readiness is an internal part check only. The views check counts, ordering, receipt identity, narrator, language, validity and frame bounds. No legacy quality audit or timestamp is a playback prerequisite.

Pre-render eligible audio. Insert audio_derivative only after verifying the stored object. Hash the processing configuration, input versions, codec and timeline policy into recipe_sha. Hash encoded bytes into asset_sha. Reuse content-addressed object keys. For a sequence either deliver an ordered manifest of ready sentence assets with gaps or render a paragraph asset. Require every member asset for manifest delivery.

Store timeline as ordered [outputLo,outputHi,partOrdinal,rawLo,rawHi] intervals in decoded output frames and raw master frames. For rendered sequences use flattened sentence parts in playback order. Represent inserted silence with null in the final three positions. Split entries at trims, edits and resampling changes. Verify the transform against decoded output including encoder delay. Bind highlights to the exact plan, recipe and asset. Store [tokenLo,tokenHi,outputLo,outputHi] intervals in timings. Preserve failed attempt diagnostics separately from readiness. Missing highlights mean pending. After MFA retry and Whisper Base fallback, unavailable means sentence highlight or plain audio. Discard unsafe timings without withdrawing valid audio.

audio_playback_assets lists eligible rendered candidates. Publish only a chosen verified recipe and asset through versioned manifests, audio_release and audio_pin. Never expose the newest staging row automatically. Keep a previous pin for rollback.

### Migration order and checks

Apply 016–021 in order to a new staging database. Backfill a shadow batch from reader panes and existing receipts. Verify repeated text, exact coverage per voice, adjacent cut safety and processing transforms against a representative book before expanding. Run V1 import and V2 ingestion against the same reader keys. Compare coverage before changing the reader. Keep the original selection and audit history for diagnostics.

### Existing catalog shadow import

The private staging database is `babeling_audio` through `services/pronunciation/registry/local-db`. The V1 candidate lives under `outputs/audio-registry/consolidated/migration21/`. Use **revision2/index.json** to select batches. For each book, use its base batch except at the listed [page, lang, par] locations, where the revision replaces the entire paragraph for all voices and kinds. Never add the counts from both batches. Resolve playback through `audio_playback_readiness` with that batch, unit and narrator. The index is private and has no publication authority.

The importer uses the pinned reader edition or, when the release ID is absent for Die Verwandlung and Pinocchio, the pinned reader manifest SHA as edition. Reuse this convention for V2. Units cover unskipped panes including hidden paragraphs. Only visible paragraphs have plans. See `revision2/crossing-words.csv` for legacy clickable spans crossing sentence boundaries. Those spans are omitted without changing reader sentences.

Each manifest binds the selection head, receipt/profile checks, ordered unit and plan files and a provisional 160 ms sentence gap. Source marks are indexed by campaign and source job in `revision2/alignments.db` with master, lookup, voice, transcript and alignment digests. Check `preserved.json` by digest for earlier verified Whisper cuts when a more recent result exists. These are raw alignment inputs. Only a rendered derivative can have output highlights. Read `report.json` for reason and title counts and `eligibility.json` for the database cross-check.

For an empty staging import, run the Python 3.11 scripts in `services/pronunciation/registry` in the local audio environment with the pinned B3 inputs and model caches. Start with `migration_freeze.py`, `migration_media.py`, `migration_sources.py` and `migration_units.py`. Use `migration_retry.py` and `migration_whisper.py` for completed alignment failures in separate caches. Run `migration_plans.py alice-in-wonderland`, then `migration_load.py alice-in-wonderland` and `migration_catalog.py`. The last step checks the pilot before expanding. Resume using the existing frozen manifests.

For later results, run the retry and fallback steps, then `migration_refresh.py NAME` with a fresh alphanumeric directory name. Review the new index before using `migration_refresh.py NAME --load`. Run `migration_verify.py NAME`, `migration_verify.py NAME --postgres` and `migration_readiness.py NAME` to reconcile the inventory and the installed SQL views. Each refresh compares with the frozen base. Preserve any subsequently approved cuts before adopting another index. No step selects a production pin or queues synthesis.


Run [the SQL regression test](../services/pronunciation/registry/test_playback_contract.sql) in a disposable PostgreSQL database after the migrations using psql with ON_ERROR_STOP enabled. The test rolls back its fixtures. It exercises reuse, direct audio without highlighting, failed shared cuts, frame overflow, incomplete sequences, multipart plans, words, wrong voice, invalidated takes and stale timing references.

## Audio First integration checkpoint

Read the [cross-campaign handoff](../services/pronunciation/registry/HANDOFF.txt) before indexing. The original queue and the one-take campaign share an edition signature and reuse numeric job IDs. Only the original queue belongs in the pilot index. Use the [read-only reconciliation](../services/pronunciation/registry/handoff.py) for the two campaigns together. Its outputs have no publication authority.

## Phase B.1 local PostgreSQL registry

The private PostgreSQL 17 database `babeling_audio` is the consolidated inventory for the two completed campaigns as of 22 December 2026. It runs on a user-only Unix socket in `outputs/audio-registry/consolidated`, without a TCP listener. From the repository root use the following commands.

```sh
services/pronunciation/registry/local-db status
# After a restart, if stopped
services/pronunciation/registry/local-db start
services/pronunciation/registry/local-db -f services/pronunciation/registry/registry_counts.sql
```

Use `local-db` alone for psql, or `local-db stop` to stop the private server. Keep this directory private and out of Git. It includes raw SQLite backups with operational information. The custom-format `babeling_audio.dump` and SHA256SUMS cover registry metadata only. Back up the FLAC stores separately.

The [consolidator](../services/pronunciation/registry/consolidate.py) applies migrations 016 and 017 and imports in one transaction. [Source provenance](../services/api/migrations/017_audio_sources.sql) keys receipts by edition, campaign, job and digest. Join audio_source to audio_take using (lookup_sha,master_sha). Original lookups use the pilot frozen-v1 key. Sentence lookups include the effective reference and image. Requested text is not proof of the exact synthesis prompt on retries. Original spans are uncorrected source coordinates. Sentence provenance contains proposed occurrence ranges, candidate ID, reference, selection, seed and attempt. Resolve each master under the campaign's configured store as <first two hex>/<next two hex>/<full digest>.flac. The pilot ledger remains a separate media cache.

For this snapshot run the following from services/pronunciation/registry. The verifier reuses its private SQLite backups and digest log. To check every file again use a fresh verification log. Future campaigns need a fresh snapshot, matching handoff and explicit scope. Never point these commands at production.

```sh
umask 077
uv run --offline --python 3.11 --with soundfile python verify_masters.py
uv run --offline --python 3.11 --with soundfile python consolidate.py
```

Import excludes quarantined, excluded, preview and rehearsal jobs. No audio_choice, audio_release or audio_pin was created. The local correction layer below supplies occurrence policies for playback selection.

## Phase B.2 local pronunciation corrections

The [versioned preparation layer](../services/api/migrations/018_audio_corrections.sql) is active in local PostgreSQL. Original text, source receipts and FLACs remain unchanged. This is independent of reader releases. Inspect from the repository root with

```sh
services/pronunciation/registry/local-db -f services/pronunciation/registry/correction_counts.sql
```

* Join on edition, build, pane digest, location and narrator. All token intervals are page-relative and half-open. The source SHA identifies the original paragraph. Never reuse an offset after a digest change. The revision records the input hashes and application time. The reviewed CSV is Logan's decision source. It does not contain per-row decision times.
* Use audio_occurrence_policy for exact word or passage hits. Group targets are candidate enclosing ranges. Resolve the whole range once and verify audio before offering it. Context-only words suppress standalone playback. An interrupted passage still requires narration. Consult audio_remedy for the 14 explicit original exclusions. A blank recovery reading retains the requested word. For expansions, check the suggested reading in context, especially interrupted “St.—”. audio_number_candidate matches the reviewed spelling to a same-voice word take without granting approval.
* audio_sentence_overlay carries corrected requests. Use audio_current_rule for word_owner, edit, word_gap, approved_cut and acoustic evidence. Respect receipt holds, atomic ranges and paragraph holds. The 16 audio_source_repair requests have verified original fragments, with neighboring checks still required. Keep their original paragraphs blocked outside those requests.
* audio_alignment_status distinguishes newly arrived masters needing timing from earlier analysis. A listen status is an individual screening result. Require block_ready_for_listening in the acoustic evidence before clearing neighbors. Preserve Logan's exact eight approved cut ranges on the base timeline. Recheck German job 546721 after trailing breath processing.
* Rebuild the pinned edition with `cd services/pronunciation/registry && uv run --offline --python 3.11 --with sqlalchemy python corrections.py`. It checks handoff hashes and projected reader coordinates, then atomically switches audio_revision_head. Repeating the same version reuses its rules. Changes to the worklist or edition require a fresh handoff and revalidation of frozen coverage checks. The private post-import dump is outputs/audio-registry/consolidated/babeling_audio_b2.dump with SHA256SUMS.b2.

## Phase B.3 private playback candidates

Run from the repository root with the local registry running. The [selector](../services/pronunciation/registry/select_audio.py) uses one read-only PostgreSQL snapshot. It verifies the frozen source and the active paragraph hashes and checks that every replacement occurrence was consumed before replacing the private output.

```sh
cd services/pronunciation/registry
uv run --offline --python 3.11 --with sqlalchemy python select_audio.py
uv run --offline --python 3.11 --with sqlalchemy python -m unittest test_select_audio
```

Read `outputs/audio-registry/consolidated/candidates.jsonl.gz` as a header with edition and revision, one record per paragraph and narrator, then a counts footer. Group by book, page, language, pane digest, build and voice. Recheck the revision before downstream use. Each token interval is half-open and page-relative. A take is [campaign, job, master SHA-256]. A parent identifies material for further analysis only.

* Words use corrected ownership. Enclosing expressions replace fragment clicks across narrators. Reading and audio choices stay voice-specific. Ambiguous, suppressed, excluded and missing requests cannot fall back to fragments.
* Sentences prefer an occurrence-bound continuous replacement, then exact same-voice passage audio. Shared recordings require evidence matching the specific text, span, voice and master. Only approved cuts can advance to processing. Keep proposed source repairs and held paragraphs out of sentence and paragraph playback.
* Paragraphs prefer an intact matching original when compatible with the corrections. Otherwise a sequence references complete sentences by zero-based index in that record. No partial sequence or concatenated sentence fragments.
* Only `process` and `process_cut` can advance to rendering. A take on a held record preserves provenance only. `listen` still requires review. Cut ranges and word starts belong to the indicated processed timeline. Never apply them to source FLACs. Revalidate boundaries, breath trimming, timing and coverage after rendering. No record authorizes playback or publication.

### Store, report and audition selections

With the private database running, use the following commands in services/pronunciation/registry. The review server requires Python 3.11+ and ffmpeg on PATH. Start the database with `./local-db start` if stopped.

```sh
python3 selection_store.py
python3 selection_review.py
```

Open [Listening Room](http://127.0.0.1:8793/). Restart the server after imports. The store command applies migration 019 locally, validates receipt references and page coverage, and activates a complete candidate batch in one transaction. An unchanged file reuses its batch. The current view follows the active correction revision. Query audio_current_selection by book, lang, voice and page for the original mapping JSON. This is private staging, separate from published choices.

The downloadable outputs/audio-registry/consolidated/selection-coverage.csv sums requests by book, language, narrator, mode and state. Query audio_selection_coverage for page-level details. Counts measure occurrences including repeated words. They do not measure distinct masters or quality. Keep silent, suppressed and excluded requests separate from synthesis gaps. Recheck missing and needs_whole_take after processing before commissioning new audio.

The player decodes intact masters to temporary in-memory WAV. A paragraph sequence requires all its parts. Click dotted spans to inspect holds. Test Spanish Pinocchio page 94 in all modes and English Alice page 3 for a continuous replacement. Confirm the player advances after switching clips and the held Pinocchio sentence never plays its neighbor.

## Phase B.4 local processing

Run from services/pronunciation/registry with local PostgreSQL running and both master stores mounted. Start one worker. The Mac runs the offline uv environment and ffmpeg. The MFA-only worker uses SSH to the PC for new alignments. Private run directory: outputs/audio-registry/consolidated/mfa-only. The previous processed directory and v1 database decisions are historical only.

```sh
nice -n 10 ./process-selected --all >> ../../../outputs/audio-registry/consolidated/mfa-only/run.log 2>&1
```

The same command resumes after interruption. Use ./watch-quality for progress and python3 selection_review.py for the [Listening Room](http://127.0.0.1:8793/). A lock excludes concurrent writers. Checkpoints switch atomically per page. Restart the worker and review server when switching batches.

### Local Listen preview

Set `NEXT_PUBLIC_MFA_READER=1` in `apps/web/.env.development.local`. With staging PostgreSQL, both master stores and the Mac MFA environment available, run `services/pronunciation/registry/preview-reader` from the repository root alongside `npm run dev:prod-auth`. Only the local HTTPS development server exposes the preview. Guest and signed-in catalog readers can both use Listen here. Remove the flag and reload the dev server to restore regular Listen. Stop the preview process with Ctrl+C and restart after changing the selection batch.

Open [Alice page 3](https://local.babeling.app/read/alice-in-wonderland?reading=en&reference=de&page=3), enable Listen and click “Alice was beginning”. Switch clips and confirm that highlighting follows the new audio. Try paragraph playback on [Alice page 45](https://local.babeling.app/read/alice-in-wonderland?reading=en&reference=de&page=45) and check that highlights continue across the sentence joins. For blocked paragraphs, check that original same-voice recordings cover the entire token range in order. The local preview can join these even when an individual sentence spans recordings. If the source chain fails validation, it tries complete sentence coverage instead. Test French Alice page 6 from “Soudain” through “y entra !”.

The [preview worker](../services/pronunciation/registry/reader_preview.py) binds to 127.0.0.1 on port 8796. Listen settings offers a voice picker saved per language in this browser. Automatic uses the default voice. Listen never switches to regular speech for a selection the preview cannot play. It reports it as unavailable. Selecting a narrator pins that voice for words, sentences and paragraphs, so a held clip may be unavailable. The worker defaults to one narrator per supported language, verifies the selected span against the frozen text and processes standalone words directly. For sentences and paragraphs it reuses matching MFA results from the read-only B.4 database or aligns the page locally on a cache miss. The first click can wait for MFA. Concurrent requests queue behind it. The private cache lives under `work/mfa-reader`. For held sentences with an identifiable recording, the preview keeps the voice and splits at the midpoint between adjacent MFA word intervals before preprocessing. Whole sentences without usable marks can play with sentence-level highlighting. Missing sources and shared takes without identifiable boundaries remain unavailable. Test the opening sentences of French Alice page 5. Preview cuts can still need listening review. These overrides never update offline decisions. When a follow-up run has finished, run `python3 saved_clips.py words` in `services/pronunciation/registry` to index its recovered clips. Word, sentence and paragraph selections then play the saved verified or recovered clip, and other selections render as above. Definition cards are unchanged. Delete `outputs/audio-registry/consolidated/preview-saved/` to turn this off. Reader definition cards use the selected narrator for headwords and concatenate standalone recordings for expressions. Generated examples keep regular playback.

### B.4.1 MFA-only worker

The original process-selected campaign uses MFA 3.4.5 alone. New process-keyed campaigns use the offline strategy below. B.3 recordings, reader tokens, quarantine decisions and text repairs remain the inputs. Recompute sentence boundaries, including previously approved cuts, and keep historical approvals for comparison only. A standalone word has a single zero start and requires no aligner. The renderer normalizes and trims clips, remaps cues, and checks decoded signal and duration. Disputed cuts stay held. Original previews only highlight with MFA timings where available.

The Mac runs the coordinator and local MFA from ~/.babeling-mfa345 with a writable ~/work directory. Both hosts use identical model files. The coordinator splits each window of up to 160 pages into disjoint batches capped at 2,400 masters per locale, alternating hosts and dividing a single batch when possible. It writes the shared alignment cache locally while rendering previously aligned pages. Check for both hosts in the MFA returned lines of mfa-only/run.log. The earlier mfa-only-v1 audit remains separate.

The PC runs WSL with ~/work/alice-align-1222/mfaenv and the acoustic models, regional dictionaries and optional G2P under ~/Documents/MFA. The [provider](../services/pronunciation/registry/mfa_provider.py) routes by narrator locale and stores returned intervals in mfa345.db. Connection and batch failures trigger a retry with increasing delay. Check run.log if a batch stalls. Only per-record failures from completed batches enter alignment-failures.jsonl. Preserve the cache for diagnosis, including raw failed intervals and model provenance. Unsupported locales remain unavailable.

Run ./export-mfa-review to refresh review.csv from PostgreSQL. It contains book, page, voice, token spans, stage-specific reason and available source identity for each uncertain or failed occurrence. Distinguish recording alignment failures from downstream cut checks, text reconciliation holds and missing source recordings. Confirm the Italian dialogue and inspect the shared mani/Attratto hold on Die Verwandlung page 60.

### B.4 selection quality audit

Run `python3 -u quality.py --follow` from services/pronunciation/registry alongside the renderer. Run `./watch-quality` to poll PostgreSQL. Stop watching with Ctrl+C. The auditor also supports one snapshot without --follow, and --recheck to reread unchanged media. It polls completed manifests, replaces each page transactionally and writes outputs/audio-registry/consolidated/mfa-only/quality.json. Follow mode exits when no occurrences remain pending. Restart after a batch change. Use migration 020 only in private staging.

Policy mfa-only-dual-v2 stores half-open token intervals, category and reason per request in audio_quality.decisions. Use audio_quality_summary for breakdowns. Verified means a B.4 render passed receipt identity, file digest, timeline and token checks, including matching adjacent cuts where comparable. It relies on B.4 for decoded-signal and acoustic screening. Uncertain includes holds and unresolved boundaries. Failed identifies missing required selections or demonstrable integrity faults. Silent and intentionally suppressed occurrences are excluded. Pending counts await a page manifest. Repeated requests count separately. Technical verification confers no publication approval.

The historical first snapshot is processed/quality-first.json. quality_sample.py uses the renderer environment to transcribe a deterministic sample of automatic cuts from currently audited pages. A transcription mismatch is a lead for review. A separate ASR spot check does not supply alignment timestamps. Compare to human labels across narrators and causes before setting acceptance thresholds.

### MFA extraction by recording ID

For new B.4 runs use [process-keyed](../services/pronunciation/registry/process-keyed) with the same selection arguments as process-selected. To resume the existing JSON run keep using process-selected. Neither launcher migrates the other's results. Run one full campaign at a time.

```sh
services/pronunciation/registry/process-keyed --book alice-in-wonderland --page 33 --voice itITf-v5
```

Both hosts run the same version of [the worker](../services/pronunciation/registry/mfa_keyed_remote.py) for every locale in MODELS. MFA 3.4.5 still writes its standard export, but the worker reads the transient corpus SQLite database by utterance and file before cleanup. Require a matching transcript, narrator and recording digest, positive-duration non-silence phones, valid intervals and full word reconciliation. A missing or rejected tier produces an empty result for that recording. Existing cut, token and neighbor checks still apply.

Use the printed mfa-keyed directory under outputs/audio-registry/consolidated for its own manifests, media, failures and SQLite caches. The directory suffix and alignment keys version the extractor independently of the legacy render recipe. Never copy these manifests into mfa-only. The existing audit watcher and reader continue using mfa-only. Verify staging with quality.classify using the keyed media root in a separate interpreter. Do not publish or update staging PostgreSQL from these checks.

### Offline fallback for new keyed runs

Install the multilingual Whisper Base checkpoint at `~/.cache/whisper/base.pt` before starting. Its digest and the fallback code version the staging directory. The worker loads model weights on CPU only when needed and caches validated marks by recording, voice, transcript and model. No inference runs in the reader.

New process-keyed runs use [playback-first-v1](../services/pronunciation/registry/minimal_holds.py). Retry empty MFA outputs once in a reduced batch. If MFA cannot supply usable timing, try Whisper Base against the same master and transcript. Whole recordings can play with a single cue even if both fail. A shared source still requires a locatable span and usable timing. First use the measured pause. If confidence checks fail, retain the warning, allow a single cue and use the midpoint between estimated word end and next onset when necessary. These estimated cuts can clip speech. Fallback cuts get the same edge silence and breath trimming as other cuts. They keep word highlighting unless the spoken words do not match the reader words or their times are unusable. If Whisper places the word at an estimated MFA edge more than 0.4 s away, all cuts from that recording use Whisper timing, and a cut that then fails its checks stays held. Adjacent cuts must agree and nonadjacent cuts must not overlap. No automatic speech regeneration.

Inspect `aligner`, `coarse`, `warning` and `checked_edges` in the private manifest. Verify by running quality.classify with the matching media root. Verification denotes eligibility under this recipe, not a listening verdict. Missing or corrupt sources, wrong references and unresolved selections cannot be served. Upstream B.3 exclusions, standalone words, private preview and the existing process-selected campaign remain unchanged. Older mfa-whisper-v1 manifests retain their original pause evidence requirements.

### Independent sentence and paragraph checks

Check each sentence independently. A sequence still needs all component sentences. Preserve source identity even when highlights fail.

Use `services/pronunciation/registry/reassess-italian` after the initial Italian recovery. It selects the original audited paragraph manifests by digest, reuses their master alignments, and writes separately under `italian_keys/independent_v1/`. The final `recovered.jsonl` includes retained and newly verified requests. Compare `comparison.json` with `report.json` to separate actual recoveries from changed failure labels. Recheck cached audio against the old clip digests and sample bounds. Use a new version directory when changing the policy. Listen to joins before any promotion.

### Italian alignment recovery

MFA 3.4.5 exports phone and word tiers by iterating two ordered result sets separately. A recording with only silence-class phones (including spn) can have word intervals but no exported phone tier. Subsequent word tiers can end up under another file's name. Keep the transcript check strict.

On the Mac with the B.4 environment, run `services/pronunciation/registry/recover-italian` once at a time. It uses the local master stores and staging PostgreSQL read-only. It reruns Italian failures in fresh corpora, joins word intervals through utterance and file IDs, checks missing exports separately for non-silence phones, then renders and audits proposed replacements. Rerun after new Italian pages finish. Only the private `outputs/audio-registry/consolidated/hold-replay/italian_keys/` workspace receives results. Use a fresh workspace when changing models or processing rules.

Only `recovered.jsonl` after successful verification contains the final proposals. Check its digest against `report.json`. Each line pins the selection batch, page, paragraph, manifest SHA and result index. Apply only to the identical baseline hold after review. Resolve new media under the recovery workspace. Intermediate patches and the alignment cache include rejected cases. No live audit changes, automatic imports or release approvals occur. Listen across joins and check narrator and highlighting before promotion.

### MFA 3.4.5 shadow replay

Private experiment in outputs/audio-registry/consolidated/processed/mfa345. No production choices were changed. mfa_snapshot.py freezes the initial quality audit by timestamp and checks all reason totals. The input directory contains verified copies of sentence and passage masters grouped by locale and narrator. The PC workspace ~/work/b4-mfa345 uses the existing alice-align-1222/mfaenv and the acoustic models, lexicons and optional G2P models named in mfa345.sh. mfa.jsonl stores the exported nonempty word intervals indexed by master SHA. Use the renderer's offline environment to run mfa_compare.py other and mfa_compare.py de, mfa_probe.py, mfa_report.py and mfa_listen.py from services/pronunciation/registry. mfa_plot.py uses matplotlib. Keep experimental outputs separate from the live build.

The replay runs in isolated processes with independent media and caches. It reopens prior boundary decisions for comparison only. Standalone words and B.3 sequence eligibility stay fixed. It verifies decoded media and reruns waveform, token and neighbor gates. MFA lacks Whisper token probabilities, so its score bypasses that specific confidence gate. Audit changes measure technical coverage. The timing probe uses a seeded subset, measuring proximity to the nearest noninitial start after quiet intervals, without human word identities. Review the paired decisions.csv and listen.html before drawing conclusions about continuous speech. The snapshot is German-heavy. Arabic was outside it.

## Phase A local pilot

Run from the repository root with the local catalog mirror, ffmpeg, Whisper base weights and the cached uv dependencies used by the Listening Room.

```sh
services/pronunciation/registry/run index
services/pronunciation/registry/run page --book pinocchio --page 94 --voice esESf21-v1
services/pronunciation/registry/run page --book alice-in-wonderland --page 13 --voice esESf21-v1
services/pronunciation/registry/run export
```

Add `--through 96` to process an inclusive range ending on page 96. Use absolute paths for optional overrides. For a restored backup, supply `--run` pointing at the snapshot directory and `--store` pointing at the restored masters. Keep the matching catalog mirror available. Rerun index before building newly accepted jobs. The single-writer lock serializes access by rejecting overlapping invocations.

The default output is `outputs/audio-registry/`. The local ledger indexes receipts and verifies FLAC bytes at processing time. Each build commits independently. Review JSON maps page spans and words to assets. Word character ranges are relative to the untrimmed span. Each media SHA resolves to `media/<first two hex digits>/<sha>.m4a`. Start samples follow word order. The next start or clip duration is the provisional cue end. An empty sentence list uses the full clip. Null cuts need review, and null references indicate missing coverage. Treat split sentences across multiple spans as ordered fragments. These internal manifests contain unapproved candidates.

The export contains receipt metadata only. On an isolated local database, apply `services/api/migrations/016_audio_registry.sql` then use `psql -X -f services/pronunciation/registry/import.sql < outputs/audio-registry/takes.csv` against that same database. Import is additive. A take remains historical if later removed from the live queue. Reconcile current receipts and review before approval. No choices, releases or pins are created automatically.

## Quarantine review before publication

Run `python3 services/pronunciation/registry/quarantine.py` from the repository root after each receipt sync and before release review. The [Audio First worklist](../services/pronunciation/registry/quarantine.csv) records Logan’s reviewed decisions for the original quarantined jobs. The read-only tool checks the run signature and exact job identity, skips recovered jobs and writes `outputs/audio-registry/quarantine-review.csv`. Review each occurrence in context. Repeated rows for the same voice job are expected. Investigate `unclassified` and `UNMAPPED` entries before signing off affected coverage. The report is advisory. The pilot exporter does not enforce release decisions yet.

| Action | Review decision |
|---|---|
| `number` | Verify the Roman numeral and cardinal or ordinal reading in the passage language. Start with ordinary lowercase number words. Listen for emphasis, timing and narrator match before reusing a take. |
| `recover` | Find or regenerate a real standalone word such as English “nab” or Spanish “leen”. Keep normal quality checks. |
| `expand` | Resolve the abbreviation or letter name in context, such as Saint in St. Simon and feet in five ft. |
| `group` | Review the enclosing expression, such as 27th, EE. UU., a name or the railroad phrase. Preserve all original token indices. |
| `context_only` | Skip isolated synthesis for interruptions and sound effects. Keep the utterance in narration. A quarantined passage still needs complete reviewed audio. |

### Required release and reader behavior

- Use the worklist to locate source spans. Its lo and hi are span token bounds and start and end are half-open character offsets in queue text. Reconcile with the pinned visible pane before assigning ranges, especially for whitespace and expanded ampersands. Never apply a global spelling blacklist. Check accepted occurrences for the same issues.
- Store the reviewed disposition, reason, reviewer and review time per release build, pane digest, book, page, narrator, occurrence range and playback mode. Invalidate on identity changes. Keep decisions separate from take approval. Publish only reviewed outcomes in the immutable page manifest.
- `available` requires approved audio. For `grouped` require a verified enclosing range and playable reference, highlight the group and play it once. For `context_only` offer available sentence playback. For `excluded` hide the isolated speaker. Both retain text interactions and narration and suppress isolated retries and fallback TTS. No silent placeholder files.
- Keep `missing` and `quarantined` unresolved. A null reference alone never means deliberate exclusion. Report reviewed omissions separately from playable groups and outstanding work. Block release for unresolved required selections, stale decisions or broken groups. Test that omitting “Th—” cannot hide an incomplete sentence.
- Preserve exact lookup identities. For equivalent readings such as two, Two, TWO and II, link each reviewed lookup to the same approved master when language, voice revision, reading, processing and intended delivery agree. Reuse encoded media when compatible. Keep historical takes. Verify that acronym IT and pronoun it can select different masters. Never infer equivalence from case folding alone.

## What happens when a reader clicks

On Spanish Pinocchio page 94, “puedo” has a standalone recording. The Spanish edition of Alice’s Adventures in Wonderland can point to that same object for the same narrator and reading. The sentence “¡Así no puedo beberlo!” comes from a different recording that includes “dijo el muñeco”. Both sentences share a passage, but each needs its own verified start and end. The full paragraph keeps the original continuous narration.

The publisher decides which files and ranges to use. The browser receives those decisions with the page. A click needs no alignment model, text search or synthesis on a catalog hit.

## Build from a recoverable snapshot

1. Use the SQLite backup API while the controller runs. Copy the referenced FLACs and published.json, then verify each accepted receipt against the copied bytes. [The PC sync script](../scripts/sync_audio_first_pc.sh) does this for a point in time. Repeat after the last retry. Check the metadata files separately and rehearse restoring a book with the Mac store unavailable.
2. Preserve the exact catalog pages, edits, layout, narrator reference files, model and worker versions, and processing recipes in a restricted archive. The existing sync covers only part of this recovery set. Keep queue snapshots private because they include operational credentials. Export only allowlisted fields to the publisher.
3. Read units, jobs and spans from the snapshot. Rebuild the visible pane using the same spelling projection and hidden paragraph rules as [prepare.py](../services/pronunciation/prepare.py). Check each normalized span against its unit. Rebuild word occurrence mappings with the producer’s lexical rules, retaining token indexes and character offsets for words spanning tokens. Fail the page on a mismatch.
4. Import only accepted files that decode and match their digest. Track review separately. Represent pending, excluded, quarantined and ambiguous selections explicitly in a coverage report. Never imply that a partial paragraph is complete.

## Reuse across releases

A lookup key represents the requested reading. Hash a versioned canonical encoding of language and locale, word or passage, exact text, resolved pronunciation and disambiguating context where necessary, voice and reference revision, model revision and synthesis policy. Exclude book and page when they do not change the reading. Preserve case, punctuation and diacritics. Do not infer an ambiguous reading from spelling alone.

A take is identified by the SHA-256 of the actual FLAC. Several takes may satisfy one lookup key. Keep the approved mapping separate so a correction can supersede a take without rewriting old releases. A processing change reuses the master. A timing-only correction can reuse the encoded file.

[The controller](../services/pronunciation/fleet.py) deletes completed leases. Current receipts cannot always establish the exact prompt, reference variant or batch seed. Scope uncertain takes to the frozen run and reviewed occurrences until validated. For future runs, commit prompt, reference digest, model and image revisions, generation settings, batch seed and item position with each accepted receipt before deleting the lease. Capture the effective short Spanish reference separately from the visible narrator ID.

## Process offline

Use a resumable worker outside the web service. Key work by master digest and recipe digest, including encoder settings and alignment model. Write to temporary files, decode and verify, then atomically promote. Repeating a completed task should reuse verified output. Keep the processing ledger separate from the active fleet database.

- Start with the [Listening Room settings](../outputs/audio-first/demo/processing.py). Review detached breath removal, quiet consonants, internal leveling and pause shortening across narrators. Compare treated and untreated samples before locking a preset.
- Benchmark mono AAC-LC in M4A against the original on Safari, iOS and Chromium. Select the encoding after reviewing short words, seek behavior, latency and file size. Account for codec padding. Measure final cues against decoded delivery audio.
- Align spoken words to existing visible token ranges. Store times as integer sample offsets on the decoded timeline and record its sample rate. Preserve silence between words. Validate monotonicity, coverage, duration and repeated words.
- Resolve sentence boundaries between the final and next phonemes using acoustic alignment and a local low-energy interval. Word onset alone can include the next syllable. For the pilot, render physical sentence files offline when a passage contains multiple sentences. Reuse the whole passage file for a single sentence. Keep continuous passage audio for paragraph playback. If a cut is uncertain, queue an isolated sentence take for review. Until approved, offer paragraph playback. Verify the final encoded cuts and rebase cues for each file.
- Measure the extra storage for sentence files. A later player can use decoded sample ranges if it provides equally clean boundaries and speed control. Avoid stopping playback from an animation frame.

## Storage and publication

Use the existing private catalog object storage pattern with a dedicated audio prefix and scoped access. Keep raw masters in the recovery archive. Use immutable delivery objects such as audio/v1/media/<digest>.m4a and audio/v1/pages/<digest>.json.gz. Hash the exact stored bytes. Store the bulk of the token, cue and playback data in page manifests. Keep the following logical tables in Postgres.

| Table | Identity | Contents |
| --- | --- | --- |
| audio_take | master digest | Lookup key, provenance reference, review state |
| audio_choice | lookup key | Approved master digest and approval revision |
| audio_release | release digest | Immutable root manifest key and checksum, recipe, coverage report |
| audio_pin | book, catalog release, build, language, narrator revision | Active audio release digest and previous digest |

Index lookup keys for batch reuse checks. Use compact binary digests. The earlier size benchmark used a simplified schema. Measure the actual migration and indexes before capacity planning. Keep the bulk build ledger offline unless production needs to query it.

The root manifest maps each page to a page manifest and checksum. Each page includes its catalog identity, visible pane digest over words, spaces, sentence and paragraph IDs, narrator revision and schema version. Map each selection to an ordered list of clip references. Each reference carries the media digest, codec, decoded sample rate, duration, and word cues with half-open token and sample ranges. Deduplicate repeated references within the page. Use stable occurrence IDs for distinct words within a token. Store no expiring URLs in immutable manifests.

Upload media first, page manifests next, then the root. Verify all references from storage and the local mirror. Switch the pin in one transaction conditional on the expected old pin and catalog identity. A stale publisher must fail. Retain the previous release for rollback and in-flight readers. Never delete a shared object while any retained manifest references it.

## API and reader

- Add a Python catalog audio resolver beside [catalog_storage.py](../services/api/src/api/services/catalog_storage.py). Resolve the authorized book and edition using the same access rules as the text reader, including saved editions. Require an exact release, build, page, pane and narrator match. Do not substitute the latest edition.
- A proposed GET /api/catalog/audio/page accepts the catalog page identity, language and narrator through a thin Next route. Return the validated page map and audio release ID. Return an explicit unavailable result for absent coverage. Reject unauthorized access. Keep text loading independent of audio failures.
- A proposed GET /api/catalog/audio/clip accepts the pinned release, page and clip ID. Confirm membership in the authorized manifest. Stream through the authenticated media route with range support and private caching for the pilot. Benchmark direct short-lived signed delivery later. Never accept arbitrary bucket paths. Cache immutable manifests by digest and authorize each access.
- [ReaderShell](../apps/web/app/%28protected%29/documents/feature/components/ReaderShell.tsx) loads the audio map asynchronously. Extend [usePronunciation](../apps/web/app/hooks/usePronunciation.ts) with an optional selection descriptor carrying pane, token range, occurrence and mode. Its current text-only resolver cannot distinguish repeated words. Preserve preview and noncatalog callers. Fetch on selection, prefetch the next clip only for continuous play, and cancel stale requests on navigation, voice change or stop.
- Feed indexed cues to [useSpokenPassage](../apps/web/app/%28protected%29/documents/feature/components/HoverText/useSpokenPassage.ts) using the media clock. Keep existing text-based cue mapping for live speech. An unavailable catalog selection offers an explicit alternative where permitted. Avoid automatic paid synthesis or silently changing narrator. Keep private uploads outside shared catalog caches.

## Delivery sequence

| Stage | Work | Acceptance check |
| --- | --- | --- |
| During generation | Export a snapshot, build a local manifest for Spanish Pinocchio page 94 and a matching Alice word occurrence, then serve from the mirror | Both “puedo” selections resolve to one object. Rebuild twice with identical output. Check both sides of “beberlo” and “dijo” at different speeds. |
| During generation | Add reader support behind a disabled-by-default catalog audio flag and rehearse failures | Check repeated tokens, spelling edits, narrator changes, stale pages, corrupt files, rapid clicks, missing sentences and zero synthesis on hits. |
| After review | Stage one book and voice with verified coverage and approved distribution rights | Compare decoded audio on target browsers, restore from backup, interrupt publication and roll back independently of text. |
| After final receipts | Sync again, reconcile outstanding jobs, process only new or revised takes and expand by reviewed release | Measure playback start latency, cache hits, missing coverage, wrong cuts, transfer volume and storage. Verify each published pin against its coverage report. |

The first milestone is a working local reader path from a verified snapshot. Production credentials, schema migration, upload and activation belong to later rollout steps.

### B.4 single-host CPU run

The paused dual run keeps its checkpoints under outputs/audio-registry/consolidated/mfa-only.
The optimized recipe rebuilds page manifests and rendered clips, reusing the MFA database.
Keep the old outputs separately for rollback. Never run two coordinators against one output directory.

1. Provision a private x86-64 Linux VM with 16 dedicated vCPUs, 32 GiB RAM and 200 GiB SSD. Use key-based SSH and a local PostgreSQL socket. Keep cloud credentials and unrelated user data off the VM.
2. Transfer the current working files including untracked registry scripts, the frozen outputs/audio-first/split-audit/verified.jsonl, and a fresh logical dump of the private babeling_audio database. Restore under the VM user using the socket and port expected by local-db. Avoid copying live pgdata or relying on pre-selection dumps.
3. Stage the two SHA-sharded master trees under /srv/masters/original and /srv/masters/sentence-v1. Verify checksums, free space and the current selection batch. Copy the paused mfa345.db into a fresh mfa-only directory. Keep the original backup. Install Linux MFA 3.4.5 and pysoundfile in ~/.babeling-mfa345, create ~/work, and copy the verified pretrained_models directory to ~/Documents/MFA. Install FFmpeg, uv and Python 3.11. Populate the offline uv cache with the exact process-selected command once without --offline using --help.
4. In services/pronunciation/registry export B4_MFA_LOCAL_ONLY=1 B4_MASTER_ROOT=/srv/masters B4_WORD_WORKERS=4. Run ./process-selected --book pinocchio --page 94 in a supervised shell. Confirm both MFA lanes log local, verify no laptop dependencies, inspect decoded clips and timestamps, and test a repeat run. Check a full German window for the previous Mac crash. Verify scratch headroom before scaling.
5. Run ./process-selected --all and python3 -u quality.py --follow under separate supervised processes with the same environment. Use ./watch-quality. Check batch retries and free space. Back up closed SQLite caches, media, manifests, failures and a new PostgreSQL dump off-host. Verify a restore before destroying the instance. Powered-off instances still accrue charges.

The isolated test_b4_perf.py replay uses the launcher's Python environment and three existing aligned page manifests. It compares decisions and timing metadata, ignoring encoded file hashes. It does not run alignment or publish audio.

## Recorded audio in the reader (implemented locally December 25)

This replaces the database lookups proposed above for playback. The reader service never queries `babeling_audio`. Everything it needs is in one immutable release, named by one pin.

* **Build.** From `services/pronunciation`, run `python -m playback.build ../../work/catalog-releases-64/releases.json ../../outputs/catalog-audio/release --jobs 8` with numpy, soundfile, num2words and sqlalchemy. It matches recordings to the published page text, encodes AAC clips into packs of about 8 MB, and writes page, book and root manifests plus `audio.json`, the pin. A rerun encodes only new clips. `report.json` lists what was left out and why.
* **Text.** Published text is the authority. A recording of any other text is left out. The original language of a book uses the modern spelling readers see (`services/api/scripts/modern_spelling`), where a compound such as *to-day* becomes one word and moves later positions.
* **Upload.** `scripts/upload_releases.py audio outputs/catalog-audio/release`, then again with `--apply --bucket NAME`.
* **Serve.** Set `CATALOG_AUDIO_RELEASE` to the contents of `audio.json`. Unset it to turn recordings off. For a local folder set `BABELING_CATALOG_AUDIO` instead of bucket credentials. `POST /catalog-audio` returns M4A audio with word times, or 422 when there is no recording, and the reader then uses live speech. `GET /catalog-audio/{book}` lists the recorded voices.
* **Positions.** Releases name pages by book, language and page number, and check the text of each selection. A changed page falls back to live speech instead of playing the wrong words. Rebuild after changing published text or spelling.
* **Coverage.** Only the 25 Audio First books have recordings. The other catalog books and personal uploads keep live speech.
* **Rejected cuts.** `outputs/pronunciation-v2/timing/first-five/rejected-cuts.json` lists cuts whose words Qwen3-ASR did not hear. The build skips them.
