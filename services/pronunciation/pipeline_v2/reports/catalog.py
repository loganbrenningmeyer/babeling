"""Read-only Stage 4 coverage audit. Flag changed reader offsets and missing pages."""

import csv
import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import matplotlib.pyplot as plt


def audit(home):
    summary = json.loads((home / "summary.json").read_text())
    corrections = {}
    if summary["stage"] in ("4F", "4G"):
        raw = Path(__file__).resolve().parents[1].joinpath("focused.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != summary["policy"]["focused.json"]:
            raise ValueError("policy drift")
        corrections = json.loads(raw)
    base = home.parents[1] / "stage1"
    report = home / "reports"
    report.mkdir(exist_ok=True)
    books = defaultdict(Counter)
    with closing(
        sqlite3.connect((home / "ledger.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        if (
            json.loads(
                db.execute('select value from meta where name="manifest"').fetchone()[0]
            )
            != summary
        ):
            raise ValueError("wrong ledger")
        if (
            db.execute("pragma quick_check").fetchone() != ("ok",)
            or db.execute("pragma foreign_key_check").fetchone()
        ):
            raise ValueError("corrupt ledger")
        if db.execute("select count(*) from attempt").fetchone()[0]:
            raise ValueError("Expected an unlaunched ledger")
        for lang, voice in summary["profiles"].items():
            for kind, field in [("word", "word_units"), ("passage", "passage_units")]:
                actual = dict(
                    db.execute(
                        "select voice,count(*) from request join occurrence on request.id=occurrence.request where lang=? and kind=? group by voice",
                        (lang, kind),
                    )
                )
                if actual != {
                    v: summary["languages"][lang]["counts"][field] for v in voice
                }:
                    raise ValueError((lang, kind))
    with (
        (report / "holds.csv").open("w") as out,
        (report / "missing-pages.csv").open("w") as miss,
    ):
        writer = csv.writer(out)
        missing = csv.writer(miss)
        writer.writerow(
            ["language", "location", "reason", "text", "source", "neighbors"]
        )
        missing.writerow(["language", "book", "page"])
        for lang, d in summary["languages"].items():
            folder = home / lang / "catalog"
            for b, n in d["missing_pages"]:
                missing.writerow([lang, b, n])
                books[lang, b]["unavailable_pages"] += 1
            for r in map(
                json.loads, (folder / "review.jsonl").read_text().splitlines()
            ):
                writer.writerow(
                    [
                        lang,
                        r["location"],
                        " ".join(r["flags"]),
                        r["text"],
                        r["source"],
                        " ".join(r["neighbors"]),
                    ]
                )
            counts = Counter()
            with (
                (base / lang / d["snapshot"] / "plan.jsonl").open() as before,
                (folder / "plan.jsonl").open() as after,
            ):
                for x, y in zip(before, after, strict=True):
                    original, r = json.loads(x), json.loads(y)
                    rule = corrections.get(lang + "|" + original["location"])
                    if rule and "text" in rule and r["text"] != original["text"]:
                        key = [
                            lang,
                            original["location"],
                            original["text"],
                            original["source"],
                        ]
                        if (
                            hashlib.sha256(
                                json.dumps(key, ensure_ascii=False).encode()
                            ).hexdigest()
                            != rule["bind"]
                        ):
                            raise ValueError("stale edit")
                        original.update(
                            text=rule["text"],
                            target_sha=hashlib.sha256(
                                rule["text"].encode()
                            ).hexdigest(),
                        )
                    if any(
                        original[k] != r[k]
                        for k in ("source", "location", "text", "target_sha")
                    ):
                        raise ValueError(r["location"])
                    b = r["location"].split(":")[0]
                    counts[r["status"]] += 1
                    books[lang, b][r["status"]] += 1
                    if r["status"] != "planned":
                        continue
                    t = r["text"]
                    stop = (
                        (r["evidence"] or {}).get("stop", len(t))
                        if lang in ("ko", "pt")
                        else len(t)
                    )
                    for kind in ("words", "narration"):
                        cursor = 0
                        gaps = []
                        for item in r[kind]:
                            a, z = item["span"]
                            if not cursor <= a < z <= stop:
                                raise ValueError(r["location"])
                            gaps.append(t[cursor:a])
                            cursor = z
                        gaps.append(t[cursor:stop])
                        for gap in gaps:
                            if not any(c.isalnum() for c in gap):
                                continue
                            import re

                            if (
                                (
                                    lang == "pt"
                                    or (
                                        lang == "ja"
                                        and r.get("excluded_notes")
                                        and gap == "？[17]」"
                                        and t.endswith(gap)
                                        and r["excluded_notes"]
                                        == [[len(t) - 5, len(t) - 1]]
                                        and kind == "words"
                                    )
                                )
                                and all(
                                    m[0] in r["source"]
                                    for m in re.finditer(r"\[\d+\]", gap)
                                )
                                and not any(
                                    c.isalnum() for c in re.sub(r"\[\d+\]", "", gap)
                                )
                            ):
                                continue
                            raise ValueError((r["location"], kind, gap))
            if any(
                counts[k] != d["counts"].get(k, 0)
                for k in ("planned", "silent", "held")
            ):
                raise ValueError(lang)
    with (report / "books.csv").open("w") as f:
        w = csv.writer(f)
        fields = ["planned", "held", "silent", "unavailable_pages"]
        w.writerow(["language", "book", *fields])
        for (lang, b), c in sorted(books.items()):
            w.writerow([lang, b, *[c[k] for k in fields]])
    chart(summary, report)


def chart(summary, report):
    fig, ax = plt.subplots(figsize=(10.1, 4.4))
    fig.subplots_adjust(left=0.17, right=0.96, top=0.68, bottom=0.18)
    fig.text(
        0.04,
        0.88,
        "V2 catalog   /   Rows with complete narration plans",
        weight="bold",
        fontsize=17,
        color="#153d35",
    )
    fig.text(
        0.04,
        0.795,
        "Same available reader rows at both stages. Higher is better. Silent rows excluded. Audio quality has not been evaluated here.",
        fontsize=9,
    )
    for i, (lang, title) in enumerate(
        [("ar", "Arabic"), ("ja", "Japanese"), ("ko", "Korean"), ("pt", "Portuguese")]
    ):
        c = summary["languages"][lang]["counts"]
        y = 3 - i
        n = c["rows"] - c.get("silent", 0)
        prev = c["previous"]
        now = c["narration_planned"]
        ax.barh(y, 100, color="#ebeff0", height=0.58)
        ax.barh(y, now / n * 100, color="#12967b", height=0.58)
        ax.barh(y, prev / n * 100, color="#355869", height=0.58)
        ax.text(-2, y, title, ha="right", va="center", weight="bold")
        ax.text(2, y, f"{prev:,} → {now:,} of {n:,}", color="white", va="center")
        ax.text(102, y, f"+{c['gained']:,} / −{c['lost']:,}", va="center", fontsize=10)
        ax.text(124, y, f"{c['held']:,}", ha="right", va="center")
    ax.text(102, 3.6, "Gained / lost", fontsize=9)
    ax.text(124, 3.6, "Held", ha="right", fontsize=9)
    ax.set(xlim=(0, 125), ylim=(-0.5, 3.9))
    ax.axis("off")
    fig.text(
        0.04,
        0.075,
        "Blue = Stage 2B baseline     Green = Stage 4 gain     Gray = remaining gap",
        fontsize=10,
    )
    fig.text(
        0.96,
        0.075,
        f"{summary['unavailable_pages']:,} unavailable pages excluded",
        ha="right",
        fontsize=9,
    )
    fig.savefig(report / "coverage.png", dpi=155)


if __name__ == "__main__":
    audit(Path(sys.argv[1]).resolve())
