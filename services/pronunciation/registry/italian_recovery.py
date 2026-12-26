"""Re-align failed Italian masters in a separate, resumable staging directory."""

import json
import os
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from replay_holds import LIVE, p, readonly

# Set ITALIAN_WORKSPACE for a fresh folder. Later scripts read the default one.
ROOT = p.HOME / "hold-replay" / os.environ.get("ITALIAN_WORKSPACE", "italian_keys")


def keyed(db):
    raw = defaultdict(list)
    for h, a, b, w in db.execute("""
        select f.name,i.begin,i.end,w.word from word_interval i
        join utterance u on u.id=i.utterance_id join file f on f.id=u.file_id
        join word w on w.id=i.word_id where i.duration>0 and w.word_type!='silence'
        order by f.name,i.begin"""):
        raw[h].append([round(a, 3), round(b, 3), w])
    return raw


def run(batch, stores, probe=False):
    labels = []
    for (c, _, h), v, t in batch:
        path = stores[c] / h[:2] / h[2:4] / (h + ".flac")
        labels.append(
            [h, v, str(path), " ".join(p.mfa_provider.WORD.findall(t)).lower()]
        )
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        subprocess.run(
            [
                Path.home() / ".babeling-mfa345/bin/python",
                Path(__file__).resolve().with_name("italian_batch.py"),
            ],
            cwd=folder,
            input=json.dumps(labels).encode(),
            check=True,
        )
        db = readonly(Path(folder) / "tmp/corpus/corpus.db")
        raw = keyed(db)
        if probe:
            supported = {
                h
                for (h,) in db.execute("""select distinct f.name from file f
                join utterance u on u.file_id=f.id join phone_interval i on i.utterance_id=u.id
                join phone ph on ph.id=i.phone_id where ph.phone_type='non_silence' and i.duration>0""")
            }
            report = {
                h: {"phones": h in supported, "intervals": raw.get(h, [])}
                for h, v, path, label in labels
            }
            (ROOT / "phone-check.json").write_text(json.dumps(report))
            db.close()
            return raw
        db.close()
        with (ROOT / "comparison.jsonl").open("a") as out:
            for h, v, path, label in labels:
                files = list((Path(folder) / "aligned").glob("**/" + h + ".json"))
                exported = (
                    json.loads(files[0].read_bytes())["tiers"]["words"]["entries"]
                    if files
                    else []
                )

                def matches(entries, label=label):
                    try:
                        return bool(p.mfa_provider.group(label, entries))
                    except ValueError:
                        return False

                print(
                    json.dumps([h, matches(exported), matches(raw.get(h, []))]),
                    file=out,
                )
                if raw.get(h) and raw[h][-1][1] > p.sf.info(path).duration + 0.05:
                    del raw[h]
        return raw


def main():
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    stores = {}
    for c in ("original", "sentence-v1"):
        db = readonly(p.HOME / (c + ".db"))
        stores[c] = Path(
            db.execute("select value from meta where key='store'").fetchone()[0]
        )
    provider = p.mfa_provider.Provider(ROOT, stores)
    base = Path.home() / "Documents/MFA/pretrained_models"
    hashes = {
        f.name: p.digest(f.read_bytes())
        for f in [base / "dictionary/italian_cv.dict", base / "acoustic/italian_cv.zip"]
    }
    sources = (
        readonly(LIVE / "mfa345.db")
        .execute("select distinct source from failure where voice like 'itIT%'")
        .fetchall()
    )
    if not sources or any(json.loads(row[0]) != hashes for row in sources):
        raise ValueError("Model drift")
    jobs = {}
    for r in map(json.loads, (LIVE / "alignment-failures.jsonl").open()):
        h, v, t = r["master"], r["voice"], r["text"]
        if not v.startswith("itIT") or provider.get(h, v, t):
            continue
        c = next(
            c
            for c, d in stores.items()
            if (d / h[:2] / h[2:4] / (h + ".flac")).is_file()
        )
        jobs.setdefault(v, []).append(((c, None, h), v, t))
    for v, items in jobs.items():
        for i in range(0, len(items), 900):
            batch = items[i : i + 900]
            raw = run(batch, stores)
            source = json.dumps(hashes, sort_keys=True)
            with provider.db:
                for ref, voice, text in batch:
                    provider.save(ref[2], voice, text, raw.get(ref[2], []), source)
            provider.export()
            print(
                v,
                i,
                len(batch),
                len(raw),
                provider.db.execute("select count(*) from failure").fetchone(),
                flush=True,
            )


if __name__ == "__main__":
    main()
