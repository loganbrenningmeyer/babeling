"""Check for long quiet runs clipped by the alignment search window."""

import numpy as np

from acoustic_first import RATE, require, storage, waveform
from acoustic_report import keyed
from realign_first import BASE
from registry import level


def full_gap(energy, p, k):
    i = int(k)
    points = p["points"]
    lo = points[i - 1] / 120
    hi = points[i + 1] / 120 if i + 1 < len(points) else len(energy)
    mark = points[i] / 120
    gaps = [
        (int(u), int(v))
        for u, v in level.runs(energy < 10**-4.5)
        if v - u >= 10 and min(v, mark + 28, hi - 9) - max(u, mark - 64, lo + 9) >= 10
    ]
    if len(gaps) != 1:
        return None
    u, v = gaps[0]
    if v - u < 16 or u <= lo or v >= hi:
        return None
    sides = energy[max(round(lo), u - 100) : u], energy[v : min(round(hi), v + 100)]
    if any(np.count_nonzero(s > 10**-3.5) < 5 for s in sides):
        return None
    return {"sample": (u + v) * 60, "quiet_ms": (v - u) * 5}


def extend(jobs, old, new, base=BASE):
    store = storage()
    marks = keyed(base / "marks.jsonl")
    evidence = []
    for j, m in new.items():
        ps = old[j], m["processed"]
        needed = [
            k
            for k in ps[0].get("edges", {})
            if "weak_neighbor" in [p["edges"][k].get("hold") for p in ps]
            and all(p["edges"][k].get("hold") in (None, "weak_neighbor") for p in ps)
        ]
        if not needed:
            continue
        x = waveform(store, jobs[j])
        energies = []
        for a, p in zip([marks[j], m], ps, strict=True):
            y, _ = level.process(
                x, RATE, [0] + [w[0] for w in a["marks"][1:]], level.OPTIONS
            )
            require(len(y) == p["samples"], "Render drift")
            energies.append(
                np.mean(y[: len(y) // 120 * 120].reshape(-1, 120) ** 2, axis=1)
            )
        for k in needed:
            gaps = [full_gap(e, p, k) for e, p in zip(energies, ps, strict=True)]
            if all(gaps) and abs(gaps[0]["sample"] - gaps[1]["sample"]) <= 1920:
                evidence.append(
                    {
                        "job": j,
                        "edge": k,
                        "before": [p["edges"][k] for p in ps],
                        "after": gaps,
                    }
                )
                for p, g in zip(ps, gaps, strict=True):
                    p["edges"][k] = g
    return evidence
