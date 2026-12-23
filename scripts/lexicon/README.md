# Five-language dictionary build

From the repository root, use Python 3.11 or later and SQLite with JSON support. Optional orjson and isal speed up ingestion. The source directory must contain SHA256SUMS and an EDITION-extract.jsonl.gz file per edition (de, en, es, fr, it). Run against a fresh destination with space for the archives, temporary files, evidence and indexes.

```sh
python -m unittest scripts.test_lexicon
python -m scripts.lexicon work/dictionary-inputs work/lexicon-next
```

The importer verifies archive and partition hashes, then processes each reading language across all five editions. It keeps the original archive line number and spelling. Lookup keys use lowercase NFC. Never append to a published build or mix shards from different runs.

* input holds partitions and checksums. Only the original archives contain every field.
* evidence holds source records, sense paths, examples and sound variants. IDs are local to a language and build.
* classified keeps definitions and proposed relationships, including rejected records. A nonnegative slot identifies a form cell. A negative slot gives the sense index as −slot − 1.
* final-links contains lookup relationships and optional intermediate targets. Per-language JSON counts include rejected claims, which can overlap other claims for the same pair.
* definitions.sqlite contains reader tables and a manifest. Publication requires all five languages, the checks.csv cases, homograph checks and SQLite integrity. The adjacent manifest.json also contains the final database hash.

The explorer needs the evidence, classified and final-links directories beside definitions.sqlite. The reader only needs definitions.sqlite for these five languages. The API requires SQLite user_version 3. For local development set DEFINITIONS_DB_PATH to this database or point data/reader-local.sqlite at it. The production entrypoint restores missing files from the private bucket using the SHA-256 pinned in services/api/scripts/restore_dictionary.py. The improved explorer path is selected in services/api/src/api/routes/dictionary.py and is independent of the reader configuration.

## Review suspect glosses

Run `python3 -m scripts.lexicon.audit_glosses work/lexicon-v3-final/definitions.sqlite outputs/gloss-audit` after publication. Open `outputs/gloss-audit/index.html` to review the flags. The command replaces its own report files and opens the dictionary read-only. Each line of review.jsonl identifies one published sense by entry key and ordinal. Compare only within the same build because source IDs can change. The rules inspect glosses only. Literal brackets and quoted titles can be legitimate. A suggested prefix is never applied automatically. These checks cannot establish semantic correctness or contextual fit.

### Full V3 review

[Search the retained senses](../../outputs/gloss-audit/full/index.html). The report opens on French → English. Clear the direction filter to inspect the full build. All scans run locally. Use Python 3.11+, Node 25 with the web dependencies installed, and the API environment for replay. From the repository root, use an empty work directory for each new run.

```sh
root=work/lexicon-v3-final
db=$root/definitions.sqlite
work=work/gloss-screen
out=outputs/gloss-audit/full
python -m scripts.lexicon.screen_glosses "$db" "$work"
python -m scripts.lexicon.gloss_language "$db" "$work/words.jsonl"
python -m scripts.lexicon.gloss_focus "$db" "$work/zfocus.jsonl"
python -m scripts.lexicon.gloss_sources "$db" "$work/zzextra.jsonl"
python -m scripts.lexicon.gloss_notes "$db" "$work/zzznotes.jsonl"
node apps/web/scripts/gloss-eld.mjs "$db" "$work/eld.ndjson"
python -m scripts.lexicon.review_glosses "$root" "$work" "$out"
PYTHONPATH=services/api/src:packages/babeling-nlp/src python -m scripts.lexicon.gloss_replay "$root" "$out"
uv run --no-project --with matplotlib python -m scripts.lexicon.gloss_report "$out"
```

The first six commands generate raw candidates on any V3 build. The review module contains decisions from this audit and checks the database digest before applying them. On another build, review the new signals and update the decisions before pinning a new digest. Keep all evidence databases from the same build. The replay needs the local French and English taggers.

Each compressed signals.jsonl.gz line contains study language, normalized lemma, POS, edition, source ID, sense ordinal, gloss, signals and primary reason. Null means no retained decision, including unreviewed candidates. Review.jsonl adds source spelling, archive line and full gloss path. One occurrence can match multiple checks. Source matches establish provenance only. The operational totals count stored senses, including those outside the reader’s first ten, and cannot estimate how often readers encounter a problem.

