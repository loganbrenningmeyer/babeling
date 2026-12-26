"""B.4 offline rendering. Page checkpoints are private and never publish selections."""

from concurrent.futures import ThreadPoolExecutor
import argparse
import time
import os
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
import fcntl
import itertools
import json
import shutil
import sqlite3
from collections import Counter
from functools import lru_cache
from pathlib import Path

import catalog  # isort: skip
import numpy as np
import soundfile as sf
from acoustic_edges import locate, measure
from acoustic_first import RATE, align, times
from acoustic_report import check
from registry import level

import build
import mfa_provider
import selection_review as review
from select_audio import RUN, digest, require
from selection_store import HOME, query

OUT = HOME / "mfa-only"
provider = None
voices = {}
retries = set()
MFA = "mfa345"


def marks_for(x, lang, text):
    if len(x) <= 30 * RATE:
        return times(x, lang, text)
    # Two overlapping windows cover this edition's longest replacement (45s).
    require(len(x) < 50 * RATE, "alignment_window")
    words = list(align.pattern.finditer(text))
    n = len(words)
    left = int(n * 29 * RATE / len(x))
    right = n - left
    require(right + 3 < left, "short_overlap")
    first = times(x[: 29 * RATE], lang, text[: words[left].start()])
    offset = len(x) - 29 * RATE
    last = times(x[offset:], lang, text[words[right].start() :])
    tail = [[a + offset / RATE, b + offset / RATE, p] for a, b, p in last]
    require(len(first) == left and len(tail) == left, "window_count")
    choices = [
        i
        for i in range(right + 1, left - 1)
        if all(abs(first[j][0] - tail[j - right][0]) <= 0.12 for j in (i - 1, i, i + 1))
        and tail[i - right][0] - first[i - 1][0] >= 0.04
    ]
    require(choices, "window_disagreement")
    split = min(choices, key=lambda i: abs(n / 2 - i))
    return first[:split] + tail[split - right :]


def process(x, starts):
    require(len(x) > 0 and x.ndim == 1 and np.isfinite(x).all(), "invalid_pcm")
    return level.process(x, RATE, starts, level.OPTIONS)


def load_evidence():
    root = catalog.default
    saved = {}
    for timeline, path in [
        ("base", "phase-a5-3/marks"),
        ("base", "phase-a5-5/base/marks"),
        ("small", "phase-a5-4/alignment"),
        ("small", "phase-a5-5/reconciled/alignment"),
    ]:
        with (root / (path + ".jsonl")).open() as f:
            for r in map(json.loads, f):
                if r.get("marks"):
                    saved[timeline, r["job"], r["master"]] = r["marks"]
    examples = json.loads((root / "phase-a5-3/example.json").read_bytes())
    return saved, {(r["job"], r["master"]): r for r in examples}


@lru_cache(6)
def timeline(ref, lang, text, model):
    campaign, job, sha = ref
    path = review.stores[campaign] / sha[:2] / sha[2:4] / (sha + ".flac")
    require(digest(path.read_bytes()) == sha, "Master drift")
    x, rate = sf.read(path)
    require(rate == RATE, "sample_rate")
    words = align.pattern.findall(text)
    require(words, "no_words")
    example = None
    if model == "standalone":
        marks = [[0, len(x) / rate, 1]]
        require(len(words) == 1, "not_single_word")
    else:
        require(model == MFA, "unexpected_aligner")
        record = provider.get(sha, voices[ref], text)
        require(record and record[0], "missing_mfa")
        marks = record[0]
        require(marks[-1][1] <= len(x) / rate + 0.05, "mfa_duration")
    require(len(marks) == len(words), "word_count")
    y, starts = process(x, [0] + [m[0] for m in marks[1:]])
    return x, y, [round(t * rate) for t in starts], marks, example


def isolate(ref, lang, text, item, x, y, marks, example):
    span = locate(text, item["text"])
    require(span, "ambiguous_text")
    i, j = span
    n = len(marks)
    if example:
        require(
            len(y) == example["samples"] and (i, j) in ((0, 4), (4, n)),
            "example_timeline",
        )
        a, b = (0, example["sample"]) if not i else (example["sample"], len(y))
        return a, b
    if "processed_range" in item:
        a, b = item["processed_range"]
        require(
            0 <= a < b <= len(y) and (i or a == 0) and (j < n or b == len(y)),
            "cut_drift",
        )
        return a, b
    job = {
        "state": "accepted",
        "attempt": 0,
        "unit": ref[1],
        "lang": lang,
        "text": text,
    }
    use = {
        "receipt_hold": False,
        "unit": ref[1],
        "location": [None, None, lang],
        "text": item["text"],
    }
    result = check(job, {"marks": marks}, measure(x, marks, span), use)
    require(result["action"] == "listen", result.get("reason", "uncertain"))
    return result["range"]


