"""Freeze the current B3 snapshot without changing its selection."""

import catalog  # isort: skip

import gzip
import json
import os
import subprocess
from itertools import groupby

from repair_first import RUN, require

from migration_media import HOME, OUT
from selection_store import DB, query

if __name__ == "__main__":
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    require(not any(OUT.glob("*.manifest.json")), "base already frozen")
    expected = set(json.loads((catalog.default / "published.json").read_bytes()))
    src = HOME / "candidates.jsonl.gz"
    batch = catalog.digest(src.read_bytes())
    (head,) = query("select json_build_array(batch,revision) from audio_selection_head")
    require(head[0] == batch, "selection drift")
    (OUT / "head.json").write_text(json.dumps(head))
    with gzip.open(src, "rb") as f:
        meta = json.loads(next(f))
        require(meta["revision"] == head[1] and meta["edition"] == RUN, "edition")
        for book, ls in groupby(
            f,
            lambda l: (
                None if l.startswith(b'{"counts"') else l.split(b'"', 4)[3].decode()
            ),
        ):
            if book is None:
                break
            require(book in expected, book)
            expected.remove(book)
            with gzip.open(OUT / (book + ".rows.gz"), "wb", compresslevel=1) as g:
                g.writelines(ls)
            print(book, flush=True)
    require(not expected, "missing books")
    for file, sql in [
        (
            "receipts",
            f"""select json_build_array(campaign,s.source_job,encode(s.master_sha,'hex'),t.lang,t.voice,t.kind,s.requested_text,s.source_unit,s.attempt,encode(s.lookup_sha,'hex'),s.frames,t.byte_count) from audio_source s join audio_take t using(lookup_sha,master_sha) where edition_sha=decode('{RUN}','hex')""",
        ),
        (
            "spans",
            f"select json_build_array(book,page,lang,lo,hi,sentence_ids,original_unit) from audio_source_span where edition_sha=decode('{RUN}','hex')",
        ),
    ]:
        with (OUT / (file + ".jsonl")).open("wb") as f:
            subprocess.run([DB, "-qAtc", sql], stdout=f, check=True)
