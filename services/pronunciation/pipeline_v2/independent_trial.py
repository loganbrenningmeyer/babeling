"""Rehearse the frozen independent Japanese and Korean length outliers privately."""

import json
import sqlite3
import sys
from pathlib import Path

from .independent import policy
from .limits import qwen_budget
from .rehearse import run_plans
from .reuse import key, profiles
from .sentence_render import WARM, selected


def run(base):
    db = sqlite3.connect((base / "queue.db").as_uri() + "?mode=ro", uri=True)
    info = json.loads(
        db.execute("select value from meta where name='manifest'").fetchone()[0]
    )
    if info["stage"] != "4I" or key(info) != base.name or info["policy"] != policy():
        raise ValueError("Changed snapshot or policy")
    home = base.parents[1] / "rehearsal-4i" / base.name
    home.mkdir(parents=True, exist_ok=True)
    plans = []
    for lang in ("ja", "ko"):
        if json.loads(json.dumps(profiles(lang))) != info["profiles"][lang]:
            raise ValueError("Profile drift")
        for (loc,) in db.execute(
            "select location from sentence where lang=? and probe=1 order by location",
            (lang,),
        ):
            ids = selected(db, info, lang, loc, True)
            records = [
                db.execute(
                    "select voice,lookup,prompt,target,alternate from request where id=?",
                    (i,),
                ).fetchone()
                for i in ids
            ]
            text, target, alt = records[0][2:]
            if len(records) != 2 or records[1][2:] != records[0][2:]:
                raise ValueError("Unpaired")
            plans.append(
                {
                    "step": len(plans) + 1,
                    "language": lang,
                    "source": loc,
                    "spoken": text,
                    "target": target,
                    "alternate": alt,
                    "review_only": True,
                    "batch_size": 1,
                    "allow_split": False,
                    "lookups": {r[0]: r[1] for r in records},
                    "budgets": {
                        r[0]: ["probe", qwen_budget(lang, text)] for r in records
                    },
                }
            )
    db.close()
    plan = home / "plans.json"
    raw = json.dumps(plans, ensure_ascii=False, sort_keys=True)
    if plan.exists() and plan.read_text() != raw:
        raise ValueError("Plan drift")
    plan.write_text(raw)
    for lang in ("ja", "ko"):
        subset = [p for p in plans if p["language"] == lang]
        if subset:
            run_plans(
                home / "qwen",
                subset,
                "qwen",
                info,
                {"language": lang, "spoken": WARM[lang]},
                independent=True,
            )
    with sqlite3.connect(home / "qwen/trial.db") as db:
        if db.execute(
            "select count(*) from request where state in ('review','quarantine')"
        ).fetchone()[0] != 2 * len(plans):
            raise RuntimeError("Resume incomplete session")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
