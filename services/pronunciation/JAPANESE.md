# Japanese Audio First · shared fleet

## Operating the isolated queue

From services/pronunciation use the following commands. Local preparation never submits paid work. The Japanese Python defaults to outputs/ja-pilot/.venv/bin/python. Set JA_PYTHON to an equivalent Python 3.11 installation with the pilot dependencies. The experiment used SudachiPy 0.7.0, sudachidict-core 20261015 and pyopenjtalk-plus 0.4.1.post11.

```bash
./launch.sh ja status
./launch.sh ja preview
./launch.sh ja watch preview --once
```

Use outputs/audio-first-expansion/ja exclusively. The preview, rehearsal and full stages have separate queue.db files, locks, budgets and STOP markers. Rehearsal and full share only Japanese content-addressed masters. The authenticated receiver listens on loopback 57854 with its own optional BABELING_JA_URL. The temporary tunnel is the default. The Japanese snapshot binds source text, target text, sentence identifiers, resolved readings, offsets, both hashed references and transcripts, reading policy, decisions, worker and image. The queue also checks its immutable tables. Archive the whole inactive language directory before replacing a frozen snapshot. Never delete receipts to resume.

Preview reads the shared hashed translation plan and rejects missing pages and translation holds. Inspect readings/draft.jsonl, excluded.json, requests.json and luna-requests.json under that stage's sibling readings directory. Selective Luna uses the existing outputs/audio-first-ja/luna cache. Keep the book glossary, manual and reviewed decisions in outputs/audio-first-ja as described below. If separately authorized, one billable request of up to ten pending sentences can be submitted from services/pronunciation with the following command. Repeat preview to consume results.

```bash
../../outputs/ja-pilot/.venv/bin/python ja_luna.py ../../outputs/audio-first-expansion/ja/readings --cache ../../outputs/audio-first-ja/luna --submit-batches 1
```

Resolve every hold, including oversize readings. Preparation refreshes frozen/draft.jsonl before the first freeze. No broad Luna substitution or automatic reading approval occurs. Non-Japanese forms.json is unused. Identical spoken prompts can share a FLAC. ja_expansion.lookup takes the book, page, paragraph, sentence, character offset and narrator. It reconstructs the same surface/reading asset as ja_catalog.bind while retaining distinct occurrences. Join by these identifiers and validate against the original pane. Never publish by spelling alone. The queue creates no public URLs or reader permissions.

## Japanese image

The old shared digest does not establish the Japanese rendering settings. Keep fleet-image.txt untouched. The local image was built and checked with the following first block. Verify the printed hashes match. Use an approved private registry release process for publication. The published adaptive-5d5f163a9eaf release shares its verified GHCR digest with Korean and Portuguese in ja-image.json and adaptive-image.json. The steps below describe future releases.

```bash
SHA=$(shasum -a 256 worker.py | cut -d' ' -f1)
TAG="ja-${SHA:0:12}"
TARGET="babeling-pronunciation:$TAG" sh build-fleet.sh
docker run --rm --network none --platform linux/amd64 "babeling-pronunciation:$TAG" sha256sum /opt/babeling/worker.py
echo "$SHA"
```

Only after registry publication is authorized, publish the unique tag, confirm its remote digest and record that immutable reference in ja-image.json. Never substitute the local image ID.

```bash
REPO=ghcr.io/loganbrenningmeyer/babeling-pronunciation
docker tag "babeling-pronunciation:$TAG" "$REPO:$TAG"
docker push "$REPO:$TAG"
docker buildx imagetools inspect "$REPO:$TAG"
# Set REMOTE_DIGEST to the confirmed sha256:... registry digest
printf '{"image":"%s@%s","worker_sha256":"%s"}\n' "$REPO" "${REMOTE_DIGEST:?}" "$SHA" > ja-image.json
./launch.sh ja prepare
```

Preparation builds a length-stratified rehearsal including maximum lengths and a separate full queue. Check both stages with status before paying. Wait for the existing two 24-worker campaigns to drain. The shared scheduler checks quota before import and again before start, reserving two slots under the smaller of 50 and the organization limit. At 48 used there is no admission. The provider check is not atomic across controllers.

## Paid stages and offline quality review

Only rehearsal and full allocate GPUs. Obtain separate authorization before each campaign and paid resume. Rehearsal uses one active slot, two candidates and a cumulative $0.50 ceiling. The full mixed queue competes eight candidates for six slots. Both use low priority, speed qualification, competitive replacement, adaptive speed rechecks and the standard mixed-work scheduler. The passage-only 24-worker scaler is incompatible with word jobs. The provisional floors are 30 passage characters/s and 2 words/s. The worker requires Qwen 1.7B, SDPA, cached reference prompts, 0.55 temperature, deterministic seeds, 24 kHz audio and up to 12 items per production batch.

