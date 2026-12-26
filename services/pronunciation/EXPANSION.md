# Audio First expansion

Use these commands from services/pronunciation. The existing passage and sentence queues remain separate. No command below publishes audio to readers.

| Profile | Renderer and references | Receiver | Local staging |
| --- | --- | --- | --- |
| ar | SILMA with Omar and Studio | 57853 | outputs/audio-first-arabic |
| ko | Qwen 1.7B with Male A and Female B | 57851 | outputs/audio-first-expansion/ko |
| pt | Qwen 1.7B with Male D and Female A | 57852 | outputs/audio-first-expansion/pt |
| ja | Qwen 1.7B with Female E and Male B | 57854 | outputs/audio-first-expansion/ja |

Japanese uses the [Japanese runbook](JAPANESE.md) for selective Luna, occurrence-specific inflections, a separately pinned worker, offline transcript screening and native signoff. Use `./launch.sh ja status` and `./launch.sh ja preview`. The forms.json instructions below apply to Korean and Portuguese.

## Local preparation

Run `./launch.sh ar status`, `./launch.sh ko status` or `./launch.sh pt status`. A page with a translation hold is counted as unavailable. The roster, hashed full translation plan, paragraph IDs, sentence IDs and nonempty targets are checked. Arabic and Korean use work/catalog-eight. Portuguese uses work/catalog-portuguese.

Arabic forwards to [arabic.sh](ARABIC.md) with the same commands, separate image, vocalization, paired checks and approval workflow. Update an existing ARABIC_URL tunnel to port 57853. Arabic uses the fleet controller with its own SILMA renderer.

For Qwen, substitute pt for ko in the examples below.

```sh
./launch.sh ko preview
./launch.sh ko watch preview
```

Preview creates a local sample of available text, excludes unresolved prompts and never rents a GPU. Refresh it as editions arrive. Review the generated reading-review.json and reading-context.json under the language directory. Supply forms.json as a JSON object mapping exact review keys to spoken replacements for the entire word or passage. Use a key from reading-context.json to override one occurrence. This takes precedence over a global reading. Reviewed overrides take precedence over automatic rules. Supply the entire spoken form, including appropriate Korean counters. Recheck names, abbreviations and ambiguous single letters by ear.

`./launch.sh ko prepare` requires complete editions and resolved readings. Preparation builds separate rehearsal and full databases and refuses to reuse incompatible receipts. Archive the language directory before changing a frozen edition or its readings. Retain reviewed forms when preparing the next snapshot. Signature checks cover source and target text, identifiers, voices, image and forms. Occurrence offsets are half-open Unicode character positions in each translated sentence. Korean word clips represent written whitespace units with punctuation separated. Reconcile against final reader tokens before publication.

## Cloud and review

The commands named rehearsal and full start paid work. Wait for the existing fleets to drain before scheduling. Each new allocation checks organization replica usage before import and again before start, reserving two slots below the lower of 50 and the reported quota. Concurrent controllers cannot reserve provider capacity atomically. Each language has separate credentials for worker sessions, a separate receiver and its own STOP marker. Use the existing registry and Salad credentials. Optional BABELING_KO_URL and BABELING_PT_URL must point to the corresponding receiver.

1. Run `./launch.sh ko rehearsal` only after budget approval. The initial policy uses one active GPU, two candidates and a cumulative $0.50 controller ceiling. Monitor with `./launch.sh ko watch rehearsal`.
2. Run `./launch.sh ko review` after all rehearsal receipts are accepted. Open the printed listen.html. A fluent listener should check both narrators including long passages and short words. After explicit sign-off, record it with `./launch.sh ko approve`. Run `./launch.sh ko verify` to verify that exact rehearsal. Changing any audio invalidates approval.
3. Set EXPANSION_BUDGET to the approved cumulative dollar ceiling. Run `./launch.sh ko full` only after rehearsal approval and cost review. Use `./launch.sh ko watch full`. The initial low-priority profile competes eight candidates for six active slots and replenishes vacancies. Qualification floors of 30 Korean or 65 Portuguese characters/s and two words/s are provisional until GPU rehearsal. This mixed queue uses the standard fleet scheduler. The 24-worker passage profile stays separate.
4. To drain, touch STOP inside the relevant rehearsal or full directory. Reconcile groups with `./launch.sh ko shutdown full` after the controller exits. Remove STOP only when ready to resume with the same inputs, store and budget. Inspect quarantines and verify clips and mappings before reader handoff. No automatic release occurs.


## Reading policy and worker release

Korean keeps ordinary digits and single Latin letters, including particles. Multi-letter Latin strings, hyphenated initials, currency or percentage symbols and numerical horsepower remain held unless reviewed. reviewed-prompts.json scopes spoken forms, splits and excluded translation tails to a sentence location and exact target hash. Recheck decisions when editions change. Portuguese expands standalone numbers, years, supported times, grouped thousands, supported measurement and currency expressions and common ordinals. Ordinary integers in prose stay unchanged. Inspect incomplete dates, markup, mixed historic money, unsupported ordinals and overlength readings. Never publish unreviewed holds. Word and passage forms remain separate.

The Qwen worker and host share worker.word_limit. The initial rule allows 2.8 seconds plus 90 ms per alphanumeric character beyond 14 and 140 ms per additional spoken word, capped at 6 seconds. Generation budgets take the longest allowance in the batch, whereas rejection is per clip. Japanese retains its kana policy and SILMA retains its existing limit. Recheck borderline clips by ear on CUDA and compare rejected words, false acceptances, pauses and hallucination rates. This heuristic has not been calibrated per narrator.

Local previews do not need a registry release. Korean and Portuguese production preparation and launch require adaptive-image.json adjacent to worker.py, containing the remote image and worker_sha256 fields described in the Japanese image release instructions. Use the current worker source for both profiles. The published GHCR tag adaptive-5d5f163a9eaf is pinned by remote digest in both adaptive-image.json and ja-image.json. Keep the older live fleet-image.txt unchanged. Worker startup verifies the source hash, Qwen revision and SDPA backend. Never replace the live image in a running queue.
