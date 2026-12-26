"""Offline BinaryAlign runner. No API, account, mirror or cloud clients required."""

import argparse
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import sys
import tempfile
import time
from itertools import combinations

OLD = ("en", "de", "es", "fr", "it")
NEW = ("ar", "ko", "ja", "pt")
LANGS = OLD + NEW
PAIRS = [(a, b) for a, b in combinations(LANGS, 2) if b in NEW]
VERSION = "pilot-06-251-v1"
HERE = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def pack(path, payload):
    data = encode(payload)
    atomic(path, gzip.compress(data, compresslevel=4, mtime=0))
    return sha(data)


def unpack(path, expected):
    data = gzip.decompress(path.read_bytes())
    check(sha(data) == expected, f"Bad checksum {path}")
    return json.loads(data)


def decoder(a, b):
    return "student-blocks" if b == "ja" and a in ("en", "ar") else VERSION


def validate_page(page):
    check(
        re.fullmatch(r"[a-z0-9][a-z0-9_-]*", page["book"])
        and type(page["page"]) == int
        and page["page"] > 0,
        "Invalid page identity",
    )
    check(set(page["panes"]) == set(LANGS), "Expected nine editions")
    ids = page["slots"]
    check(ids and ids == sorted(ids) and len({s for p, s in ids}) == len(ids), "Invalid slots")
    for lang, pane in page["panes"].items():
        words = pane["words"]
        stops = pane["ends"]
        check(
            len(stops) == len(ids)
            and stops[-1] == len(words) == len(pane["spaces"])
            and all(x < y for x, y in zip([0] + stops, stops)),
            "Invalid boundaries " + lang,
        )
        check(
            all(w.strip() for w in words) and all(not g.strip() for g in pane["spaces"]),
            "Invalid tokens " + lang,
        )


def bounds(pane, i):
    return (pane["ends"][i - 1] if i else 0), pane["ends"][i]


def score_pages(model, pages):
    """Pool sentence pairs across all pages and languages by decoder."""
    results = [{} for _ in pages]
    for mode in (VERSION, "student-blocks"):
        inputs = []
        offsets = []
        for page, out in zip(pages, results, strict=True):
            validate_page(page)
            for a, b in PAIRS:
                if decoder(a, b) != mode:
                    continue
                pane, other = page["panes"][a], page["panes"][b]
                edges = []
                out[a + "-" + b] = edges
                for i in range(len(page["slots"])):
                    u, v = bounds(pane, i)
                    x, y = bounds(other, i)
                    inputs.append((pane["words"][u:v], other["words"][x:y]))
                    offsets.append((edges, u, x))
        engine = model.binaryalign
        links = (
            engine._student_blocks(inputs, model.reader_threshold)
            if mode == "student-blocks"
            else engine._page_links(inputs, model.reader_threshold, False)
        )
        for (edges, u, x), (forward, reverse, _) in zip(offsets, links, strict=True):
            check(
                {(i, j) for i, js in forward.items() for j in js}
                == {(i, j) for j, ii in reverse.items() for i in ii},
                "Asymmetric prediction",
            )
            edges.extend([u + i, x + j] for i in sorted(forward) for j in sorted(forward[i]))
    return results


def validate_result(page, out):
    from bisect import bisect_right

    check(set(out) == {a + "-" + b for a, b in PAIRS}, "Wrong pair inventory")
    warnings = []
    for a, b in PAIRS:
        left, right = page["panes"][a], page["panes"][b]
        key = a + "-" + b
        f, r = {}, {}
        for i, j in out[key]:
            check(
                0 <= i < len(left["words"])
                and 0 <= j < len(right["words"])
                and bisect_right(left["ends"], i) == bisect_right(right["ends"], j),
                "Cross-slot link " + key,
            )
            check(j not in f.setdefault(i, set()), "Duplicate edge")
            f[i].add(j)
            r.setdefault(j, set()).add(i)
        check(
            all(f[i] == f[k] for i, js in f.items() for j in js for k in r[j]),
            "Incomplete unit " + key,
        )
        if not f or max(map(len, [*f.values(), *r.values()])) > 6:
            warnings.append(key)
    return warnings


def runtime(root):
    manifest = json.loads((root / "runtime.json").read_bytes())
    for name, h in manifest["files"].items():
        check(file_sha(root / name) == h, "Runtime mismatch: " + name)
    return sha(encode(manifest))


