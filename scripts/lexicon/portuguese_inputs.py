"""Stream multilingual Wiktionary snapshots, retaining original line numbers."""

import gzip
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .stage import checksum

INPUT = Path("work/portuguese-input")
ARCHIVES = {
    lang: Path(f"work/korean-beta/{lang}.jsonl.gz")
    for lang in ("de", "es", "it", "fr", "ko")
}
ARCHIVES.update(
    ja=Path("work/japanese-input/ja.gz"),
    en=Path("work/dictionary-20261213T020208Z/en-extract.jsonl.gz"),
)


def select(edition):
    source = ARCHIVES[edition]
    result = INPUT / (edition + ".filtered")
    if result.exists():
        raise FileExistsError(result)
    temp = result.with_suffix(".tmp")
    with gzip.open(source, "rb") as f, temp.open("xb") as out:
        for n, row in enumerate(f, 1):
            if b'"lang_code": "pt"' in row or b'"lang_code":"pt"' in row:
                out.write(str(n).encode() + b"\t" + row)
    temp.rename(result)
    print(edition, checksum(source), checksum(result), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(select, ["en", "fr", "ja", "ko", "es", "it", "de"]))
