"""Private keyed renderer. Audio availability and cue quality are independent."""

import itertools
from collections import defaultdict

import offline_alignment as oa
import process_selection as p
from mfa_words import key as spoken_key

FAMILY = "playback-first-v1"
# Seconds. An estimated cut uses Whisper when the two word onsets differ by more.
ONSET_GAP = 0.4
# Seconds. Words starting closer together than this share one highlight.
CUE_GAP = 0.04
WARNINGS = {
    "compressed_alignment",
    "highlight_timing",
    "uncertain_edge",
    "weak_neighbor",
    "competing_pauses",
    "no_clear_pause",
    "short_pause",
    "invalid_cues",
    "token_mismatch",
    "token_count",
    "invalid_tokens",
}
WHISPER_FAILURES = {
    "alignment_window",
    "short_overlap",
    "window_count",
    "word_count",
    "invalid_intervals",
    "window_disagreement",
}


def source(ref):
    campaign, _, h = ref
    path = p.review.stores[campaign] / h[:2] / h[2:4] / (h + ".flac")
    if not path.is_file():
        raise ValueError("missing_media")
    p.require(p.digest(path.read_bytes()) == h, "corrupt_media")
    try:
        x, rate = p.sf.read(path)
    except p.sf.LibsndfileError as exc:
        raise ValueError("corrupt_media") from exc
    p.require(
        rate == p.RATE and x.ndim == 1 and len(x) and p.np.isfinite(x).all(),
        "corrupt_media",
    )
    return x


def choose_timeline(ref, voice, text):
    record = p.provider.get(ref[2], voice, text)
    if record and record[0]:
        try:
            return oa.M, oa.timeline(ref, voice, text, oa.M)
        except ValueError as exc:
            if str(exc) not in {"word_count", "mfa_duration", "missing_mfa"}:
                raise
    try:
        return oa.W, oa.timeline(ref, voice, text, oa.W)
    except ValueError as exc:
        if str(exc) not in WHISPER_FAILURES:
            raise
        return "none", None


def fallback_edge(k, ev, points, marks, size):
    if k in (0, len(marks)):
        return {"sample": 0 if k == 0 else size, "end_of_master": True}
    edge = ev["edges"][str(k)]
    if "hold" not in edge:
        return edge
    # Use the processed onset clock. The previous word's length estimates its
    # end, limited by the next onset if pause compression shortened the gap.
    prev_end = points[k - 1] + round((marks[k - 1][1] - marks[k - 1][0]) * p.RATE)
    onset = points[k]
    return {
        "sample": (min(prev_end, onset) + onset) // 2,
        "method": "aligned_midpoint",
        "warning": edge["hold"],
    }


def disputed(ref, voice, text, line, items):
    """Cuts with an estimated MFA edge that Whisper places elsewhere.

    Returns their indices and the Whisper timeline, which is None if it failed.
    """
    estimated = {}
    for i, item in items.items():
        span = p.locate(text, item["text"])
        if not span:
            continue
        x, _, marks, _, _ = line
        evidence = p.measure(x, marks, span)
        if "hold" in evidence:
            continue
        edges = [k for k in span if 0 < k < len(marks) and "hold" in evidence["edges"][str(k)]]
        if edges:
            estimated[i] = edges
    if not estimated:
        return set(), None
    try:
        other = oa.timeline(ref, voice, text, oa.W)
    except ValueError as exc:
        if str(exc) not in WHISPER_FAILURES:
            raise
        # Nothing to compare with, so keep the MFA cuts.
        return set(), None
    wrong = {
        i
        for i, edges in estimated.items()
        if any(abs(other[2][k][0] - line[2][k][0]) > ONSET_GAP for k in edges)
    }
    return wrong, other


def word_cues(row, item, text, points, end):
    """Cue starts and reader tokens per word, or None if they cannot be matched."""
    lo, hi = item["tokens"]
    words = [w for w in row["words"] if lo <= w["tokens"][0] < w["tokens"][1] <= hi]
    spoken = p.align.pattern.findall(text)
    if not words or spoken != [w.get("text") for w in words] or len(points) != len(words):
        return None
    if points[0] != 0 or any(b < a for a, b in itertools.pairwise(points)):
        return None
    starts, groups = [], []
    for k, t in enumerate(points):
        if starts and (t - starts[-1] < CUE_GAP * p.RATE or end - t < CUE_GAP * p.RATE):
            groups[-1][1] = k + 1
        else:
            starts.append(t)
            groups.append([k, k + 1])
    tokens = [[words[i]["tokens"][0], words[j - 1]["tokens"][1]] for i, j in groups]
    if any(a[1] > b[0] for a, b in itertools.pairwise(tokens)):
        return None
    return starts, tokens


