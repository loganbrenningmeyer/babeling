"""Pack a restored catalog-only snapshot for private, immutable bucket reads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path

import psycopg


def digest(data):
    return sha256(data).hexdigest()


def build(connection, root):
    directory = root / "archive/v1"
    directory.mkdir(parents=True, exist_ok=True)

    def store(blob):
        checksum = digest(blob)
        path = directory / checksum
        if not path.exists():
            path.write_bytes(blob)
        if digest(path.read_bytes()) != checksum:
            raise ValueError("Local archive checksum mismatch")
        return checksum

    def shard(batch):
        # JSONB text escapes embedded newlines. Decode just the requested record.
        lines = []
        for ident, src, tgt, preview, alignment in batch:
            header = json.dumps([ident, src, tgt, digest(preview.encode())])
            lines.append(header.encode() + b"\t" + alignment.encode())
        return store(gzip.compress(b"\n".join(lines), compresslevel=3, mtime=0))

    images, groups = {}, {}
    with connection.cursor(name="images") as cursor:
        cursor.execute("SELECT id, content_sha256, byte_length, data FROM catalog_payload.document_images")
        cursor.itersize = 32
        for ident, checksum, length, data in cursor:
            if len(data) != length or store(data) != checksum:
                raise ValueError(f"Invalid image {ident}")
            images[ident] = checksum

    print("Images", len(images), flush=True)
    with connection.cursor(name="alignments") as cursor, ThreadPoolExecutor(4) as pool:
        cursor.execute("""SELECT id, src_lang, tgt_lang, translated_text, alignment_data::text
                          FROM catalog_payload.page_translations ORDER BY id""")
        # Bound queued work even for large catalogs.
        while True:
            batches = [cursor.fetchmany(128) for _ in range(4)]
            if not batches[0]:
                break
            for batch, checksum in zip(batches, pool.map(shard, [b for b in batches if b])):
                groups[batch[0][0]] = checksum

    manifest = dict(version=1, images=images, groups=groups)
    pin = store(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())
    print("CATALOG_ARCHIVE_SHA256=" + pin)
    return pin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mirror_root", type=Path)
    args = parser.parse_args()
    with psycopg.connect("") as db:
        db.read_only = True
        if not db.info.host.startswith("/"):
            raise SystemExit("Use a local snapshot via a Unix socket")
        build(db, args.mirror_root)
