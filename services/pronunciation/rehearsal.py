"""Build an isolated GPU rehearsal for every voice, including the Spanish regression."""

import json
import shutil
import sqlite3

from prepare import default, pilot, schema

folder = default.parent / "audio-first-rehearsal"


def main():
    folder.mkdir(mode=0o700, exist_ok=True)
    if (folder / "queue.db").exists():
        raise FileExistsError("Do not overwrite a rehearsal")
    shutil.copyfile(default / "published.json", folder / "published.json")
    db = sqlite3.connect(folder / "building.db")
    schema(db)
    db.execute("attach database ? as fullset", (str(default / "queue.db"),))
    db.execute("insert into meta select * from fullset.meta")
    db.execute("insert into meta values('scope','rehearsal')")
    db.execute("create temp table picked(id integer primary key)")
    for v in json.loads((pilot / "manifest.json").read_text())["voices"]:
        for kind, lo, hi in [
            ("word", 4, 12),
            ("passage", 40, 100),
            ("passage", 145, 240),
        ]:
            db.execute(
                """insert or ignore into picked select id from fullset.jobs where kind=? and size between ? and ? and voice=? order by id limit 2""",
                (kind, lo, hi, v["id"]),
            )
    db.execute("""insert or ignore into picked select j.id from fullset.jobs j join fullset.units u on j.unit=u.id
  where j.voice='esESm12-v1' and u.text='Della se deslizó de la mesa y corrió hacia él.'""")
    db.execute(
        "insert into jobs(id,unit,voice,kind,size) select id,unit,voice,kind,size from fullset.jobs where id in picked"
    )
    db.execute(
        "insert into units select * from fullset.units where id in (select unit from jobs)"
    )
    for table in ("titles", "spans"):
        db.execute(
            f"insert into {table} select * from fullset.{table} where unit in (select id from units)"
        )
    if (
        db.execute("select count(distinct voice) from jobs").fetchone()[0] != 14
        or not db.execute(
            "select 1 from units where text like 'Della se deslizó%'"
        ).fetchone()
    ):
        raise RuntimeError("Incomplete sample")
    db.commit()
    db.close()
    (folder / "building.db").replace(folder / "queue.db")
    print(folder)


if __name__ == "__main__":
    main()
