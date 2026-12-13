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
