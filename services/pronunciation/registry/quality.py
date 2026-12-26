"""Read B.4 checkpoints, classify B.3 occurrences and commit complete pages."""

import argparse
import csv
import fcntl
import io
import itertools
import json
import os
import re
import shutil
import sys
import subprocess
import time
from collections import Counter

from select_audio import catalog, digest, require
from selection_store import DB, HOME, query

ROOT = HOME / "mfa-only"
POLICY = "mfa-only-dual-v2"
HYBRID = "mfa-whisper-v1"
PLAYBACK = "playback-first-v1"
MODES = ("word", "sentence", "paragraph")
CATEGORIES = ("verified", "uncertain", "failed", "excluded")


def media(c):
    h = c["sha"]
    if not re.fullmatch("[a-f0-9]{64}", h):
        return "invalid_digest"
    path = ROOT / "media" / h[:2] / (h + ".m4a")
    if not path.exists():
        return "missing_media"
    if digest(path.read_bytes()) != h:
        return "corrupt_media"
    return None


def assess(item, result, mode):
    state = item["state"]
    if state in ("suppressed", "silent", "excluded"):
        return "excluded", state
    if "hold" in result:
        why = result["hold"]
        if why.startswith("mfa_") and why not in ("mfa_unavailable", "mfa_neighbor"):
            return "failed", why
        if why == "missing" and state == "missing":
            return "failed", "missing_selection"
        return "uncertain", why
    clips = result["clips"]
    if len(clips) != 1:
        return "failed", "clip_count"
    c = clips[0]
    ref = item.get("take") or item.get("parent")
    if not ref or ref[2] != c["master"]:
        return "failed", "wrong_master"
    error = media(c)
    if error:
        return "failed", error
    starts, tokens = c["starts"], c["tokens"]
    if (
        not starts
        or starts[0] != 0
        or len(starts) != len(tokens)
        or any(a >= b for a, b in zip(starts, starts[1:] + [c["samples"]]))
    ):
        return "failed", "invalid_timeline"
    lo, hi = item["tokens"]
    if any(not lo <= a < b <= hi for a, b in tokens) or any(
        a[1] > b[0] and a != b for a, b in itertools.pairwise(tokens)
    ):
        return "failed", "invalid_tokens"
    if c.get("timeline") not in (("standalone",) if mode == "word" else ("mfa345", HYBRID, PLAYBACK)):
        return "failed", "unexpected_aligner"
    if c["timeline"] in (HYBRID, PLAYBACK):
        minimal = c["timeline"] == PLAYBACK
        unaligned = minimal and c.get("aligner") == "none" and c.get("coarse") and not c["bounds"]
        if (not unaligned and c.get("aligner") not in ("mfa345", "whisper-base")) or type(c.get("coarse")) is not bool:
            return "failed", "invalid_provenance"
        if c["coarse"] and ((not minimal and not c["bounds"]) or starts != [0] or tokens != [[lo, hi]]):
            return "failed", "invalid_coarse_cue"
        if c["bounds"]:
            if not re.fullmatch("[a-f0-9]{64}", c.get("clock", "")):
                return "failed", "invalid_clock"
            edges = c.get("checked_edges") or []
            if [e.get("sample") for e in edges] != c["bounds"] or any(
                "hold" in e or (not e.get("end_of_master") and e.get("quiet_ms", 0) < 80 and not (minimal and e.get("method") == "aligned_midpoint"))
                for e in edges
            ):
                return "failed", "invalid_edges"
    if state == "process":
        return (
            ("verified", "whole") if not c["bounds"] else ("failed", "unexpected_cut")
        )
    realigned = c["timeline"] in ("mfa345", HYBRID, PLAYBACK) and state in (
        "listen",
        "neighbor_review",
        "needs_isolation",
        "process_cut",
    )
    if not realigned and state not in ("needs_isolation", "listen", "process_cut"):
        return "uncertain", state
    if not c["bounds"] or c["bounds"][0] < 0 or c["bounds"][1] <= c["bounds"][0]:
        return "failed", "invalid_cut"
    if not realigned and (
        item.get("processed_range", c["bounds"]) != c["bounds"]
        or item.get("timeline", c["timeline"]) != c["timeline"]
    ):
        return "failed", "cut_drift"

    return "verified", "automatic_cut"


