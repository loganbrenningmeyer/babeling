# Translation-only catalog expansion

Run from the project root in the Babeling Python environment with the checkout packages and prompts. The Mac runner uses an exclusive lock. Plans and job data stay in `work/catalog-eight`. Keep that directory across runs. A new base has an independent spending ledger.

```sh
export PYTHONPATH="$PWD/scripts:$PWD/packages/binaryalign/src:$PWD/packages/babeling-nlp/src:$PWD/services/api/src"
export BABELING_PROMPTS_DIR="$PWD/services/api/prompts"
python scripts/catalog_eight.py status
python scripts/catalog_eight.py plan --scope pilot
python scripts/catalog_eight.py plan --scope full
python outputs/catalog-eight/forecast.py
```

Planning is offline. It reads the local catalog mirror pin from `~/.config/babeling/catalog-mirror`, verifies compressed pages and manifests, and uses Core and Short reads from the roster. The checkout needs the matching `work/content-live/plans.json` for page exclusions and hidden paragraph indices. Each row pins the original page key and checksum. Original paragraph and sentence IDs can have gaps. Preserve them in the alignment exporter. The frozen editions and their existing links remain in the mirror. The plan and new translations alone are insufficient for all-pairs alignment.

## Paid operations

`submit --scope pilot --limit 15` submits up to fifteen unreserved page translations. The initial pilot was already submitted. Use `status` to see local reservations. The full scope shares those reservations. For an authorized expansion, each `submit --scope full --limit N` submits at most N new requests in a single batch. It advances to new work on every invocation. There is no automatic full run. The request cap does not cap dollar spending.

`collect --job BATCH_ID` checks one batch, keeping raw results and per-key structural holds. Repeat until terminal. `review --job BATCH_ID --limit N` enables up to N standard Luna editorial requests for that job, counting prior cached reviews. With zero or no limit it stops before an uncached paid review. Contextual checks can hold a draft. These single-job commands do not perform automatic repair. Use the separate full-run worker below for that workflow. Accepted editions are under `editions/BOOK/pages/NNNNN/LANG.json`. The result, review, source and request files under `jobs/HASH` provide the provenance for each edition. Replaying collection or review preserves completed work.

If the process stops after uploading an input file but before persisting the batch ID, `status` reports its file ID. Match it against the provider batch list and use `reconcile --job BATCH_ID`. The runner verifies the file ID before attaching it. Investigate unsubmitted, expired, failed and held keys separately. Reservations intentionally prevent duplicate charging. Keep the manifest, raw responses and ledger together.

No action starts Modal, GPU alignment, database writes or publication.

The full-run worker has taken over the pilot. Do not run both collectors together. For the original standalone trial, `python outputs/catalog-eight/finish_pilot.py` follows only its recorded batch ID, fetches results, checks drafts and updates the local report. It caps additional editorial requests at 15 across the job. It exits after collection and review or after 25 hours. Rerunning it reuses saved results. See `work/catalog-eight/pilot.log` for local progress.

## Automated review of the December 21 expansion

The Mac worker owns collection for the previously submitted pilot and full jobs. The authorized run uses `--submit-remaining` to add unreserved requests as batches finish. It keeps at most 33,015 requests active. A capacity failure is retried only after confirming that the provider rejected the whole batch with zero work. The previous job and corresponding error are retained under `rejected/`. Without that flag, the worker only collects, reviews and repairs reserved translations. It uses paid standard Luna calls for editorial checks and targeted repairs. It can also regenerate missing, expired or malformed individual outputs once at standard rates. There is no global dollar cap. A repair must pass whole-page validation. Blocked or unresolved pages are held outside the approved editions. Raw output and receipts stay under the local jobs directory.

Run `./scripts/watch_translations.py` for a read-only terminal dashboard. Use `--once` for a snapshot or `--interval 30` to refresh every 30 seconds. Ctrl+C exits only the dashboard.

Read latest totals in `work/catalog-eight/progress.json`, manual cases in `work/catalog-eight/holds.json` and activity in `work/catalog-eight/finish.log`. The totals update on each polling cycle. Reserved keys include any batches awaiting a capacity retry. Estimated spend covers collected batch usage and recorded decisions. Completion means every planned key has an approval or a hold. Other batch failures and cancellations require investigation. The GPU exporter requires approvals for every key.

To resume after a reboot, use the same Python environment, credentials and checkout from the project root. The worker takes a singleton lock and verifies the fixed plan, edition checksums and reservations. Replays use cached standard responses. Do not run the legacy single-job review over repaired jobs.

```sh
caffeinate -i python -u scripts/finish_catalog_eight.py --submit-remaining --plan-sha 707e859ee549d019f935fdeb277308bf3ea561a6142cf69e9053198b15add4b2 >>work/catalog-eight/finish.log 2>&1
```

## Offline alignment

Use the same checkout environment as above. Run these on the Mac.

```sh
python scripts/export_catalog_gpu.py smoke
python scripts/export_catalog_gpu.py pilot --inspect
python scripts/export_catalog_gpu.py full --inspect
```

The smoke scope is the independently tested Alice excerpt. The other scopes require every new translation to have passed review against that exact source, model and prompt. Omit --inspect when the scope has no missing approvals. Transfer work/catalog-gpu/runtime, README.txt, smoke and results-cpu once. Transfer pilot and full directories after their respective exports. The pinned weights and tokenizer come from the local checkpoint and Hugging Face cache. No credentials or database files belong in the transfer.

