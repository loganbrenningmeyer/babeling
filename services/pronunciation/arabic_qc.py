"""Post-generation SILMA checks. Never change original receipts or publish assets."""

import argparse
import base64
import csv
import io
import json
import sqlite3
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlparse

import soundfile as sf

from arabic_audit import inspect
from arabic_policy import VOICES
from arabic_recheck import save, select
from arabic_semantic import triage
from fleet import checked, clip, digest
from fleet import save as store_bytes


def read(p):
    return json.loads(p.read_text())


def fingerprint(data):
    return digest(json.dumps(data, sort_keys=True).encode())


def snapshot(folder):
    out = folder / "qc"
    with sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True) as db:
        meta = dict(db.execute("select * from meta"))
        if meta["engine"] != "silma-v1" or meta["scope"] != folder.name:
            raise ValueError("Wrong Arabic queue")
        if (
            folder.name == "full"
            and db.execute("select count(*) from units").fetchone()[0] * 2
            != db.execute("select count(*) from jobs").fetchone()[0]
        ):
            raise ValueError("Missing catalog jobs")
        if db.execute("select count(*) from jobs where state != 'accepted'").fetchone()[
            0
        ]:
            raise ValueError("Resolve incomplete or quarantined jobs before QC")
    rows = inspect(folder, out, direct=True)
    pairs = {}
    for r in rows:
        if r["state"] != "accepted" or r["kind"] not in ("word", "passage"):
            raise ValueError("Incomplete queue")
        pairs.setdefault((r["unit"], r["kind"], r["spoken"]), []).append(r["voice"])
    if not rows or any(sorted(v) != sorted(VOICES) for v in pairs.values()):
        raise ValueError("Incomplete narrator pairs")
    return meta, rows


def prepare(folder):
    _, rows = snapshot(folder)
    path = folder / "qc/results.csv"
    with path.with_suffix(".tmp").open("w") as f:
        w = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        w.writeheader()
        w.writerows(rows)
    path.with_suffix(".tmp").replace(path)


def evaluate(folder):
    meta, rows = snapshot(folder)
    cache = folder / "qc/semantic"
    small, base = read(cache / "asr.json"), read(cache / "base.json")
    if any(
        r["sha"] not in small or r["sha"] not in base
        for r in rows
        if r["kind"] == "passage"
    ):
        raise ValueError("Incomplete transcription coverage")
    plan = triage(rows, small, base)
    if plan != read(cache / "plan.json"):
        raise ValueError("Stale QC, rerun qc")
    select(plan, cache, small, base)
    indexed = {r["id"]: r for r in plan}
    holds = []
    for row in rows:
        r = indexed.get(row["id"], {})
        reasons = [r.get("reason", "")]
        if row["review"] and (
            row["kind"] == "word"
            or "Near boundary" in row["review"]
            or "numeric" in row["review"]
        ):
            reasons.append(row["review"])
        if row["sample"]:
            reasons.append("Listening sample")
        if not any(reasons):
            continue
        proposed = r.get("proposed")
        hold = {
            "id": row["id"],
            "voice": row["voice"],
            "kind": row["kind"],
            "text": row["spoken"],
            "reason": ", ".join(filter(bool, reasons)),
            "audio": Path(row["path"]).as_uri(),
            "baseline": r.get("baseline", []),
            "original": row["sha"],
            "candidate": proposed,
            "blocked": any(c.isdigit() for c in row["spoken"]),
        }
        hold["options"] = [
            {"file": name, "sha": r["hashes"][name], "heard": pair}
            for name, pair, safe in r.get("options", [])
            if safe and (name == proposed or r["reason"] == "extra final consonant")
        ]
        hold["token"] = fingerprint([meta["signature"], meta["scope"], hold, r])
        holds.append(hold)
    return meta, rows, holds


def choices(holds, decisions):
    if not isinstance(decisions, dict) or set(decisions) != {h["token"] for h in holds}:
        raise ValueError("Missing or stale listening decisions")
    selected = {}
    for h in holds:
        choice = decisions[h["token"]]
        if h["blocked"]:
            raise ValueError("Fix unresolved numeric readings in preparation")
        options = {o["file"]: o for o in h["options"]}
        if isinstance(choice, str) and choice in options:
            selected[h["id"]] = options[choice]
        elif choice != "original":
            raise ValueError(f"Unresolved recording {h['id']}")
    return selected


