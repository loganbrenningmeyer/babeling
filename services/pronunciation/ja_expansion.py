"""Japanese adapter for the shared expansion queues."""

import json

from arabic import scan
from prepare import digest, here, root, roster


def catalog():
    rows, missing = scan(root / "work/catalog-eight", roster(), "ja")
    return [
        {
            "book": x["book"],
            "page": x["page"],
            "par": x["paragraph"],
            "sent": x["id"],
            "ja": x["ja"],
            "source": x["src"],
        }
        for x in rows
    ], missing


def image(required=True, *, filename="ja-image.json"):
    pin = here / filename
    if not pin.exists() and not required:
        return "unbuilt"
    if not pin.exists():
        raise ValueError(f"Build and pin {filename} first")
    import re

    data = json.loads(pin.read_text())
    name = data["image"]
    if (
        data["worker_sha256"] != digest((here / "worker.py").read_bytes())
        or name == (here / "fleet-image.txt").read_text().strip()
        or not re.fullmatch(
            r"ghcr.io/loganbrenningmeyer/babeling-pronunciation@sha256:[0-9a-f]{64}",
            name,
        )
    ):
        raise ValueError(f"Stale worker pin in {filename}")
    return name


def inputs(home, action, refs):
    from expansion import identity, require

    rows, missing = catalog()
    if action == "status":
        print("Japanese sentences", len(rows), "worker", image(False))
        for scope in ("preview", "rehearsal", "full"):
            db = home / scope / "queue.db"
            if db.is_file():
                import sqlite3
                from contextlib import closing

                with closing(
                    sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
                ) as con:
                    print(
                        scope,
                        dict(
                            con.execute(
                                "select state,count(*) from jobs group by state"
                            )
                        ),
                    )
        return [], missing, {}, None
    preview = action == "preview"
    if not preview:
        require(not missing, "Incomplete Japanese editions")
    frozen = home / "frozen"
    path = home / "readings" if preview else frozen
    if preview or (
        action == "prepare"
        and not any((home / s / "queue.db").exists() for s in ("rehearsal", "full"))
    ):
        import ja_catalog

        ja_catalog.stage(
            rows,
            luna="selective",
            destination=path,
            decisions_dir=root / "outputs/audio-first-ja",
        )
    draft = path / "draft.jsonl"
    raw = draft.read_bytes()
    prepared = []
    held = []
    for x, y in zip(rows, map(json.loads, raw.splitlines()), strict=True):
        require(all(y[k] == v for k, v in x.items()), "Japanese edition changed")
        if y["holds"] or any(len(r) > 46 for _, _, _, r in y["audio_words"]):
            held.append(y["key"])
            continue
        prepared.append(dict(x, paragraph=x["par"], id=x["sent"], draft=y))
    print(len(prepared), "eligible sentences,", len(held), "held")
    if preview:
        (path / "excluded.json").write_text(json.dumps(held))
    else:
        require(not held, "Review frozen readings first")
    config = root / "outputs/audio-first-ja"
    files = [
        config / n
        for n in ("glossary.json", "manual.json", "reviewed.json", "reviewed-luna.json")
    ]
    files += sorted((config / "luna").glob("*.json"))
    files += [
        here / n
        for n in (
            "ja_stage.py",
            "ja_catalog.py",
            "ja_luna.py",
            "ja_fragments.py",
            "japanese.py",
            "ja_expansion.py",
            "worker.py",
            "ja_check.py",
            "ja_queue_qc.py",
            "ja_asr.py",
            "expansion.py",
        )
    ]
    signature = identity(
        [
            "ja-selective-v1",
            refs,
            image(not preview),
            digest(raw),
            [(p.name, digest(p.read_bytes())) for p in files if p.is_file()],
        ]
    )
    return prepared, missing, {}, signature


def units(row):
    from japanese import kana

    d = row["draft"]
    for a, b, w, r in d["audio_words"]:
        yield "word", a, b, kana(r, True), r, kana(r, True) + "。"
    for part in d.get("parts", [d]):
        yield (
            "passage",
            part.get("start", 0),
            part.get("end", len(d["ja"])),
            part["katakana"],
            part["full"],
            part["hiragana"],
        )


def lookup(db, book, page, paragraph, sent, offset, voice):
    """Resolve a character offset within this exact sentence, including suffix taps."""
    rows = db.execute(
        """select o.lo,o.hi,o.original,q.target,j.sha,j.state
        from occurrences o join jobs j on j.unit=o.unit join japanese q on q.unit=o.unit
        where o.book=? and o.page=? and o.paragraph=? and o.sent=? and o.lo<=? and o.hi>?
        and j.kind='word' and j.voice=?""",
        (book, page, paragraph, sent, offset, offset, voice),
    ).fetchall()
    if len(rows) != 1 or rows[0][5] != "accepted":
        return None
    a, b, w, r, sha, _ = rows[0]
    from expansion import PAIRS
    from ja_catalog import asset

    return {
        "lo": a,
        "hi": b,
        "surface": w,
        "reading": r,
        "asset": asset({"id": voice, "sha256": PAIRS["ja"][voice]}, w, r),
        "sha": sha,
    }
