"""Read-only production metadata export. Run via prepare.py, not at import."""

import base64
import gzip
import json
import os
import sys

import psycopg

books = sys.argv[1:]
pins = [
    json.loads(os.getenv(k) or "{}")
    for k in ("CATALOG_BUCKET_RELEASES", "CATALOG_BUCKET_TRANSITION")
]
with psycopg.connect(os.environ["DATABASE_URL"].replace("+psycopg", "")) as db:
    db.read_only = True
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    out = {}
    for b, lang, build, release, view in db.execute(
        """SELECT b.book_id,b.original_lang,b.build_signature,b.catalog_release,v.layout
 FROM catalog_books b JOIN catalog_publication p USING(book_id)
 JOIN catalog_editions e USING(book_id) JOIN catalog_reading_view v ON v.document_id=e.document_id AND v.build_signature=b.build_signature
 WHERE b.book_id=ANY(%s) AND p.hold_reason IS NULL AND e.lang=b.original_lang""",
        (books,),
    ):
        pin = next(
            d[b]
            for d in pins
            if b in d and d[b]["build"] == build and d[b]["release"] == release
        )
        edits = {
            n: [digest, patch]
            for n, digest, patch in db.execute(
                """SELECT dp.page_number,s.pane_sha,s.edits FROM catalog_editions e JOIN document_pages dp ON dp.document_id=e.document_id JOIN catalog_spelling s ON s.page_id=dp.id JOIN catalog_reading_view v ON v.document_id=e.document_id AND v.layout=s.layout AND v.revision='core-v1' WHERE e.book_id=%s and e.lang=%s and s.release_sha=%s""",
                (b, lang, pin["sha256"]),
            )
        }
        out[b] = dict(pin=pin, lang=lang, view=view, edits=edits)
print(base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
