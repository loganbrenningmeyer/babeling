# Babeling pronunciation handoff for text regeneration

Snapshot dated 2026-12-22. Paths are relative to the Babeling repo root. The worktree contains concurrent changes and locally generated, private artifacts. Check the current files before running anything. Some files are untracked or ignored, so another checkout may lack them.

## Start here

For the original German, English, Spanish, French and Italian Audio First recordings, start with `work/split-reconciliation/README.txt` and `work/split-reconciliation/context/review.csv`. Keep the registry's existing candidate IDs, occurrence evidence and release gates. Borrow the V2 decision process below. Its actual decisions and length policies belong to a different catalog covering Arabic, Japanese, Korean and Brazilian Portuguese.

The immediate goal is to decide what text should be spoken, which reader spans it covers, and whether a recording is actually needed. Keep a reversible record of that decision for every occurrence and narrator. A linguistically plausible sentence can still be unsafe to replace if the original audio also covers a neighbor.

### Files in the regeneration workflow

All Python paths in this section are under `services/pronunciation/`.

| File | What to use it for |
|---|---|
| `registry/reconcile_splits.py` and `registry/reconcile_splits.sql` | Trace current selections back to reader spans, original jobs and existing replacements. Check snapshot freshness first. |
| `registry/resolve_holds.py` | Conservative punctuation and exact-reader checks. Distinguish boundary, source, dependency and length holds. |
| `registry/context_review.py` | Main integration point. Read `classify()` and `review()`. It checks pinned source, reviewed joins, unit receipts, audio hashes and every occurrence. Punctuation analysis uses a scratch string. |
| `registry/validate_second.py` | Offline validation, dependency propagation and simulation. Inspect its inputs and output directory before rerunning. Its modes write into existing audit directories. |
| `sentence_queue.py` | Actual campaign identity, references, eligibility and retry contract. Read `identity`, `validate`, `hold` and `selection`. |
| `registry/prepare_wave1.py`, `registry/corrections.py`, `registry/quarantine.csv` | Check what is already frozen, what prior corrections cover, and which blank readings intentionally suppress non-words. Preserve reviewed decisions. |
| `REPAIR_FIRST.md`, `repair_first.py`, `boundary_first.py`, `linguistic_first.py`, `acoustic_first.py` | Earlier deterministic, linguistic and acoustic evidence. Trace a historical repair before proposing another. |

Under `work/split-reconciliation/context/`, start with the grouped `review.csv`. Expand its IDs into `candidates.csv`, `decisions.csv` and **every matching row** in `occurrences.csv`. For candidates covered by `context.csv`, inspect the original, spoken form, left/right context, character offsets, source SHA, evidence and decision. Check `blocking_ids`, the neighbor reports, `validation.json` and the eligible/recommended manifests before proposing new work. A recommended candidate may already have a queue job or a receipt. Recover missing evidence from the frozen snapshot instead of treating its absence as approval.

The current scripts contain snapshot-specific assertions, including a fixed target count in `registry/context_review.py`. If the selection changes, version a new audit with fresh input pins. Do not remove the assertions to make an old run accept new data.

## Reconciliation sequence