def classify(r, results):
    words, sentences, par = r["words"], r["sentences"], r["paragraph"]
    items = words + sentences + [par]
    require(len(items) == len(results), "Manifest length mismatch")
    groups = [results[: len(words)], results[len(words) : -1], results[-1:]]
    out = {}
    for mode, entries, parts in zip(MODES, [words, sentences, [par]], groups):
        decisions = []
        for x, res in zip(entries, parts):
            if mode == "paragraph" and "sequence" in x and "clips" in res:
                seq = x["sequence"]
                if any(out["sentence"][i][2] != "verified" for i in seq):
                    cat, why = "uncertain", "component_review"
                elif res["clips"] != [groups[1][i]["clips"][0] for i in seq]:
                    cat, why = "failed", "sequence_drift"
                else:
                    cat, why = "verified", "sequence"
            else:
                cat, why = assess(x, res, mode)
            decisions.append([*x["tokens"], cat, why])
        out[mode] = decisions
        if mode == "sentence":
            for i, d in enumerate(decisions):
                if d[3] != "automatic_cut":
                    continue
                c = parts[i]["clips"][0]
                edges = c.get("checked_edges")
                for side, other in [(0, i - 1), (1, i + 1)]:
                    edge = edges[side] if edges and len(edges) == 2 else {}
                    quiet = (
                        edge.get("sample") == c["bounds"][side]
                        and edge.get("quiet_ms", 0) >= 80
                    )
                    if side == 0 and c["bounds"][0] == 0:
                        continue
                    if not 0 <= other < len(parts):
                        if side == 0:
                            d[2:] = ["uncertain", "unpaired_start"]
                        continue
                    adjacent = entries[other].get("parent") or entries[other].get(
                        "take"
                    )
                    if not adjacent or adjacent[2] != c["master"]:
                        continue
                    peer = parts[other].get("clips", [None])[0]
                    # A keyed cut has its own measured pause. A missing peer
                    # cannot invalidate that pause, but conflicting cuts still do.
                    if not peer and (quiet or (c["timeline"] == PLAYBACK and edge.get("method") == "aligned_midpoint")):
                        continue
                    if (
                        not peer
                        or not peer["bounds"]
                        or peer["timeline"] != c["timeline"]
                        or (c["timeline"] in (HYBRID, PLAYBACK) and peer.get("clock") != c["clock"])
                        or peer["bounds"][1 - side] != c["bounds"][side]
                        or (not quiet and decisions[other][2] != "verified")
                    ):
                        d[2:] = ["uncertain", "neighbor_unresolved"]
                        break
    return out


def commit(batch, pages):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for page, raw in pages:
        book, lang, voice, num = page
        require(
            all(re.fullmatch(r"[\w-]+", v) for v in (book, lang, voice, batch))
            and type(num) == int,
            "Invalid key",
        )
        data = json.loads(raw)
        require(data["page"] == page, "Page mismatch")
        rows = list(
            query(f"""select mapping from audio_current_selection where batch='{batch}' and book='{book}'
         and lang='{lang}' and voice='{voice}' and page={num} order by par""")
        )
        require(rows, "Inactive batch")
        for r, res in zip(rows, data["rows"], strict=True):
            out = classify(r, res)
            counts = Counter(
                f"{mode}.{category}.{why}"
                for mode, ds in out.items()
                for _, _, category, why in ds
            )
            writer.writerow(
                [
                    batch,
                    *page,
                    r["location"][3],
                    POLICY,
                    data["recipe"],
                    digest(raw),
                    json.dumps(out),
                    json.dumps(counts),
                ]
            )
    sql = (
        """BEGIN;
    CREATE TEMP TABLE incoming (LIKE audio_quality INCLUDING DEFAULTS) ON COMMIT DROP;
    COPY incoming(batch,book,lang,voice,page,par,policy,recipe,manifest,decisions,counts) FROM STDIN CSV;
"""
        + buf.getvalue()
        + r"""\.
    INSERT INTO audio_quality SELECT * FROM incoming ON CONFLICT(batch,book,lang,voice,page,par,policy)
    DO UPDATE SET (manifest,recipe,decisions,counts,checked_at)=(excluded.manifest,excluded.recipe,excluded.decisions,excluded.counts,now());
    COMMIT;
"""
    )
    subprocess.run([DB, "-q"], input=sql, text=True, check=True)


REFRESH = 10


