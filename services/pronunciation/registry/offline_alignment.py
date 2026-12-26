"""Offline alignment for keyed campaigns. Keep validated MFA clips first."""

import itertools
import json
import math
from functools import lru_cache

import independent_cuts
import process_selection as p

FAMILY = "mfa-whisper-v1"
W = "whisper-base"
M = "mfa345"
need = p.require


def relax(marks, ev, i, j):
    """Keep original checks at real cuts. Collapse unreliable internal cues."""
    n = len(marks)
    points = ev["points"]
    need(n == len(points) and j <= n, "word_count")
    adjacent = set()
    if i:
        adjacent.update([i - 1, i])
    if j < n:
        adjacent.update([j - 1, j])
    need(
        all(marks[k][1] - marks[k][0] >= 0.04 - 1e-6 for k in adjacent),
        "compressed_alignment",
    )
    need(
        min(marks[k][2] for k in {i, j - 1, max(i - 1, 0), min(j, n - 1)}) >= 0.01,
        "uncertain_edge",
    )
    for k in (i, j):
        if 0 < k < n:
            edge = ev["edges"][str(k)]
            need("hold" not in edge, edge.get("hold", "bad_edge"))
    lo = ev["edges"][str(i)]["sample"] if i else 0
    hi = ev["edges"][str(j)]["sample"] if j < n else ev["samples"]
    need(
        hi - lo >= 0.08 * p.RATE
        and (not i or lo > points[i - 1])
        and hi > points[j - 1],
        "highlight_timing",
    )
    need(all(lo <= x < hi for x in points[i + 1 : j]), "cue_outside")
    return lo, hi


def render(row, item, ref, text, method, flex, timeline, out):
    x, y, marks, points, clock = timeline(ref, row["voice"], text, method)
    cut = item["state"] != "process"
    bounds = None
    grouped = False
    spoken = p.align.pattern.findall(item["text"] if cut else text)
    lo, hi = item["tokens"]
    words = [w for w in row["words"] if lo <= w["tokens"][0] < w["tokens"][1] <= hi]
    need(spoken == [w.get("text") for w in words], "token_mismatch")
    if cut:
        span = p.locate(text, item["text"])
        need(span, "ambiguous_text")
        i, j = span
        ev = p.measure(x, marks, span)
        job = {
            "state": "accepted",
            "attempt": 0,
            "unit": ref[1],
            "lang": row["location"][2],
            "text": text,
        }
        use = {
            "receipt_hold": False,
            "unit": ref[1],
            "location": row["location"],
            "text": item["text"],
        }
        check = p.check(job, {"marks": marks}, ev, use)
        if check["action"] == "listen":
            bounds = check["range"]
        else:
            why = check["reason"]
            need(flex and why in ("compressed_alignment", "highlight_timing"), why)
            bounds = list(relax(marks, ev, i, j))
            grouped = True
        edges = [
            {"sample": 0 if k == 0 else len(y), "end_of_master": True}
            if k in (0, len(marks))
            else ev["edges"][str(k)]
            for k in span
        ]
        need([e["sample"] for e in edges] == list(bounds), "edge_drift")
        start, end = bounds
        offsets = [0] + [v - start for v in points[i + 1 : j]]
        y, ts = p.level.process(
            y[start:end],
            p.RATE,
            [t / p.RATE for t in offsets],
            p.level.OPTIONS - {"pauses", "local"},
        )
        points = [round(t * p.RATE) for t in ts]
    starts, groups = p.cue_groups(points, len(y))
    need(len(words) == groups[-1][1], "token_count")
    tokens = [[words[i]["tokens"][0], words[j - 1]["tokens"][1]] for i, j in groups]
    if grouped:
        starts, tokens = [0], [[lo, hi]]
    clip = p.build.encode(out, y, starts)
    need(
        p.digest(
            (out / "media" / clip["sha"][:2] / (clip["sha"] + ".m4a")).read_bytes()
        )
        == clip["sha"],
        "media drift",
    )
    need(
        len(starts) == len(tokens)
        and starts[0] == 0
        and all(i < j for i, j in zip(starts, starts[1:] + [clip["samples"]])),
        "invalid_cues",
    )
    need(
        all(lo <= i < j <= hi for i, j in tokens)
        and all(a[1] <= b[0] for a, b in itertools.pairwise(tokens)),
        "invalid_tokens",
    )
    return dict(
        clip,
        tokens=tokens,
        bounds=bounds,
        master=ref[2],
        timeline=method,
        clock=clock,
        coarse=grouped,
        checked_edges=edges if cut else None,
    )


def conflict(i, x, j, y):
    if j < i:
        return conflict(j, y, i, x)
    if not x["bounds"] or not y["bounds"] or x["master"] != y["master"]:
        return False
    end, start = x["bounds"][1], y["bounds"][0]
    return x["clock"] != y["clock"] or end > start or (j == i + 1 and end != start)