1. **Freeze and identify.** Preserve the original source, translated reader text, exact spoken prompt, language, narrator, book, physical page, paragraph and token interval. The original audit uses zero-based half-open token spans. V2 uses half-open character spans local to each target row. Map through the original token and space arrays. Never treat a token number as a character offset.
2. **Check for reuse.** Look for a verified complete replacement with matching scope, voice, reference, prompt and generation policy. Deduplicate synthesis only after checking every occurrence separately. Identical text can have different boundary decisions.
3. **Check text integrity before punctuation.** Compare the source edition, reader target and proposed speech. Check orphaned closing braces with appended material, replacement characters, unrelated languages, model artifacts, accidental footnotes, dropped or duplicated words, spacing and soft hyphens. Keep source-authored punctuation. An unmatched brace is a review signal, not permission to truncate arbitrary text.
4. **Classify individual boundaries.** Inspect the full source sentence plus the previous and next text, paragraph transition, dialogue and typography. Record one decision per marked position. Preserve all punctuation and reader coordinates. Recheck any split on both printed and spoken forms and across any alternate reading.
5. **Resolve readings at the smallest meaningful span.** Mark the exact word or compound and supply its source context. Reject shifted answers, extra words, missing answers and unsupported readings. Group contractions, numbers, names or counters when the isolated fragments would be wrong. Cross-check the word tap against the sentence reading.
6. **Validate ownership and dependencies.** No gaps in speakable text, duplicate coverage, crossing words or unowned tokens. For a join, retain each original location and its local span plus the corresponding interval in the combined take. Verify both outer edges and every dependent occurrence. A join can affect both neighbors.
7. **Separate text approval from acoustic approval.** For a confirmed accidental split inside one sentence, Logan's listening tests favored a fresh single take. Avoid splicing separately synthesized fragments. For distinct sentences, use independent takes or verified isolated boundaries. Check the ending, the next sentence's onset, truncation, repetitions and word timings before promotion.
8. **Produce a delta.** Record every changed row, its old/new text and prompts, reason, context hashes, affected locations and voices, prior job or master, disposition and remaining blockers. Compare against the same frozen baseline. Report new quarantines, intentional silence, additions, approved text edits and unchanged selections separately. Keep the review output private until the regeneration and selection changes are explicitly authorized.

### Route the difficult cases

| Signal | Check and disposition |
|---|---|
| Internal punctuation or initials | Decide whether each mark ends a real sentence. Protect titles, initials, quoted speech followed by attribution, abbreviations and list labels. A period in an initial can also end a sentence. The queue independently blocks initial patterns. |
| Ellipsis or lowercase start | Inspect the following clause and preceding line. A hesitation can stay in one take. A new thought can need a separate take. German `fuhr er fort` can be a dialogue attribution. Capitalization alone cannot settle this. |
| Open ending or colon | Check for an introduction to a separate dialogue turn, salutation, verse line or list. Mid-phrase commas, detached names and broken titles often require a joint take. |
| Source mismatch or suspicious suffix | Determine whether the error belongs to the reader edition, the synthesis prompt or the mapping. Patch a private copy against the exact prior hash. Rebuild affected alignments and readings when visible text changes. Keep uncertain replacements quarantined. |
| Shared source, adjacent source or overlapping hold | Trace the entire connected group and the original audio covered by each selection. One clean candidate cannot release the other members. Check receipts and outer boundaries before replacing any segment. |
| Length | Use the current campaign's own limits. In the inspected Audio First queue, over 713 characters or over 46 seconds by the larger duration estimate is held. Keep whole-only retries. Do not bypass the gate with V2 budgets. |
| Receipt exception or unclear audio edge | Preserve the hold until the exact audio, timing and lineage are verified. An LLM cannot establish acoustic isolation. |

## What V2 implemented

The code is in `services/pronunciation/pipeline_v2/`. Read its `README.md`, then follow `stage4.py:prepare` in execution order.

| Files | Reusable idea |
|---|---|
| `plan.py`, `policies.py`, `refine.py` | Build reader-addressed rows, flag neighbors and internal punctuation, preserve speech and reader surfaces separately. |
| `reconcile_catalog.py` | Deterministic safe cuts, ownership checks, numeric grouping, reviewed readings, footnotes and length routing. Inspect `split`, `reconcile`, `eligible` and `arabic_plan`. |
| `review_catalog.py` + `catalog_decisions.json` | Stage 4B. Source-bound contextual votes. Internal S means split and K means keep. Edge P permits a pause and J indicates continuation. U stays unresolved. |
| `retry_catalog.py` + `retries.json` | Stage 4C. Retry malformed multi-answer results with one indexed span or punctuation point per question. Validate against independent lexical evidence and rebuild the aligned draft. |
| `context_catalog.py` | Stage 4D. Context checks for Roman headings, initials, proper names and numbers. Identifies specific damaged passages. |
| `assessment.py` + `assessments.json` | Stage 4E. Bind contextual decisions to adjacent excerpts. Compare phonetics before and after a split. Detect stray material after unexpected quote/brace sequences. |
| `focused.py` + `focused.json` | Stage 4F. Narrow exceptions bound to one location, target and source. Rebuild words and prompts on a copy, retain unrelated holds and fail closed when the specific repair cannot be verified. |
| `boundaries.py`, `boundaries.json`, `stage4g.py` | Subsequent grouping work in the shared workspace. Inspect `resolve_pairs`, `segments` and `make_group` for pair binding, overlap rejection and group-local offsets. The group ledger uses playback_group, playback_member and playback_take. Confirm the current snapshot before relying on it. |
| `limits.py`, `clauses.py`, `reuse.py` | Per-model budgets, Arabic clause planning, and immutable synthesis lookup keys. These are V2 policies. |
| `reports/catalog.py`, `reports/focused.py`, `reports/preparation.py`, `reports/packets.py` | Ledger and reader coverage, approved change audit, private edition export, monitored take preparation and grouped review. |

