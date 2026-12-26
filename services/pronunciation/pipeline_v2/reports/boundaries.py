"""Compare frozen catalogs and exercise actual group lookups per word and voice."""

import csv
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

import matplotlib.pyplot as plt

from ..group_playback import at, sequence


def audit(home):
    manifest = json.loads((home / "summary.json").read_text())
    base = home.parents[1] / "stage4f" / manifest["parent"]
    groups = json.loads((home / "groups.json").read_text())
    out = home / "reports"
    out.mkdir(exist_ok=True)
    counts = Counter()
    rows = {}
    with (base / "reports/triage.csv").open() as stream:
        expected = {
            (x["language"], x["location"])
            for x in csv.DictReader(stream)
            if x["priority"] == "neighbor boundary"
        }
    for lang in manifest["languages"]:
        name = Path(lang) / "catalog/plan.jsonl"
        with (home / name).open() as new, (base / name).open() as old:
            for a, b in zip(old, new, strict=True):
                if a == b:
                    continue
                x, y = json.loads(a), json.loads(b)
                if (
                    x["status"] != "held"
                    or y["status"] != "planned"
                    or any(
                        x[k] != y[k]
                        for k in (
                            "location",
                            "text",
                            "target_sha",
                            "source",
                            "neighbors",
                        )
                    )
                ):
                    raise ValueError("Unexpected plan change")
                if x["words"] and [w["span"] for w in x["words"]] != [
                    w["span"] for w in y["words"]
                ]:
                    raise ValueError("Word moved")
                loc = y["location"]
                rows[lang, loc] = y
                if (lang, loc) in expected:
                    counts[lang] += 1
                elif not y.get("excluded_notes"):
                    raise ValueError("Unrelated change")
    if expected - rows.keys():
        raise ValueError("Unresolved neighbor")
    checks = 0
    with (
        closing(
            sqlite3.connect(
                (home / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as db,
        (out / "boundaries.csv").open("w", encoding="utf-8-sig") as f,
    ):
        writer = csv.writer(f)
        writer.writerow(
            [
                "language",
                "reader locations",
                "reader spans",
                "text",
                "takes per voice",
                "spoken prompts in order",
                "group",
            ]
        )
        for g in groups:
            lang = g["language"]
            gid = g["id"]
            members = g["members"]
            for voice in manifest["profiles"][lang]:
                once = sequence(db, lang, voice, [gid])
                if len(once) != len(g["pieces"]) or once != sequence(
                    db, lang, voice, [gid] * len(members)
                ):
                    raise ValueError("Repeated or missing take")
                for item, piece in zip(once, g["pieces"], strict=True):
                    (prompt,) = db.execute(
                        "select prompt from request where id=?", (item["request"],)
                    ).fetchone()
                    if prompt != piece["spoken"] or item["pause_ms"] != piece.get(
                        "pause", 0
                    ):
                        raise ValueError("Prompt drift")
                for m in members:
                    r = rows[lang, m["location"]]
                    if (
                        r["text"][slice(*m["span"])]
                        != g["text"][slice(*m["group_span"])]
                    ):
                        raise ValueError("Offset drift")
                    for w in r["words"]:
                        a, b = w["span"]
                        if m["span"][0] <= a < b <= m["span"][1]:
                            if any(
                                at(db, lang, voice, m["location"], i) != once
                                for i in (a, b - 1)
                            ):
                                raise ValueError("Wrong playback")
                            checks += 1
            writer.writerow(
                [
                    lang,
                    " + ".join(m["location"] for m in members),
                    [m["span"] for m in members],
                    g["text"],
                    len(g["pieces"]),
                    " | ".join(q["spoken"] for q in g["pieces"]),
                    gid,
                ]
            )
    if checks != sum(
        len(r["words"]) * len(manifest["profiles"][l]) for (l, _), r in rows.items()
    ):
        raise ValueError("Unowned words")
    print(counts, checks, "word/voice checks")
    fig, ax = plt.subplots(figsize=(8.4, 3.2))
    ax.axis("off")
    ax.set(xlim=(-6, 23), ylim=(-1, 5))
    ax.text(
        -6,
        4.48,
        "Neighboring sentence boundaries   /   Stage 4G",
        weight="bold",
        fontsize=15,
    )
    ax.text(
        -6,
        3.9,
        f"{len(expected)} of {len(expected)} flagged reader rows resolved   •   Counts exclude the linked Japanese footnote row",
        fontsize=10,
    )
    for i, (lang, title) in enumerate(
        [("ja", "Japanese"), ("ar", "Arabic"), ("pt", "Portuguese"), ("ko", "Korean")]
    ):
        y = 3 - i * 0.78
        ax.text(-6, y, title, va="center")
        ax.barh(y, counts[lang], height=0.48, color="#007462")
        ax.text(counts[lang] + 0.4, y, f"{counts[lang]} / {counts[lang]}", va="center")
    ax.text(
        -6,
        -0.65,
        "Rows cleared for planning / rows flagged in 4F   •   Higher is better",
        fontsize=9,
    )
    fig.tight_layout()
    fig.savefig(out / "boundaries.png", dpi=170)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
