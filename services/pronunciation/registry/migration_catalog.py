"""Resume after the representative title. Keep imports bounded and local."""

import os
from concurrent.futures import ThreadPoolExecutor

from migration_load import load
from migration_media import OUT
from migration_plans import export, setup

if __name__ == "__main__":
    os.umask(0o077)
    from migration_pilot import check

    check()
    setup()

    def submit(b):
        print("START", b, flush=True)
        load(b)

    with ThreadPoolExecutor(3) as pool:
        results = []
        for file in sorted(OUT.glob("*.pane.gz"), key=lambda p: p.stat().st_size):
            book = file.name.split(".")[0]
            if book == "alice-in-wonderland":
                continue
            if not (OUT / (book + ".manifest.json")).exists():
                export(book)
            results.append(pool.submit(submit, book))
            for f in results:
                if f.done():
                    f.result()
        for f in results:
            f.result()
