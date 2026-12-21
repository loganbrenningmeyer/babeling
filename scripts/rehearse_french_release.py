"""Rehearse a French reader overlay in memory against two local mirrors only."""

import argparse
import gzip
import json
import os
import sqlite3
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from api.services import catalog_storage as storage
from api.services.catalog_bucket import digest, reverse
from api.services.catalog_payloads import database_alignment


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(root, pointer):
    with storage._Mirror(root).get_object(Bucket="mirror", Key=pointer["key"])[
        "Body"
    ] as stream:
        data = stream.read()
    require(
        len(data) == pointer["bytes"] and digest(data) == pointer["sha256"],
        pointer["key"],
    )
    return data


def alignment(page, key):
    if page["directions"][key]["reverse"]:
        return reverse(page["alignments"]["-".join(reversed(key.split("-")))])
    return page["alignments"][key]


def run(root, pins, overlay, output):
    output.mkdir(parents=True, exist_ok=False)
    index = json.loads((overlay / "index.json").read_bytes())
    require(not json.loads((overlay / "holds.json").read_bytes()), "Editorial holds")
    mapping = json.loads((overlay / "mapping.json").read_bytes())
    storage.load_mirror_releases(root, pins)
    current = json.loads(os.environ["CATALOG_BUCKET_RELEASES"])
    proposed = dict(current)
    for book, entry in index.items():
        require(entry["base"] == current[book], f"Pin drift: {book}")
        proposed[book] = {**current[book], **entry["candidate"]}
    os.environ.update(
        BABELING_CATALOG_MIRROR=str(overlay),
        CATALOG_BUCKET_RELEASES=json.dumps(proposed),
    )
    storage._release.cache_clear()
    storage._client.cache_clear()
    counts = Counter()
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE snapshot (id TEXT PRIMARY KEY, payload BLOB)")
    for book, entry in index.items():
        original = json.loads(read(root, entry["base"]))
        candidate = json.loads(read(overlay, entry["candidate"]))
        require(
            original.keys() == candidate.keys()
            and original["pages"].keys() == candidate["pages"].keys(),
            book,
        )
        require(
            all(original[k] == candidate[k] for k in original if k != "pages"), book
        )
        for number, ptr in candidate["pages"].items():
            prev = original["pages"][number]
            if ptr == prev:
                continue
            edits = mapping[f"{book}/{number}"]
            old_blob = read(root, prev)
            new_blob = read(overlay, ptr)
            old, new = [
                json.loads(gzip.decompress(raw)) for raw in (old_blob, new_blob)
            ]
            require(set(new["directions"]) == set(old["directions"]), number)
            require(len(new["directions"]) == 20, book)
            counts["pages"] += 1
            pending = {}
            for lang, doc in new["documents"].items():
                before = old["documents"][lang]
                require((doc != before) == (lang in edits), lang)
                if lang in edits:
                    require(
                        doc["document_id"] == before["document_id"]
                        and doc["pages"][0]["id"] == before["pages"][0]["id"],
                        number,
                    )
                    pending[lang] = before["pages"][0], doc["pages"][0]
                    counts["edition_pages"] += 1
            for key, direction in new["directions"].items():
                x, y = key.split("-")
                before = old["directions"][key]["text"]
                after = direction["text"]
                require((before != after) == (y in edits), key)
                counts["references"] += int(before != after)
                if x in edits or y in edits:
                    pending[key] = (
                        [before, alignment(old, key)],
                        [after, alignment(new, key)],
                    )
                    counts["direction_rows"] += 1
                else:
                    require(alignment(old, key) == alignment(new, key), key)
            db.execute("DELETE FROM snapshot")
            db.executemany(
                "INSERT INTO snapshot VALUES (?,?)",
                [(k, encode(v[0])) for k, v in pending.items()],
            )
            db.execute("SAVEPOINT rehearsal")
            for key, (before, after) in pending.items():
                changed = db.execute(
                    "UPDATE snapshot SET payload=? WHERE id=? AND payload=?",
                    (encode(after), key, encode(before)),
                )
                require(changed.rowcount == 1, key)
            staged = {k: json.loads(v) for k, v in db.execute("SELECT * FROM snapshot")}
            for key in new["directions"]:
                x, y = key.split("-")
                doc = old["documents"][x]
                page = staged.get(x, doc["pages"][0])
                identity = SimpleNamespace(
                    book_id=book,
                    catalog_release=current[book]["release"],
                    build_signature=current[book]["build"],
                    page_number=int(number),
                    document_id=doc["document_id"],
                    page_id=page["id"],
                )
                text, links = (
                    staged[key]
                    if key in staged
                    else (old["directions"][key]["text"], alignment(old, key))
                )
                row = SimpleNamespace(
                    translated_text=text, alignment_data=links, catalog_payload_id=1
                )
                result = storage.published_bucket_page(identity, x, y, row)
                require(
                    result
                    and result["document"]["pages"][0] == page
                    and result["alignment"] == database_alignment(None, row),
                    (book, number, key),
                )
                counts["directions"] += 1
            db.execute("ROLLBACK TO rehearsal")
            require(
                all(
                    json.loads(v) == pending[k][0]
                    for k, v in db.execute("SELECT * FROM snapshot")
                ),
                number,
            )
            db.execute("RELEASE rehearsal")
            counts["rollback_pages"] += 1
            # Immutable old/new page objects supply both sides of the local dry run.
            for folder, blob in (("base", old_blob), ("candidate", new_blob)):
                path = output / folder / book / (number + ".json.gz")
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(blob)
    require(counts["pages"] == len(mapping), "Incomplete coverage")
    (output / "pins.local.json").write_bytes(encode(proposed))
    (output / "results.json").write_bytes(encode(counts))
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("mirror", "pins", "overlay", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with patch.dict(os.environ):
        run(args.mirror, args.pins, args.overlay, args.output)
