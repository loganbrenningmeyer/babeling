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

### Reader alignment

With `npm run dev`, the Python API loads BinaryAlign on your machine the first time a page needs alignment. The default checkpoint is `artifacts/binaryalign/en-all/model-pretrain-step50000.ckpt`. Set `BINARYALIGN_CKPT_PATH` if you keep it elsewhere.

The hosted API image sets `BABELING_ALIGN_BACKEND=modal` and calls the private `babeling-align-cpu-trial` app. For other hosted launchers, set the same variable. Provide workspace access through `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`, and select the deployment’s environment with `MODAL_ENVIRONMENT`.

Once the current page has a translation, the reader starts preparing the following page. It can translate that page while the current page aligns. Each reader schedules one alignment at a time. Hosted alignment uses an 8-core, 8 GiB CPU worker. Turning the page reuses work in progress or the saved result.

To update the Modal worker, activate the Babeling Python environment and run `sh scripts/modal_deploy.sh` from a checkout with the checkpoint.
