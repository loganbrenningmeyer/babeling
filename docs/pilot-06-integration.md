# Pilot 06 local preview

The default student and its Modal app remain unchanged. From the Babeling root in the babeling environment, pass a UTF-8 AlignRequest on stdin.

```sh
echo '{"src_lang":"en","tgt_lang":"es","paragraphs":[{"par_id":0,"sentences":[{"sent_id":0,"source":"They voted against the proposal.","target":"Votaron en contra de la propuesta."}]}]}' | python scripts/preview_pilot06.py
```

For local API development set these in the API process only, before imports. Restart to change modes.

```sh
export PYTHONUTF8=1
export PYTHONPATH="$PWD/services/api/src:$PWD/packages/babeling-nlp/src:$PWD/packages/binaryalign/src"
export BABELING_ALIGN_BACKEND=local
export BINARYALIGN_READER_MODEL=pilot-06
export BINARYALIGN_CKPT_PATH="$PWD/artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
export BINARYALIGN_READER_DIR="$PWD/artifacts/binaryalign/pilot-06"
export DEFINITIONS_DB_PATH="$PWD/data/definitions.sqlite"
python -m unittest discover -s services/api/tests -p test_pilot06.py
node scripts/test_reader_unit.mjs
```

Use the bundled manifest and reader weights together. The student tensor digest is invariant to removal of optimizer state. A different student checkpoint will fail validation. To return to local student inference set BINARYALIGN_READER_MODEL=student and restart with the epoch-3 checkpoint.

## Storage and behavior

Version 5 identifies pilot-06-251-v1. Version 4 remains reserved for pilot-06-191-v1. Each unit is a complete reciprocal block of page-local IDs. Missing keys indicate a single unaligned token. Only versions 4 and 5 allow expansion back through one partner to recover the same-pane unit. The clicked index stays first for lookup and annotation. Never relabel legacy maps as 4 or 5. Do not run legacy completion or pruning over these groups. The two scoring orders need not agree. Reuse one scored result by swapping panes and directions for a saved page.

The local catalog scorer inherits the same opt-in configuration. The pinned student backfill jobs and paid canary validators are intentionally unchanged. Do not run them for Pilot 06. A later migration needs its own worker identity checks and a separate staging area.

For future remote testing the candidate uses babeling-align-pilot-06-251-t4. The worker and client must select the same mode. The private candidate is deployed under babelingtestuser in main. Its input is sentence text. The catalog batch uses a separate temporary worker for saved word arrays. Reverting the backend does not change already saved pages.


## Published bucket catalog

Run from the Babeling checkout on the Mac with the babeling environment active, Railway linked to production and Modal authenticated as babelingtestuser. The canary uses the API boto3 dependency. The batch packages the same student and Pilot weights as the candidate. No deployment command runs in batch mode.

```sh
bash scripts/catalog_pilot.sh check
bash scripts/catalog_pilot.sh canary
# Paid full build, local output only. Repeat to resume.
caffeinate -i bash scripts/catalog_pilot.sh full
```

The source is the published `copies/2026-12-12-01/reader` release. Every run compares Railway pins to `~/Documents/Babeling Catalog/2026-12-12/reader/releases.json` and checks manifest and page hashes against those pins. The canary also downloads page 13 from Alice, Cyrano, Die Verwandlung, Don Quijote and I Promessi Sposi. It exercises the bucket reader in both directions. Completed pages are reused after checksum and structure validation. To deliberately recompute one page, move its local .receipt aside with the job stopped. Keep one writer per output directory.

The full command uses up to eight T4 workers. The canary queues at most four concurrent calls. Avoid overlapping the full run with other large GPU jobs. Only saved sentence word lists go to the scorer. It produces local files under `~/Documents/Babeling Catalog/candidates/pilot-06-251-v1/<source hash>/reader`. Blank pages, images and covers still reference the original objects. Keep those objects available. Only new page blobs and book manifests belong in a future upload. Never upload receipts or publish an incomplete run.

Guest and saved catalog reads use the same verified bucket page even if PostgreSQL contains older links. Saved personal translations still take precedence. The database supplies the fallback for an unavailable or mismatched release. Shared editorial corrections must be included in a published release. Editing only a database alignment will leave the bucket version visible.

Before switching traffic, compare shared SQL alignment data with the original snapshot and reconcile any intervening corrections. Compare source.json to the then-live release pins, upload to the inactive candidate keys, verify every checksum from storage, and test version 5 highlights, personal translations and SQL fallback through the reader. Only after approval switch CATALOG_BUCKET_RELEASES to the new releases.json. Restore source.json to roll back. The batch does not change serving configuration or existing uploads.

## Fresh EPUB expansion

Use `scripts/expand_catalog.py` for the staged 40-title selection. It explicitly resolves the private Pilot deployment on the babelingtestuser profile in main. The separate `catalog_pilot.sh full` job consumes existing reader tokens. It cannot prepare new EPUBs. The generic student backfill and unconfigured parallel commands do not enforce the expansion checks.

From the repository root with the babeling environment active, run the read-only provider check with `bash scripts/expand_catalog.sh preflight`. This rewrites the local unstarted plan. Rebuild sources separately if parsing, boundaries, print maps or the prompt changed. Compare manifests and layout before replacing staged files. The preflight verifies saved requests and images but does not parse every EPUB again.

Only the explicit `run` action incurs provider work. Before launching, check the remaining workspace balance after any concurrent jobs. The billing guard sees aggregate delayed usage. The launch compares the frozen plan, hashes the serving task's checkpoint, reader and code, and requires a Pilot canary before Luna submission. A mismatch stops submission. Text scoring and repair must return pilot-06-251-v1 and version 5. Review holds and rehearse bucket packaging, bidirectional reading and print navigation before publication. This launcher creates local candidates only.

Use `bash scripts/expand_catalog.sh test-pilot` to verify local scoring without inheriting a legacy checkpoint override. The wrapper scopes the Pilot student and reader paths to one process. For an authorized paid launch, use `caffeinate -i bash scripts/expand_catalog.sh run >> work/expansion40/run.log 2>&1`. Watch with `python scripts/watch_catalog.py --expansion`.

The existing-title overlay publisher assumes existing database identities. New titles need a separate release rehearsal that provisions edition metadata, checks every direction against the reader, and extends the current Railway bucket pins without changing existing titles. Do not use the standalone SQL import as the production publisher.
