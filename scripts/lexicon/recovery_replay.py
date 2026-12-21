"""Exercise real routing, sharding and imports with synthetic payloads in disposable storage."""

from pathlib import Path
import sqlite3
import tempfile
import argparse
from contextlib import closing
from . import recovery, verification, enrich_run, enrich as e


def replay(source):
    samples = dict(
        en="example",
        de="Beispiel",
        es="ejemplo",
        fr="exemple",
        it="esempio",
        ar="مثال",
        ko="예시",
        ja="例",
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "simulation"
        recovery.prepare(source, root, preview=True)
        with closing(sqlite3.connect(root / "run.sqlite")) as db:
            for stage in enrich_run.STAGES:
                wave = root / stage
                if stage != "draft":
                    if not db.execute(
                        "SELECT 1 FROM draft WHERE verdict IS NULL LIMIT 1"
                    ).fetchone():
                        break
                    enrich_run.export(db, wave, stage)
                for shard in sorted(wave.glob("0*")):
                    results = shard / "mock.jsonl"
                    with (shard / "map.jsonl").open() as index, results.open(
                        "w"
                    ) as dest:
                        for line in index:
                            key, lang, t, verify, ids = e.json.loads(line)
                            answers = {}
                            for j, uid in enumerate(ids):
                                value = samples[t]
                                if verify:
                                    value = dict(
                                        meaning="test",
                                        verdict="OK" if uid % 7 else "FORM",
                                    )
                                    if stage == "contrast":
                                        value["back_translation"] = "test"
                                answers[str(j)] = value
                            body = dict(
                                status="completed",
                                output=[
                                    dict(
                                        content=[
                                            dict(
                                                type="output_text",
                                                text=e.compact(answers),
                                            )
                                        ]
                                    )
                                ],
                            )
                            dest.write(
                                e.compact(
                                    dict(
                                        custom_id=key,
                                        response=dict(status_code=200, body=body),
                                    )
                                )
                                + "\n"
                            )
                    e.ingest(db, shard, results)
                    e.ingest(db, shard, results)
            verification.complete(db)
            assert db.execute("pragma quick_check").fetchone() == ("ok",)
            assert not db.execute(
                """select 1 from draft d left join recovery_origin o using(id,target)
                    where o.id is null or o.route='manual' limit 1"""
            ).fetchone()
            print(
                "Offline replay complete",
                db.execute("select expected from run_config").fetchone()[0],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    replay(parser.parse_args().source)
