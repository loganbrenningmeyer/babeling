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