def rescue(row, items, src, keep, results, timeline, out):
    for stage, method in [(1, W), (2, M), (2, W)]:
        proposals = {}
        for i, r in results.items():
            if "clip" in r:
                continue
            ref, _, t = src[i]
            if (
                stage == 2
                and method == M
                and r["reason"] not in ("compressed_alignment", "highlight_timing")
            ):
                continue
            if (
                stage == 2
                and method == W
                and r["attempts"].get("1-whisper-base")
                not in ("compressed_alignment", "highlight_timing")
            ):
                continue
            label = f"{stage}-{method}"
            try:
                clip = render(row, items[i], ref, t, method, stage == 2, timeline, out)
                need(
                    not any(conflict(i, clip, j, c) for j, c in keep.items()),
                    "existing_boundary",
                )
                proposals[i] = clip
            except json.JSONDecodeError:
                raise
            except ValueError as e:
                if str(e) in (
                    "wrong master",
                    "media drift",
                    "master drift",
                    "rate drift",
                ):
                    raise
                r["attempts"][label] = str(e)
        for i, clip in proposals.items():
            if any(conflict(i, clip, j, c) for j, c in proposals.items() if j != i):
                results[i]["attempts"][f"{stage}-{method}"] = "new_boundary"
            else:
                results[i].update(clip=clip, stage=stage)
                keep[i] = clip


@lru_cache(1)
def model_hash():
    return p.digest(p.align.MODEL.read_bytes())


@lru_cache(8)
def timeline(ref, voice, text, method):
    lang = voice[:2]
    if method == M:
        x, y, points, marks, _ = p.timeline(ref, lang, text, p.MFA)
        return x, y, marks, points, p.digest(y.tobytes())

    campaign, _, h = ref
    source = p.review.stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
    need(p.digest(source.read_bytes()) == h, "master drift")
    x, rate = p.sf.read(source)
    need(rate == p.RATE and x.ndim == 1, "rate drift")
    key = p.catalog.key(FAMILY, ref, voice, text, model_hash())
    path = p.OUT / "whisper" / key[:2] / (key + ".json")
    if path.exists():
        record = json.loads(path.read_bytes())
        need(record["id"] == key and record["model"] == model_hash(), "wrong master")
        marks = record["marks"]
    else:
        marks = p.marks_for(x, lang, text)
    need(marks and len(marks) == len(p.align.pattern.findall(text)), "word_count")
    need(
        all(
            0 <= a <= b <= len(x) / rate + 0.05 and math.isfinite(prob)
            for a, b, prob in marks
        )
        and all(a[1] <= b[0] for a, b in itertools.pairwise(marks)),
        "invalid_intervals",
    )
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"id": key, "marks": marks, "model": model_hash()}))
        tmp.replace(path)
    y, ts = p.process(x, [0] + [m[0] for m in marks[1:]])
    return x, y, marks, [round(t * rate) for t in ts], p.digest(y.tobytes())


RETRYABLE = {
    "mfa_missing_output",
    "mfa_unknown_phone_word",
    "mfa_unmapped",
    "mfa_extra_tokens",
    "mfa_invalid_intervals",
    "mfa_duration",
    "mfa_neighbor",
    "word_count",
    "compressed_alignment",
    "highlight_timing",
    "uncertain_edge",
    "weak_neighbor",
    "competing_pauses",
    "no_clear_pause",
    "short_pause",
    "invalid_cues",
}


def aligned_items(row, failures=None):
    if failures is None:
        failures = {}
    selected = independent_cuts.aligned_items(row, failures)
    items = [*row["sentences"], row["paragraph"]]
    voice = row["voice"]
    keep = {}
    for i, clip in selected.items():
        clip.update(aligner=M, coarse=False)
        if clip["bounds"]:
            ref = p.candidate(items[i])
            clip["clock"] = timeline(ref, voice, p.texts[ref], M)[-1]
            if i < len(row["sentences"]):
                keep[i] = clip

    src, results = {}, {}
    for i, reason in failures.items():
        if reason not in RETRYABLE or i in selected:
            continue
        ref = p.candidate(items[i])
        if not ref or voice[:4] not in p.mfa_provider.MODELS:
            continue
        need(
            p.voices[ref] == voice and row["location"][2] == voice[:2], "Narrator drift"
        )
        src[i] = ref, voice, p.texts[ref]
        results[i] = {"reason": reason, "attempts": {}}
    rescue(row, items, src, keep, results, timeline, p.OUT)
    for i, result in results.items():
        if "clip" in result:
            clip = result["clip"]
            selected[i] = dict(
                clip,
                aligner=clip["timeline"],
                timeline=FAMILY,
                stage=result["stage"],
                original_hold=failures.pop(i),
                review=bool(clip["bounds"]) and items[i]["state"] != "process_cut",
            )
    return selected