def load_model(root, device):
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
        BINARYALIGN_READER_DIR=str(root / "pilot-06"),
    )
    if device == "cpu":
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
    sys.path.insert(0, str(root / "src"))
    import torch
    from babeling_nlp.align import Aligner
    from binaryalign.inference.reader import READER_ID

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable. Use a CUDA build of PyTorch on the GPU host.")
    torch.set_num_threads(1)
    model = Aligner(str(root / "backbone"), str(root / "student.ckpt"), reader_mode="pilot-06")
    check(READER_ID == VERSION and model.binaryalign.reader is not None, "Wrong decoder")
    check(next(model.binaryalign.model.parameters()).device.type == device, "Wrong device")
    print(torch.cuda.get_device_name(0) if device == "cuda" else "CPU verification", flush=True)
    return model


def run(dataset, out, root, device, chunk, limit, verify):
    manifest = json.loads((dataset / "manifest.json").read_bytes())
    check(
        manifest["format"] == 1 and manifest["pairs"] == [list(p) for p in PAIRS], "Unknown format"
    )
    rid = runtime(root)
    check(rid == manifest["runtime"], "Incompatible model or code")
    identity = dict(dataset=sha(encode(manifest)), runtime=rid, device=device)
    state = out / "identity.json"
    if state.exists():
        check(json.loads(state.read_bytes()) == identity, "Choose a fresh output directory")
    else:
        check(not verify, "No existing run")
        atomic(state, encode(identity))
    model = None
    start = time.monotonic()
    done = new = 0
    scoring_seconds = 0
    seen = set()
    warnings = []
    for shard in manifest["shards"]:
        check(Path(shard["file"]).name == shard["file"], "Invalid shard path")
        pages = unpack(dataset / shard["file"], shard["digest"])
        check(len(pages) == shard["pages"], "Missing pages")
        for p in pages:
            validate_page(p)
            key = p["book"], p["page"]
            check(key not in seen, "Repeated page")
            seen.add(key)
        for offset in range(0, len(pages), chunk):
            group = pages[offset : offset + chunk]
            pending = []
            for p in group:
                path = out / p["book"] / f'{p["page"]:05}.json.gz'
                receipt = path.with_suffix(".sha256")
                if receipt.exists():
                    record = unpack(path, receipt.read_text().strip())
                    check(
                        record["identity"] == identity and record["page"] == sha(encode(p)),
                        "Stale result",
                    )
                    flags = validate_result(p, record["edges"])
                    if flags:
                        warnings.append([p["book"], p["page"], flags])
                    done += 1
                else:
                    check(not verify, "Missing result " + str(path))
                    if not limit or new + len(pending) < limit:
                        pending.append((p, path, receipt))
            if pending:
                if model is None:
                    model = load_model(root, device)
                tick = time.monotonic()
                outputs = score_pages(model, [p for p, _, _ in pending])
                scoring_seconds += time.monotonic() - tick
                for (p, path, receipt), edges in zip(pending, outputs, strict=True):
                    flags = validate_result(p, edges)
                    if flags:
                        warnings.append([p["book"], p["page"], flags])
                    h = pack(path, dict(identity=identity, page=sha(encode(p)), edges=edges))
                    atomic(receipt, h.encode())
                    done += 1
                    new += 1
                print(f"{done}/{manifest['pages']} pages, {new*len(PAIRS)} new pairs", flush=True)
            if limit and new >= limit:
                break
        if limit and new >= limit:
            break
    summary = dict(
        **identity,
        checked_pages=done,
        new_pages=new,
        pair_count=done * len(PAIRS),
        complete=done == manifest["pages"],
        seconds=round(time.monotonic() - start, 3),
        review=warnings,
    )
    if scoring_seconds:
        summary.update(
            scoring_seconds=round(scoring_seconds, 4),
            scored_pairs_per_second=round(new * len(PAIRS) / scoring_seconds, 3),
        )
    if device == "cuda" and model is not None:
        import torch

        summary.update(
            gpu=torch.cuda.get_device_name(0),
            peak_allocated_bytes=torch.cuda.max_memory_allocated(),
        )
    if not limit:
        check(summary["complete"], "Page count mismatch")
    atomic(out / ("verify.json" if verify else "progress.json"), encode(summary))
    print({**summary, "review": len(warnings)})
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--chunk", type=int, default=2)
    parser.add_argument("--limit", type=int, default=0, help="Maximum new pages this invocation")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.chunk < 1 or args.limit < 0 or (args.verify and args.limit):
        parser.error("Invalid limits")
    # WSL2/Linux filesystem lock. Two invocations must not share output writes.
    import fcntl

    args.output.mkdir(exist_ok=True, parents=True)
    with (args.output / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args.dataset, args.output, HERE, args.device, args.chunk, args.limit, args.verify)