def cue_groups(points, end):
    """Preserve measured onsets. Indistinguishable words share one highlight."""
    require(points and points[0] == 0 and end > 0, "invalid_cues")
    starts = []
    groups = []
    for i, t in enumerate(points):
        require(0 <= t <= end and (not i or t >= points[i - 1]), "invalid_cues")
        if starts and (t == starts[-1] or t == end):
            groups[-1][1] = i + 1
        else:
            starts.append(t)
            groups.append([i, i + 1])
    return starts, groups


def render(ref, lang, text, item, cut):
    model = item.get("timeline", "base")
    x, y, points, marks, example = timeline(ref, lang, text, model)
    bounds = None
    if cut:
        a, b = isolate(ref, lang, text, item, x, y, marks, example)
        bounds = [a, b]
        i, j = locate(text, item["text"])
        points = [0] + [v - a for v in points[i + 1 : j]]
        require(points == item.get("word_starts", points), "cue_drift")
        # Only trim the newly exposed ends, without compressing pauses twice.
        y, starts = level.process(
            y[a:b],
            RATE,
            [v / RATE for v in points],
            level.OPTIONS - {"pauses", "local"},
        )
        points = [round(t * RATE) for t in starts]
    starts, groups = cue_groups(points, len(y))
    clip = build.encode(OUT, y, starts)
    if len(groups) != len(points):
        clip["groups"] = groups
    return dict(**clip, bounds=bounds, master=ref[2], timeline=model)


word_pool = None
pending_words = {}


def init_words(stores, root):
    global OUT
    review.stores = stores
    OUT = root
    build.FAST_AAC = True


def cache_key(ref, lang, text, item, cut):
    parts = (ref, lang, text, item.get("text") if cut else None,
             item.get("timeline"), item.get("processed_range"), item.get("word_starts"))
    if item.get("timeline") == MFA:
        return catalog.key(recipe, *parts, item.get("alignment_key"))
    return catalog.key(recipe, *parts)


def schedule_words(rows):
    pending_words.clear()
    if word_pool is None:
        return
    for row in rows:
        lang = row["location"][2]
        for word in row["words"]:
            if word["state"] != "process" or "sequence" in word:
                continue
            item = dict(word, timeline="standalone")
            ref = tuple(item.get("take") or item["parent"])
            key = cache_key(ref, lang, item["text"], item, False)
            if key not in pending_words and not db.execute(
                "select 1 from clip where id=?", (key,)
            ).fetchone():
                pending_words[key] = word_pool.submit(render, ref, lang, item["text"], item, False)


def clip_for(r, item, word):
    if word:
        item = dict(item, timeline="standalone")
    cut = item["state"] != "process"
    ref = tuple(item.get("take") or item["parent"])
    lang = r["location"][2]
    text = item["text"] if word else texts[ref]
    key = cache_key(ref, lang, text, item, cut)
    hit = db.execute("select body from clip where id=?", (key,)).fetchone()
    if hit:
        clip = json.loads(hit[0])
        h = clip["sha"]
        if not (OUT / "media" / h[:2] / (h + ".m4a")).is_file():
            hit = None
    if not hit:
        future = pending_words.get(key) if word else None
        clip = future.result() if future else render(ref, lang, text, item, cut)
        db.execute("insert or replace into clip values(?,?)", (key, json.dumps(clip)))
    a, b = item["tokens"]
    words = [] if word else [w for w in r["words"] if a <= w["tokens"][0] < w["tokens"][1] <= b]
    spoken = align.pattern.findall(item["text"] if cut else text)
    if word:
        tokens = [item["tokens"]] * len(clip["starts"])
    else:
        tokens = [w["tokens"] for w in words]
        require(
            len(tokens)
            == (clip["groups"][-1][1] if "groups" in clip else len(clip["starts"]))
            and spoken == [w.get("text") for w in words],
            "token_mismatch",
        )
    if not word and "groups" in clip:
        tokens = [[tokens[i][0], tokens[j - 1][1]] for i, j in clip["groups"]]
    return dict(**clip, tokens=tokens, review=cut and item["state"] != "process_cut")


