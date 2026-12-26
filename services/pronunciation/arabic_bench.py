"""Isolated cost sample from available editions. No production snapshot or queue."""

import concurrent.futures, random, time, json, sqlite3
import arabic as a

OUT = a.OUT / "paired-sample"


def verify():
    rows = a.read(OUT / "snapshot.json")
    actual, _ = a.scan(a.BASE, a.roster())
    available = {a.encode(r) for r in actual}
    if not (1 <= len(rows) <= 256 and all(a.encode(r) in available for r in rows)):
        raise ValueError("Invalid benchmark source")
    return a.signature(rows, a.read(OUT / "readings.json"), a.numeric_forms(OUT))


def build():
    from openai import OpenAI

    if (OUT / "rehearsal/queue.db").exists():
        raise FileExistsError(
            "Keep the previous benchmark intact. Archive it before preparing another."
        )
    OUT.mkdir(exist_ok=True)
    rows, _ = a.scan(a.BASE, a.roster())
    rng = random.Random(64)
    todo = {a.key(r): r for r in rng.sample(rows, 192)}

    def invoke(keys):
        req = a.request(todo, keys)
        path = OUT / (req["custom_id"] + ".json")
        if not path.exists():
            start = time.monotonic()
            result = OpenAI(timeout=100, max_retries=0).responses.create(**req["body"])
            a.save(
                path,
                dict(
                    seconds=time.monotonic() - start,
                    usage=result.usage.model_dump(),
                    text=result.output_text,
                    status=result.status,
                ),
            )
        res = a.read(path)
        print(
            len(keys),
            res["status"],
            round(res["seconds"], 2),
            res["usage"]["input_tokens"],
            res["usage"]["output_tokens"],
        )
        data = json.loads(res["text"]) if res["status"] == "completed" else {}
        return {
            k: data[str(i)]
            for i, k in enumerate(keys)
            if a.valid(todo[k]["ar"], data.get(str(i)))
        }

    cache = {}
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for batch in ex.map(invoke, a.batches(todo)):
            cache.update(batch)
    sample = [r for k, r in todo.items() if k in cache]
    print("valid", len(sample), "of", len(todo))
    a.prepare(OUT, sample, cache)
    a.save(OUT / "snapshot.json", sample)
    a.save(OUT / "readings.json", cache)
    track()


def track():
    with sqlite3.connect(OUT / "rehearsal/queue.db") as db:
        db.executescript("""CREATE TABLE bench(id text primary key,worker text,kind text,started real,rendered real,done real,num integer,chars integer,gpu real,bad integer);
CREATE TABLE stages(worker text,stage text,ts real);
CREATE TRIGGER track_start after insert on leases begin
insert into bench(id,worker,kind,started,num,chars) values(new.id,new.worker,json_extract(new.batch,'$.kind'),(julianday('now')-2440587.5)*86400,json_array_length(new.batch,'$.items'),(select sum(length(json_extract(value,'$[3]'))) from json_each(new.batch,'$.items')));end;
CREATE TRIGGER track_gpu after update of metrics on leases when new.metrics is not null begin
update bench set rendered=(julianday('now')-2440587.5)*86400,gpu=json_extract(new.metrics,'$.seconds'),bad=(select sum(value) from json_each(new.metrics,'$.bad')) where id=new.id;end;
CREATE TRIGGER track_done after delete on leases begin
update bench set done=(julianday('now')-2440587.5)*86400 where id=old.id;end;
CREATE TRIGGER track_stage after update of stage on workers when new.stage!=old.stage begin
insert into stages values(new.id,new.stage,(julianday('now')-2440587.5)*86400);end;""")
        print(
            db.execute(
                "select kind,count(*),sum(size) from jobs group by kind"
            ).fetchall()
        )


if __name__ == "__main__":
    build()
