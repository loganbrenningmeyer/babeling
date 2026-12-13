"""Import the extracted bundles into disposable, socket-only PostgreSQL and exercise catalog routes."""

import gzip
import json
import os
import subprocess
import tempfile
from itertools import permutations
from pathlib import Path

from extract_catalog_stories import (
    LANGS,
    OUT,
    ROOT,
    parent,
    read,
    require,
    save,
    verified,
)


def compare(old, new, start, end):
    # Reconstruct parent coordinates independently from paragraph IDs.
    offsets = []
    for side in ("src", "tgt"):
        p = old[side]
        v = new[side]
        ids = [j for j, i in enumerate(p["parIds"]) if start <= i < end]
        offsets.append(ids[0])
        for j, i in enumerate(ids):
            require(
                v["words"][j] == p["words"][i]
                and v["parIds"][j] == p["parIds"][i] - start
                and v["sentIds"][j] == p["sentIds"][i] - p["sentIds"][ids[0]],
                side,
                i,
            )
            require(
                v["spaces"][j] == (p["spaces"][i] if j < len(ids) - 1 else ""), side, i
            )
        require(len(ids) == len(v["words"]), side)
        for field, key in [("parIds", "parToWordIds"), ("sentIds", "sentToWordIds")]:
            index = {}
            for i, value in enumerate(v[field]):
                index.setdefault(str(value), []).append(i)
            require(index == v[key], key)
        s2p = {str(s): p for s, p in zip(v["sentIds"], v["parIds"])}
        p2s = {}
        for s, p in s2p.items():
            p2s.setdefault(str(p), []).append(int(s))
        require(v["sentToParIds"] == s2p and v["parToSentIds"] == p2s, side)
    for key, side, (x, y) in [
        ("srcToTgt", "src", offsets),
        ("tgtToSrc", "tgt", offsets[::-1]),
    ]:
        restored = {
            str(int(i) + x): [j + y for j in js] for i, js in new["align"][key].items()
        }
        require(
            restored
            == {
                i: js
                for i, js in old["align"][key].items()
                if start <= old[side]["parIds"][int(i)] < end
            },
            key,
        )