def live_eta(batch, audits):
    """Blend timed trial and resumed page throughput, excluding the pause."""
    try:
        run = json.loads((ROOT / "resume.json").read_bytes())
        with (ROOT / "resume.log").open() as log:
            header = log.readline().split()
        if run["batch"] != batch or len(header) != 6 or header[1] != batch:
            return []
        total = int(header[5])
        done = dict(audits).get(header[3], 0)
        info = [("Audited pages", f"{done:,}/{total:,} ({done/total:.1%})")]
        if done >= total:
            return info + [("ETA", "Complete")]
        for key in ("worker", "audit"):
            try:
                os.kill(run[key], 0)
            except ProcessLookupError:
                return info + [("ETA unavailable", f"{key} stopped")]
        now = time.time()
        seconds = now - run["start"]
        pages = done - run["completed"]
        for path in sorted((ROOT / "trial").glob("*/summary.json"), reverse=True):
            if path.stat().st_mtime > run["start"]:
                continue
            trial = json.loads(path.read_bytes())["final"]
            if len(trial["pages"]) == run["completed"]:
                seconds += trial["elapsed"]
                pages += len(trial["pages"])
            break
        if pages <= 0 or seconds <= 0:
            return info + [("ETA", "Measuring pace")]
        remaining = (total - done) * seconds / pages
        finish = time.strftime("%a %b %d %I:%M %p %Z", time.localtime(now + remaining))
        return info + [("Avg per hour", f"{3600*pages/seconds:,.0f} pages"),
                       ("Remaining", f"~{remaining/3600:.1f} hours"),
                       ("Est. finish", finish)]
    except (OSError, ValueError, KeyError, IndexError):
        return []


def dashboard(batch, table, audits, failures, columns, color):
    def style(value, code):
        return f"\033[{code}m{value}\033[0m" if color else value

    width = min(96, columns - 1) - 4
    lines = []

    def rule(left, right):
        lines.append(style(left + "─" * (width + 2) + right, "2"))

    def row(value, code="", length=None):
        padding = width - (len(value) if length is None else length)
        edge = style("│", "2")
        lines.append(
            edge
            + " "
            + (style(value, code) if code else value)
            + " " * padding
            + " "
            + edge
        )

    def pair(label, value, code=""):
        row(label + value.rjust(width - len(label)), code)

    pending = table["all"][-1]
    total = sum(table["all"])
    done = total - pending
    state = "IN PROGRESS" if pending else "COMPLETE"
    rule("╭", "╮")
    pair("AUDIO QUALITY", state, "1;36" if pending else "1;32")
    pair(f"Batch {batch[:12]}", POLICY)
    rule("├", "┤")
    percent = done * 100 / total if total else 0
    label = f"{percent:.2f}%"
    if pending and percent >= 99.995:
        label = ">99.99%"
    elif done and percent < 0.005:
        label = "<0.01%"
    pair(f"{done:,} / {total:,} requests audited", label, "1")
    filled = width * done // total if total else 0
    row(style("█" * filled, "36") + style("░" * (width - filled), "2"), length=width)
    rule("├", "┤")

    labels = [c.title() for c in (*CATEGORIES, "pending")]
    colors = ["32", "33", "31", "2", "36"]
    sizes = [max(len(label), len(f"{n:,}")) for label, n in zip(labels, table["all"])]
    if width >= 9 + sum(sizes) + 5:
        gap, extra = divmod(width - 9 - sum(sizes), 5)
        sizes = [size + gap + (i < extra) for i, size in enumerate(sizes)]
        header = "".join(
            style(s.rjust(w), "1;" + c) for s, w, c in zip(labels, sizes, colors)
        )
        row(style("Mode     ", "1") + header, length=width)
        for mode, values in table.items():
            if mode == "all":
                rule("├", "┤")
            name = style(mode.title().ljust(9), "1" if mode == "all" else "0")
            cells = "".join(
                style(f"{n:,}".rjust(w), c if n else "2")
                for n, w, c in zip(values, sizes, colors)
            )
            row(name + cells, length=width)
    else:
        # Transpose to keep each category on one line in split terminals.
        sizes = [
            max(len(m), *(len(f"{n:,}") for n in values)) for m, values in table.items()
        ]
        gap = (width - 9 - sum(sizes)) // 4
        if gap < 1:
            for mode, values in table.items():
                pair(mode.title(), f"{sum(values):,} requests", "1")
                for label, n, code in zip(labels, values, colors):
                    pair(label, f"{n:,}", code if n else "2")
        else:

            def compact(label, values, code):
                cells = "".join(v.rjust(w + gap) for v, w in zip(values, sizes))
                pair(label, cells, code)

            compact("Status", [m.title() for m in table], "1")
            for label, values, code in zip(labels, zip(*table.values()), colors):
                compact(label, [f"{n:,}" for n in values], code)

    rule("├", "┤")
    for recipe, pages in audits:
        pair(f"MFA {recipe[:8]}", f"{pages:,} audited page/voice pairs")
    for label, value in live_eta(batch, audits):
        pair(label, value, "1;36")
    if failures is not None:
        pair(
            "Unique recording alignment failures",
            f"{failures:,}",
            "1;31" if failures else "32",
        )
    rule("├", "┤")
    pair(
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"{REFRESH}s refresh · Ctrl+C quit" if pending else "Finished",
        "2",
    )
    rule("╰", "╯")
    return "\n".join(lines)


