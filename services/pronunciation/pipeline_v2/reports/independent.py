"""Cross-check sentence ownership, original translation slots and narrator coverage."""

import csv
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from prepare import root

from ..stage4 import sha


def audit(folder):
    db = sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True)
    meta = json.loads((folder / "summary.json").read_text())
    parent = folder.parents[1] / "stage4h" / meta["parent"]
    out = folder / "reports"
    out.mkdir(exist_ok=True)
    summary = {}
    with (out / "probes.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["language", "location", "characters", "prompt"])
        for lang, voices in meta["profiles"].items():
            base = (
                root
                / "work"
                / ("catalog-portuguese" if lang == "pt" else "catalog-eight")
                / "full"
            )
            data = (base / "plan.jsonl").read_bytes()
            if sha(data) != json.loads((base / "manifest.json").read_text())["sha256"]:
                raise ValueError("Translation plan drift")
            rows = {
                loc: (text, mode, probe)
                for loc, text, mode, probe in db.execute(
                    "select location,text,mode,probe from sentence where lang=?",
                    (lang,),
                )
            }
            if not rows:
                continue
            books = {loc.split(":")[0] for loc in rows}
            slots = {
                f"{page['book']}:{page['page']}:{p['par_id']}:{s['sent_id']}": s[
                    "source"
                ]
                for page in map(json.loads, data.splitlines())
                if page["book"] in books
                for p in page["paragraphs"]
                for s in p["sentences"]
            }
            stats = Counter()
            with (parent / lang / "catalog/plan.jsonl").open() as stream:
                for r in map(json.loads, stream):
                    loc = r["location"]
                    if loc not in rows:
                        if meta["panes"]:
                            continue
                        raise ValueError(loc)
                    text, mode, probe = rows.pop(loc)
                    if slots.get(loc) != r["source"] or text != r["text"]:
                        raise ValueError("Source mismatch " + loc)
                    stats[mode] += 1
                    stats["probe"] += probe
                    stats["previous_multi"] += len(r["narration"]) > 1
                    stats["previous_group"] += any(
                        "group_id" in p for p in r["narration"]
                    )
            if rows:
                raise ValueError("Unexpected location")
            counts = Counter()
            for loc, v, n, first, last, mode in db.execute(
                """select m.location,r.voice,count(*),min(ordinal),max(ordinal),s.mode
             from member m join request r on m.request=r.id and m.lang=r.lang join sentence s on s.lang=m.lang and s.location=m.location
             where m.lang=? and r.kind='passage' group by m.location,r.voice""",
                (lang,),
            ):
                if (
                    v not in voices
                    or first != 0
                    or last != n - 1
                    or (mode == "direct" and n != 1)
                    or (mode == "pieces" and (lang != "ar" or n < 2))
                ):
                    raise ValueError(loc)
                counts[loc] += 1
            if len(counts) != stats["direct"] + stats["pieces"] or set(
                counts.values()
            ) != {len(voices)}:
                raise ValueError("Missing narrator")
            writer.writerows(
                db.execute(
                    """select distinct m.lang,m.location,length(prompt),prompt from sentence s join member m using(lang,location) join request r on m.request=r.id where s.probe and m.lang=? order by 3 desc""",
                    (lang,),
                )
            )
            summary[lang] = stats
    db.close()
    (out / "coverage.json").write_text(json.dumps(summary, indent=2))
    print(summary)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