def test(socket):
    from api.database.db import Base, SessionLocal, engine
    from api.database.models import AppUser, DocumentReadProgress
    from api.routes import catalog as c
    from api.routes import page_translations as pt
    from api.services.catalog_bucket import reverse
    from catalog_database import import_catalog
    from fastapi import HTTPException
    from sqlalchemy import select
    from starlette.requests import Request

    require(
        engine.url.query["host"] == socket and engine.url.database == "story_test",
        "unexpected database",
    )
    Base.metadata.create_all(engine)
    entries = read(OUT.parent / "catalog.json")
    result = []
    seen = set()
    for entry in entries:
        slug = entry["id"]
        bundle = OUT / slug

        def load(bundle=bundle, entry=entry):
            return import_catalog(bundle, Path(entry["file"]), catalog_entry=entry)

        docs = load()
        require(load() == docs and not seen.intersection(docs.values()), slug)
        seen.update(docs.values())
        print("Imported", slug, flush=True)
    with SessionLocal() as db:
        cards = {card["id"]: card for card in c.catalog(db)}
        require(set(cards) == {e["id"] for e in entries}, "catalog")
        user = AppUser(clerk_user_id="story-local")
        db.add(user)
        db.commit()
        for entry in entries:
            slug = entry["id"]
            origin = entry["origin"]
            x = origin["first"]
            y = origin["last"]
            cut = origin["paragraph_cut"]
            root, pin, m = parent(origin["book"])
            require(pin == origin["pin"], slug)
            count = y - x + 1
            card = cards[slug]
            for l in LANGS:
                ed = card["editions"][l]
                require(
                    ed["totalPages"] == count
                    and set(ed["references"]) == set(LANGS) - {l},
                    slug,
                    l,
                )
            checked_images = 0
            for i, n in enumerate(range(x, y + 1), 1):
                p = json.loads(gzip.decompress(verified(root, m["pages"][str(n)])))
                start = cut[0] if cut and n == x else 0
                end = cut[1] if cut and n == y else None
                for a, b in permutations(LANGS, 2):
                    page = c.published_page(slug, i, a, b, db)
                    page["alignment"] = json.loads(json.dumps(page["alignment"]))
                    doc = page["document"].model_dump(mode="json")
                    q = doc["pages"][0]
                    old = p["documents"][a]["pages"][0]
                    require(
                        doc["catalog_book_id"] == slug
                        and q["page_number"] == i
                        and doc["total_pages"] == count,
                        slug,
                        i,
                    )
                    expected = "\n\n".join(old["src_text"].split("\n\n")[start:end])
                    require(q["src_text"] == expected, slug, n, a, "reading")
                    if b == next(l for l in LANGS if l != a):
                        image_ids = [
                            z["document_image_id"]
                            for z in q["blocks"]
                            if z["block_type"] == "image"
                        ]
                        parent_images = []
                        paragraph = -1
                        for block in old["blocks"]:
                            if block["block_type"] == "text":
                                paragraph += 1
                            elif (start == 0 or paragraph >= start) and (
                                end is None or paragraph < end
                            ):
                                parent_images.append(block["document_image_id"])
                        for image_id, source_id in zip(
                            image_ids, parent_images, strict=True
                        ):
                            image = c.published_image(slug, a, image_id, db).body
                            require(
                                image
                                == verified(root, m["images"][f"{a}/{source_id}"]),
                                slug,
                                i,
                                a,
                            )
                            checked_images += 1
                    k = f"{a}-{b}"
                    d = p["directions"][k]
                    require(
                        page["reference"]
                        == "\n\n".join(d["text"].split("\n\n")[start:end]),
                        slug,
                        n,
                        k,
                        "reference",
                    )
                    oldalign = (
                        reverse(p["alignments"][f"{b}-{a}"])
                        if d["reverse"]
                        else p["alignments"][k]
                    )
                    if start or end:
                        compare(
                            oldalign,
                            page["alignment"],
                            start,
                            end or len(oldalign["src"]["parToWordIds"]),
                        )
                    else:
                        require(oldalign == page["alignment"], slug, i, k)
                    if i == 1:
                        opened = c.open_edition(
                            slug,
                            c.OpenEdition(
                                reading=a,
                                reference=b,
                                published_document_id=doc["document_id"],
                            ),
                            db,
                            user,
                        )
                        require(
                            opened["documentId"] == doc["document_id"]
                            and opened["page"] == 1,
                            slug,
                            k,
                        )
                        signed = pt.load_page_translation(
                            Request({"type": "http", "method": "GET"}),
                            q["id"],
                            a,
                            b,
                            db,
                            user,
                        ).model_dump(mode="json", by_alias=True)["page_translation"]
                        require(
                            signed["alignment_data"] == page["alignment"]
                            and signed["translated_text"] == page["reference"],
                            slug,
                            k,
                        )
                        progress = db.scalars(
                            select(DocumentReadProgress).filter_by(
                                user_id=user.id,
                                document_id=doc["document_id"],
                                tgt_lang=b,
                            )
                        ).one()
                        progress.current_page_number = count
                        db.commit()
                        resumed = c.open_edition(
                            slug,
                            c.OpenEdition(
                                reading=a,
                                reference=b,
                                published_document_id=doc["document_id"],
                            ),
                            db,
                            user,
                        )
                        require(
                            resumed["page"] == count
                            and resumed["documentId"] == doc["document_id"],
                            slug,
                            k,
                            "resume",
                        )
            try:
                c.published_page(slug, count + 1, "en", "fr", db)
            except HTTPException as exc:
                require(exc.status_code == 404, slug)
            else:
                raise ValueError("page past end")
            print("Verified", slug, flush=True)
            result.append(
                {
                    "story": slug,
                    "parent": origin["book"],
                    "first": x,
                    "last": y,
                    "pages": count,
                    "editions": len(LANGS),
                    "directions": 20,
                    "illustrations_checked": checked_images,
                    "resume_checks": 20,
                    "reader_page_checks": count * 20,
                    "passed": True,
                }
            )
    save(ROOT / "outputs/story-port/results.json", result)
    engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="story-") as socket:
        data = Path(socket) / "pg"

        def run(*args):
            subprocess.run(args, check=True, stdout=subprocess.DEVNULL)

        run("initdb", "-D", data, "--no-locale", "-E", "UTF8", "-A", "trust")
        run(
            "pg_ctl",
            "-D",
            data,
            "-o",
            f"-h '' -k {socket} -p 55439",
            "-l",
            Path(socket) / "pg.log",
            "-w",
            "start",
        )
        try:
            run("createdb", "-h", socket, "-p", "55439", "story_test")
            os.environ["DATABASE_URL"] = (
                f"postgresql+psycopg:///story_test?host={socket}&port=55439"
            )
            os.environ.pop("CATALOG_BUCKET_RELEASES", None)
            test(socket)
        finally:
            run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")