Run the WSL commands in [the package instructions](../work/catalog-gpu/README.txt). Each shard freezes word arrays, whitespace and exclusive sentence ends. The slots array maps each sentence to the original paragraph and sentence IDs. The five existing panes include originalStarts to reverse compaction across hidden paragraphs. Each new pair stores unique [left, right] word indices into the visible panes. Reverse lookups transpose these edges. English and Arabic paired with Japanese use reciprocal student groups. Other pairs use Pilot 06. Review empty links and groups larger than six before any catalog merge. A complete progress file records scoring completion only. Publication requires a separate importer and review.

Use a new output directory after a runtime or data change. Checkpoint receipts are committed last. If an interrupted write leaves no receipt, the next run regenerates that page. A bad checksum stops the run so the damaged file can be investigated. Keep the original dataset and results together. Verify transferred CUDA outputs with the same runner and default device setting plus --verify. That path checks checksums and link structure without loading CUDA.


## Brazilian Portuguese

The isolated plan, reservations, receipts, editions and holds live in `work/catalog-portuguese`. Use the checkout environment above with the Portuguese beta and local dependencies enabled. The original 3-target worker continues to use its own ledger. Never reuse the pilot experiment directory.

Offline preparation and status only

```sh
export BABELING_PORTUGUESE_BETA=1
export PYTHONPATH="$PWD/work/portuguese-reader/deps:$PYTHONPATH"
python scripts/catalog_eight.py plan --portuguese --scope full
python scripts/catalog_eight.py status --portuguese
```

Run `./scripts/watch_translations.py --both` to monitor both ledgers. Each group has its own worker status, batch counts, validation progress, holds and cost estimate. Portuguese shows STAGED until startup. Press r to refresh or q to leave the dashboard.

Run `./scripts/run_catalog_portuguese.sh` for an offline plan and reservation check. After approval, `./scripts/run_catalog_portuguese.sh --start` starts or resumes the foreground worker and appends to `work/catalog-portuguese/finish.log`. Set BABELING_PYTHON to override the local Babeling interpreter. The Portuguese worker refills up to 5,000 outstanding requests in chunks of at most 1,000. The ceiling applies only to this ledger. Other jobs share provider capacity. Empty capacity rejections are retried automatically.

For an authorized paid run, use the full worker with `--portuguese --plan-sha <sha256 from the Portuguese full manifest> --submit-remaining`. The Portuguese flag selects its own lock and ledger. Collection and review can still incur standard API charges without the submission flag. The bounded manual review command also supports Portuguese. Use `./scripts/watch_translations.py --portuguese` once collection starts.

Portuguese uses the same validation, targeted review, repair and hold rules as Arabic, Japanese and Korean. Clean drafts need no separate editorial audit. The worker verifies the Portuguese prompt digest and approved edition checksums. The offline GPU package still targets the prior eight languages.

## Publishing the new editions

`scripts/publish_languages.py` adds Arabic, Japanese, Korean and Brazilian Portuguese editions to books that are already published. It reads the alignment dataset and results in `work/catalog-gpu-9` and the release mirror they were made from. It changes no existing document, page or translation.

```sh
python scripts/publish_languages.py --database-url "$URL" --book alice-in-wonderland
python scripts/publish_languages.py --database-url "$URL" --all --apply
```

Without `--apply` everything is rolled back. A database named `railway` or on port 15432 also needs `--production`. Each book is one transaction, and running it again adds nothing. `--titles` takes `{"book": {"ja": "title"}}`. Without it the new editions use the original title.

The API must include the change that reads added languages from SQL before anything is published.

### Bucket releases with the new editions

`scripts/build_language_releases.py --database-url URL --book BOOK` writes nine-language page files, a manifest and `releases.json` under `work/catalog-releases-9/`. The database must already hold the new editions, because release pages name their IDs. It is only read, and nothing is uploaded or activated.

A release pin lists its `languages`. The reader takes Arabic, Japanese, Korean and Portuguese pairs from a release only when the pin lists them, and from SQL otherwise. Activating a release also means setting `catalog_books.catalog_release` to its identity.

Pages are written in version 2 by default, which stores each distinct pane and text once. `catalog_bucket.expand_page` returns any page in the version 1 layout, and the reader accepts both. Deploy that reader before activating a version 2 release. `--page-version 1` writes the old layout.

### Publishing with the links in the bucket

`publish_languages.py` defaults to `--links release`. It writes the editions and only the translation rows that pair the original language, marked `{"storedIn": "release"}` instead of word links. It registers no language pairs, so readers cannot see the new languages yet. `--links sql` keeps the earlier self-contained behavior.

1. Publish with `--apply`. New pages get their IDs here, so releases built from another database cannot be used.
2. Build the releases from that same database with `build_language_releases.py --all --jobs 6`.
3. Run `upload_releases.py catalog releases.json`, first without and then with `--apply --bucket NAME`. It sends only missing objects, never replaces one and resumes after an interruption.
4. Deploy the new reader with the old pins in `CATALOG_BUCKET_RELEASES` and the new ones in `CATALOG_BUCKET_TRANSITION`, and with the four language switches on in both the API and the web app. Reading continues from the current release.
5. Run `publish_languages.py --database-url URL --all --activate releases.json --apply`. In one transaction per book it switches `catalog_release`, registers the pairs and moves the book's `catalog_spelling` rows to the new release. Without that last step modern spelling would switch off without an error, because each row names the release it was checked against.

To undo a book, set `catalog_release` back to `replaces.release`, delete its pairs with an added language, and set `release_sha` in `catalog_spelling` from the pin's `sha256` back to `replaces.sha256`, in one transaction.

`publish_languages.py` and the builder read two datasets by default: the full run, and `work/catalog-grimms-opening/gpu` with pages 1 and 3 of *Grimms Märchen*. A hidden-page list from an older edition had left those two out. Publishing refuses any visible page that has text and no translation.

A server without the new pin answers 503 for the new pairs, never an empty translation. Blank pages still load.