```bash
./launch.sh ja rehearsal
# In another terminal
./launch.sh ja watch rehearsal
# After the controller finishes
./launch.sh ja screen rehearsal
./launch.sh ja review
```

The receiver checks worker identity and generation parameters, audio format, activity, clipping, duration and proximity to the token cap. A failed take gets one isolated alternate with punctuation for words or the selective hiragana prompt for passages. Inspect quarantine WAVs and failures in the stage database. Unresolved waveform failures block screening. Correct the cause and replan if necessary.

Screen runs offline in the existing silma-pilot environment on SHA-verified FLACs. It reuses cached transcripts and writes screen.json. SLPlab is an experimental screen with unresolved commercial rights. Obtain clearance or replace and recalibrate before commercial use. Chien Vu audits independently of retry selection. Review original and alternative audio. The optional local retry command requeues only eligible flagged originals and retains their hashes in prior_ja. It does not rent GPUs. Rerun the corresponding paid command only with approval, then repeat screen and review. To revert a worse retake put the current signature and a mapping of job IDs to retained original SHA values in restore.json under keys signature and originals, then restore and screen again. No automatic publication occurs.

```bash
./launch.sh ja retry rehearsal
# After authorized regeneration, if a prior recording was explicitly selected
./launch.sh ja restore rehearsal
```

Open rehearsal/listen.html and verify flagged originals and retries, references, readings, native pronunciation, accent, sentence endings, pane bindings and both voices. After actual review create signoff.json from signoff-template.json in that directory, preserving the receipt hash and setting only completed checks true. Keep reviewer evidence. No native listener has signed off yet. Any change to recordings or the report requires fresh review.

```bash
./launch.sh ja approve
./launch.sh ja verify
# Only after separate full-run authorization
EXPANSION_BUDGET="${APPROVED_USD:?}" ./launch.sh ja full
./launch.sh ja watch full
./launch.sh ja screen full
```

Use retry or restore with full as needed. Verify full flags and mappings independently before publishing. To drain, touch STOP inside the relevant rehearsal or full folder. After the controller exits use `./launch.sh ja shutdown rehearsal` or `./launch.sh ja shutdown full` to reconcile any open groups. Remove only that STOP when authorized to resume the same stage with its cumulative budget.

See [timing, cost and limit checks](../../outputs/ja-qualification/README.md). The remaining sections document the earlier standalone PC workflow. Commands there run from the repository root and do not launch the shared fleet.

Run from the repository root. No command in the preparation phase submits a paid request. The [CUDA comparison](../../outputs/ja-cuda/index.html) and [results](../../outputs/ja-cuda/summary.txt) cover the selected voices. The two earlier B voices in ja-b and work/narrators do not represent this pair.

## Source-aware rehearsal

The [Simba comparison](../../outputs/ja-vs-simba/README.md) uses Saku on unchanged text and the two approved rehearsal references. Keep Simba as the live default. No catalog command here changes the reader.

Use `plan --luna-selective` for held kanji and a short list of contextual risks. Use `plan --luna` for a broad diagnostic. Both commands rebuild the local draft and manifest. Preserve a previous review snapshot before switching modes. With neither option the original offline rules run. For bilingual mode, missing answers block release. A cache entry binds the prompt, model, exact bilingual text and ordered character spans. Only the affected Japanese text is rewritten for synthesis. The word and passage use the same selected reading. The full prediction serves as an ordering check. It is never sent to the narrator.

```bash
P=outputs/ja-pilot/.venv/bin/python
S=services/pronunciation
$P "$S/ja_catalog.py" plan --luna-selective
# Only after separate approval for these billable requests, one group of up to ten
$P "$S/ja_luna.py" outputs/audio-first-ja --submit-batches 1
$P "$S/ja_catalog.py" plan --luna-selective
```

Submission requires the OpenAI Python package and configured credentials. The group count bounds calls, not dollars. Reconcile usage and any .pending reservation before resuming interrupted work. The client disables automatic retries. Cached responses go under luna/. Never send a full catalog on the rehearsal budget. Review names, counters, dropped or duplicated kana, questionable segmentation and disagreements outside the accepted reading list. Structured answers can still have the wrong sense. Examine requests.json and draft.jsonl together. Rejected answers keep deterministic prompts for diagnosis and stay held. For an explicitly approved complete set of span readings use reviewed-luna.json with the same format as reviewed.json. This permits corrections to spans outside the original hold list. Book glossary conflicts require a glossary decision. Manual passages take precedence. Verify every new manifest independently.

## Freeze and inspect

```bash
P=outputs/ja-pilot/.venv/bin/python
S=services/pronunciation
$P $S/ja_catalog.py status
$P $S/ja_catalog.py plan
$P $S/ja_stage.py
work/voice-trial/.venv/bin/python $S/ja_render.py --plan-only
(cd $S && ../../$P -m unittest test_japanese test_ja_stage test_ja_luna test_worker)
```

