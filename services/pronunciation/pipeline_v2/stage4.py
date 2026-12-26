"""Build a private catalog ledger, retaining an explicit inventory of every hold."""

import hashlib
import json
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from expansion import OUT as EXPANSION
from prepare import here

from .assessment import assess, edge_votes
from .clauses import plan
from .context_catalog import improve
from .focused import apply as focus
from .limits import route
from .reconcile_catalog import ROUTINE, arabic_plan, eligible, reconcile
from .retry_catalog import retry
from .reuse import approved, key, profiles, resolve
from .review_catalog import edge_index
from .review_catalog import review as review_row
from .stage2b import OUT, SCHEMA, STORE, populate


def sha(data):
    return hashlib.sha256(data).hexdigest()


def frozen(path):
    raw = (path / "summary.json").read_bytes()
    if sha(raw) != path.name:
        raise ValueError("Snapshot digest mismatch")
    return json.loads(raw)


def baseline(lang, row):
    if row["holds"] or not row["narration"]:
        return False
    if lang == "ar":
        return all(plan(row, p)[0] for p in row["narration"])
    return all(
        not p["holds"] and route(lang, "", row, p)[0] == "baseline"
        for p in row["narration"]
    )


def validate(r):
    for group in ("words", "narration"):
        end = 0
        for u in r[group]:
            a, b = u["span"]
            if not end <= a < b <= len(r["text"]):
                raise ValueError(r["location"])
            end = b
    if r["narration"] and any(
        not any(
            a <= w["span"][0] < w["span"][1] <= b
            for a, b in (p["span"] for p in r["narration"])
        )
        for w in r["words"]
    ):
        raise ValueError("Unowned word " + r["location"])


