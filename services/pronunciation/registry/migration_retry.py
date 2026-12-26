"""Only retry completed legacy failures outside the live worker cache."""

import json
import os
from pathlib import Path

import process_keyed as k
from mfa_provider import Provider
from migration_media import OUT, db


def retry():
    os.umask(0o077)
    stores = {
        c: Path(
            db(c + ".db")
            .execute("select value from meta where key='store'")
            .fetchone()[0]
        )
        for c in ("original", "sentence-v1")
    }
    k.renderer.review.stores = stores
    old = db("mfa-only/mfa345.db")
    known = {
        h
        for h, ok in json.loads(
            (OUT.parent / "hold-replay/italian_keys/phone-check.json").read_bytes()
        ).items()
        if not ok["phones"]
    }
    italian = db("hold-replay/italian_keys/mfa345.db")
    key = Provider.key
    refs = {
        (h, v, t): (c, j, h)
        for c, j, h, l, v, kind, t, *_ in map(
            json.loads, (OUT / "receipts.jsonl").open()
        )
        if kind != "word"
    }
    store = OUT / "retry"
    store.mkdir(exist_ok=True)
    provider = k.KeyedProvider(store, stores)
    k.renderer.mfa_provider.remote = k.remote
    jobs = []
    for h, v, t in old.execute(
        "select master,voice,transcript from failure order by voice"
    ):
        if (
            h not in known
            and italian.execute(
                "select 1 from alignment where id=? and marks!='null'", (key(h, v, t),)
            ).fetchone()
        ):
            continue
        if not provider.get(h, v, t):
            jobs.append((refs[h, v, t], v, t))
    print("retry", len(jobs), flush=True)
    import itertools
    import subprocess

    for locale, group in itertools.groupby(
        sorted(jobs, key=lambda a: a[1][:4], reverse=True), lambda a: a[1][:4]
    ):
        group = list(group)
        for i in range(0, len(group), 900):
            chunk = group[i : i + 900]
            print(locale, i, len(chunk), flush=True)
            try:
                hashes, out = k.remote(chunk, stores, k.MODELS[locale], "mac")
            except subprocess.CalledProcessError:
                print("MFA failed; defer to Whisper", locale, i, flush=True)
                continue
            with provider.db:
                for (_, _, h), v, t in chunk:
                    provider.save(h, v, t, out[h], json.dumps(hashes, sort_keys=True))
            print("saved", locale, i, flush=True)


if __name__ == "__main__":
    retry()