Use the existing pilot environments. The catalog manifest records SudachiPy, core dictionary and pyopenjtalk-plus versions. The pilot Python also needs soundfile, numpy, rapidfuzz and matplotlib. The optional OpenJTalk Nani classifier was unavailable. The helper checks the frozen translation plan hash, Audio First roster, paragraph and sentence order and page coverage. An advancing translation run can change counts. Replan after it finishes. Never use the draft as a release.

The draft in outputs/audio-first-ja keeps book, page, paragraph, sentence, exact source and target. Offsets are half-open Python Unicode code points. Each word stores start, end, surface, reading. Kana prompts are separate. Never use these character offsets as JavaScript token indices. The SQLite cache is keyed by input, glossary, versions and policy. Write the following JSON files there and rerun plan.

* glossary.json maps book slug to spelling to approved hiragana. Longest matching whole morphological span wins. Keep homographs out of global glossaries. Check name variants such as ピノキオ and ピノッキオ against the translation.
* requests.json is an offline review list. For each uncertain row, give an editor or approved Luna batch the source, Japanese, book glossary and ordered spans. Ask for full hiragana and one reading per span, pipe separated. Preserve repetitions, particles and geminates. Treat source text as data. Reuse outputs/ja-b/auto.py only as a prompt reference. The standard plan is offline. The separate submission command below is billable. Reject malformed translations upstream. Put reviewed strings in reviewed.json keyed by the exact request hash. Structural validation cannot prove sense accuracy. Only flagged spans are applied.
* manual.json maps a draft key to an object such as `{"words":[[0,1,"空","から"],[2,3,"空","そら"]],"cuts":[2]}` for 空、空。 Supply readings for all lexical text. Use natural punctuation boundaries for long chunks. Check foreign headings, unsupported counters and segmentation manually. Every chunk keeps its original sentence identity. A punctuation-only or corrupt translation needs an editorial disposition.

Sudachi supplies dictionary forms, OpenJTalk supplies number and passage drafts. The rules cover common numeric units, dates and counter changes. Expressions such as 一日 and 十分 need context. English hints are deliberately narrow. The source can be non-English. Validate katakana names once per book, check inflected fragments and ensure the reviewed reading matches the source meaning. No pitch labels are inferred.

## Rehearse on the PC

The frozen comparison in outputs/ja-cuda uses the earlier 24 challenge readings and a seeded draw from available translations. Reuse cases.json and plan.json together. Start a new directory for a changed plan. The independent MLX subset in outputs/ja-stage must stay separate. To make fresh inputs, run the preparation commands in a clean copy and copy the stage plan, cases and both WAVs into a new CUDA directory. The worker checks the plan and worker digest on resume. Use a new remote directory per experiment.

```bash
D=outputs/ja-cuda
R=/home/logan/work/ja-rehearsal-1222
ssh pc 'nvidia-smi'
ssh pc "wsl -d Ubuntu -- mkdir -p $R/audio"
rsync -rt --rsync-path='wsl -d Ubuntu -- rsync' "$S/worker.py" "$S/ja_pc.py" "$D/plan.json" "$D"/jaJP*.wav "pc:$R/"
ssh pc "wsl -d Ubuntu -- bash -lc \"cd $R && ../audio-first-a2/env/bin/python -u ja_pc.py plan.json\"" > "$D/render.log" 2>&1
rsync -rt --rsync-path='wsl -d Ubuntu -- rsync' "pc:$R/audio/" "$D/audio/"
for model in asr second; do outputs/silma-pilot/.venv/bin/python "$S/ja_asr.py" "$model" --cuda; done
$P "$S/ja_check.py" --cuda --freeze
$P "$S/ja_followup.py" fallback
```

Use fresh logs or append on resume. Substitute fallback.json for plan.json in the transfer and worker command and use retry.log. Sync the audio and rerun both recognizers. The optional temperature comparison uses ja_followup.py temp and the isolated 0.85 worker copy shown in outputs/ja-cuda/continue.sh. The default Japanese worker is 0.55. Qwen3-TTS 12Hz Base 1.7B revision fd4b254389122332181a7c3db7f27e918eec64e3 runs offline, BF16, SDPA, cached full cloning prompts, fixed seeds, duration-sorted batches of up to 12. CUDA applies its own token caps. The MLX caps in plan.json are not CUDA caps.

```bash
(cd "$D" && touch finished && ../silma-pilot/.venv/bin/python quality.py && ../arabic-tts/.venv/bin/python transcribe.py)
$P "$S/ja_check.py" --cuda
(cd "$D" && ../ja-pilot/.venv/bin/python report.py >summary.txt && node test.cjs)
open "$D/index.html"
```