ELD uses the same extrasmall model and reliability check as the upload worker. The scan tests the whole gloss and separately applies the ten-word, matching-halves rule. It does not subsample long texts. The lexical pass learns markers from same-language glosses with at least 20 appearances and a frequency ratio over 12 against each other edition. The French-focused check adds short tokens supported by French headwords and glosses. Inspect names, grammatical references, quotations, cognates, borrowings and abbreviation expansions before accepting a language mismatch.

### Local repair candidate

[Compare the proposals](../../outputs/gloss-repair/index.html). The reviewed patch in outputs/gloss-repair/decisions.jsonl is the reproducible input. It combines pattern-based edits with manual translations and editorial decisions. It is tied to the original build and cannot be applied to a new import as-is. Source archive lines are one-based. Each record includes the full entry key, ordinal, original gloss, decision and rationale. A replacement changes only the gloss. Suppression removes the reader sense and any newly empty row, while the source and patch retain the original text. Keep and review leave the original unchanged.

Use a fresh destination and the API Python environment for verification.

```sh
out=outputs/gloss-repair
candidate=work/gloss-repair/rebuild
python -m scripts.lexicon.repair_glosses work/lexicon-v3-final/definitions.sqlite "$out/decisions.jsonl" "$candidate"
PYTHONPATH=services/api/src:packages/babeling-nlp/src python -m scripts.lexicon.verify_repairs work/lexicon-v3-final "$candidate" "$out"
PYTHONPATH=packages/babeling-nlp/src python -m scripts.lexicon.check_targeted "$candidate" "$out"
uv run --no-project --with matplotlib python -m scripts.lexicon.repair_report "$out"
```

The candidate has its own manifest with the parent and patch checksums. Its removed-links.json records form links whose last compatible target was removed. Coverage compares lookups for affected direct lemma, POS and edition combinations with the original spelling. Other senses or grammatical roles may still be available. Preview replay uses isolated words. In preview.json the boolean marks a sense ID from the original audit, including repaired senses. The reader hashes sense content, so a changed gloss gets a new sense key. Test cached cards and saved vocabulary, review inferred translations, and address lost lookups before a production release.

The report opens on the targeted follow-up. Expand Original V3 gloss to compare source text. The lookup check records surviving same-spelling, same-POS senses in targeted.json. References range from independent sources to the original lexical entries. Usage-based readings remain provisional.

## Offline multilingual enrichment

Run from the repo root using the API Python environment with local packages installed. Install tiktoken for pricing and matplotlib for plotting. The seven-language base is the verified Korean build. Preserve the source DB and plan together. The plan includes the database SHA-256 and an immutable seed inventory. Use a fresh plan for each new base.

```sh
base=work/korean-reader/definitions.sqlite
p=work/enrichment/shelf.sqlite
mkdir -p work/enrichment
# Already completed locally. Do not rerun plan on the same destination.
catalog=work/enrichment/catalog
python -m scripts.lexicon.catalog_words "$catalog"
for lang in en es fr de it; do
  python -m scripts.lexicon.catalog_tag "$catalog" "$lang"
done
python -m scripts.lexicon.enrich plan "$base" "$p" --pud outputs/alignment-expansion/pud --catalog "$catalog"
python -m scripts.lexicon.enrich_cost "$p" outputs/catalog-enrichment
python -m scripts.lexicon.enrich_plot outputs/catalog-enrichment
python -m unittest scripts.test_enrich
```

A gap means no edition for that spelling, lowercased key and POS. Each sense from the first usable edition (native, English, then stable language order) gets a job for each missing non-native language. Entries from inverted Korean translations are excluded as seeds. Existing editions may be partial and are never topped up automatically. Tags, examples and translations may be incomplete. Input examples are truncated to 180 characters when present. Catalog extraction uses the Core Shelf roster, local content-audit snapshot, visibility plan and matching modernization edits. Pages with inconsistent visibility metadata are omitted and logged in excluded.json. The private local cache contains short windows for tagging. No catalog excerpts go to Luna. Per spelling, spaCy tags one sampled context and projects its lemma and POS to that spelling's occurrences. This can miss alternate readings. PUD uses token-level annotations or Korean morphology. POS and spelling must match the dictionary key. Book breadth counts distinct titles per language.

Export and cost estimation share these scopes. Use a new plan for the revised schema and do not mix in earlier batch maps.
- pud includes PUD matches only.
- catalog includes any Core Shelf match.
- combined includes the union of those sets.
- focused (the export default) includes PUD matches or matches in at least two titles. It drops entries tagged rare, obsolete, archaic, dated or historical at sense level.
- full includes all eligible entries. Request it explicitly with --scope full for export or --scopes full for pricing.