def candidate(item):
    if item["state"] not in (
        "process",
        "needs_isolation",
        "listen",
        "neighbor_review",
        "process_cut",
    ):
        return None
    ref = tuple(item.get("take") or item.get("parent") or ())
    return ref if ref and ref not in retries else None


def aligned_items(r, failures=None):
    """Choose one timing source for all cuts of a master in this paragraph."""
    groups = {}
    entries = r["sentences"] + [r["paragraph"]]
    if failures is None:
        failures = {}
    for i, x in enumerate(entries):
        ref = candidate(x)
        if ref:
            groups.setdefault(ref, []).append(i)
    selected = {}
    for ref, indices in groups.items():
        text = texts[ref]
        record = provider.get(ref[2], r["voice"], text)
        if not record or not record[0]:
            why = "mfa_" + record[1].rsplit(":", 1)[-1] if record else "mfa_unavailable"
            for index in indices:
                failures[index] = why
            continue
        trial = {}
        try:
            for i in indices:
                item = entries[i].copy()
                for k in ("processed_range", "word_starts"):
                    item.pop(k, None)
                item.update(timeline=MFA, alignment_key=catalog.key(*record))
                clip = clip_for(r, item, False)
                trial[i] = clip
            cuts = [clip["bounds"] for clip in trial.values() if clip["bounds"]]
            require(
                all(a[1] == b[0] for a, b in itertools.pairwise(cuts)), "mfa_neighbor"
            )
        except ValueError as exc:
            for index in indices:
                failures[index] = str(exc) if index == i else "shared_group_hold"
            continue
        selected.update(trial)
    return selected


def paragraph(r):
    failures = {}
    selected = aligned_items(r, failures) if provider else {}
    out = []
    entries = [*r["words"], *r["sentences"], r["paragraph"]]
    for i, item in enumerate(entries):
        state = item["state"]
        try:
            if i - len(r["words"]) in selected:
                result = {"clips": [selected[i - len(r["words"])]]}
            elif state == "process" and "sequence" in item:
                seq = [out[len(r["words"]) + j] for j in item["sequence"]]
                require(all(q.get("clips") for q in seq), "sequence_incomplete")
                result = {"clips": [q["clips"][0] for q in seq]}
            elif i < len(r["words"]) and state == "process":
                result = {"clips": [clip_for(r, item, True)]}
            elif i - len(r["words"]) in failures:
                result = {"hold": failures[i - len(r["words"])]}
            elif state in ("process", "process_cut", "listen", "needs_isolation"):
                result = {"hold": "receipt_review"}
            else:
                result = {"hold": state}
        except ValueError as e:
            result = {"hold": str(e)}
        out.append(result)
    return out


