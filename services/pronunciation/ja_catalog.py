"""Freeze translations, stage readings and export review requests. No network calls."""

import hashlib
import json
import sqlite3
import sys
from importlib.metadata import version as installed
from pathlib import Path

import ja_luna
from ja_fragments import playback_words
from ja_stage import corpus, digest, refs, resolve, version
from japanese import prepare_reading, word_key
from prepare import roster

base = Path("work/catalog-eight")
folder = Path("outputs/audio-first-ja")


def read(p, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def inventory():
    plan = base / "full/plan.jsonl"
    if (
        hashlib.sha256(plan.read_bytes()).hexdigest()
        != read(base / "full/manifest.json")["sha256"]
    ):
        raise ValueError("plan drift")
    books = set(roster())
    if books != set(read(Path("outputs/audio-first/published.json"))):
        raise ValueError("roster drift")
    wanted = set()
    for line in plan.open():
        r = json.loads(line)
        if r["book"] in books:
            k = r["book"], r["page"]
            if "ja" not in r["targets"] or k in wanted:
                raise ValueError(k)
            wanted.add(k)
    rows = list(corpus())
    missing = wanted - {(x["book"], x["page"]) for x in rows}
    held = [
        k
        for k in read(base / "holds.json")
        if k.endswith(":ja") and k.split(":")[0] in books
    ]
    if {b for b, p in wanted} != books or any(not x["ja"].strip() for x in rows):
        raise ValueError("incomplete")
    print("missing", len(missing), "held", len(held), "available sentences", len(rows))
    return rows, missing, held


def asset(v, surface, reading):
    return digest([version, *word_key(v["id"], v["sha256"], surface, reading)])


def bind(row, pane, indices, voice):
    """Exact projection only. A grouped counter may cover multiple original tokens."""
    t = ""
    bounds = {}
    for i in indices:
        if pane["sentIds"][i] != row["sent"]:
            raise ValueError("sentence")
        a = len(t)
        t += pane["words"][i]
        bounds[a] = (len(t), i)
        t += pane["spaces"][i]
    if t.rstrip() != row["ja"].rstrip():
        raise ValueError("pane drift")
    mapping = {}
    for a, b, w, r in row.get("audio_words", row["words"]):
        if a not in bounds or row["ja"][a:b] != w:
            raise ValueError("boundary")
        at = a
        while at < b:
            if at not in bounds:
                raise ValueError("gap")
            at, i = bounds[at]
            if at > b or i in mapping:
                raise ValueError("crossing")
            key = asset(voice, w, r)
            mapping[i] = {
                "surface": pane["words"][i],
                "reading": r,
                "asset": key,
                "url": f"/pronunciation/ja/{key}.flac",
            }
    return mapping


def manual_passage(row, decision):
    """Explicit, reviewed alternatives for nonstandard headings and long passages."""
    from japanese import check_reading, kana

    text = row["ja"]
    words = decision["words"]
    cursor = 0
    for a, b, w, r in words:
        check_reading(r)
        if (
            not cursor <= a < b <= len(text)
            or text[a:b] != w
            or any(c.isalnum() for c in text[cursor:a])
        ):
            raise ValueError("manual span drift")
        cursor = b
    if not words or any(c.isalnum() for c in text[cursor:]):
        raise ValueError("missing manual readings")
    parts = []
    cursor = 0
    for end in [*decision.get("cuts", []), len(text)]:
        if not cursor < end <= len(text) or any(a < end < b for a, b, w, r in words):
            raise ValueError("invalid cut")
        sub = [(a, b, w, r) for a, b, w, r in words if cursor <= a and b <= end]
        prompt = text[cursor:end]
        for a, b, w, r in reversed(sub):
            prompt = prompt[: a - cursor] + kana(r, True) + prompt[b - cursor :]
        if not sub or len(prompt) > 135:
            raise ValueError("manual chunk length")
        parts.append(
            {
                "ja": text[cursor:end],
                "start": cursor,
                "end": end,
                "katakana": prompt,
                "hiragana": kana(prompt),
                "full": "".join(r for a, b, w, r in sub),
            }
        )
        cursor = end
    return dict(
        row,
        parts=parts,
        words=words,
        holds=[],
        **{k: "".join(p[k] for p in parts) for k in ["katakana", "hiragana", "full"]},
    )


def stage(rows, *, luna=False, destination=None, decisions_dir=None):
    return _stage(
        rows, destination or folder, decisions_dir or destination or folder, luna
    )


def _stage(rows, folder, config, luna):
    folder.mkdir(parents=True, exist_ok=True)
    glossary = read(config / "glossary.json", {})
    manual = read(config / "manual.json", {})
    decisions = read(config / "reviewed.json", {})
    approved = read(config / "reviewed-luna.json", {}) if luna else {}
    versions = {
        n: installed(n) for n in ["sudachipy", "sudachidict-core", "pyopenjtalk-plus"]
    }
    policy = hashlib.sha256(
        Path(__file__).with_name("ja_stage.py").read_bytes()
    ).hexdigest()
    cache = sqlite3.connect(folder / "cache.db")
    cache.execute("create table if not exists readings(k text primary key,data text)")
    answers = ja_luna.cached(config / "luna") if luna else {}
    pending = {}
    todo = {}
    count = 0
    words = set()
    chars = 0
    with (folder / "draft.tmp").open("w") as f:
        for i, row in enumerate(rows):
            g = glossary.get(row["book"], {})
            k = digest([version, versions, policy, row, g])
            cached = cache.execute(
                "select data from readings where k=?", (k,)
            ).fetchone()
            if cached:
                x = json.loads(cached[0])
            else:
                x = resolve(row, g)
                cache.execute(
                    "insert into readings values(?,?)",
                    (k, json.dumps(x, ensure_ascii=False)),
                )
                if i % 100 == 0:
                    cache.commit()
            if k in manual:
                x = manual_passage(row, manual[k])
            elif k in approved or (k in decisions and x["holds"]):
                # Explicit review is authoritative, including non-held conflicts
                # raised by the bilingual pass. Preserve approved book entries.
                spans = [w[:3] for w in x["words"]]
                response = approved[k] if k in approved else decisions[k]
                d = prepare_reading(row["ja"], spans, response)
                edits = {
                    a: (w, r)
                    for (a, b, w, old), r in zip(x["words"], d["reads"], strict=True)
                    if (k in approved and r != old) or [a, w] in x["holds"]
                }
                if any(w in g and g[w] != r for w, r in edits.values()):
                    raise ValueError("review conflicts with glossary " + k)
                x = resolve(row, g, edits)
                if x["holds"] or [w[:3] for w in x["words"]] != spans:
                    raise ValueError(k)
            else:
                if luna and (
                    ja_luna.targets(x) if luna == "selective" else ja_luna.spans(x)
                ):
                    lk = ja_luna.key(x)
                    if lk not in answers:
                        pending[lk] = {
                            field: x[field] for field in ("source", "ja", "words")
                        }
                        x["holds"].append([0, "pending Luna"])
                    else:
                        try:
                            x = ja_luna.merge(
                                row, x, answers[lk], g, selective=luna == "selective"
                            )
                        except ValueError as exc:
                            x["holds"].append([0, "invalid Luna: " + str(exc)])
                if x["holds"]:
                    todo[k] = dict(
                        row,
                        spans=[w[:3] for w in x["words"]],
                        review=x["holds"],
                        glossary=g,
                        proposal=x.get("luna"),
                    )
            if k not in manual and (
                not x["full"]
                or len(x["katakana"]) > 135
                or not x["words"]
                or any(c.isascii() and c.isalpha() for c in row["ja"])
            ):
                x["holds"].append([0, "manual passage review"])
            count += bool(x["holds"])
            chars += len(x["katakana"])
            x["audio_words"] = playback_words(x)
            words.update((w, r) for a, b, w, r in x["audio_words"])
            f.write(json.dumps(dict(x, key=k), ensure_ascii=False) + "\n")
    cache.commit()
    cache.close()
    (folder / "draft.tmp").replace(folder / "draft.jsonl")
    if luna:
        (folder / "luna-requests.json").write_text(
            json.dumps(pending, ensure_ascii=False)
        )
    (folder / "requests.json").write_text(json.dumps(todo, ensure_ascii=False))
    print(
        "review sentences",
        count,
        "requests",
        len(todo),
        "unique words",
        len(words),
        "prompt characters",
        chars,
    )
    return count, versions


if __name__ == "__main__":
    rows, missing, held = inventory()
    if sys.argv[1] == "status":
        sys.exit()
    if sys.argv[1] != "plan":
        raise SystemExit("status | plan")
    luna = "selective" if "--luna-selective" in sys.argv else "--luna" in sys.argv
    count, versions = stage(rows, luna=luna)
    manifest = {
        "version": version,
        "dependencies": versions,
        "luna": ja_luna.MODEL if luna else None,
        "selective": luna == "selective",
        "voices": refs(),
        "missing": sorted(missing),
        "held": held,
        "review": count,
        "sha256": hashlib.sha256((folder / "draft.jsonl").read_bytes()).hexdigest(),
    }
    (folder / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2)
    )
