"""Arabic V2 only. Preserve the reader sentence and split its synthesis plan."""

import hashlib
import json
import re
from pathlib import Path

from arabic_policy import timing

from .limits import REFERENCES

EXCEPTIONS = json.loads(Path(__file__).with_name("arabic_pauses.json").read_text())
TOKEN = re.compile(r"[^\s—]+—?|—")
MARK = re.compile("[ً-ْٰ]")


def linguistic_plan(src, t, lo):
    """Use frozen positions only for the exact vocalized prompt and aligned reader tokens."""
    cuts = EXCEPTIONS.get(hashlib.sha256(t.encode()).hexdigest())
    if not cuts:
        return [], "needs_linguistic_review"
    left = list(TOKEN.finditer(src))
    right = list(TOKEN.finditer(t))
    if (
        [MARK.sub("", x[0]) for x in left] != [MARK.sub("", x[0]) for x in right]
        or any(type(n) is not int or not 0 < n < len(right) for n in cuts)
        or cuts != sorted(set(cuts))
    ):
        return [], "needs_linguistic_review"
    result = []
    i = 0
    for j in [*cuts, len(right)]:
        chunk = t[right[i].start() : right[j - 1].end()]
        if not 2 <= seconds(chunk) <= 12 or not any(c.isalpha() for c in chunk):
            return [], "needs_linguistic_review"
        pause = PAUSE.get(chunk[-1], 130) if j < len(right) else 0
        result.append(
            {
                "span": [lo + left[i].start(), lo + left[j - 1].end()],
                "spoken": chunk,
                "holds": [],
                "pause": pause,
            }
        )
        i = j
    return result, "linguistic_clauses"


BREAK = re.compile(r"[،,؛;:](?=\s+\S)")
STRONG = "؛;:"
PAUSE = {"؛": 250, ";": 250, ":": 230, "،": 130, ",": 130}


def seconds(text):
    return (
        max(timing(text, "passage", v, n, p)[1] for v, (n, p) in REFERENCES.items())
        * 256
        / 24000
    )


def plan(row, unit):
    """Return ordered reader spans, or no requests if any piece is unsafe."""
    t = unit["spoken"]
    if not t or row["holds"] or set(unit["holds"]) - {"long_prompt"}:
        return [], "text_hold"
    if seconds(t) <= 12:
        return [dict(unit, holds=[], pause=0)], "whole"
    lo, hi = unit["span"]
    src = row["text"][lo:hi]
    left = list(BREAK.finditer(src))
    right = list(BREAK.finditer(t))
    if [x[0] for x in left] != [x[0] for x in right]:
        return [], "punctuation_mismatch"
    edges = (
        [(0, 0)]
        + [(a.end(), b.end()) for a, b in zip(left, right)]
        + [(len(src), len(t))]
    )
    # Minimize joins first, then prefer strong punctuation and balanced durations.
    best = {0: ((0, 0, 0), [])}
    for j, (end, stop) in enumerate(edges[1:], 1):
        for i in range(j - 1, -1, -1):
            a, b = edges[i]
            if i not in best:
                continue
            chunk = t[b:stop].lstrip()
            duration = seconds(chunk)
            if not 2 <= duration <= 12 or not any(c.isalpha() for c in chunk):
                continue
            start = end - len(src[a:end].lstrip())
            if start >= end:
                continue
            (count, weak, cost), prior = best[i]
            score = (
                count + 1,
                weak + int(stop < len(t) and chunk[-1] not in STRONG),
                cost + (duration - 8) ** 2,
            )
            if j not in best or score < best[j][0]:
                pause = PAUSE[chunk[-1]] if stop < len(t) else 0
                best[j] = (
                    score,
                    prior
                    + [
                        {
                            "span": [lo + start, lo + end],
                            "spoken": chunk,
                            "holds": [],
                            "pause": pause,
                        }
                    ],
                )
    if len(edges) - 1 not in best:
        return linguistic_plan(src, t, lo)
    return best[len(edges) - 1][1], "clauses"


def assemble(waves, pauses):
    """Join reviewed 24 kHz mono clips. Return waveform and join centers in frames."""
    import numpy as np

    if (
        len(waves) != len(pauses)
        or not waves
        or pauses[-1] != 0
        or any(p not in PAUSE.values() for p in pauses[:-1])
    ):
        raise ValueError("Incomplete clause group")
    levels = []
    pieces = []
    for i, x in enumerate(waves):
        if x.ndim != 1 or len(x) < 240 or not np.isfinite(x).all():
            raise ValueError("Invalid clause")
        rms = np.sqrt(np.mean(x[: len(x) // 240 * 240].reshape(-1, 240) ** 2, axis=1))
        active = np.flatnonzero(rms > 0.004)
        if not np.any(rms > 0.012):
            raise ValueError("Silent clause")
        levels.append(np.sqrt(np.mean(rms[rms > 0.012] ** 2)))
        a = max(0, active[0] * 240 - 960) if i else 0
        b = min(len(x), (active[-1] + 1) * 240 + 960) if i < len(waves) - 1 else len(x)
        y = x[a:b].copy()
        y[:120] *= np.linspace(0, 1, 120)
        y[-120:] *= np.linspace(1, 0, 120)
        pieces.append(y)
    out = []
    centers = []
    pos = 0
    for y, level, pause in zip(pieces, levels, pauses, strict=True):
        out.append(y * np.clip(np.median(levels) / level, 0.8, 1.25))
        pos += len(y)
        if pause:
            gap = pause * 24
            centers.append(pos + gap // 2)
            out.append(np.zeros(gap))
            pos += gap
    audio = np.concatenate(out)
    return audio / max(1, np.max(abs(audio)) / 0.98), centers
