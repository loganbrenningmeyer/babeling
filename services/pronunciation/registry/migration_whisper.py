import json
import os
from pathlib import Path

import migration_plans as mp
import offline_alignment as oa
import whisper_hold_trial as trial
from migration_media import OUT, db
from process_keyed import renderer as p

if __name__ == "__main__":
    os.umask(0o077)
    trial.CACHE = OUT / "whisper"
    trial.CACHE.mkdir(exist_ok=True)
    stores = {
        c: Path(
            db(c + ".db")
            .execute("select value from meta where key='store'")
            .fetchone()[0]
        )
        for c in ("original", "sentence-v1")
    }
    p.review.stores = stores
    p.OUT = OUT / "fallback"
    mp.setup()
    tasks = []
    for (c, j), (h, l, v, kind, t, u, a, key, n) in mp.jobs.items():
        if v not in mp.legacy.get(h, []) or mp.alignment(c, j, h, v, t)[0]:
            continue
        if (
            v.startswith("it")
            and not mp.current.execute(
                "select 1 from alignment where id=?", (mp.k.KeyedProvider.key(h, v, t),)
            ).fetchone()
        ):
            continue
        tasks.append(
            (
                (c, j, h),
                v,
                t,
                stores[c] / h[:2] / h[2:4] / (h + ".flac"),
                oa.model_hash(),
            )
        )
    print(len(tasks), flush=True)
    for ref, v, t, path, model in tasks:
        h = ref[2]
        dst = trial.CACHE / (h + ".json")
        if dst.exists():
            continue
        try:
            rec = oa.timeline(ref, v, t, oa.W)
            marks, error = rec[2], None
        except ValueError as ex:
            marks, error = None, str(ex)
        tmp = dst.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "id": p.catalog.key(ref, v, t, model),
                    "model": model,
                    "marks": marks,
                    "error": error,
                }
            )
        )
        tmp.replace(dst)
        print(v, h[:10], error, flush=True)