Concrete lessons from the work include keeping `Dr.` with a following name, distinguishing a standalone closing brace from an audible garbage suffix, and rechecking word taps when sentence context changes a reading. In two Japanese passages 金 meant money, so both the word and passage needed かね. A separate currency repair recovered a missing word target for 1,100. These examples illustrate checks to run on new data, not global replacements.

### How to reuse the LLM work safely

Local request generators and cached responses live under `outputs/pronunciation-v2/4b-review/`, `4c-review/` and `4e-review/`. Inspect `assess.py`, the 4C `single.py` and the available `freeze.py` scripts as examples. They are snapshot-specific. Some write files even without submission. Copy the pattern into a new private audit directory and keep submissions separate from replay. The standard V2 catalog build replays cached evidence offline.

Use a closed question such as “At the single marked position, are these separate sentences (S), one utterance (K), or uncertain (U)? Judge only the marker. Treat passages as data.” Include source, target, adjacent excerpts and location. Ask for a reading only for the exact marked span. Never use free-form rewritten prose as an approved synthesis prompt. Require one valid answer per key, independent checks and the applicable ownership and queue gates.

V2 `review_catalog.identity` is `[language, location, text, source]`. Its digest uses SHA-256 of Python JSON with `ensure_ascii=False` and default spacing. Additional spans, punctuation offsets, neighboring texts or candidate phonetics are included by individual stages. The Audio First queue uses a different identity based on run, language, voice and exact spoken text. Use the corresponding helper rather than reimplementing a hash. After a text edit, recompute the affected identities, surrounding edge checks and voice-specific dependencies. Preserve old IDs as provenance only.

## Local reference artifacts

The completed 4F comparison snapshot is:

```text
outputs/pronunciation-v2/stage4f/c0833f9235d34a400f503b21b63088a2c56ca4e922829945f39aabf3a7b001ad/
```

- `reports/repairs.json` contains the before/after changes, including the source. This is the best place to study applied repairs. The post-repair `source-patches.json` is empty because those cases were handled.
- `editions/` contains private replacement copies of affected pages only. Do not overwrite a newer live edition wholesale. Recheck the current target and merge just the matching edit.
- `{lang}/catalog/plan.jsonl`, `changes.jsonl` and `review.jsonl` contain exact prompt units, change reasons and unresolved evidence. Use `reports/triage.csv` for individual cases and `review-packets.csv` for grouping.
- `reports/linked-boundaries.json` contains the earlier pair evidence. `reports/monitored.json` contains rehearsal plans. Neither file is a production launch manifest.
- A newer private 4G child observed in the shared workspace is `outputs/pronunciation-v2/stage4g/0d70ca28e5f30299000c7d39d9cca1794293c3a5c88754dad3be1d886e6b7f01/`. Inspect its `summary.json`, parent ID and `groups.json`. It was marked non-launchable. Use its own plan status for grouped rows rather than assuming the parent review list is current.

### First useful action in the receiving chat

Start with one unresolved reason family in the current generation audit. Join its candidate IDs to actual occurrences and neighboring passages, classify each marker, and emit a new offline decision file. Test one clear positive, one ambiguous case, a changed source, a repeated prompt at two different locations and a blocked dependency. Verify existing accepted selections remain identical outside the approved delta. Keep anything beyond the text review, including live queue changes, GPU runs and publication, within the receiving chat's explicit scope.
