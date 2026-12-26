# Audio First · 24-worker passage profile

Saved December 21, 2026 after the live queue reached 24 productive workers.
[Profile](profiles/audio-first-24.sh) · [Launcher](launch.sh) · [Full runbook](README.md)

## Inspect without renting GPUs

From the repository root, run

```bash
cd services/pronunciation
./launch.sh show-audio-first-24
python3 watch.py --once
```

The preview prints the pinned image and controller flags offline. The watcher reads the local queue. While the controller is running, use `python3 watch.py` to monitor it. Do not start another launcher.

## Reuse after a clean stop

This profile is for the Audio First **passage phase**. For a new mixed queue, follow the preparation, rehearsal and word-generation steps in the [runbook](README.md) first. Check that no words remain pending, leased or held. Use the same verified publication, reference recordings, queue and audio store on resume. The launcher checks their compatibility. Keep the matching rehearsal database and private pilot inputs available.

1. Check that the old controller has exited and Salad groups have stopped. Reconcile open groups using the runbook if needed. Clear the queue's STOP marker only when ready to resume.
2. Use the existing Salad and registry credentials, local tunnel binary or configured HTTPS URL, and original AUDIO_STORE. The default queue is `outputs/audio-first/queue.db` and the default store is `~/Library/Application Support/Babeling/Audio First`. A saved `outputs/audio-first/scale-limit` overrides the ceiling. Use `python3 manage.py scale 24` if restoring a lower ceiling to 24.
3. To start a **paid** run from this directory, run `caffeinate -i ./launch.sh audio-first-24`. Monitor in a separate terminal. This alias pins the saved digest. The existing `adaptive` alias shares the flags but honors the usual image override.
4. To stop, touch `../../outputs/audio-first/STOP` from this directory and confirm the groups shut down. Never rerun a one-time receiver transfer script.

## What the profile preserves

| Setting | Saved behavior |
| --- | --- |
| Fleet | Low-priority RTX 3090, 24 GB, up to $0.127 per GPU-hour |
| Target | 24 productive workers, 12 concurrent starts, 32 open groups including replacements |
| Spending | $30 cumulative controller ceiling for this queue, including prior charges. No automatic reset or provider-side guarantee |
| Lifetime | Up to 12 hours per allocation, shortened by reservations and staggered deadlines |
| Recruitment | No cumulative launch cap. Five failed starts without a new productive worker trigger a ten-minute cooldown |
| Qualification | One round for vacancies, two for challengers. Minimum 80 passage chars/s and 2 words/s, no probe flags, early rejection when passing becomes impossible |
| Scheduling | Accepted throughput ranking, warm replacements, progress-aware download timeouts, fixed target with no efficiency rollback. Manual ceiling and budget still apply |
| Accounting | Confirmed initial download time excluded with a one-minute safety margin. Uncertain intervals and outstanding reservations remain covered |

The profile reuses the scheduling policy in adaptive.py, controller.py, downloads.py, fleet.py and wait_cost.py. A fresh start collects new performance measurements. It does not restore a previous controller's in-memory windows, worker identities, or temporary tunnel. The source snapshot excludes credentials, recordings and queue data. It requires the surrounding Babeling checkout and private inputs.

For continuous replacement readings use the [separate sentence queue](SENTENCE_24.md). It has its own budget, receipts and stop marker.
