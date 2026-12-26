"""Isolated Audio First queues for the audited Qwen narrator pairs."""

import argparse
import base64
import fcntl
import hashlib
import html
import json
import random
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from arabic import read, save, scan
from expansion_readings import automatic
from fleet import clip
from prepare import digest, here, root, roster, schema

OUT = root / "outputs/audio-first-expansion"
REFS = root / "outputs/narrator-check"
IMAGE = (here / "fleet-image.txt").read_text().strip()
LANG = {"ja": "Japanese", "ko": "Korean", "pt": "Portuguese"}
PORT = {"ja": 57854, "ko": 57851, "pt": 57852}
PAIRS = {
    "ja": {
        "jaJP-fE-47e6b988": "47e6b9883cf7b2bd89eb7ae27eae27ff0089c7945de717f6a15d9c64873b9ad1",
        "jaJP-mB-678cac52": "678cac52b83adb70352c8d2217e84f12e9e7e48184ffef6692fe828e6cd907b8",
    },
    "ko": {
        "koKR-mA-1b63bc80": "1b63bc80a9636da070af897559b1dd3f72a2281eff43f3ca3896d9729e589ccc",
        "koKR-fB-05295e14": "05295e14b04d496abbce9c34bed5ee1547cdb2b69383b300e4c86c52cb8a94a0",
    },
    "pt": {
        "ptBR-mD-d2a7a4e4": "d2a7a4e4b9b67064f8ee02866c97c74fc1f724f6bc8fd1a4aba9e80bd08e83f2",
        "ptBR-fA-b73a6f94": "b73a6f94517b7e0201d53664df308f6d155ec0e9cf7d0b1a928518f5c5bbd69e",
    },
}
ENGINE = "qwen-expansion-v1"
WORD = re.compile(r"[^\W_]+(?:(?:[’'\-]|(?<=\d)[.,:](?=\d))[^\W_]+)*")
COUNT = 300


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(x):
    return digest(json.dumps(x, sort_keys=True, ensure_ascii=False).encode())


def references(lang):
    voices = read(REFS / "voices.json")
    result = {}
    for key, sha in PAIRS[lang].items():
        info = voices[key]
        raw = (REFS / (key + ".wav")).read_bytes()
        require(
            info["id"] == key
            and info["code"] == lang
            and info["language"] == LANG[lang]
            and info["ref_text"].strip()
            and digest(raw) == sha == info["sha256"],
            "Narrator mismatch " + key,
        )
        result[key] = [base64.b64encode(raw).decode(), info["ref_text"], LANG[lang]]
    return result


def worker_image(lang):
    if lang == "ja":
        from ja_expansion import image

        return image()
    from ja_expansion import image

    return image(filename="adaptive-image.json")


def inputs(lang, action=None):
    if lang == "ja":
        from ja_expansion import inputs as japanese_inputs

        return japanese_inputs(OUT / lang, action, references(lang))
    base = root / "work" / ("catalog-eight" if lang == "ko" else "catalog-portuguese")
    rows, missing = scan(base, roster(), lang)
    forms = OUT / lang / "forms.json"
    forms = read(forms) if forms.exists() else {}
    require(isinstance(forms, dict), "Invalid reviewed forms")
    return (
        rows,
        missing,
        forms,
        identity(
            [
                ENGINE,
                lang,
                rows,
                forms,
                references(lang),
                digest((here / "expansion_readings.py").read_bytes()),
                read(here / "reviewed-prompts.json")[lang],
                digest((here / "worker.py").read_bytes()),
                worker_image(lang)
                if action not in ("preview", "status")
                else "offline",
            ]
        ),
    )


def split(text):
    # Half-open character offsets in the frozen sentence, never reader token indices.
    for m in WORD.finditer(text):
        yield "word", m.start(), m.end()
    start = None
    end = 0
    for m in re.finditer(r"\S+", text):
        require(len(m[0]) <= 256, "Oversize token requires editorial review")
        if start is not None and m.end() - start > 256:
            if WORD.search(text, start, end):
                yield "passage", start, end
            start = None
        if start is None:
            start = m.start()
        end = m.end()
    if start is not None and WORD.search(text, start, end):
        yield "passage", start, end