def coarse(item, ref, text, line, reason, row=None):
    cut = item["state"] != "process"
    bounds = None
    evidence = {}
    words = None  # Spoken words and their onsets in the finished clip.
    if line is None:
        p.require(not cut, "missing_split_alignment")
        y, _ = p.process(source(ref), [0])
    else:
        x, y, marks, points, clock = line
        if not cut:
            words = text, points
        if cut:
            span = p.locate(text, item["text"])
            p.require(span, "ambiguous_text")
            ev = p.measure(x, marks, span)
            p.require("hold" not in ev, ev.get("hold", "invalid_timeline"))
            edges = [fallback_edge(k, ev, points, marks, len(y)) for k in span]
            bounds = [e["sample"] for e in edges]
            a, b = bounds
            p.require(0 <= a < b <= len(y), "invalid_cut")
            evidence = {"clock": clock, "checked_edges": edges}
            # Trim the newly exposed edges like any other cut. Word onsets only
            # anchor breath detection here.
            i, j = span
            offsets = [0] + [min(max(v - a, 0), b - a) for v in points[i + 1 : j]]
            onsets = sorted({0, *(v for v in offsets if v < b - a)})
            y, mapped = p.level.process(
                y[a:b],
                p.RATE,
                [v / p.RATE for v in onsets],
                p.level.OPTIONS - {"pauses", "local"},
            )
            # The trimmer skips edits that would collapse uncertain onsets.
            # A single onset cannot collapse, so silence still comes off here.
            lead, _ = p.level.process(y, p.RATE, [0], {"leading"})
            removed = len(y) - len(lead)
            y, _ = p.level.process(y, p.RATE, [0], {"leading", "trailing"})
            moved = dict(zip(onsets, (round(t * p.RATE) for t in mapped), strict=True))
            moved[b - a] = len(y) + removed
            words = item["text"], [
                min(max(moved[v] - removed, 0), len(y)) for v in offsets
            ]
    cues = None
    if row and words and reason != "token_mismatch":
        cues = word_cues(row, item, *words, len(y))
    starts, tokens = cues or ([0], [item["tokens"]])
    clip = p.build.encode(p.OUT, y, starts)
    return dict(
        clip,
        master=ref[2],
        bounds=bounds,
        coarse=cues is None,
        tokens=tokens,
        warning=reason,
        **evidence,
    )


def aligned_items(row, failures=None):
    if failures is None:
        failures = {}
    items = [*row["sentences"], row["paragraph"]]
    groups = defaultdict(list)
    for i, item in enumerate(items):
        if ref := p.candidate(item):
            groups[ref].append(i)
    selected = {}
    for ref, indices in groups.items():
        text, voice = p.texts[ref], row["voice"]
        p.require(
            p.voices[ref] == voice and row["location"][2] == voice[:2], "Narrator drift"
        )
        try:
            source(ref)
            method, line = choose_timeline(ref, voice, text)
        except ValueError as exc:
            failures.update(dict.fromkeys(indices, str(exc)))
            continue
        # Neighbouring cuts must share one clock, so a disputed edge moves every
        # cut from this recording. Whole takes keep their MFA highlighting.
        cuts = {i: items[i] for i in indices if items[i]["state"] != "process"}
        wrong, other = set(), None
        if method == oa.M and cuts:
            wrong, other = disputed(ref, voice, text, line, cuts)
        for i in indices:
            item = items[i]
            use, timing = (oa.W, other) if wrong and i in cuts else (method, line)
            try:
                if item["state"] == "process" and item.get("text"):
                    p.require(
                        spoken_key(item["text"]) == spoken_key(text), "wrong_transcript"
                    )
                if timing is None:
                    clip = coarse(item, ref, text, None, "missing_alignment", row)
                else:
                    try:
                        clip = oa.render(
                            row, item, ref, text, use, False, oa.timeline, p.OUT
                        )
                    except ValueError as exc:
                        if str(exc) not in WARNINGS:
                            raise
                        clip = coarse(item, ref, text, timing, str(exc), row)
                selected[i] = dict(clip, aligner=use, timeline=FAMILY, review=False)
                if use != method:
                    selected[i]["switched"] = "onset_disagreement"
            except ValueError as exc:
                failures[i] = str(exc)
    cuts = [
        (i, c) for i, c in selected.items() if c["bounds"] and i < len(row["sentences"])
    ]
    for i, c in cuts:
        for j, d in cuts:
            if i < j and oa.conflict(i, c, j, d):
                for idx in (i, j):
                    selected.pop(idx, None)
                    failures[idx] = "invalid_shared_cut"
    return selected
