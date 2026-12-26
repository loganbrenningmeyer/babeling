"""Independent onset proxy on a stratified paired sample. No reference transcripts."""

import json
import random
from collections import defaultdict

import numpy as np

import process_selection as p
from mfa_snapshot import OUT


def probe():
    rng = random.Random(345)
    groups = defaultdict(list)
    for h, (v, t) in sorted(json.loads((OUT / "jobs.json").read_bytes()).items()):
        groups[v[:2]].append((h, v, t))
    with (OUT / "probe.jsonl").open("w") as f:
        for lang, items in groups.items():
            for h, v, text in rng.sample(items, min(36, len(items))):
                x, sr = p.sf.read(OUT / "input" / v[:4] / v / (h + ".flac"))
                if len(x) > 30 * sr:
                    continue
                marks = p.marks_for(x, lang, text)
                e = np.mean(x[: len(x) // 120 * 120].reshape(-1, 120) ** 2, axis=1)
                # Voice onset after >=150 ms below -45 dBFS followed by sustained signal.
                edges = [
                    j / 200
                    for i, j in p.level.runs(e < 10**-4.5)
                    if j - i >= 30 and np.count_nonzero(e[j : j + 18] > 1e-4) >= 8
                ]
                print(json.dumps([h, lang, marks, edges]), file=f, flush=True)


if __name__ == "__main__":
    probe()