Use the same scope for generation and verification. Counts are evidence of exposure, not confirmed sense usage. All eligible senses within the matched spelling and POS are priced. Arabic and Korean headwords currently have corpus evidence only, but both languages can receive translations of catalog headwords.

Export one bounded shard at a time. The default is 320 translations, with an upper limit of 50,000 translations per export. Each request has up to 32 senses. Exporting makes no paid calls.

```sh
folder=work/enrichment/draft-001
python -m scripts.lexicon.enrich export "$p" "$folder" --languages ko --targets ar --minimum 1 --limit 320
```

Both standard and submit incur API fees. For fast standard requests use the following instead of Batch submission and collection. The standard runner uses five concurrent requests and reuses saved responses from the same export directory. Avoid simultaneous runs on the same shard.

```sh
python -m scripts.lexicon.enrich standard "$folder"
python -m scripts.lexicon.enrich ingest "$p" "$folder"
```

Repeat for a separate verification export. The live pilot used the same standard endpoint and a local response cache. The revised pilot plan is work/enrichment/live-pilot-v2/pilot.sqlite. Continue from a backup of that plan to preserve pilot decisions and avoid paying twice. Inspect held items before publication. The report under outputs/enrichment-pilot/revised includes usage and a pair-weighted standard-price projection. The pilot sampled up to six high-priority slots then randomly sampled up to 26 others per direction. The estimate excludes retry costs and assumes similar gloss lengths in future shards.

For Batch processing use submit. It sends public dictionary evidence and optional examples, never the reader corpus. Configure the API client as for catalog translation. Check the requests file first. Submit once, then poll with collect until completed. Preserve batch.id and both JSONL files. On interrupted submission reconcile with the provider before resubmitting. Unfinished requests remain eligible. Ingest before exporting another shard of the same scope to avoid duplicate spending.

```sh
python -m scripts.lexicon.enrich submit "$folder"
python -m scripts.lexicon.enrich collect "$folder"
python -m scripts.lexicon.enrich ingest "$p" "$folder"
folder=work/enrichment/check-001
python -m scripts.lexicon.enrich export "$p" "$folder" --verify --languages ko --targets ar --limit 320
# Repeat submit, collect and ingest for this separate review folder.
```

Use the receipt table to total returned input_tokens and output_tokens. Check error files separately. A basic script/markup screen precedes independent Luna review. Both passes use the same model and can make correlated errors. Audit draft joined to seed on id before promotion. Set verdict to 'rejected' for unsuitable rows in the plan. Rejected and invalid rows are retained for audit. The following local operation copies the base, inserts only accepted records with new negative IDs, stores origin metadata in enrichment, checks SQLite integrity and refuses existing destinations. It never uploads or changes a production pin.

```sh
python -m scripts.lexicon.enrich publish "$p" "$base" work/enrichment/candidate.sqlite
```

Pricing uses sampled serialized request bodies with o200k_base as a proxy. It allows 8, 16 or 32 tokens per gloss in both the generated response and subsequent review input. Both passes include estimated JSON overhead. Costs assume all drafts reach review, reasoning disabled, no retries, no cache discount and standard US Batch pricing of $0.05 per million input and $0.25 per million output tokens. Recheck https://developers.openai.com/api/docs/models/gpt-6-luna before paid runs. No Modal inference is involved.

## Eight-language hybrid Batch run

Use scripts.lexicon.enrich_run for the structured review path. The older enrich export --verify command uses a different schema. The pinned run at work/enrichment/hybrid-v1 has already completed prepare and the draft export. No network request happens during those operations. A new run can use a fresh directory and a plan generated with enrich plan from the same V3 base, PUD folder and catalog counts. The hybrid scope selects common senses when the lemma and POS occur in PUD, in two books or at least five times in the catalog.

Run from the repository root with the Babeling Python environment. Check the provider's queued token allowance before submitting. Each submit sends one paid file. Use the numbered directories listed in the wave manifest. Only submit after run authorization.

```sh
RUN=work/enrichment/hybrid-v1
python -m scripts.lexicon.enrich_run status "$RUN"
python -m scripts.lexicon.enrich_run submit "$RUN" --wave draft --shard 0000
python -m scripts.lexicon.enrich_run collect "$RUN" --wave draft
python -m scripts.lexicon.enrich_run ingest "$RUN" --wave draft
```

Check the first file's actual usage and outputs before scaling. Complete all files within the account queue allowance. Never duplicate a live wave. If batch.id exists but is empty, reconcile the upload and batch with the provider before retrying. Once all jobs in a wave are terminal, collect and ingest again. For missing responses, use export with the same stage and a fresh wave name, e.g. draft-retry1. Only missing work is exported. A malformed response stops the shard transaction for investigation. Preserve raw results and isolate malformed lines before replaying successful ones.