def status(batch, total, *, columns=0, color=False):
    rows = list(
        query(f"""select json_build_array(mode,category,reason,sum(requests)) from audio_quality_summary
        where batch='{batch}' and policy='{POLICY}' group by mode,category,reason order by mode,category,reason""")
    )
    counts = Counter()
    for mode, cat, _, n in rows:
        counts[mode, cat] += n
    table = {}
    for m in (*MODES, "all"):
        keys = MODES if m == "all" else [m]
        nums = [sum(counts[k, c] for k in keys) for c in CATEGORIES]
        pending = sum(total[k] for k in keys) - sum(nums)
        table[m] = [*nums, pending]
    audits = list(
        query(f"""select json_build_array(recipe,count(distinct manifest)) from audio_quality
            where batch='{batch}' and policy='{POLICY}' group by recipe order by recipe""")
    )
    failures = ROOT / "alignment-failures.jsonl"
    failure_count = None
    if failures.exists():
        with failures.open() as f:
            failure_count = sum(1 for _ in f)
    if columns >= 52:
        return (
            dashboard(batch, table, audits, failure_count, columns, color),
            rows,
            pending,
        )
    lines = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"Batch {batch[:12]} · {POLICY}",
        f"{'Mode':12}" + "".join(f"{k:>12}" for k in (*CATEGORIES, "pending")),
    ]
    for mode, values in table.items():
        lines.append(f"{mode:12}" + "".join(f"{n:12,d}" for n in values))
    for recipe, pages in audits:
        lines.append(f"MFA only {recipe[:8]} · {pages:,} audited page/voice pairs")
    for label, value in live_eta(batch, audits):
        lines.append(f"{label}  {value}")
    if failure_count is not None:
        lines.append(f"Unique recording alignment failures: {failure_count}")
    return "\n".join(lines), rows, pending


def run(args):
    if not args.watch:
        subprocess.run(
            [DB, "-qf", catalog.HERE / "../../api/migrations/020_audio_audit.sql"],
            check=True,
        )
        lock = (ROOT / "quality.lock").open("w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    (batch,) = query(
        "select to_json(batch) from audio_current_selection group by batch"
    )
    total = dict(
        query(
            "select json_build_array(mode,sum(requests)) from audio_selection_coverage group by mode"
        )
    )
    if args.watch:
        interactive = sys.stdout.isatty() and os.getenv("TERM") != "dumb"
        color = interactive and not os.getenv("NO_COLOR")
        try:
            while True:
                columns = shutil.get_terminal_size().columns if interactive else 0
                text, _, pending = status(batch, total, columns=columns, color=color)
                if interactive:
                    text = "\033[H" + text.replace("\n", "\033[K\n") + "\033[J"
                print(text, flush=True, end="" if interactive and pending else "\n")
                if not pending:
                    return
                time.sleep(REFRESH)
        except KeyboardInterrupt:
            print()
            return
    known = {
        name
        for (name,) in query(
            f"select json_build_array(manifest) from audio_quality where batch='{batch}' and policy='{POLICY}' group by manifest"
        )
    }
    seen = {}
    while True:
        todo = []
        for path in sorted((ROOT / batch).glob("*.json")):
            stamp = path.stat().st_mtime_ns
            if seen.get(path) == stamp:
                continue
            raw = path.read_bytes()
            seen[path] = stamp
            if digest(raw) in known and not args.recheck:
                continue
            page = json.loads(raw)["page"]
            require(path.stem == catalog.key(*page), "Invalid manifest path")
            todo.append((page, raw))
            if len(todo) == 10:
                commit(batch, todo)
                todo = []
        if todo:
            commit(batch, todo)
        text, rows, pending = status(batch, total)
        print(text, flush=True)
        tmp = ROOT / "quality.tmp"
        tmp.write_text(
            json.dumps(
                {"batch": batch, "policy": POLICY, "status": text, "rows": rows},
                indent=2,
            )
        )
        tmp.replace(ROOT / "quality.json")
        if not args.follow or not pending:
            return
        time.sleep(30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--recheck", action="store_true")
    run(parser.parse_args())