def prepare(lang, path, dest, drafts, answers, forms, decisions=None):
    src = frozen(path)
    neighbors = edge_index(lang, path / "plan.jsonl", decisions) if decisions else {}
    retry_links = {}
    if decisions and "retry" in decisions:
        for pair, v in edge_index(
            lang, path / "plan.jsonl", decisions["retry"]
        ).items():
            old = neighbors.get(pair)
            retry_links[pair] = v if old in (None, "U") else old
    votes = (
        edge_votes(lang, path / "plan.jsonl", decisions)
        if decisions and "assessment" in decisions
        else {}
    )
    counts = Counter()
    reasons = Counter()
    changes = Counter()
    pages = set()
    dest.mkdir(parents=True)
    digest = hashlib.sha256()
    before = hashlib.sha256()
    with (
        (path / "plan.jsonl").open("rb") as lines,
        (dest / "plan.jsonl").open("wb") as out,
        (dest / "review.jsonl").open("w") as review,
        (dest / "changes.jsonl").open("w") as log,
    ):
        for line in lines:
            before.update(line)
            r = json.loads(line)
            loc = r["location"]
            pages.add(tuple(loc.split(":")[:2]))
            counts["rows"] += 1
            if sha(r["text"].encode()) != r["target_sha"]:
                raise ValueError("Text drift")
            old = baseline(lang, r)
            counts["previous"] += int(old)
            changeset = reconcile(lang, r, drafts.get(loc), answers, forms)
            if decisions:
                changeset.extend(
                    review_row(lang, r, drafts.get(loc), decisions, neighbors)
                )
            if decisions and "retry" in decisions:
                changeset.extend(
                    retry(lang, r, drafts.get(loc), decisions, retry_links)
                )
            if decisions and decisions.get("context"):
                changeset.extend(
                    improve(lang, r, drafts.get(loc), decisions, retry_links)
                )
            if decisions and "assessment" in decisions:
                changeset.extend(assess(lang, r, drafts.get(loc), decisions, votes))
            if decisions and "focused" in decisions:
                changeset.extend(focus(lang, r, decisions["focused"], forms))
            if changeset:
                changes.update(changeset)
                print(json.dumps([loc, changeset]), file=log)
            silent = r["holds"] in (["silent"], ["reviewed_exclusion"])
            flags = set(r["holds"])
            narr = []
            word = []
            if not r["holds"]:
                validate(r)
                if not r["narration"]:
                    flags.add("no_narration")
                for w in r["words"]:
                    if w["holds"]:
                        word.extend(w["holds"])
                    elif w["spoken"]:
                        counts["word_units"] += 1
                for p in r["narration"]:
                    if lang == "ar":
                        pieces, status = arabic_plan(r, p)
                        if not pieces:
                            narr.extend(p["holds"] or [status])
                        else:
                            if "".join(
                                "".join(x["spoken"] for x in pieces).split()
                            ) != "".join(p["spoken"].split()):
                                raise ValueError("Arabic text loss")
                            counts["passage_units"] += len(pieces)
                    elif p["holds"]:
                        narr.extend(p["holds"])
                    elif eligible(lang, p):
                        counts["passage_units"] += 1
                    else:
                        raise ValueError("Unclassified prompt")
                flags.update(narr + word)
            if silent:
                status = "silent"
            elif flags:
                status = "held"
            else:
                status = "planned"
            counts[status] += 1
            ready = not r["holds"] and not narr and bool(r["narration"])
            counts["narration_planned"] += int(ready)
            counts["lost"] += int(old and not ready)
            counts["gained"] += int(not old and ready)
            if status == "held":
                reasons.update(flags)
                print(
                    json.dumps(
                        {
                            "flags": sorted(flags),
                            "location": loc,
                            "text": r["text"],
                            "source": r["source"],
                            "neighbors": r["neighbors"],
                            "evidence": r["evidence"],
                            "passages": r["narration"],
                            "held_words": [w for w in r["words"] if w["holds"]],
                        },
                        ensure_ascii=False,
                    ),
                    file=review,
                )
            r["status"] = status
            raw = (json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n").encode()
            digest.update(raw)
            out.write(raw)
    if (
        before.hexdigest() != src["plan_sha"]
        or counts["rows"] != src["counts"]["sentences"]
    ):
        raise ValueError("Incomplete input")
    return {
        "snapshot": path.name,
        "plan_sha": digest.hexdigest(),
        "counts": dict(counts),
        "pages_with_rows": len(pages),
        "missing_pages": src["missing_pages"],
        "flags": dict(reasons),
        "actions": dict(changes),
    }


def build(
    stage,
    *,
    reviewed=False,
    retried=False,
    context=False,
    assessed=False,
    focused=False,
):
    assessed = assessed or focused
    context = context or assessed
    retried = retried or context
    reviewed = reviewed or retried
    info = frozen(stage)
    if info["stage"] != "2A" or info["launchable"] is not False:
        raise ValueError("Expected offline stage 2A")
    for name, digest in info["policy"].items():
        if sha((here / name).read_bytes()) != digest:
            raise ValueError("Stale worker " + name)
    langs = info["languages"]
    voices = {l: profiles(l) for l in langs}
    choices = approved()
    sources = {
        p.name: sha(p.read_bytes())
        for p in [
            *Path(__file__).parent.glob("*.py"),
            *Path(__file__).parent.glob("*.json"),
            here / "arabic_numbers.py",
            here / "ja_luna.py",
            here / "ja_stage.py",
            here / "reviewed-prompts.json",
        ]
        if not p.name.startswith("test_")
    }
    import arabic
    import ja_luna

    answers = (
        ja_luna.cached(here.parents[1] / "outputs/audio-first-ja/luna")
        if "ja" in langs
        else {}
    )
    forms = {}
    if "ar" in langs:
        forms["ar"] = arabic.numeric_forms(arabic.OUT)
    if "ko" in langs:
        roman = {}
        for decision in json.loads((here / "reviewed-prompts.json").read_text())[
            "ko"
        ].values():
            for k, v in decision.get("forms", {}).items():
                if k.startswith("word|"):
                    roman.setdefault(k[5:], set()).add(v)
        forms["ko"] = {k: next(iter(v)) for k, v in roman.items() if len(v) == 1}
    sources["readings"] = key(answers, forms)
    drafts = {}
    if "ja" in langs:
        data = (EXPANSION / "ja/readings/draft.jsonl").read_bytes()
        sources["draft"] = sha(data)
        for d in map(json.loads, data.splitlines()):
            if d["holds"]:
                drafts[":".join(str(d[k]) for k in ("book", "page", "par", "sent"))] = d
    decisions = (
        json.loads(Path(__file__).with_name("catalog_decisions.json").read_text())
        if reviewed
        else None
    )
    if retried:
        decisions["retry"] = json.loads(
            Path(__file__).with_name("retries.json").read_text()
        )
    if context:
        decisions["context"] = True
    if assessed:
        decisions["assessment"] = json.loads(
            Path(__file__).with_name("assessments.json").read_text()
        )
    if focused:
        decisions["focused"] = json.loads(
            Path(__file__).with_name("focused.json").read_text()
        )
    batch = key(
        stage.name,
        voices,
        sources,
        sorted(choices.items()),
        "4F"
        if focused
        else "4E"
        if assessed
        else "4D"
        if context
        else "4C"
        if retried
        else reviewed,
    )
    base = OUT.parent / (
        "stage4f"
        if focused
        else "stage4e"
        if assessed
        else "stage4d"
        if context
        else "stage4c"
        if retried
        else "stage4b"
        if reviewed
        else "stage4"
    )
    dest = base / batch
    base.mkdir(exist_ok=True)
    if dest.exists():
        saved = json.loads((dest / "summary.json").read_text())
        with closing(
            sqlite3.connect((dest / "ledger.db").as_uri() + "?mode=ro", uri=True)
        ) as db:
            if (
                saved["batch"] != batch
                or json.loads(
                    db.execute(
                        "select value from meta where name='manifest'"
                    ).fetchone()[0]
                )
                != saved
            ):
                raise ValueError("Manifest mismatch")
            for k, l, v, kind, master in db.execute(
                "select lookup,lang,voice,kind,master from request where state='reuse'"
            ):
                if resolve(choices, STORE, k, l, v, kind) != master:
                    raise ValueError("Approval drift")
        for l, d in saved["languages"].items():
            if sha((dest / l / "catalog/plan.jsonl").read_bytes()) != d["plan_sha"]:
                raise ValueError("Plan drift")
        print(dest)
        return dest
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        folder = Path(tmp) / "catalog"
        folder.mkdir()
        result = {
            "stage": "4F"
            if focused
            else "4E"
            if assessed
            else "4D"
            if context
            else "4C"
            if retried
            else "4B"
            if reviewed
            else "4",
            "launchable": False,
            "input": stage.name,
            "batch": batch,
            "profiles": voices,
            "policy": sources,
            "routine": ROUTINE,
            "languages": {},
        }
        for lang, d in langs.items():
            result["languages"][lang] = prepare(
                lang,
                OUT.parent / "stage1" / lang / d["snapshot"],
                folder / lang / "catalog",
                drafts if lang == "ja" else {},
                answers,
                forms.get(lang, {}),
                decisions,
            )
            print(lang, result["languages"][lang]["counts"], flush=True)
        with closing(sqlite3.connect(folder / "ledger.db")) as db, db:
            db.executescript(SCHEMA)
            db.execute("pragma foreign_keys=on")
            db.execute("pragma cache_size=-180000")
            for l, d in result["languages"].items():
                populate(
                    db,
                    folder / l / "catalog",
                    d,
                    voices[l],
                    choices,
                    STORE,
                    arabic_planner=arabic_plan,
                    passage_gate=eligible,
                )
            db.execute("create index links on occurrence(request)")
            db.execute(
                "create index parents on ar_piece(location,parent_lo,parent_hi,ordinal)"
            )
            for l, d in result["languages"].items():
                d["requests"] = dict(
                    db.execute(
                        "select kind,count(*) from request where lang=? group by kind",
                        (l,),
                    )
                )
                for kind in ("word", "passage"):
                    expected = d["counts"].get(kind + "_units", 0) * len(voices[l])
                    actual = db.execute(
                        "select count(*) from occurrence o join request r on r.id=o.request where r.lang=? and r.kind=?",
                        (l, kind),
                    ).fetchone()[0]
                    if expected != actual:
                        raise ValueError((l, kind, expected, actual))
            result["unavailable_pages"] = sum(
                len(d["missing_pages"]) for d in result["languages"].values()
            )
            result["held_rows"] = sum(
                d["counts"].get("held", 0) for d in result["languages"].values()
            )
            result["catalog_complete"] = not result["unavailable_pages"] and set(
                langs
            ) == {"ja", "ko", "pt", "ar"}
            result["freeze_ready"] = (
                result["catalog_complete"] and not result["held_rows"]
            )
            db.execute("insert into meta values('manifest',?)", (json.dumps(result),))
        (folder / "summary.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False)
        )
        folder.rename(dest)
    print(dest, flush=True)
    return dest


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve(),
        reviewed="--reviewed" in sys.argv[2:],
        retried="--retried" in sys.argv[2:],
        context="--context" in sys.argv[2:],
        assessed="--assessed" in sys.argv[2:],
        focused="--focused" in sys.argv[2:],
    )
