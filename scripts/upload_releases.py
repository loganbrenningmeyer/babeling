"""Upload catalog page releases or recorded audio to the private catalog bucket.

    python scripts/upload_releases.py catalog work/catalog-releases-64/releases.json
    python scripts/upload_releases.py audio outputs/catalog-audio/release
    ... --apply --bucket NAME

Without --apply this only checks the local files. With it, the bucket credentials
come from the same AWS_* variables as the reader service. An object is written only
when its key is free, and an existing object must already hold the same bytes, so a
rerun resumes and nothing is ever replaced or deleted. Uploading does not make
readers use anything: that takes the pins this prints and, for pages, activation.
"""

import argparse
import base64
import gzip
import json
import os
import re
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from hashlib import md5, sha256
from pathlib import Path

HASH = re.compile(r"[0-9a-f]{64}")
CATALOG = re.compile(r"candidates/[\w.-]+/[0-9a-f]{16}/reader/[\w./-]+")
AUDIO = re.compile(r"catalog-audio/v1/(packs|pages|books|roots)/[0-9a-f]{2}/[0-9a-f]{64}(\.aac|\.json\.gz)")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(root, entry):
    data = (root / entry["key"]).read_bytes()
    check(sha256(data).hexdigest() == entry["sha256"], "Local file is damaged: " + entry["key"])
    return data


def catalog_objects(pins):
    """(groups to upload in order, objects that must already exist) of catalog releases."""
    root = pins.resolve().parent
    pages, manifests, images = {}, {}, {}
    for book, pin in json.loads(pins.read_text()).items():
        manifest = json.loads(read(root, pin))
        check(manifest["book"] == book, "Wrong book in " + pin["key"])
        manifests[pin["key"]] = pin["sha256"]
        pages |= {e["key"]: e["sha256"] for e in manifest["pages"].values()}
        images |= {e["key"]: e["bytes"] for e in manifest["images"].values()}
    check(all(CATALOG.fullmatch(k) and ".." not in k for k in (*pages, *manifests)), "Unexpected object key")
    return root, [pages, manifests], images


def audio_objects(folder):
    """Everything one audio release needs, with its root manifest last."""
    root = folder.resolve()

    def load(entry):
        return json.loads(gzip.decompress(read(root, entry)))

    pin = json.loads((root / "audio.json").read_text())
    release = load(pin)
    packs, pages, books = {}, {}, {}
    for book in release["books"].values():
        books[book["key"]] = book["sha256"]
        for numbers in load(book)["pages"].values():
            for entry in numbers.values():
                pages[entry["key"]] = entry["sha256"]
                for name in load(entry)["packs"]:
                    check(HASH.fullmatch(name), "Unexpected pack name")
                    packs[f"catalog-audio/v1/packs/{name[:2]}/{name}.aac"] = name
    groups = [packs, pages, books, {pin["key"]: pin["sha256"]}]
    check(all(AUDIO.fullmatch(k) for group in groups for k in group), "Unexpected object key")
    return root, groups, {}


def client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=os.environ["AWS_ENDPOINT_URL"], region_name=os.environ["AWS_DEFAULT_REGION"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(s3={"addressing_style": os.getenv("AWS_S3_ADDRESSING", "virtual")}, connect_timeout=10,
                      read_timeout=120, max_pool_connections=32, retries={"mode": "standard", "total_max_attempts": 6}))


def listed(s3, bucket, keys):
    """{key: (bytes, etag)} already in the bucket, near these keys."""
    found = {}
    for prefix in sorted({"/".join(k.split("/")[:3]) + "/" for k in keys}):
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            for item in page.get("Contents", ()):
                found[item["Key"]] = (item["Size"], item["ETag"].strip('"'))
    return found


def put(s3, bucket, root, key, sha, existing):
    """Write one object if its key is free. Returns (bytes, whether it was sent)."""
    from botocore.exceptions import ClientError

    data = read(root, dict(key=key, sha256=sha))
    tag = md5(data)
    same = (len(data), tag.hexdigest())
    if existing:
        check(existing == same, "A different object already uses " + key)
        return len(data), False
    kind = "audio/aac" if key.endswith(".aac") else "application/json"
    try:
        # The server rejects a body that does not match ContentMD5.
        s3.put_object(Bucket=bucket, Key=key, Body=data, IfNoneMatch="*", ContentType=kind,
                      ContentMD5=base64.b64encode(tag.digest()).decode())
    except ClientError as error:
        # An earlier attempt may have been stored although its reply was lost.
        if error.response["ResponseMetadata"]["HTTPStatusCode"] not in (409, 412):
            raise
    head = s3.head_object(Bucket=bucket, Key=key)
    check((head["ContentLength"], head["ETag"].strip('"')) == same, "Stored object differs: " + key)
    return len(data), True


def upload(s3, bucket, root, groups, needed, workers=16, say=print):
    """Send each group completely before the next, so a manifest never names a missing object."""
    there = listed(s3, bucket, [*needed, *(k for g in groups for k in g)])
    lost = [k for k, size in needed.items() if there.get(k, (None,))[0] != size]
    check(not lost, f"{len(lost)} existing images are missing from the bucket, such as {lost[:1]}")
    total, done, sent, size, began, shown = sum(map(len, groups)), 0, 0, 0, time.monotonic(), 0
    with ThreadPoolExecutor(workers) as pool:
        for group in groups:
            todo, pending = iter(group.items()), set()
            while True:
                while len(pending) < workers * 2 and (item := next(todo, None)):
                    pending.add(pool.submit(put, s3, bucket, root, *item, there.get(item[0])))
                if not pending:
                    break
                finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in finished:
                    length, new = future.result()
                    done, sent, size = done + 1, sent + new, size + length * new
                if time.monotonic() - shown > 10 or done == total:
                    shown = time.monotonic()
                    rate = size / max(shown - began, 0.1)
                    say(f"{done:,}/{total:,} objects | {sent:,} sent | {size / 1e9:.2f} GB | {rate / 1e6:.1f} MB/s")
    return sent


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=["catalog", "audio"])
    parser.add_argument("source", type=Path, help="releases.json, or the audio release folder")
    parser.add_argument("--apply", action="store_true", help="write to the bucket")
    parser.add_argument("--bucket", help="must match AWS_S3_BUCKET_NAME")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    root, groups, needed = (catalog_objects if args.kind == "catalog" else audio_objects)(args.source)
    files = [(k, s) for g in groups for k, s in g.items()]
    size = sum((root / k).stat().st_size for k, _ in files)
    print(f"{len(files):,} objects, {size / 1e9:.2f} GB, {len(needed):,} images expected in the bucket", flush=True)
    if not args.apply:
        with ThreadPoolExecutor(8) as pool:
            for _ in pool.map(lambda f: len(read(root, dict(key=f[0], sha256=f[1]))), files):
                pass
        print("Every local file matches its checksum. Nothing was uploaded.")
        return
    check(args.bucket and args.bucket == os.environ.get("AWS_S3_BUCKET_NAME"),
          "--bucket must name the bucket in AWS_S3_BUCKET_NAME")
    upload(client(), args.bucket, root, groups, needed, args.workers, lambda line: print(line, flush=True))
    print("Uploaded and verified. Readers do not use it until the service is configured with",
          args.source if args.kind == "catalog" else root / "audio.json")


if __name__ == "__main__":
    sys.exit(main())