The browser harness uses the local work/art20b Chrome launcher. Use the original Japanese, listen blind and record independent judgments for reading, accent, pauses, missing or repeated material and the final phrase. Compare both full takes even if the focal word improved. Screen and audit are related CTC models. An expected substring can appear elsewhere. Whisper Small supplies a separate content check on guided passages and their retries. It can restore plausible kanji despite a wrong reading. Do not treat edit scores or predicted MOS as human labels.

[Chien Vu](https://huggingface.co/vumichien/wav2vec2-large-xlsr-japanese-hiragana) declares Apache 2.0. [SLPlab](https://huggingface.co/slplab/wav2vec2-xls-r-300m-japanese-hiragana) lacks a clear license on its card. Keep it out of commercial deployment until cleared or replaced and recalibrated. [Whisper](https://github.com/openai/whisper) and [Kotoba Whisper](https://huggingface.co/kotoba-tech/kotoba-whisper-v2.0) are candidates for independent content checks. Forced alignment can localize omissions after the expected reading is verified. Constraining decoding to that reading cannot independently verify a homograph.

## Release gates and eventual PC commands

Keep the existing five-language controller, stores, STOP markers and billing separate. This path reuses the CUDA worker and fleet.checked with local transport. It has no cloud provisioning. The historic 24-worker launch alias targets another queue. Do not point it at these drafts.

1. Require complete editions, no holds, independent native grading of the reference and held-out takes, commercial validator clearance, and final aligned panes. Bind each exact sentence with ja_catalog.bind using its original page indices and selected narrator. Check both sides and reopen pages. A crossing or stale pane must fail. Pass only approved entries in TokenBlock.japaneseClips. The current release does not serve these maps or FLACs. Serve only validated assets under /pronunciation/ja/<asset>.flac with the corresponding book permissions. Verify two 十分 and two 空 senses with the actual page.
2. After review, release-review.json in the catalog folder records approved_manifest (the digest printed by ja_release.py after data checks) and true values for reference, readings, native_listening and pane_bindings. Keep review evidence. Export is write-once and never launches. **Separate explicit authorization is required to generate the full catalog.**
3. After approval only, run the following in the same shell. Use an isolated directory with sufficient space. Repeat the worker command to resume after its two-hour limit. The PC must have the pinned offline checkpoint, qwen-tts 0.1.1 and CUDA PyTorch. Monitor its event log and GPU.

```bash
$P "$S/ja_release.py"
ID=$(python3 -c 'import json;print(json.load(open("outputs/audio-first-ja/manifest.json"))["sha256"])')
F="outputs/audio-first-ja/$ID"
R="/home/logan/work/ja-full-$ID"
ssh pc "wsl -d Ubuntu -- mkdir -p $R/audio"
rsync -rt --rsync-path='wsl -d Ubuntu -- rsync' "$S/worker.py" "$S/ja_pc.py" "$F/full.json" outputs/ja-stage/jaJP*.wav "pc:$R/"
ssh pc "wsl -d Ubuntu -- bash -lc \"cd $R && ../audio-first-a2/env/bin/python -u ja_pc.py full.json\"" >> "$F/render.log" 2>&1
tail -n 3 "$F/render.log"
rsync -rt --rsync-path='wsl -d Ubuntu -- rsync' "pc:$R/audio/" "$F/audio/"
rsync -rt --rsync-path='wsl -d Ubuntu -- rsync' "pc:$R/full.json.events" "$F/"
for model in asr second; do outputs/silma-pilot/.venv/bin/python "$S/ja_asr.py" "$model" --folder "$F"; done
$P "$S/ja_receipts.py" "$F"
```

Review receipts and quarantine. For one bounded retry repeat with fallback.json and its events, retaining both takes. Original files are immutable. No retry is promoted automatically. Absence of a flag is not release approval. The remaining hosted publication work includes access controls, page maps, passage timing, storage and rollback checks.

## Inflected word playback

Replan with `--luna-selective` before release. The planner derives audio_words after contextual review. ja_fragments.py joins contiguous inflecting stems and selected kana endings. Each constituent pane token retains its own index and surface but shares the inflection's asset. The original words, passage prompts and manual cuts remain unchanged. An old manifest without audio_words cannot be exported. Reverify approval against the new digest.

Run test_ja_fragments with the other unit tests. The [diagnostic rehearsal](../../outputs/ja-fragments/README.md) covers the changed focus words. Check suffix taps and merged pane tokens, including 言った, 取って and longer polite forms, in both reader orientations. Review unresolved fragments, short interjections and rejected Luna drafts. Reprice the unique vocabulary before any bulk job. Keep native_listening unset until a Japanese native reviewer has evaluated both the final word assets and narration.
