# Babeling
### Learn any language with any book

Try for free at [babeling.vercel.app](https://babeling.vercel.app)

### Local development

Run `npm run dev` (or `rd` if you have `alias rd='npm run dev'`) from the repo root or `apps/web`. This starts Next.js on port 3000 and the Python API on port 8000. Ctrl+C stops both and closes any tunnel the command opened.

For a new machine:

- Install web dependencies with `npm ci --prefix apps/web` from the repo root.
- Install the API and NLP packages in your Babeling Python environment with `python -m pip install -e ./packages/babeling-nlp -e ./services/api`. The launcher uses an active virtualenv or non-base Conda environment. With Conda available and neither active, it selects the environment named `babeling`. Otherwise it uses `python3`.
- For Railway Postgres, run `railway login` and `railway link` from the repo root, select the intended project and environment, and configure Railway SSH access. Export the app's development settings in your shell, including `NEXT_PUBLIC_API_URL=http://localhost:8000` and a PostgreSQL `DATABASE_URL` with your credentials, database name and host `127.0.0.1:15432` or `localhost:15432`.

When the database URL points at that local port, the API launcher opens the Postgres tunnel or reuses an existing one and waits for a successful database query before starting Uvicorn. If another process holds that port and the database check fails, the launcher opens a fresh tunnel on an available port and passes its URL to the API.

### Speechify pronunciation trial

Install `ffmpeg` for local dictionary-word playback. The API uses a localized “The word:” lead-in and extracts the selected word using Speechify’s timestamps. Export `SPEECHIFY_API_KEY` in the shell that starts the Python API. Run `npm run dev:speechify` and open <http://localhost:3100/library>. The preview API runs on port 8101 and accepts browser requests from port 3100. In the reader, use Listen on a sentence to hear Simba 3.5 with word highlighting, or play a word from the definition card. Voice IDs and locales are in `services/api/src/api/config.py`.

### Reader translation

Set `OPENAI_API_KEY` on the Python API for new page translations. Babeling uses `gpt-6-luna` with low reasoning and one required output field per source sentence. Definition cards also use Luna Low with two language-keyed examples. Set `GEMINI_API_KEY` for the fallback when Luna returns an incomplete or malformed card.

### Reader alignment

Local development and the hosted API use the private Modal T4 worker by default. Run `npm run dev` for Modal or `BABELING_ALIGN_BACKEND=local npm run dev` to test inference on your machine. Restart the dev command when changing the setting. For local inference, the default checkpoint is `artifacts/binaryalign/en-all/model-pretrain-step50000.ckpt`; override its path with `BINARYALIGN_CKPT_PATH`.

The Python API accepts `BABELING_ALIGN_BACKEND=modal` or `local`. For Modal, use an authenticated workspace profile or provide `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`. Select the deployment environment with `MODAL_ENVIRONMENT` if needed. The T4 worker runs the distilled BinaryAlign student in `babeling-align-student-t4`.

The student scores full sentence pairs through 512 combined subwords, including special tokens. Above 512 it starts with nearby overlapping whole-word windows and widens the search for poorly covered spans. The reader and catalog repair use the same scorer and retain the original word IDs. The worker batches by input length and limits attention padding for long pairs.

Once the current page has a translation, the reader starts preparing the following page. It can translate that page while the current page aligns. Each reader schedules one alignment at a time. Turning the page reuses work in progress or the saved result.

To update the Modal worker, activate the Babeling Python environment and run `sh scripts/modal_deploy.sh` from a checkout with the checkpoint.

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

From the repository root, place the named source files under `work/launch-inputs/` or supply `--inputs DIR`. The staged Perrault text contains the eight French prose tales from Gutenberg 33931, and the Grimm text uses the selected German collection in Gutenberg 77905. Use this offline command to paginate, validate the selection, prepare the source editions and see the remaining workload:

```sh
python scripts/parallel_catalog.py
```

For a paid run after selecting the student, deploy it on T4 under a **distinct versioned app name** exposing `AlignService.align(payload)` with the reader's existing `ModelAlignment` response (including selective reverse candidates). Keep that deployment fixed for the build. Set `STUDENT_MODAL_APP` to its deployed name and use:

```sh
python scripts/parallel_catalog.py --run --modal-app "$STUDENT_MODAL_APP" --workers 4
```

The run needs an OpenAI API key and an authenticated Modal profile. Use `--modal-environment` to select a different environment. Translation batches contain at most 100 page translations. The coordinator submits chunks across books, polls completion, and sends each translated book's missing page-pairs to the shared worker pool. Modal decides how many containers serve those calls. The default queue budget of 18 million uses the serialized request size in UTF-8 bytes as a conservative input-token estimate; lower it when other jobs share the organization's quota. Files under `--output` (default `work/launch-catalog`) preserve active Batch IDs, completed editions and pair results. Rerun the same command after interruption. Use a fresh output directory for another alignment deployment.

The terminal shows elapsed time for the current invocation, completed books, and translated and aligned page-pairs for each title. Counts include files saved by previous runs. The active batch column shows how many submitted requests OpenAI reports completed at the last poll. Translations count toward the saved total after the runner downloads and validates them. The display refreshes every second in a full-height terminal. Short terminals and redirected logs receive snapshots every 30 seconds and at exit.

A finished book has a `complete.json` marker. To import that book, use the single-book builder's `--import-only` option with its original file, language, and bundle directory.

### Audit and repair a catalog build

Run the audit during or after a build. Pass the catalog directory to scan every book, or pass one book's output directory to restrict the run.

```sh
python scripts/repair_catalog.py work/launch-catalog --report work/catalog-audit.json
```

The audit reads saved files and reports copied sentences across adjacent translation entries, invalid or missing alignment files, stretches with no word links, and sentence pairs over the old 256-subword limit. Files that the active build has yet to produce count as pending. The report lists which language pairs need to be rebuilt when a translation changes.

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
