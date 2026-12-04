# Babeling
### Learn any language with any book

Try for free at [babeling.vercel.app](https://babeling.vercel.app)

### Local development

Run `npm run dev` (or `rd` if you have `alias rd='npm run dev'`) from the repo root or `apps/web`. This starts Next.js on port 3000 and the Python API on port 8000. Ctrl+C stops both and closes any tunnel the command opened.

For a new machine:

- Install web dependencies with `npm ci --prefix apps/web` from the repo root.
- Install the API and NLP packages in your Babeling Python environment with `python -m pip install -e ./packages/babeling-nlp -e ./services/api`. The launcher uses an active virtualenv or non-base Conda environment. With Conda available and neither active, it selects the environment named `babeling`. Otherwise it uses `python3`.
- For Railway Postgres, run `railway login` and `railway link` from the repo root, select the intended project and environment, and configure Railway SSH access. Export the app's development settings in your shell, including `NEXT_PUBLIC_API_URL=http://localhost:8000` and a PostgreSQL `DATABASE_URL` with your credentials, database name and host `127.0.0.1:15432` or `localhost:15432`.

When the database URL points at that local port, the API launcher opens the Postgres tunnel or reuses an existing one and waits for a successful database query before starting Uvicorn.

### Speechify pronunciation trial

Export `SPEECHIFY_API_KEY` in the shell that starts the Python API. Run `npm run dev:speechify` and open <http://localhost:3100/library>. The preview API runs on port 8101 and accepts browser requests from port 3100. In the reader, use Listen on a sentence to hear Simba 3.5 with word highlighting, or play a word from the definition card. Voice IDs and locales are in `services/api/src/api/config.py`.

### Reader alignment

With `npm run dev`, the Python API loads BinaryAlign on your machine the first time a page needs alignment. The default checkpoint is `artifacts/binaryalign/en-all/model-pretrain-step50000.ckpt`. Set `BINARYALIGN_CKPT_PATH` if you keep it elsewhere.

The hosted API image sets `BABELING_ALIGN_BACKEND=modal` and calls the private `babeling-align-cpu-trial` app. For other hosted launchers, set the same variable. Provide workspace access through `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`, and select the deployment’s environment with `MODAL_ENVIRONMENT`.

Once the current page has a translation, the reader starts preparing the following page. It can translate that page while the current page aligns. Each reader schedules one alignment at a time. Hosted alignment uses an 8-core, 8 GiB CPU worker. Turning the page reuses work in progress or the saved result.

To update the Modal worker, activate the Babeling Python environment and run `sh scripts/modal_deploy.sh` from a checkout with the checkpoint.

### Build an offline catalog book

From the repository root, activate the Babeling Python environment and set
`GEMINI_API_KEY` and the reader database's `DATABASE_URL`. Supply a UTF-8 text file, EPUB, or PDF and the language of the
text in that particular edition:

```sh
python scripts/build_catalog.py testing/epub/the-little-prince.epub --source en --output work/catalog/the-little-prince
```

Add `--prepare-only` to inspect the extracted book before submitting translations.
EPUB and PDF use the app's importers. Their `layout.json` maps source pages to
catalog pages and preserves the ordered text and illustration blocks. Image-only
pages remain in the layout. Scanned PDFs need an OCR text layer for translation.

The script submits the four other languages to Gemini Batch, polls for completion,
then runs BinaryAlign once for each of the ten language pairs on each page.
Supported originals are `en`, `fr`, `es`, `it`, and `de`. Local alignment uses the
same checkpoint and spaCy models as the development reader. Set
`BABELING_ALIGN_BACKEND=modal` to use the configured private worker instead.

Keep the output directory to resume a stopped build with the same command.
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
