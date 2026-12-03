# Compare checkpoints in the Babeling reader

Run from this Babeling checkout on the machine holding the BinaryAlign checkpoints.
Use the Python environment that trained the models. The script imports Babeling's
own inference, tokenization, and API postprocessing from this checkout. It runs
locally on CUDA when available. Pass `--device cpu` or `--device mps` to override.

## Windows setup

From the parent folder of your BinaryAlign repo, check out the evaluation branch:

```powershell
git clone --depth 1 --branch test/reader-checkpoint-comparison https://github.com/loganbrenningmeyer/babeling.git babeling-reader-eval
cd babeling-reader-eval
```

In PowerShell, install the reader dependencies and the same five spaCy models used
by the deployed alignment worker. The training environment supplies PyTorch and
Transformers.

```powershell
python -m pip install matplotlib modal "pydantic>=2"
foreach ($m in @("en_core_web_sm","fr_core_news_sm","es_core_news_sm","it_core_news_sm","de_core_news_sm")) {
    python -m pip install "https://github.com/explosion/spacy-models/releases/download/$m-3.8.0/$m-3.8.0-py3-none-any.whl"
}
```

With BinaryAlign and Babeling checked out side by side, run:

```powershell
python testing/binaryalign/compare_reader_checkpoints.py --current "../binaryalign/runs/all_langs/training/checkpoints/model-pretrain-step50000.ckpt" --candidate "../binaryalign/runs/multilingual_expanded/training/checkpoints/model-pretrain-step50000.ckpt"
```

Change either path to point at the checkpoint on your machine. The default
comparison uses current at 0.025 and candidate at 0.5 and 0.65. For other
candidate settings pass, for example, `--candidate-cutoffs 0.4 0.5 0.65`.
The default output folder is `testing/binaryalign/reader-comparison-output`.

## Reading the output

- **report.md** prints the exact literal, whole-phrase, and correct-blank counts.
  It compares each candidate to deployment, shows how many exact taps the
  reader repairs gained or lost, and gives examples of changed highlights.
- **reader-highlights.png** plots the three exact-highlight rates.
- **directions.csv** breaks down the raw and final results by translation direction
  and tapped pane. **changes.csv** lists changed highlights with the exact word
  indices so repeated words can be distinguished.

Each of the 16 authored sentence groups has English, French, Spanish, Italian
and German versions. For each of 20 directed requests, the script scores
annotated words in both the source and translated pane. Every member of a
marked phrase expects the whole corresponding expression, including separated
words. Some versions deliberately omit a detail to test blank taps.
The same passage contributes multiple related taps. The report resamples entire
passages when calculating uncertainty. These probes measure specific reader
behaviors; a few pages from a book you care about provide a separate check.

The small JSON dictionary fixture contains the Wiktionary verb headwords matched
by Babeling on these fixed sentences. It was derived by running the production
phrase recognizers with every token eligible and the five spaCy 3.8.0 models.
This keeps the PC test independent of the full definitions database. To evaluate
with your own dictionary or after changing the passages or language models, pass
`--dictionary PATH/TO/definitions.sqlite`. The production phrase rules and
selective reverse logic run for both checkpoints.