def main():
    global evidence, examples, db, recipe, texts, compatible, provider, OUT, legacy_word
    parser = argparse.ArgumentParser()
    parser.add_argument("--book")
    parser.add_argument("--page", type=int)
    parser.add_argument("--voice")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--redo", action="store_true")
    args = parser.parse_args()
    require(args.book or args.all, "Specify --book or --all")
    global word_pool
    build.FAST_AAC = True
    workers = int(os.getenv("B4_WORD_WORKERS", "4"))
    review.prepare()
    if workers > 0:
        word_pool = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"),
                                        initializer=init_words, initargs=(review.stores, OUT))
    OUT.mkdir(exist_ok=True)
    lock = (OUT / "worker.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    hashes = [
        digest(Path(p).read_bytes())
        for p in [
            __file__,
            level.__file__,
            build.__file__,
            *(
                catalog.HERE.parent / name
                for name in (
                    "acoustic_edges.py",
                    "acoustic_first.py",
                    "acoustic_report.py",
                )
            ),
        ]
    ]
    compatible = legacy_word = None
    provider = mfa_provider.Provider(OUT, review.stores)
    recipe = catalog.key(
        *hashes,
        MFA,
        *[
            digest((catalog.HERE / name).read_bytes())
            for name in ("mfa_provider.py", "mfa_remote.py", "mfa_words.py")
        ],
    )
    db = sqlite3.connect(OUT / "cache.db", timeout=90)
    db.execute("create table if not exists clip(id text primary key,body text)")

    texts = {}
    for (
        c,
        j,
        h,
        t,
        v,
        attempt,
    ) in query(f"""select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),requested_text,voice,attempt)
      from audio_source s join audio_take using(lookup_sha,master_sha) where kind!='word' and encode(edition_sha,'hex')='{RUN}'"""):
        ref = (c, j, h)
        texts[ref] = t
        voices[ref] = v
        if attempt >= 2:
            retries.add(ref)
    indices = [
        i
        for i, (b, l, v, p) in enumerate(review.pages)
        if (not args.book or b == args.book)
        and (not args.page or p == args.page)
        and (not args.voice or v == args.voice)
    ]
    require(indices, "No pages")
    print("Batch", review.batch, "recipe", recipe, "pages", len(indices))
    priority = [
        ("die-verwandlung", 60, "itITf-v5"),
        ("pinocchio", 94, "esESf21-v1"),
        ("alice-in-wonderland", 3, "enGBf1-m1"),
        ("pinocchio", 94, "deDEf-v6"),
        ("alice-in-wonderland", 62, "esMXm-v1"),
        ("siddhartha", 5, "frFRf-v4"),
    ]

    def order(idx):
        b, l, v, p = review.pages[idx]
        if (b, p, v) in priority:
            return priority.index((b, p, v))
        return (
            len(priority) if (b, p, l) == ("pinocchio", 94, "es") else len(priority) + 1
        )

    ordered = sorted(indices, key=order)
    # A single background writer fills the alignment cache while pages render.
    def prepare_window(window):
        writer = mfa_provider.Provider(OUT, review.stores)
        try:
            pending = []
            for nxt in window:
                for row in review.page_data(nxt)[0]:
                    for entry in row["sentences"] + [row["paragraph"]]:
                        ref = candidate(entry)
                        if ref:
                            require(voices[ref] == row["voice"], "Narrator drift")
                            pending.append((ref, voices[ref], texts[ref]))
            writer.prepare(pending)
        finally:
            writer.db.close()

    ordered = [idx for idx in ordered if args.redo or not (
        (path := OUT / review.batch / (catalog.key(*review.pages[idx]) + ".json")).exists()
        and json.loads(path.read_bytes())["recipe"] == recipe)]
    windows = [ordered[:len(priority)]] if ordered else []
    for idx in ordered[len(priority):]:
        if len(windows) == 1 or len(windows[-1]) >= 160 or review.pages[windows[-1][0]][2][:4] != review.pages[idx][2][:4]:
            windows.append([])
        windows[-1].append(idx)
    pool = ThreadPoolExecutor(1)
    # Keep both aligners fed during slow rendering, with bounded prefetch.
    ahead = 3
    futures = {i: pool.submit(prepare_window, w) for i, w in enumerate(windows[:ahead])}
    deadline = float(os.environ.get("B4_DEADLINE", 0))
    starts = {window[0]: i for i, window in enumerate(windows)}
    for pos, idx in enumerate(ordered):
        dst = OUT / review.batch / (catalog.key(*review.pages[idx]) + ".json")
        if (
            dst.exists()
            and not args.redo
            and json.loads(dst.read_bytes())["recipe"] == recipe
        ):
            continue
        require(shutil.disk_usage(OUT).free > 12 * 1024**3, "Disk reserve")
        if idx in starts:
            try:
                futures.pop(starts[idx]).result()
            except TimeoutError:
                if deadline and time.time() >= deadline - 120:
                    break
                raise
            following = starts[idx] + ahead
            if following < len(windows):
                futures[following] = pool.submit(prepare_window, windows[following])
        if deadline and time.time() >= deadline - 5:
            break
        rows, _ = review.page_data(idx)
        schedule_words(rows)
        results = []
        for r in rows:
            results.append(paragraph(r))
            db.commit()
        require(
            all(
                c["timeline"] in (MFA, "standalone")
                for items in results
                for result in items
                for c in result.get("clips", [])
            ),
            "Unexpected alignment source",
        )
        dst.parent.mkdir(exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"recipe": recipe, "page": review.pages[idx], "rows": results},
                separators=(",", ":"),
            )
        )
        if dst.exists():
            previous = json.loads(dst.read_bytes())["recipe"]
            if previous != recipe:
                backup = OUT / "history" / review.batch / previous / dst.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                if not backup.exists():
                    backup.hardlink_to(dst)
        tmp.replace(dst)
        print(
            review.pages[idx],
            Counter(item.get("hold", "rendered") for row in results for item in row),
            Counter(
                c["timeline"]
                for row, r in zip(results, rows)
                for result in row[len(r["words"]) :]
                for c in result.get("clips", [])
            ),
        )


if __name__ == "__main__":
    main()