def reviewed_spans(text, decision):
    """Apply reviewed bounds to the audio only, retaining original character offsets."""
    if decision.get("target_sha") != digest(text.encode()):
        decision = {}
    region = text[: decision.get("stop", len(text))]
    cut = decision.get("break", len(region))
    for offset, part in ((0, region[:cut]), (cut, region[cut:])):
        for k, a, b in split(part):
            yield (
                k,
                a + offset,
                b + offset,
                decision.get("forms", {}).get(k + "|" + part[a:b]),
                None,
                None,
            )


def reading(lang, kind, text, forms, location="", reviewed=None):
    key = kind + "|" + text
    value = forms.get(location + "|" + key, forms.get(key, reviewed))
    if value is None:
        value = automatic(lang, kind, text)
        if value is None or len(value) > 256:
            return None
    require(
        isinstance(value, str)
        and value.strip()
        and len(value) <= 256
        and WORD.search(value),
        "Invalid reading " + key,
    )
    return value


def content(db):
    h = hashlib.sha256()
    for query in [
        "select * from units order by id",
        "select id,unit,voice,kind,size from jobs order by id",
        "select * from occurrences order by rowid",
        "select * from titles order by book,unit",
    ]:
        for r in db.execute(query):
            h.update(json.dumps(tuple(r)).encode() + b"\n")
    if db.execute("select 1 from sqlite_master where name='japanese'").fetchone():
        for r in db.execute("select * from japanese order by unit"):
            h.update(json.dumps(tuple(r)).encode() + b"\n")
    return h.hexdigest()