After all draft responses are accounted for, export --stage strict --wave strict and repeat the submit, collect, ingest sequence. Then export --stage contrast --wave contrast and repeat. The second review only sees strict approvals. SENSE, FORM, CHECK and UNSUPPORTED are held. A secondary VAGUE alone does not override strict approval. Review the audit trail before creating a local candidate with scripts.lexicon.enrich publish. Publication requires complete decisions and the matching base. No command deploys the dictionary.

Use the recovery view in run.sqlite for deferred work. Key any new attempt by the base digest, seed id, target and attempt number. Join audit on id and target for the original structured output and request id. Read from a snapshot or short read transaction and write recovery to a separate database. Preserve the original draft. Recheck regenerated entries through both gates and merge separately after verification.

The cost projection uses the stored 56-direction pilot and the draft manifest. Run outputs/enrichment-ready/price.py with the repository root, outputs/verify-trials and outputs/verify-56 on PYTHONPATH to reproduce it.

## Live run below 75% coverage

The paid run uses work/enrichment/level75 exclusively. selection.json records the frozen 32 directions. The 56-direction hybrid-v1 preview is separate and should stay unsent for this run.

From the repository root, run ./scripts/watch_enrichment.py for a read-only display or add --once. It reads local snapshots from the detached babel-level75 screen worker. Closing the watcher does not affect paid work. The worker polls every 90 seconds between passes, with at most six active batches. The display estimates charges from imported token receipts only. Inspect work/enrichment/level75/worker.log for exceptions.

If the Mac restarts or the worker stops, first inspect the log and batch IDs. Reconcile any empty batch.id with the provider before restarting. Resume the existing run with the original API credentials using screen -dmS babel-level75 "$PWD/scripts/level75-start.sh" from the repository root. Do not rerun preparation. Creating work/enrichment/level75/PAUSE pauses new submissions at the next check without cancelling jobs already submitted. Removing the file permits further submissions.

While work/enrichment/level75/HOLD_AFTER_STRICT exists, the worker exits after the strict review without submitting the contrast review. Run `python -m scripts.lexicon.strict_sample` to write outputs/enrichment-level75/strict-sample.csv with up to 10 approvals and 5 rejections per direction. To continue, remove the file and restart the worker.

Successful completion writes work/enrichment/level75/finished after the completeness check. Preserve the database and audit records. Publication and regeneration of held entries are separate operations.

## Recovery after the 75% run

Use the same Python environment from the repository root. A preview reads a consistent snapshot without changing the running job. The replay uses temporary storage and synthetic replies; it makes no model calls.

```sh
python -m scripts.lexicon.recovery_replay work/enrichment/level75
python -m scripts.lexicon.recovery preview work/enrichment/recovery-sample
python -m scripts.lexicon.recovery status work/enrichment/recovery-sample
```

After all original decisions are final, use a **new** directory once for the full attempt. Never reuse a preview. Preparation is offline. The live command submits paid Luna batches and resumes the same directory if interrupted. Use the same credentials as the original run and the same batch reconciliation procedure for ambiguous batch.id files. Reusing this directory avoids duplicate attempts. The runner stops before merge.

```sh
R=work/enrichment/level75-recovery
python -m scripts.lexicon.recovery prepare "$R"
python -m scripts.lexicon.recovery status "$R"
# Paid, only after authorization
python -u -m scripts.lexicon.recovery run "$R" --live
# Local merge after inspecting results
python -m scripts.lexicon.recovery merge "$R" --output work/enrichment/level75-merged.sqlite
```

The recovery database keeps one attempt per original sense ID and target, pinned to the original dictionary digest. Only held records enter the snapshot. Whitespace-only corrections skip generation and still require both reviewers. Empty or invalid translations, copied evidence, incomplete names, and sense, form or specificity disagreements get a targeted regeneration. Unsupported evidence, unresolved ambiguity and local grammar flags remain manual. Identical rejected drafts cannot be promoted. Missing transport responses can be re-exported by the worker. Inspect outstanding cases with `SELECT * FROM manual_review ORDER BY freq DESC` and join audit by id and target to see generated text and verdicts.

The merged file is a new staging database. It retains original_audit for promoted entries and merged_recovery for original holds. The first pass and recovery remain separately readable. Check results before using enrich publish with the original base and a fresh destination. No automated deployment occurs.
