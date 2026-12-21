# Babeling
### Learn any language with any book

Try for free at [babeling.vercel.app](https://babeling.vercel.app)

### Local development

Run `npm run dev` (or `rd` if you have `alias rd='npm run dev'`) from the repo root or `apps/web`. This starts Next.js on port 3000 and the Python API on port 8000. Ctrl+C stops both and closes any tunnel the command opened.

For a new machine:

- Install web dependencies with `npm ci --prefix apps/web` from the repo root.
- Install the API and NLP packages in your Babeling Python environment with `python -m pip install -e ./packages/babeling-nlp -e ./services/api`. The launcher uses an active virtualenv or non-base Conda environment. With Conda available and neither active, it selects the environment named `babeling`. Otherwise it uses `python3`.
- For Railway Postgres, run `railway login` and `railway link` from the repo root, select the intended project and environment, and configure Railway SSH access. Export the app's development settings in your shell, including `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` and a PostgreSQL `DATABASE_URL` with your credentials, database name and host `127.0.0.1:15432` or `localhost:15432`.

When the database URL points at that local port, the API launcher opens the Postgres tunnel or reuses an existing one and waits for a successful database query before starting Uvicorn. If another process holds that port and the database check fails, the launcher opens a fresh tunnel on an available port and passes its URL to the API.

### Debug production Clerk locally on macOS

With the live Clerk keys, issuer `https://clerk.babeling.app`, its `/.well-known/jwks.json` URL and audience `babeling-api` loaded in your shell, run `npm run dev:prod-auth`. Open `https://local.babeling.app` using VS Code’s **Browser: Open Integrated Browser** command. The local **Babeling • Production Clerk** launch configuration starts the task and opens the integrated browser with F5 when installed.

The launcher adds a loopback entry to /etc/hosts and trusts a self-signed TLS certificate for this hostname in your login keychain. It asks for macOS authorization to bind port 443 and drops privileges before relaying traffic to Next.js on 3443. The API listens on 8102. Stop the task with Ctrl+C. Account and database changes persist. Normal dev on localhost needs development keys.

### Browse the database

Run `npm run db` from the repository root in the production Clerk environment used by `npm run dev:prod-auth`. Accounts shows database readers matching live Clerk IDs at startup. Restart to pick up Clerk changes. The local VS Code extension in `scripts/db-browser` opens the viewer in the integrated browser. To install on another machine, run `npx @vscode/vsce package --allow-missing-repository --skip-license --no-dependencies -o /tmp/babeling-db.vsix && code --install-extension /tmp/babeling-db.vsix` from that directory, then reload the workspace. Keep the terminal link secret and stop the viewer with Ctrl+C. The viewer uses `DATABASE_URL`, including the Railway tunnel when configured. **Deletions affect the connected database immediately.**

Open **Accounts → Open → Vocabulary** to delete one word or reset all words in a source language. Search only filters the table. **Library → Remove** clears membership, progress and personal translations for that reader while preserving vocabulary and shared documents. **Progress** clears one reading direction. Deleting an app account leaves the Clerk identity intact. **Documents** is a read-only inventory of stored pages, translation counts and published catalog languages. Refresh existing reader tabs after changes.

Open **Catalog → Edit cover** to compare a new JPEG, PNG or WebP with the stored cover. Search by title in any edition, author or catalog ID. **Save cover** updates all current language editions in the connected database. Refresh Browse and Library to see the change. Use a still image up to 10 MB and 25 megapixels. The viewer saves a WebP copy within 1600 × 2400 pixels while preserving proportions. Repository artwork and the cover manifest stay unchanged, so republishing or running the editorial cover backfill can replace this edit.

### Gutenberg book search

Find a Book reads a SQLite index of Gutenberg’s bulk RDF catalog. Build the local index with `python3 scripts/build_gutenberg_search.py`. The default development file is `services/api/.local/gutenberg.sqlite`. Set `GUTENBERG_CATALOG_PATH` to an absolute path to use a different file for both the builder and the API.

The Railway API image defaults to `/mnt/data/gutenberg.sqlite` on the existing volume. Its entrypoint checks at startup and hourly while running. A missing or week-old catalog triggers a background build. The builder locks the refresh, checks free space and validates the staged database before publishing it. Search continues using the previous snapshot during refresh. On a first deployment, wait for `/gutenberg-catalog?search=monde%20verne&languages=fr` to return book 800 before switching the web client. To force a refresh inside the deployed container, run `python /app/scripts/build_gutenberg_search.py`.

### Speechify pronunciation trial

Install `ffmpeg` for local dictionary-word playback. The API uses a localized “The word:” lead-in and extracts the selected word using Speechify’s timestamps. Export `SPEECHIFY_API_KEY` in the shell that starts the Python API. Run `npm run dev:speechify` and open <http://localhost:3100/library>. The preview API runs on port 8101 and accepts browser requests from port 3100. In the reader, use Listen on a sentence to hear Simba 3.5 with word highlighting, or play a word from the definition card. Voice IDs and locales are in `services/api/src/api/config.py`.

### Reader translation

The December 11 catalog migration published repaired editions. Production uploads still use the earlier spaCy splitter and the keyed-translation retry. Fresh catalog builds from this checkout apply the newer punctuation and citation checks before assigning sentence IDs. Catalog collection can also repair flagged passages, revalidate translations and queue sparse alignments for review. The targeted edits to existing books are release data. See the [upload request builder](services/api/src/api/services/translation_pipeline.py) and [catalog collector](scripts/build_catalog.py) for the two entry points.

Set `OPENAI_API_KEY` on the Python API for new page translations. Babeling uses `gpt-6-luna` with low reasoning and one required output field per source sentence. Definition cards also use Luna Low with two language-keyed examples. Set `GEMINI_API_KEY` for the fallback when Luna returns an incomplete or malformed card.

### Reader alignment

Local development and the hosted API use the private Modal T4 worker by default. Run `npm run dev` for Modal or `BABELING_ALIGN_BACKEND=local npm run dev` to test inference on your machine. Restart the dev command when changing the setting. For local inference, the default checkpoint is `artifacts/binaryalign/en-all/model-pretrain-step50000.ckpt`; override its path with `BINARYALIGN_CKPT_PATH`.

The Python API accepts `BABELING_ALIGN_BACKEND=modal` or `local`. For Modal, use an authenticated workspace profile or provide `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`. Select the deployment environment with `MODAL_ENVIRONMENT` if needed. The T4 worker runs the distilled BinaryAlign student in `babeling-align-student-t4`.

The student scores full sentence pairs through 512 combined subwords, including special tokens. Above 512 it starts with nearby overlapping whole-word windows and widens the search for poorly covered spans. The reader and catalog repair use the same scorer and retain the original word IDs. The worker batches by input length and limits attention padding for long pairs.

Once the current page has a translation, the reader starts preparing the following page. It can translate that page while the current page aligns. Each reader schedules one alignment at a time. Turning the page reuses work in progress or the saved result.

To update the Modal worker, activate the Babeling Python environment and run `sh scripts/modal_deploy.sh` from a checkout with the checkpoint. The deploy script uses the distilled word-pair student by default and checks its architecture before uploading. To select another student checkpoint for deployment, set `BABELING_DEPLOY_CHECKPOINT`.

### Build an offline catalog book

From the repository root, activate the Babeling Python environment and set
`OPENAI_API_KEY` and the reader database's `DATABASE_URL`. Supply a UTF-8 text file, EPUB, or PDF and the language of the
text in that particular edition:

```sh
python scripts/build_catalog.py /path/to/your-book.epub --source en --output work/catalog/your-book
```

Add `--prepare-only` to inspect the extracted book before submitting translations.
EPUB and PDF use the app's importers. Their `layout.json` maps source pages to
catalog pages and preserves the ordered text and illustration blocks. Image-only
pages remain in the layout. Scanned PDFs need an OCR text layer for translation.

The script submits the four other languages to OpenAI Batch, polls for completion,
then runs BinaryAlign once for each of the ten language pairs on each page.
Supported originals are `en`, `fr`, `es`, `it`, and `de`. Catalog alignment uses the same backend selection as the reader. Set
`BABELING_ALIGN_BACKEND=local` to run the checkpoint on your machine.

Keep the output directory to resume a stopped build with the same command. A preexisting Gemini manifest resumes with its original model and requires `GEMINI_API_KEY` for unfinished translations.
Batch jobs can take hours. Each numbered directory under `pages/` holds five
language files with corresponding paragraph and sentence IDs, plus ten
`source-target.json` alignment files in the reader's saved format. Each pair
file includes both word-link maps. `manifest.json` records pair orientations.
`complete.json` marks a finished disk bundle. The script then imports five
source-language editions and their four target languages into the reader's PostgreSQL
tables in one transaction and prints the document IDs after commit. Existing shared
translations and personal retranslations are preserved. A matching source upload can
reuse the original library entry. New editions can be added to a particular library
with `--user-id N`, where N is that account's numeric `app_users.id`.

Use `--files-only` to build without a database connection. To import a completed
bundle, repeat its command with `--import-only`. This also retries a failed database
import without calling translation or alignment providers.

### Parallel launch catalog

The launch selection in [scripts/launch_catalog.json](scripts/launch_catalog.json) lists the source edition and requested target languages for each of the 20 books. Each original–target pair produces links for reading in either direction. The coordinator writes reader bundles locally; importing them into the database is a separate step.

From the repository root, place the named source files under `work/launch-inputs/` or supply `--inputs DIR`. New curated builds use EPUBs. Record an `epub_unavailable_reason` in the selection for a title that needs another format. Existing TXT bundles resume and import with their recorded `legacy_file`. Prepare EPUB replacements in a separate output directory. The Perrault EPUB should contain the selected eight French prose tales from Gutenberg 33931. The Grimm edition is Gutenberg 77905. Use this offline command to paginate, validate the selection, prepare the source editions and see the remaining workload:

```sh
python scripts/parallel_catalog.py
```

For a paid run after selecting the student, deploy it on T4 under a **distinct versioned app name** exposing `AlignService.align(payload)` with the reader's existing `ModelAlignment` response (including selective reverse candidates). Keep that deployment fixed for the build. Set `STUDENT_MODAL_APP` to its deployed name and use:

```sh
python scripts/parallel_catalog.py --run --modal-app "$STUDENT_MODAL_APP" --workers 4
```

The run needs an OpenAI API key and an authenticated Modal profile. Use `--modal-environment` to select a different environment. Translation batches contain at most 100 page translations. The coordinator submits chunks across books and starts alignment as soon as a page pair is ready. It retries individual invalid pages while other batches run. Modal serves up to `--workers` concurrent calls from this coordinator. The default `--queue-tokens 18000000` estimates one input token per three serialized UTF-8 bytes, allowing headroom against the launch pilot's measured average of about 4.4 bytes per token. Lower the budget when other jobs share the quota. The older `--queue-budget` option still takes bytes. If OpenAI rejects work because the token queue is full, the coordinator keeps collecting accepted batches and probes for room with one batch after backoff or a completion. Files under `--output` (default `work/launch-catalog`) preserve active Batch IDs, completed editions and pair results. Rerun the same command after interruption. Use a fresh output directory for another alignment deployment.

The terminal shows elapsed time for the current invocation, completed books, and translated and aligned page-pairs for each title. Counts include files saved by previous runs. The active batch column shows how many submitted requests OpenAI reports completed at the last poll. Translations count toward the saved total after the runner downloads and validates them. The display refreshes every second in a full-height terminal. Short terminals and redirected logs receive snapshots every 30 seconds and at exit.

A finished book has a `complete.json` marker. To import that book, use the single-book builder's `--import-only` option with its original file, language, and bundle directory.

To publish a shared catalog listing, apply `services/api/migrations/006_curated_catalog.sql` to an existing reader database, or initialize a new database with the SQLAlchemy models. Add the title, author and genres to the book's launch catalog entry. Optional `titles` maps edition language codes to localized titles, and `cover_path` identifies a catalog thumbnail. Use the same import command with `--catalog-id` and the stable launch-list ID:

```sh
python scripts/build_catalog.py work/launch-inputs/cuentos-de-la-selva.epub --source es --output work/launch-catalog/cuentos-de-la-selva --import-only --catalog-id cuentos-de-la-selva
```

The transaction publishes the catalog record, edition document IDs and supported language directions together. Omit `--user-id` when seeding the shared catalog.


### Shared editorial covers

Apply `services/api/migrations/008_pair_study_direction.sql` to existing reader databases before starting the API with per-reading orientation support. Existing bookmarks are resolved by their last-read time.

Apply `services/api/migrations/007_editorial_covers.sql` to an existing database before starting the updated API. From the repository root in the API environment, backfill already published editions with:

```sh
PYTHONPATH=services/api/src python scripts/editorial_covers.py
```

The backfill reads the approved WebPs in `apps/web/public/catalog-covers`. Each distinct image is stored once in `editorial_covers`, keyed by its SHA-256. All published language editions of a selected book receive that ID in `documents.editorial_cover_id`. Future catalog imports assign it during publication. Rerunning the backfill is safe. The imported image remains in `documents.cover_image_id` as the fallback when the editorial ID is null. Editorial assets are public.

### Audit and repair a catalog build

Run the audit during or after a build. Pass the catalog directory to scan every book, or pass one book's output directory to restrict the run.

```sh
python scripts/repair_catalog.py work/launch-catalog --report work/catalog-audit.json
```

The audit reads saved files and reports copied sentences across adjacent translation entries, invalid or missing alignment files, and stretches with no word links. Sentence length alone does not trigger rescoring. Files that the active build has yet to produce count as pending. The report lists which language pairs need to be rebuilt when a translation changes.

Once the builder has released its lock, repair completed bundles in place. Start with a single book or use `--limit` to repair a small number of pages first.

```sh
python scripts/repair_catalog.py work/launch-catalog --apply --limit 5 --report work/catalog-repair.json
python scripts/repair_catalog.py work/launch-catalog --apply
```

Alignment repair runs the local student checkpoint. It uses full sentence pairs through 512 combined subwords and overlapping windows for longer pairs. With unchanged text, it fills gaps on the existing word IDs. A translation repair uses paid Luna calls for the affected page and language and regenerates the alignment files that use that edition. Use `--alignment-only` to skip translation calls. Uncertain spans that still have no links are listed for review. Rerun `--apply` to resume an interrupted page.

Run repairs before importing finished bundles. The repair command operates on local files. An already published book requires a separate database update for its readers to receive those fixes.

### Deploy the distilled BinaryAlign student

Place the multilingual-expanded, teacher-weight-0.25 epoch-3 checkpoint at
`artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt` in the checkout
used for deployment. From a Modal-authenticated environment with PyTorch installed, run
`sh scripts/modal_deploy.sh`. The launcher packages the model weights, architecture,
projection width and saved cutoff. For this checkpoint the packaging message should
show 0.725. Check a newly aligned reader page after deployment.

The previous teacher deployment is `babeling-align-cpu-trial`. To roll back to it, point `ALIGN_APP` in `services/api/src/api/modal_worker.py` to that app and redeploy the API.

### Reader dictionary and vocabulary

Use Python 3.11 or newer to run `bash scripts/rebuild_dictionary.sh`. It downloads the five extracts and compiles a verified V3 database under the new build directory at `v3/definitions.sqlite`. The standalone `scripts/wiktionary.py` importer is for inspecting raw editions only.

Set `DEFINITIONS_DB_PATH` to the V3 SQLite file. The API container validates the mounted file at startup and restores the checksum-pinned backup from the private catalog bucket if the file is missing. Apply `services/api/migrations/011_vocabulary_meanings.sql` to existing PostgreSQL databases before deploying the vocabulary API. The web server uses `NEXT_PUBLIC_API_URL` for the API origin and the existing Clerk backend token for reader requests.

For the optional second catalog expansion, set `BABELING_EXPANSION_PROFILE` to the dedicated Modal workspace before running `bash scripts/expand_catalog20b.sh preflight`. The web and API services do not need this setting.