def build(lang, scope, rows, forms, signature, folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "queue.db"
    require(
        scope == "preview" or not path.exists(),
        "Refusing to overwrite existing receipts",
    )
    if scope == "preview" and path.exists():
        with closing(sqlite3.connect(path)) as previous:
            require(
                dict(previous.execute("select * from meta")).get("scope") == "preview"
                and not previous.execute(
                    "select 1 from jobs where state!='pending'"
                ).fetchone(),
                "Cannot replace started preview",
            )
    temp = path.with_suffix(".building")
    temp.unlink(missing_ok=True)
    with closing(sqlite3.connect(temp)) as db:
        schema(db)
        db.execute(
            "create table occurrences(book text,page integer,paragraph integer,sent integer,lo integer,hi integer,unit integer,original text)"
        )
        if lang == "ja":
            from ja_expansion import units

            db.execute(
                "create table japanese(unit integer primary key,target text,alternate text)"
            )
            db.execute(
                "create table prior_ja(job integer primary key,sha text,seconds real,bytes integer)"
            )
        ids = {}
        unresolved = set()
        contexts = {}
        decisions = read(here / "reviewed-prompts.json").get(lang, {})
        for row in rows:
            text = row[lang]
            spans = (
                units(row)
                if lang == "ja"
                else reviewed_spans(
                    text,
                    decisions.get(
                        f"{row['book']}:{row['page']}:{row['paragraph']}:{row['id']}",
                        {},
                    ),
                )
            )
            for kind, lo, hi, spoken, target, alternate in spans:
                original = text[lo:hi]
                location = f"{row['book']}:{row['page']}:{row['paragraph']}:{row['id']}:{lo}:{hi}"
                if lang != "ja":
                    spoken = reading(lang, kind, original, forms, location, spoken)
                if spoken is None:
                    unresolved.add(kind + "|" + original)
                    contexts[location + "|" + kind + "|" + original] = {
                        "source": row.get("src", ""),
                        "target": text,
                    }
                    continue
                key = (kind, spoken)
                if key not in ids:
                    ids[key] = db.execute(
                        "insert into units(lang,kind,text) values(?,?,?)", (lang, *key)
                    ).lastrowid
                    if lang == "ja":
                        db.execute(
                            "insert into japanese values(?,?,?)",
                            (ids[key], target, alternate),
                        )
                uid = ids[key]
                if lang == "ja" and db.execute(
                    "select target,alternate from japanese where unit=?", (uid,)
                ).fetchone() != (target, alternate):
                    raise ValueError("Conflicting Japanese prompt " + spoken)
                db.execute(
                    "insert or ignore into titles values(?,?)", (row["book"], uid)
                )
                db.execute(
                    "insert into occurrences values(?,?,?,?,?,?,?,?)",
                    (
                        row["book"],
                        row["page"],
                        row["paragraph"],
                        row["id"],
                        lo,
                        hi,
                        uid,
                        original,
                    ),
                )
        if lang != "ja":
            save(folder.parent / "reading-review.json", sorted(unresolved))
            save(folder.parent / "reading-context.json", contexts)
        require(
            scope == "preview" or not unresolved,
            "Complete forms.json for reading-review.json",
        )
        if scope != "full":
            rng = random.Random(731)
            keep = []
            for kind, n in (("word", 100), ("passage", 200)):
                pool = sorted((len(t), i) for (k, t), i in ids.items() if k == kind)
                require(len(pool) >= n, "Insufficient rehearsal coverage")
                for i in range(n):
                    keep.append(
                        rng.choice(pool[i * len(pool) // n : (i + 1) * len(pool) // n])[
                            1
                        ]
                    )
                if lang == "ja":
                    keep[-1] = pool[-1][1]  # Always exercise the longest expansion.
            db.execute(
                "delete from units where id not in (" + ",".join("?" * len(keep)) + ")",
                keep,
            )
            for table in ("titles", "occurrences"):
                db.execute(
                    f"delete from {table} where unit not in (select id from units)"
                )
        if lang == "ja":
            db.execute("delete from japanese where unit not in (select id from units)")
            db.execute(
                "create index ja_position on occurrences(book,page,paragraph,sent,lo,hi)"
            )
        db.executemany(
            "insert into jobs(unit,voice,kind,size) select id,?,kind,length(text) from units",
            [(v,) for v in PAIRS[lang]],
        )
        db.executemany(
            "insert into meta values(?,?)",
            {
                "signature": signature,
                "engine": ENGINE,
                "lang": lang,
                "scope": scope,
                "content": content(db),
            }.items(),
        )
        print(
            scope,
            db.execute("select kind,count(*) from jobs group by kind").fetchall(),
            *([] if lang == "ja" else [len(unresolved), "readings needing review"]),
        )
        db.execute("create index unit_occurrences on occurrences(unit)")
        db.commit()
    temp.replace(path)


def probes(db, lang):
    tests = {}
    for kind, prefix, size in (("passage", "p", 16), ("word", "w", 24)):
        if lang == "ja":
            size = 12
        pool = list(
            db.execute(
                "select j.voice,j.id,u.text from jobs j join units u on j.unit=u.id where j.kind=? order by j.size,j.unit,j.voice limit 96 offset (select count(*)/3 from jobs where kind=?)",
                (kind, kind),
            )
        )
        for i in range(4 if prefix == "p" else 2):
            label = f"p{i // 2}{i % 2}" if prefix == "p" else f"w{i}"
            items = [[v, str(j), v, t] for v, j, t in pool[i * size : (i + 1) * size]]
            require(len(items) == size, "Missing qualification material")
            tests[label] = {"id": label, "kind": kind, "items": items}
    return {"refs": references(lang)}, tests


def check(db, lang, scope, signature):
    meta = dict(db.execute("select * from meta"))
    require(
        meta["lang"] == lang
        and meta["scope"] == scope
        and meta["engine"] == ENGINE
        and meta["signature"] == signature,
        "Queue snapshot, engine or voice changed",
    )
    require(meta["content"] == content(db), "Queue text or mapping changed")
    return meta


def review(lang, signature, action):
    folder = OUT / lang / "rehearsal"
    with closing(
        sqlite3.connect((folder / "queue.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        meta = check(db, lang, "rehearsal", signature)
        require(
            meta.get("image") == worker_image(lang)
            and meta.get("store") == str(OUT / lang / "masters"),
            "Wrong rehearsal image or store",
        )
        rows = db.execute(
            """select j.id,j.voice,j.sha,u.kind,u.text from jobs j join units u on j.unit=u.id where j.state='accepted' order by j.unit,j.voice"""
        ).fetchall()
        require(len(rows) == 2 * COUNT, "Incomplete rehearsal")
        if lang == "ja":
            from ja_queue_qc import verify_screen

            screen = verify_screen(db, folder, signature)
            flags = {x["id"]: x for x in read(folder / "screen.json")["flags"]}
        page = [
            "<!doctype html><meta charset=utf-8><title>Audio First review</title><style>body{max-width:850px;margin:auto;font:16px/1.6 system-ui}section{padding:15px;border-top:1px solid #aaa}audio{vertical-align:middle}</style><h1>"
            + LANG[lang]
            + " listening review</h1><p>Check words, numbers, names, accents, phrasing and endings for both voices before approval.</p>"
        ]
        for jid, voice, sha, kind, text in rows:
            path = clip(Path(meta["store"]), sha)
            require(digest(path.read_bytes()) == sha, "Damaged rehearsal clip")
            if action == "review":
                if lang == "ja":
                    original = db.execute(
                        "select o.original from occurrences o join jobs j on o.unit=j.unit where j.id=? limit 1",
                        (jid,),
                    ).fetchone()[0]
                    text = original + " → " + text
                    if jid in flags:
                        flag = flags[jid]
                        text += (
                            " · "
                            + ", ".join(flag["why"])
                            + " · "
                            + flag["screen"]
                            + " / "
                            + flag["audit"]
                        )
                        if flag["prior"]:
                            old = clip(Path(meta["store"]), flag["prior"])
                            page.append(
                                f'<p>Original {jid}</p><audio controls preload="none" src="{html.escape(old.as_uri())}"></audio>'
                            )
                page.append(
                    f'<section>{jid} · {kind} · {voice}<p>{html.escape(text)}</p><audio controls preload="none" src="{html.escape(path.as_uri())}"></audio></section>'
                )
        receipt = {
            "signature": signature,
            "recordings": identity(rows),
            "image": worker_image(lang),
        }
        if lang == "ja":
            receipt["screen"] = screen
            evidence = {
                "receipt": identity(receipt),
                "native_listening": True,
                "reference": True,
                "readings": True,
                "pane_bindings": True,
                "flags_reviewed": True,
            }
            if action == "review":
                save(
                    folder / "signoff-template.json",
                    dict.fromkeys(evidence, False) | {"receipt": identity(receipt)},
                )
            else:
                require(
                    read(folder / "signoff.json") == evidence,
                    "Native listening and Japanese review signoff required",
                )
        if action == "review":
            (folder / "listen.html").write_text("".join(page))
            save(folder / "review.json", receipt)
            print(folder / "listen.html")
        elif action == "approve":
            require(
                receipt == read(folder / "review.json"), "Review these recordings first"
            )
            save(folder / "approved.json", receipt)
        else:
            require(
                receipt == read(folder / "approved.json"),
                "Rehearsal approval missing or stale",
            )


def validate_launch(db, args):
    lang = args.expansion
    scope = args.folder.name
    require(
        scope in ("rehearsal", "full")
        and args.folder.resolve() == OUT / lang / scope
        and args.store.resolve() == OUT / lang / "masters"
        and args.port == PORT[lang],
        "Wrong expansion folder or receiver",
    )
    _, missing, _, signature = inputs(lang)
    require(not missing, "Incomplete editions")
    check(db, lang, scope, signature)
    if lang == "ja":
        require(
            args.priority == "low" and args.slots <= 6 and args.candidates <= 8,
            "Wrong Japanese fleet limits",
        )
        if scope == "rehearsal":
            require(
                args.slots == 1 and args.candidates <= 2 and args.budget <= 0.50,
                "Japanese rehearsal limits",
            )
    if scope == "full":
        review(lang, signature, "verify")
    return signature


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("lang", choices=LANG)
    parser.add_argument(
        "action",
        choices=["status", "preview", "prepare", "review", "approve", "verify"],
    )
    args = parser.parse_args()
    lang, action = args.lang, args.action
    folder = OUT / lang
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "prepare.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows, missing, forms, signature = inputs(lang, action)
        print(LANG[lang], list(PAIRS[lang]), "verified")
        if action == "status":
            return
        if action == "preview":
            return build(lang, "preview", rows, forms, signature, folder / "preview")
        require(not missing, "Incomplete or held pages. Use preview only.")
        if action == "prepare":
            for scope in ("rehearsal", "full"):
                dest = folder / scope
                if (dest / "queue.db").exists():
                    with closing(sqlite3.connect(dest / "queue.db")) as db:
                        check(db, lang, scope, signature)
                else:
                    build(lang, scope, rows, forms, signature, dest)
        else:
            review(lang, signature, action)


if __name__ == "__main__":
    main()
