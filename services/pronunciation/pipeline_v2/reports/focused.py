"""Validate scoped 4F changes and export private replacement edition pages."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def edition_page(root, l, old, new, pages):
    book, page, par, sent = old["location"].split(":")
    rel = Path(book) / "pages" / f"{int(page):05}" / (l + ".json")
    path = (
        root
        / "work"
        / ("catalog-portuguese" if l == "pt" else "catalog-eight")
        / "editions"
        / rel
    )
    if rel not in pages:
        pages[rel] = json.loads(path.read_bytes())
    (target,) = [
        s
        for p in pages[rel]["paragraphs"]
        if p["par_id"] == int(par)
        for s in p["sentences"]
        if s["sent_id"] == int(sent)
    ]
    if target["target"] != old["text"]:
        raise ValueError(("edition drift", rel))
    target["target"] = new["text"]


def verify(old, new, l, rules):
    key = l + "|" + old["location"]
    data = [l, old["location"], old["text"], old["source"]]
    rule = rules.get(key, {})
    bound = rule.get("bind") == sha(json.dumps(data, ensure_ascii=False).encode())
    if (
        new["location"] != old["location"]
        or new["source"] != old["source"]
        or sha(new["text"].encode()) != new["target_sha"]
    ):
        raise ValueError(key)
    if old != new and not bound:
        raise ValueError(("unapproved change", key))
    if old["text"] != new["text"] and rule.get("text") != new["text"]:
        raise ValueError(key)
    if old["status"] != "held" and (
        old["status"] != new["status"] or old["words"] != new["words"]
    ):
        raise ValueError(("regression", key))
    if old["status"] == "planned" and old["narration"] != new["narration"]:
        if rule.get("mode") != "trim":
            raise ValueError(key)
        for a, b in zip(old["narration"], new["narration"], strict=True):
            for field in ("spoken", "alternate"):
                if a.get(field, "").removesuffix("}").rstrip() != b.get(field, ""):
                    raise ValueError(key)
    if old["text"] != new["text"] and any(
        "}" in p["spoken"] or "�" in p["spoken"] for p in new["narration"]
    ):
        raise ValueError(("dirty prompt", key))
    return bound


def audit(base, home):
    root = Path(__file__).resolve().parents[4]
    summary = json.loads((home / "summary.json").read_text())
    raw = (Path(__file__).resolve().parents[1] / "focused.json").read_bytes()
    if summary["stage"] != "4F" or summary["policy"]["focused.json"] != sha(raw):
        raise ValueError("rules changed")
    rules = json.loads(raw)
    pages = {}
    counts = {}
    changes = []
    for lang in ("ar", "ja", "ko", "pt"):
        c = counts[lang] = Counter()
        with (
            (base / lang / "catalog/plan.jsonl").open() as x,
            (home / lang / "catalog/plan.jsonl").open() as y,
        ):
            for a, b in zip(x, y, strict=True):
                old, new = json.loads(a), json.loads(b)
                matched = verify(old, new, lang, rules)
                if old["status"] == "held":
                    c[new["status"]] += 1
                if matched:
                    changes.append(
                        {
                            "language": lang,
                            "location": new["location"],
                            "previous": old["status"],
                            "status": new["status"],
                            "mode": rules[lang + "|" + old["location"]]["mode"],
                            "before": old["text"],
                            "after": new["text"],
                            "source": new["source"],
                        }
                    )
                if old["text"] != new["text"]:
                    edition_page(root, lang, old, new, pages)
                    c["edits"] += 1
    if len(changes) != len(rules):
        raise ValueError("Unmatched rules")
    for rel, p in pages.items():
        dest = home / "editions" / rel
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(json.dumps(p, ensure_ascii=False))
    out = home / "reports"
    out.mkdir(exist_ok=True)
    (out / "repairs.json").write_text(
        json.dumps({"counts": counts, "changes": changes}, indent=2, ensure_ascii=False)
    )
    print(counts, len(pages))
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.axis("off")
    ax.set(xlim=(-26, 160), ylim=(-0.5, 6))
    ax.text(
        -26,
        5.48,
        "Stage 4E → 4F    /    Previously held catalog rows",
        fontsize=15,
        weight="bold",
    )
    ax.text(
        -26,
        4.89,
        "Green shows the share ready for narration. Silent rows need no recording.",
        fontsize=10,
    )
    for x, t in [
        (-26, "Language"),
        (0, "Ready / previous holds"),
        (105, "Silent"),
        (129, "Held"),
        (157, "Text edits*"),
    ]:
        ax.text(x, 4.19, t, weight="bold", ha="left" if x <= 0 else "right")
    for i, (l, c) in enumerate(
        zip(
            ["Overall", "Arabic", "Japanese", "Korean", "Portuguese"],
            [sum(counts.values(), Counter()), *counts.values()],
            strict=True,
        )
    ):
        y = 3.56 - i * 0.82
        n = c["planned"] + c["silent"] + c["held"]
        ax.text(-26, y, l, va="center", weight="normal" if i else "bold")
        ax.barh(y, 50, height=0.46, color="#e4ecec")
        ax.barh(y, 50 * c["planned"] / max(1, n), height=0.46, color="#007462")
        for x, v in [
            (81, f"{c['planned']} / {n}"),
            (105, c["silent"]),
            (129, c["held"]),
            (157, c["edits"]),
        ]:
            ax.text(x, y, str(v), ha="right", va="center")
    ax.text(
        -26,
        -0.45,
        "* Text edits include punctuation cleanup on previously ready rows. They can overlap other columns.",
        fontsize=9,
    )
    fig.tight_layout()
    fig.savefig(out / "focused.png", dpi=170)


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:]))
