# Babeling pronunciation handoff for the next SaladCloud run

Please base new synthesis on the reader-defined sentence pipeline in Stage 4I. Reuse the existing SaladCloud infrastructure where compatible. Check current code and frozen inputs before any launch. This handoff describes local implementation and rehearsal evidence, not approval to rent GPUs or publish audio.

## Start here

- [V2 README, Stage 4I](../services/pronunciation/pipeline_v2/README.md#stage-4i--independent-reader-sentences) describes current generation semantics. Earlier stages document how reviewed readings were derived.
- [Catalog audio, shared V1 and V2 contract](catalog-audio.md#shared-v1-and-v2-contract) takes precedence over historical pilot sections. See services/api/migrations/021_audio_playback_contract.sql.
- [Original catalog reconciliation](pronunciation-reconciliation-handoff.md) covers existing German, English, Spanish, French and Italian recordings.
- PRODUCTION_PLAN.md entries for reader-sourced V2 generation and Arabic SILMA duration review explain remaining verification.

## What is actually integrated

The local outputs/pronunciation-v2/stage4i/*/queue.db snapshots both contain ar, ja, ko and pt only. Inspection of sentence.lang and sentence.binding showed no final pane bindings in either snapshot. outputs/pronunciation-v2/rehearsal-4i/ contains rehearsal artifacts. A rehearsal is not a release. Some dependencies and outputs are untracked or local.

The original five languages have a separate Audio First registry, reconciliation and migration path. All nine share a target playback contract. The original five have not been incorporated into the inspected V2 generation queues. Preserve their masters, approved replacements, quarantines, MFA checkpoints and occurrence evidence. Do not blanket-regenerate them or copy the four-language exceptions onto them.

## Current V2 generation path

Paths below are relative to services/pronunciation/. Start with pipeline_v2/run and pipeline_v2/__main__.py. Within pipeline_v2/ read these groups in order.

- independent.py, reader_sentences.py, sentence_render.py and test_independent.py define Stage 4I queues, reader identities, assembly and private PC rendering.
- policies.py, context_catalog.py, reconcile_catalog.py, catalog_decisions.json, targeted.py and targeted.json contain adapters and reviewed decisions. Retain frozen Stage 4H inputs and their 4G and 4F ancestors. Earlier joins cannot override final reader boundaries.
- reuse.py, limits.py, attempts.py, rehearse.py and gpu_stdio.py define request identity, voice profiles, generation budgets, retries and rehearsal execution. Inspect the actual model and reference digests before dispatch.
- Accept final pane JSONL with edition, build, book, lang, page, words, spaces, sentIds and parIds. Use pipeline_v2/run sentences build "$D" --panes "$PANE_FILE" with D pointing to the frozen 4H digest directory. Check supplied pane coverage against the intended catalog. Unbound builds are provisional.
- Preserve one reader sentence per playback identity. Never join across sentence IDs. Preserve clickable word occurrences, paragraph order, silent rows, exact spans, per-voice mappings and ordered model pieces. Distinguish character offsets from reader token ranges. A request may be reused at multiple locations. No automatic split retry. Do not promote held, partial or unverified results.

## Language-specific dependencies

- Japanese (ja), Qwen3-TTS 1.7B, Female E and Male B. Preserve contextual readings, inflections, alternate prompts and target checks. Read JAPANESE.md, ja_expansion.py, ja_catalog.py, ja_luna.py, ja_asr.py, ja_queue_qc.py and ja_release.py.
- Korean (ko), Qwen3-TTS 1.7B, Male A and Female B. Preserve reviewed forms and number normalization. Read EXPANSION.md, expansion.py, expansion_readings.py, spoken.py and pipeline_v2/policies.py.
- Brazilian Portuguese (pt), Qwen3-TTS 1.7B, Male D and Female A. Preserve reviewed readings, number normalization and the extended whole-sentence budget. Also inspect pipeline_v2/limits.py, pt_worker.py, pt_retry.py and pt_listened.json. Use live budget code for all Qwen languages. Prior trial maxima are not hard splitting rules.
- Arabic (ar), SILMA, Omar and Studio. Preserve source-aware vocalization, number handling and QC. Read ARABIC.md, arabic.py, arabic_numbers.py, arabic_policy.py, silma_worker.py, arabic_qc.py and arabic_semantic.py. Use the V2 planner in pipeline_v2/reader_sentences.py, stage4h.py, clauses.py and reconcile_catalog.py with arabic_pauses.json, arabic_catalog_pauses.json and targeted.json. Keep eligible takes whole through 12 estimated seconds. Honor explicitly reviewed clauses, use punctuation first for longer takes and frozen linguistic exceptions where necessary. Preserve shared boundaries across voices, exact word coverage and ordered pauses within one reader sentence. Never substitute the old 120-character whitespace chunker. Check both voices at joins and endings.

## SaladCloud integration gap

The V2 sentence renderer is a private PC path. The saved 24-worker configurations apply to the original campaigns. They do not launch Stage 4I queues.

- Inspect README.md, AUDIO_FIRST_24.md, SENTENCE_24.md, profiles/audio-first-24.sh, profiles/sentence-24.sh, launch.sh and arabic.sh. Original profiles use different candidate counts and budgets. The legacy expansion and Arabic launchers have separate defaults.
- Inspect controller.py, adaptive.py, fleet.py, worker.py, silma_worker.py, manage.py and watch.py. The current controller rejects combining adaptive mode with either expansion or Arabic modes. A flag change alone is insufficient.
- Check Fleet.Dockerfile, build-fleet.sh, fleet-image.txt, adaptive-image.json, ja-image.json, Arabic.Dockerfile, build-arabic.sh and the local outputs/audio-first-arabic/paired-image.txt from the repository root. Confirm the selected image actually runs the intended V2 prompt, budget and retry rules. SILMA needs its own worker entrypoint and qualification.
- Before scaling, verify a V2 dispatch and receipt adapter against the local renderer for each language and voice. Test interrupted leases, deduplication, retries, immutable references, cost ceilings and shared organization capacity. Rehearse actual production batching, especially Arabic joins and long Qwen sentences. Keep synthesis, timing, verification and publication separate.

## Original five and downstream playback

From services/pronunciation/ inspect registry/reconcile_splits.py, registry/reconcile_splits.sql, registry/resolve_holds.py, registry/migration_units.py, registry/migration_plans.py, registry/migration_media.py, registry/migration_readiness.py and registry/migration_verify.py. For the B.4 MFA-only path inspect registry/process_selection.py, registry/mfa_provider.py and registry/quality.py. Keep missing MFA outputs visible. Stage 4I does not itself run alignment. Verify bindings and delivery readiness separately before publication.
