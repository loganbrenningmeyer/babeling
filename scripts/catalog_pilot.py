"""Build a local, resumable, release-pinned candidate. Never write to Railway."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import gzip
import json
import os
from pathlib import Path
import subprocess
import tempfile

from api.modal_worker import PILOT_CATALOG_GPUS
from api.services.catalog_bucket import digest, read_page, verified_get

MODEL = "pilot-06-251-v1"
SOURCE = "copies/2026-12-12-01/reader"
ROOT = Path.home() / "Documents/Babeling Catalog/2026-12-12/reader"
SAMPLE = {"alice-in-wonderland", "cyrano-de-bergerac", "die-verwandlung",
          "don-quijote", "i-promessi-sposi"}


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def production():
    env = json.loads(subprocess.check_output(["railway", "variables", "-s", "babeling", "--json"]))
    pins = json.loads(env["CATALOG_BUCKET_RELEASES"])
    if (env["RAILWAY_ENVIRONMENT_NAME"] != "production" or not pins
            or env["AWS_ENDPOINT_URL"] != "https://t3.storageapi.dev"
            or pins != json.loads((ROOT / "releases.json").read_bytes())):
        raise ValueError("Production release differs from mirror. Refresh and review before running.")
    return pins, env


def read(entry, relative):
    data = (ROOT / relative).read_bytes()
    if (entry["key"] != f"{SOURCE}/{relative}" or len(data) != entry["bytes"]
            or digest(data) != entry["sha256"]):
        raise ValueError(f"Source mismatch: {relative}")
    return data


def sentences(a):
    x, y = a["src"], a["tgt"]
    ids = sorted(x["sentToWordIds"], key=int)
    for pane in (x, y):
        slots = pane["sentToWordIds"]
        if (set(slots) != set(ids) or len(pane["sentIds"]) != len(pane["words"])
                or [i for s in ids for i in slots[s]] != list(range(len(pane["words"])))
                or any(pane["sentIds"][i] != int(s) for s in ids for i in slots[s])):
            raise ValueError("Invalid sentence partition")
    for s in ids:
        u, v = x["sentToWordIds"][s], y["sentToWordIds"][s]
        yield u, v, ([x["words"][i] for i in u], [y["words"][j] for j in v])


def validate(a):
    p, q = a["align"]["srcToTgt"], a["align"]["tgtToSrc"]
    for f, g, left, right in ((p, q, a["src"], a["tgt"]), (q, p, a["tgt"], a["src"])):
        for key, values in f.items():
            i = int(key)
            if (str(i) != key or not 0 <= i < len(left["words"])
                    or not 1 <= len(values) <= 6 or values != sorted(set(values))):
                raise ValueError("Invalid reader group")
            for j in values:
                if (type(j) is not int or not 0 <= j < len(right["words"])
                        or left["sentIds"][i] != right["sentIds"][j]
                        or i not in g[str(j)] or g[str(j)] != g[str(values[0])]):
                    raise ValueError("Inconsistent reader block")


def rebuild(page, score):
    jobs = [(a, *row) for a in page["alignments"].values() if a for row in sentences(a)]
    if not jobs:
        raise ValueError("No sentences on aligned page")
    model, results = score([job[-1] for job in jobs])
    if model != MODEL:
        raise ValueError("Wrong reader")
    for a in page["alignments"].values():
        if a is not None:
            a.update(readerAlignmentVersion=5, align={"srcToTgt": {}, "tgtToSrc": {}})
    for (a, u, v, _), (forward, inverse) in zip(jobs, results, strict=True):
        for name, links, src, tgt in (("srcToTgt", forward, u, v), ("tgtToSrc", inverse, v, u)):
            for i, js in links.items():
                if not 0 <= i < len(src) or any(not 0 <= j < len(tgt) for j in js):
                    raise ValueError("Index outside sentence")
                a["align"][name][str(src[i])] = [tgt[j] for j in js]
    return gzip.compress(encode(page), compresslevel=6, mtime=0)


def verify(source, blob, book, number, smoke):
    candidate = json.loads(gzip.decompress(blob))
    for k, a in candidate["alignments"].items():
        if a is None:
            continue
        if a["readerAlignmentVersion"] != 5:
            raise ValueError("Wrong wire version")
        validate(a)
        source["alignments"][k].update(align=a["align"], readerAlignmentVersion=5)
    if candidate != source:
        raise ValueError("Non-alignment content changed")
    if smoke:
        for key in candidate["directions"]:
            read_page(blob, book, number, *key.split("-"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["canary", "check", "full"])
    mode = parser.parse_args().mode
    pins, env = production()
    prefix = f"candidates/{MODEL}/{digest(encode(pins))[:16]}/reader"
    out = ROOT.parents[1] / prefix
    smoke = mode == "canary"
    if smoke:
        from api.services.catalog_storage import _client
        os.environ.update({k: v for k, v in env.items() if k.startswith("AWS_")})
        client = _client()
        if not SAMPLE <= pins.keys():
            raise ValueError("Missing sample books")
    manifests = {}
    jobs = []
    for book, pin in sorted(pins.items()):
        if smoke and book not in SAMPLE:
            continue
        manifest = json.loads(read(pin, f"{book}/manifest.json"))
        if manifest["version"] != 1 or manifest["book"] != book:
            raise ValueError(book)
        manifests[book] = manifest
        for n, entry in manifest["pages"].items():
            if not smoke or n == "13":
                jobs.append((book, n, entry))
    if smoke and len(jobs) != len(SAMPLE):
        raise ValueError("Incomplete sample")

    def process(job):
        book, n, entry = job
        relative = f"{book}/pages/{int(n):05}.json.gz"
        raw = read(entry, relative)
        if smoke and verified_get(client, env["AWS_S3_BUCKET_NAME"], entry) != raw:
            raise ValueError("Live bucket mismatch")
        page = json.loads(gzip.decompress(raw))
        if not any(a is not None for a in page["alignments"].values()):
            return entry
        if mode == "check":
            for a in page["alignments"].values():
                if a is not None:
                    list(sentences(a))
            return entry
        path = out / relative
        receipt = path.with_suffix(".receipt")
        if receipt.exists():
            blob = path.read_bytes()
            if json.loads(receipt.read_bytes()) != [MODEL, entry["sha256"], digest(blob)]:
                raise ValueError(f"Invalid resume data: {path}")
        else:
            blob = rebuild(page, worker.score.remote)
            page = json.loads(gzip.decompress(raw))
        verify(page, blob, book, int(n), smoke)
        if not receipt.exists():
            save(path, blob)
            save(receipt, encode([MODEL, entry["sha256"], digest(blob)]))
        return dict(key=f"{prefix}/{relative}", sha256=digest(blob), bytes=len(blob))

    def run():
        limit = PILOT_CATALOG_GPUS if mode == "full" else 4
        with ThreadPoolExecutor(limit) as pool:
            # Bound outstanding GPU calls even if a page fails or the operator stops.
            pending = {}
            todo = iter(jobs)
            i = 0
            while i < len(jobs):
                while len(pending) < limit and (job := next(todo, None)):
                    pending[pool.submit(process, job)] = job
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    book, n, _ = pending.pop(future)
                    try:
                        manifests[book]["pages"][n] = future.result()
                    except Exception as exc:
                        raise RuntimeError(f"Failed on {book} page {n}") from exc
                    i += 1
                    if smoke or i % 500 == 0:
                        print(i, "/", len(jobs), book, n, flush=True)

    print(mode, len(jobs), "pages", out, flush=True)
    if mode == "check":
        run()
    else:
        from api.modal_catalog_pilot import app, CatalogPilot
        with app.run(environment_name="main"):
            worker = CatalogPilot()
            run()
    if production()[0] != pins:
        raise ValueError("Published release changed")
    if mode == "full":
        candidate = {}
        for book, manifest in manifests.items():
            blob = encode(manifest)
            save(out / book / "manifest.json", blob)
            candidate[book] = dict(pins[book], key=f"{prefix}/{book}/manifest.json",
                                   sha256=digest(blob), bytes=len(blob))
        save(out / "source.json", encode(pins))
        save(out / "releases.json", encode(candidate))
    print("Verified", mode, "No publication performed.")


if __name__ == "__main__":
    main()
