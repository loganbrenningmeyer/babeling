"""Backfill only translated pairs from the published 50. No activation or SQL writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import fcntl
import gzip
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import time

from api.modal_worker import ALIGN_APP, PILOT_CATALOG_GPUS
from api.services.catalog_bucket import verified_get, read_page, reverse
from catalog_pilot import MODEL, ROOT, SAMPLE, digest, encode, rebuild, save, sentences, validate

BASE = ROOT.parents[1]
SOURCE_HASH = "3b3514f0ed301a979a68b811c995c59921c41d37ef319007fb1d0ced8bb8f1ed"
PREFIX = f"candidates/{MODEL}-pairs/{SOURCE_HASH[:16]}/reader"
OUT = BASE / PREFIX
LANGS = {"de", "en", "es", "fr", "it"}
BUCKET = "babeling-catalog-kjbidspt"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def production():
    env = json.loads(subprocess.check_output(
        ["railway", "variables", "-s", "babeling", "-e", "production", "--json"]))
    pins = json.loads(env["CATALOG_BUCKET_RELEASES"])
    require(env["RAILWAY_PROJECT_ID"] == "9c07b93a-7883-486a-8b98-6234f0e644ee"
            and env["RAILWAY_ENVIRONMENT_NAME"] == "production"
            and env["AWS_S3_BUCKET_NAME"] == BUCKET
            and env["AWS_ENDPOINT_URL"] == "https://t3.storageapi.dev"
            and env["BINARYALIGN_READER_MODEL"] == "pilot-06"
            and len(pins) == 50 and digest(encode(pins)) == SOURCE_HASH,
            "Production release or model changed. Review before proceeding.")
    return pins, env


def model_check():
    import torch
    from binaryalign.inference.reader import load_bundle, READER_ID
    folder = Path(os.environ["BINARYALIGN_READER_DIR"])
    manifest = json.loads((folder / "manifest.json").read_bytes())
    require(ALIGN_APP == "babeling-align-pilot-06-251-t4" and READER_ID == MODEL
            and PILOT_CATALOG_GPUS == 8 and manifest["reader"] == "simple-0-251.pt"
            and manifest["student_weights_sha256"] ==
            "539f0f03f6873a431872810c1a77ee733c392d6e57467245b4943f3bc766d1cd",
            "Unexpected Pilot configuration")
    student = torch.load(os.environ["BINARYALIGN_CKPT_PATH"], map_location="cpu",
                         weights_only=True, mmap=True)
    load_bundle(folder, student["model"])
    print("Verified", MODEL, "reader + frozen student", flush=True)


def local(entry):
    path = BASE / entry["key"].replace("copies/2026-12-12-01/", "2026-12-12/", 1)
    data = path.read_bytes()
    require(len(data) == entry["bytes"] and digest(data) == entry["sha256"], f"Stale mirror {path}")
    return data


def plan(page):
    docs = page["documents"]
    original = docs["en"]["original_lang"]
    targets = sorted(LANGS - {original})
    directions = page["directions"]
    expected = {f"{a}-{b}" for t in targets for a, b in ((original,t),(t,original))}
    require(page["version"] == 1 and set(docs) == LANGS and original in LANGS
            and all(d["original_lang"] == original for d in docs.values())
            and set(directions) == expected and len(page["alignments"]) == 4,
            "Expected four published original pairs")
    panes = {}
    blank = all(a is None for a in page["alignments"].values())
    for key, a in page["alignments"].items():
        x, y = key.split("-")
        require(not directions[key]["reverse"] and directions[y+"-"+x]["reverse"], "Wrong orientation")
        if blank:
            continue
        require(a and a["readerAlignmentVersion"] == 5, "Mixed model or missing pane")
        for lang, pane in ((x, a["src"]), (y, a["tgt"])):
            require(panes.setdefault(lang, pane) == pane, "Inconsistent source tokens")
    refs = {t: directions[original+"-"+t]["text"] for t in targets}
    require(all(bool(text) != blank for text in refs.values()), "Unexpected empty reference")
    additions, views = {}, {}
    for x, y in combinations(targets, 2):
        key = x+"-"+y
        additions[key] = None if blank else dict(src=panes[x], tgt=panes[y])
        views[key] = dict(text=refs[y], reverse=False)
        views[y+"-"+x] = dict(text=refs[x], reverse=True)
    return additions, views


def complete(page, additions, views, score):
    if any(additions.values()):
        rebuild({"alignments": additions}, score)
    return gzip.compress(encode({**page, "alignments": {**page["alignments"], **additions},
                                 "directions": {**page["directions"], **views}}), compresslevel=6, mtime=0)


def verify(page, blob, book, number, smoke):
    additions, views = plan(page)
    result = json.loads(gzip.decompress(blob))
    for key, expected in additions.items():
        if expected is not None:
            actual = result["alignments"][key]
            validate(actual)
            expected.update(align=actual["align"], readerAlignmentVersion=5)
    require(result == {**page, "alignments": {**page["alignments"], **additions},
                       "directions": {**page["directions"], **views}}, "Unexpected content changes")
    require(sum(1 for _ in translation_rows(result)) == (12 if any(additions.values()) else 0),
            "Wrong translation row count")
    if smoke:
        for key, view in result["directions"].items():
            x, y = key.split("-")
            response = read_page(blob, book, number, x, y)
            require(response["reference"] == view["text"] and response["alignment"] ==
                    reverse(read_page(blob, book, number, y, x)["alignment"]), "Reader reversal failed")
    return [key for key, a in additions.items() if a and not a["align"]["srcToTgt"]]


def translation_rows(page):
    """Stream only new PageTranslation rows for a separate transactional import."""
    for key in plan_keys(page):
        src, tgt = key.split("-")
        view = page["directions"][key]
        pair = tgt+"-"+src if view["reverse"] else key
        alignment = page["alignments"][pair]
        if alignment is not None:
            yield dict(document_page_id=page["documents"][src]["pages"][0]["id"],
                       src_lang=src, tgt_lang=tgt, translated_text=view["text"],
                       alignment_data=reverse(alignment) if view["reverse"] else alignment)


def resume(path, entry):
    receipt = path.with_suffix(".receipt")
    if not receipt.exists():
        return None
    blob = path.read_bytes()
    require(json.loads(receipt.read_bytes()) == [MODEL, entry["sha256"], digest(blob)],
            f"Bad receipt {path}")
    return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "canary", "full", "stage"])
    mode = parser.parse_args().mode
    OUT.mkdir(parents=True, exist_ok=True)
    lock = (OUT / ".lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    model_check()
    pins, env = production()
    import boto3
    from botocore.config import Config
    client = boto3.client("s3", endpoint_url=env["AWS_ENDPOINT_URL"],
                          region_name=env["AWS_DEFAULT_REGION"],
                          aws_access_key_id=env["AWS_ACCESS_KEY_ID"],
                          aws_secret_access_key=env["AWS_SECRET_ACCESS_KEY"],
                          config=Config(s3={"addressing_style":"virtual"},
                                        retries={"total_max_attempts":5}))
    manifests, jobs = {}, []
    with ThreadPoolExecutor(6) as pool:
        def manifest(item):
            book, pin = item
            data = local(pin)
            require(verified_get(client, BUCKET, pin) == data, "Stale live manifest")
            m = json.loads(data)
            require(m["book"] == book and m["version"] == 1, "Wrong book")
            return book, m
        manifests.update(pool.map(manifest, sorted(pins.items())))
    for book, m in manifests.items():
        for n, entry in m["pages"].items():
            sample = (book in SAMPLE and n == "13") or (book == "grimms-maerchen" and n == "2")
            if sample or mode != "canary":
                jobs.append((book, n, entry, sample))
    require(len(jobs) == (6 if mode == "canary" else 13038), "Incomplete release")
    print(mode, len(jobs), OUT, flush=True)
    started = time.monotonic()
    holds, counts = [], dict.fromkeys(pins, 0)

    def process(job):
        book, n, entry, sample = job
        data = local(entry)
        if sample:
            require(verified_get(client, BUCKET, entry) == data, "Stale live page")
        page = json.loads(gzip.decompress(data))
        additions, views = plan(page)
        aligned = any(additions.values())
        if mode == "check":
            for a in additions.values():
                if a:
                    require(list(sentences(a)), "Missing sentence partition")
            return entry, aligned, []
        rel = f"{book}/pages/{int(n):05}.json.gz"
        path = OUT / rel
        receipt = path.with_suffix(".receipt")
        blob = resume(path, entry)
        if blob is None:
            require(mode != "stage", "Incomplete candidate")
            blob = complete(page, additions, views, worker.score.remote)
        flags = verify(page, blob, book, int(n), sample)
        if not receipt.exists():
            save(path, blob)
            save(receipt, encode([MODEL, entry["sha256"], digest(blob)]))
        ptr = dict(key=f"{PREFIX}/{rel}", sha256=digest(blob), bytes=len(blob))
        if mode == "stage":
            require(staged[book]["pages"][n] == ptr, "Changed candidate")
            upload(ptr, blob)
        return ptr, aligned, flags

    def run():
        limit = PILOT_CATALOG_GPUS
        with ThreadPoolExecutor(limit) as pool:
            pending, todo, done = {}, iter(jobs), 0
            while done < len(jobs):
                while len(pending) < limit and (job := next(todo, None)):
                    pending[pool.submit(process, job)] = job
                for f in wait(pending, return_when=FIRST_COMPLETED)[0]:
                    b, n, _, _ = pending.pop(f)
                    try:
                        ptr, aligned, flags = f.result()
                    except Exception as e:
                        raise RuntimeError(f"{b} page {n}") from e
                    manifests[b]["pages"][n] = ptr
                    counts[b] += int(aligned)
                    holds.extend((b, n, key) for key in flags)
                    done += 1
                    if done % 100 == 0 or done == len(jobs):
                        print(f"{done:,}/{len(jobs):,} pages | {sum(counts.values())*6:,} pairs | "
                              f"{time.monotonic()-started:.0f}s | {b} {n}", flush=True)

    def upload(ptr, blob):
        args = dict(Bucket=BUCKET, Key=ptr["key"])
        require(ptr["key"].startswith(PREFIX+"/"), "Outside candidate")
        try:
            client.head_object(**args)
        except client.exceptions.ClientError as e:
            if e.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            client.put_object(**args, Body=blob, IfNoneMatch="*")
        require(verified_get(client, BUCKET, ptr) == blob, "Upload verification failed")

    if mode == "stage":
        candidate = json.loads((OUT/"releases.json").read_bytes())
        staged = {b:json.loads(local(candidate[b])) for b in pins}
        run()
    elif mode == "check":
        run()
    else:
        from api.modal_catalog_pilot import app, CatalogPilot
        with app.run(environment_name="main"):
            worker = CatalogPilot()
            run()
    require(production()[0] == pins, "Release changed during run")
    if mode != "canary":
        require(sum(counts.values()) == 12971 and all(m["aligned"] == counts[b]*8
                for b,m in manifests.items()), "Wrong text or image page count")
    if mode in ("full", "stage"):
        release, pairs = {}, []
        for b, m in manifests.items():
            m["aligned"] = counts[b]*20
            blob = encode(m)
            release[b] = dict(pins[b], key=f"{PREFIX}/{b}/manifest.json", bytes=len(blob), sha256=digest(blob))
            if mode == "stage":
                require(candidate[b] == release[b], "Manifest drift")
                upload(release[b], blob)
            else:
                save(OUT/b/"manifest.json", blob)
            first = json.loads(gzip.decompress(local(m["pages"]["1"])))
            pairs.extend([b, *key.split("-")] for key in plan_keys(first))
        if mode == "full":
            save(OUT/"source.json", encode(pins))
            save(OUT/"new-directions.json", encode(pairs))
            save(OUT/"review.json", encode(sorted(holds)))
            save(OUT/"releases.json", encode(release))
        print("Empty link sets for review:", len(holds))
    print("Verified", mode, "No activation or database changes.")


def plan_keys(page):
    original = page["documents"]["en"]["original_lang"]
    return sorted(k for k in page["directions"] if original not in k.split("-"))


if __name__ == "__main__":
    main()