def manifest(folder, evaluation, decisions, *, write=False):
    meta, rows, holds = evaluation
    selected = choices(holds, decisions)
    store = Path(meta["store"])
    assets = []
    for row in rows:
        h = selected.get(row["id"])
        sha = row["sha"]
        if h:
            raw = (folder / "qc/semantic" / h["file"]).read_bytes()
            if digest(raw) != h["sha"]:
                raise ValueError("Retake changed")
            error, flac, _ = checked(raw, "passage", row["spoken"])
            if error:
                raise ValueError(error)
            sha = digest(flac)
            path = clip(store, sha)
            if write and not path.exists():
                store_bytes(path, flac)
            if digest(path.read_bytes()) != sha:
                raise ValueError("Damaged retake")
        assets.append(
            {
                "id": row["id"],
                "unit": row["unit"],
                "voice": row["voice"],
                "kind": row["kind"],
                "original": row["sha"],
                "sha": sha,
            }
        )
    return {
        "signature": meta["signature"],
        "scope": meta["scope"],
        "image": meta["image"],
        "decisions": decisions,
        "assets": assets,
    }


def verify(folder):
    if not (folder / "qc/release.json").is_file():
        raise ValueError("Missing QC release. Run arabic.sh qc and finalize first.")
    release = read(folder / "qc/release.json")
    if release != manifest(folder, evaluate(folder), release["decisions"]):
        raise ValueError("Arabic QC manifest changed")


def review_cards(holds, out, embed):
    for row in holds:
        yield f'<article id="clip-{row["id"]}"><strong>{escape(row["voice"])} · {row["kind"]} {row["id"]}</strong>'
        yield f'<div>{escape(row["reason"])}</div><p lang="ar" dir="rtl">{escape(row["text"])}</p>'
        clips = [("Original", row["audio"], row["original"], row["baseline"])]
        for i, opt in enumerate(row["options"], 1):
            note = (
                "suggested"
                if opt["file"] == row["candidate"]
                else "check ending by ear"
            )
            clips.append(
                (
                    f"Take {i} · {note}",
                    "semantic/" + opt["file"],
                    opt["sha"],
                    opt["heard"],
                )
            )
        for label, url, sha, heard in clips:
            if embed:
                path = (
                    Path(unquote(urlparse(url).path))
                    if url.startswith("file:")
                    else out / url
                )
                raw = path.read_bytes()
                if digest(raw) != sha:
                    raise ValueError(f"Changed recording {path.name}")
                samples, rate = sf.read(io.BytesIO(raw), dtype="int16")
                wav = io.BytesIO()
                sf.write(wav, samples, rate, format="WAV", subtype="PCM_16")
                url = (
                    "data:audio/wav;base64," + base64.b64encode(wav.getvalue()).decode()
                )
            yield f'<b>{label}</b><audio controls preload="metadata" src="{escape(url)}"></audio>'
            for line in heard:
                yield f'<div dir="rtl" lang="ar">{escape(line)}</div>'
        yield "</article>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "report", "finalize", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("decisions", nargs="?", type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    out = folder / "qc"
    if args.action == "prepare":
        return prepare(folder)
    if args.action == "verify":
        verify(folder)
        print("Verified", out / "release.json")
        return
    result = evaluate(folder)
    if args.action == "finalize":
        if not args.decisions:
            parser.error("Supply the exported listening decisions")
        release = manifest(folder, result, read(args.decisions), write=True)
        save(out / "release.json", release)
        print("Staged", len(release["assets"]), "recordings", out / "release.json")
        return
    holds = result[2]
    save(out / "holds.json", holds)
    page = Path(__file__).with_suffix(".html").read_text()
    cards = "".join(review_cards(holds, out, folder.name == "rehearsal"))
    page = page.replace("<!--CARDS-->", cards)
    controls = [
        {k: h[k] for k in ("id", "kind", "token", "blocked", "candidate")}
        | {"options": [{"file": o["file"]} for o in h["options"]]}
        for h in holds
    ]
    data = json.dumps(controls, ensure_ascii=False).replace("<", r"\u003c")
    (out / "index.html").write_text(page.replace("/*DATA*/", data))
    print(
        len(holds),
        "listening checks,",
        sum(bool(h["candidate"]) for h in holds),
        "proposed retakes",
    )
    print(out / "index.html")


if __name__ == "__main__":
    main()
