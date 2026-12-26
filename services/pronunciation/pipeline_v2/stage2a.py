"""Analyze frozen 1B inputs. Write private plans, with no queue or launch path."""

import csv
import filecmp
import hashlib
import json
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from arabic_policy import VOICES
from expansion import OUT as EXPANSION
from expansion import PAIRS
from prepare import here, root

from .limits import route
from .plan import LIMIT

OUT = root / "outputs/pronunciation-v2/stage2a"


def quantiles(values):
    data = sorted(values)
    return (
        {
            str(q): data[math.ceil(len(data) * q / 100) - 1]
            for q in (50, 90, 95, 99, 100)
        }
        if data
        else {}
    )


def select(samples):
    # Same distinct text on both voices. Include extremes as well as the median.
    for key, group in sorted(samples.items()):
        ordered = sorted(
            group.values(), key=lambda x: (len(x["spoken"]), x["prompt_sha"])
        )
        for i in sorted({0, len(ordered) // 2, len(ordered) - 1}):
            yield dict(ordered[i], stratum=key)


def analyze(path, folder):
    raw = (path / "summary.json").read_bytes()
    d = json.loads(raw)
    lang = d["language"]
    if (
        hashlib.sha256(raw).hexdigest() != path.name
        or path.parent.name != lang
        or d["stage"] != "1B"
        or d["launchable"] is not False
        or lang not in LIMIT
    ):
        raise ValueError("Expected immutable offline Stage 1B snapshot")
    voices = VOICES if lang == "ar" else tuple(PAIRS[lang])
    held_drafts = {}
    if lang == "ja":
        with (EXPANSION / "ja/readings/draft.jsonl").open() as f:
            for draft in map(json.loads, f):
                key = ":".join(str(draft[k]) for k in ("book", "page", "par", "sent"))
                if key in held_drafts:
                    raise ValueError("Duplicate Japanese draft")
                held_drafts[key] = (
                    draft["ja"],
                    draft["source"],
                    len(draft.get("katakana") or ""),
                )
    counts = Counter()
    lengths = []
    eligible = []
    samples = defaultdict(dict)
    sha = hashlib.sha256()
    with (
        (folder / (lang + ".csv")).open("w", newline="") as f,
        (path / "plan.jsonl").open("rb") as plan,
    ):
        writer = csv.writer(f)
        writer.writerow(
            [
                "location",
                "span",
                "target_sha",
                "prompt_sha",
                "characters",
                "route",
                "holds",
                "voice_budgets",
            ]
        )
        for line in plan:
            sha.update(line)
            r = json.loads(line)
            counts["rows"] += 1
            if not r["narration"]:
                counts["without_narration"] += 1
                draft_length = None
                if lang == "ja" and r["location"] in held_drafts:
                    text, source, size = held_drafts[r["location"]]
                    if text == r["text"] and source == r["source"]:
                        draft_length = size
                        counts["held_draft_above_legacy"] += int(size > LIMIT[lang])
                writer.writerow(
                    [
                        r["location"],
                        None,
                        r["target_sha"],
                        None,
                        draft_length,
                        "no_plan",
                        r["holds"],
                        None,
                    ]
                )
            for part in r["narration"]:
                prompt = part["spoken"] or ""
                n = len(prompt)
                if n:
                    lengths.append(n)
                checks = {voice: route(lang, voice, r, part) for voice in voices}
                routes = {v[0] for v in checks.values()}
                status = next(
                    k
                    for k in (
                        "text_hold",
                        "limit_hold",
                        "edge_probe",
                        "long_probe",
                        "baseline",
                    )
                    if k in routes
                )
                counts[status] += 1
                for voice, (kind, _) in checks.items():
                    if kind == "limit_hold":
                        counts["limit_" + voice] += 1
                holds = sorted(set(part["holds"] + r["holds"]))
                if n > LIMIT[lang]:
                    counts["above_legacy"] += 1
                key = hashlib.sha256(prompt.encode()).hexdigest()
                writer.writerow(
                    [
                        r["location"],
                        part["span"],
                        r["target_sha"],
                        key,
                        n,
                        status,
                        holds,
                        json.dumps(checks),
                    ]
                )
                if status == "text_hold":
                    continue
                eligible.append(n)
                if status == "limit_hold":
                    continue
                # Divide overlength prompts into comparable bands relative to V1.
                band = next(
                    (b for b in (0.5, 1, 1.5, 2, 3, 4) if n <= b * LIMIT[lang]), "tail"
                )
                samples[status + "_" + str(band)].setdefault(
                    key,
                    {
                        "language": lang,
                        "location": r["location"],
                        "span": part["span"],
                        "target_sha": r["target_sha"],
                        "prompt_sha": key,
                        "spoken": prompt,
                        "target": part.get("target"),
                        "alternate": part.get("alternate"),
                        "budgets": checks,
                        "allow_split": False,
                        "batch_size": 1,
                        "launchable": False,
                    },
                )
    if sha.hexdigest() != d["plan_sha"] or counts["rows"] != d["counts"]["sentences"]:
        raise ValueError("Stage 1B plan mismatch")
    probes = sorted(
        select(samples), key=lambda item: (len(item["spoken"]), item["prompt_sha"])
    )
    for step, item in enumerate(probes, 1):
        item["step"] = step
        item["requires_previous_pass"] = step > 1
        item["review_only"] = item["stratum"].startswith("edge_probe")

    return {
        "snapshot": path.name,
        "catalog_complete": d["catalog_complete"],
        "missing_pages": len(d["missing_pages"]),
        "counts": counts,
        "prompt_characters": quantiles(lengths),
        "screened_characters": quantiles(eligible),
        "old_limit": LIMIT[lang],
        "probes": len(probes),
        "voices": list(voices),
    }, probes


def build(paths):
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp) / "snapshot"
        folder.mkdir()
        results = {}
        with (folder / "benchmark.jsonl").open("w") as f:
            for path in sorted(paths):
                info, probes = analyze(path, folder)
                lang = path.parent.name
                if lang in results or lang not in LIMIT:
                    raise ValueError("Invalid snapshot set")
                results[lang] = info
                for item in probes:
                    print(json.dumps(item, ensure_ascii=False, sort_keys=True), file=f)
        inputs = [
            "pipeline_v2/stage2a.py",
            "pipeline_v2/limits.py",
            "pipeline_v2/pt_worker.py",
            "pipeline_v2/attempts.py",
            "pipeline_v2/plan.py",
            "worker.py",
            "fleet.py",
            "arabic_policy.py",
            "silma_worker.py",
            "build-arabic.sh",
            "expansion.py",
        ]
        report = {
            "stage": "2A",
            "launchable": False,
            "languages": results,
            "files": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in folder.iterdir()
            },
            "policy": {
                n: hashlib.sha256((here / n).read_bytes()).hexdigest() for n in inputs
            },
        }
        raw = json.dumps(report, sort_keys=True, indent=2) + "\n"
        (folder / "summary.json").write_text(raw)
        dest = OUT / hashlib.sha256(raw.encode()).hexdigest()
        if dest.exists():
            if any(
                not filecmp.cmp(p, dest / p.name, shallow=False)
                for p in folder.iterdir()
            ):
                raise ValueError("Changed snapshot")
        else:
            folder.rename(dest)
        print(dest, flush=True)
        return dest
