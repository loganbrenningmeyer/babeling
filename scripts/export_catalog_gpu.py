"""Freeze existing tokens and reviewed new translations for the offline reader runner."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import tempfile

import catalog_eight as c
import catalog_gpu as gpu
from api.services.segmenter import get_segmenter

DEFAULT = c.ROOT / "work/catalog-gpu"


def build_runtime(root):
    """Copy only inference sources and known model files. No project configuration or secrets."""
    dest = root / "runtime"
    if dest.exists():
        gpu.check(
            gpu.file_sha(dest / "catalog_gpu.py") == gpu.file_sha(Path(gpu.__file__)),
            "Runner changed. Build a new runtime.",
        )
        return
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "runtime"
        src = stage / "src"
        src.mkdir(parents=True)
        shutil.copyfile(gpu.__file__, stage / "catalog_gpu.py")
        for package, files in [
            ("binaryalign", [
                "__init__.py",
                "languages_generated.py",
                "models/*.py",
                "inference/*.py",
                "tokenization/*.py",
            ]),
            (
                "babeling-nlp",
                ["__init__.py", "align.py", "schemas/__init__.py", "schemas/align.py"],
            ),
        ]:
            folder = c.ROOT / "packages" / package / "src" / package.replace("-", "_")
            for pattern in files:
                for path in folder.glob(pattern):
                    target = src / path.relative_to(folder.parent)
                    target.parent.mkdir(exist_ok=True, parents=True)
                    shutil.copyfile(path, target)
        models = c.ROOT / "artifacts/binaryalign"
        for name in ("manifest.json", "reader.pt"):
            (stage / "pilot-06").mkdir(exist_ok=True)
            shutil.copyfile(models / "pilot-06" / name, stage / "pilot-06" / name)
        metadata = c.read(stage / "pilot-06/manifest.json")
        weights = models / "distilled-expanded/student-epoch-3.ckpt"
        shutil.copyfile(weights, stage / "student.ckpt")
        cache = Path.home() / ".cache/huggingface/hub/models--microsoft--mdeberta-v3-base/snapshots"
        snapshot = next(
            d
            for d in sorted(cache.iterdir())
            if (d / "spm.model").is_file() and (d / "config.json").is_file()
        )
        (stage / "backbone").mkdir()
        for name in ("config.json", "tokenizer_config.json", "spm.model"):
            shutil.copyfile(snapshot / name, stage / "backbone" / name)
        (stage / "requirements.txt").write_text(
            "transformers==4.57.3\ntokenizers==0.22.2\nspacy==3.8.0\nnumpy==1.26.4\nprotobuf==3.20.3\nsentencepiece==0.2.1\npydantic==2.12.5\nregex==2025.11.3\n"
        )
        files = {
            str(p.relative_to(stage)): gpu.file_sha(p) for p in stage.rglob("*") if p.is_file()
        }
        gpu.check(
            metadata["id"] == gpu.VERSION
            and files["student.ckpt"] == metadata["student_sha256"]
            and files["pilot-06/reader.pt"] == metadata["reader_sha256"],
            "Unexpected weights",
        )
        gpu.atomic(stage / "runtime.json", gpu.encode(dict(files=files, model=metadata["id"])))
        stage.rename(dest)


def accepted(base):
    entries = {}
    for path in (base / "jobs").glob("*/review.json"):
        job = c.read(path.parent / "job.json")
        decisions = c.read(path)
        for key, decision in decisions.items():
            if decision["issues"]:
                continue
            gpu.check(key not in entries, "Duplicate approval: " + key)
            entries[key] = (decision["checksum"], job["reserved"][key])
    return entries


def pane_tokens(segmenter, text):
    """Words and gaps for one sentence. Verse keeps its line breaks."""
    words, gaps = segmenter.tokenize_with_spaces(text)
    if "\n" not in text or "".join(a + b for a, b in zip(words, gaps)) == text:
        return words, gaps
    words, gaps = [], []
    for n, line in enumerate(text.split("\n")):
        if n and gaps:
            gaps[-1] += "\n"
        w, g = segmenter.tokenize_with_spaces(line)
        words.extend(w)
        gaps.extend(g)
    return words, gaps


def new_pane(edition, slots, lang):
    words, gaps, ends = [], [], []
    segmenter = get_segmenter(lang)
    translations = [
        (p["par_id"], s["sent_id"], s["target"])
        for p in edition["paragraphs"]
        for s in p["sentences"]
    ]
    gpu.check([[a, b] for a, b, _ in translations] == slots, "Wrong edition slots " + lang)
    for i, (pid, _, text) in enumerate(translations):
        text = text.strip()
        w, g = pane_tokens(segmenter, text)
        gpu.check(
            w and "".join(a + b for a, b in zip(w, g, strict=True)) == text,
            "Tokenizer lost text " + lang,
        )
        if i + 1 < len(slots):
            g[-1] += getattr(segmenter, "sentence_gap", " ") if pid == slots[i + 1][0] else "\n\n"
        words.extend(w)
        gaps.extend(g)
        ends.append(len(words))
    return dict(words=words, spaces=gaps, ends=ends)


def frozen(pane, slots):
    words, gaps, ends, starts = [], [], [], []
    for pid, sid in slots:
        ix = pane["sentToWordIds"][str(sid)]
        gpu.check(
            ix
            and ix == list(range(ix[0], ix[-1] + 1))
            and all(pane["sentIds"][i] == sid and pane["parIds"][i] == pid for i in ix),
            "Invalid existing pane",
        )
        starts.append(ix[0])
        words.extend(pane["words"][i] for i in ix)
        gaps.extend(pane["spaces"][i] for i in ix)
        ends.append(len(words))
    return dict(words=words, spaces=gaps, ends=ends, originalStarts=starts)


def make_page(row, mirror, editions):
    obj = json.loads(gzip.decompress(c.checked(mirror, row["ref"])))
    slots = [[p["par_id"], s["sent_id"]] for p in row["paragraphs"] for s in p["sentences"]]
    panes = {}
    for pair, a in obj["alignments"].items():
        for lang, side in zip(pair.split("-"), ("src", "tgt"), strict=True):
            if lang in gpu.OLD:
                gpu.check(
                    panes.setdefault(lang, a[side]) == a[side],
                    "Existing alignments disagree on " + lang,
                )
    result = {lang: frozen(panes[lang], slots) for lang in gpu.OLD}
    result.update({lang: new_pane(editions[lang], slots, lang) for lang in gpu.NEW})
    page = dict(
        book=row["book"],
        page=row["page"],
        original=row["src"],
        mirror=row["ref"]["sha256"],
        slots=slots,
        panes=result,
    )
    gpu.validate_page(page)
    return page


def inventory(base, scope, portuguese=None):
    info, rows = c.load_plan(base / ("pilot" if scope == "smoke" else scope))
    if scope == "smoke":
        quick = c.read(c.ROOT / "outputs/catalog-eight/quick.json")
        row = next(r for r in rows if r["book"] == "alice-in-wonderland")
        pars = quick["original"]
        gpu.check(pars == row["paragraphs"][: len(pars)], "Sample source mismatch")
        editions = {r["language"]: r["edition"] for r in quick["results"] if not r["issues"]}
        gpu.check(set(editions) == set(gpu.NEW), "Unreviewed sample")
        return info, [({**row, "paragraphs": pars}, editions)], 0
    # Portuguese was translated under its own plan, ledger and prompt.
    other = portuguese or c.PORTUGUESE
    other_info, other_rows = c.load_plan(other / "full")
    pt_rows = {(r["book"], r["page"]): r for r in other_rows}
    main = (base, info, accepted(base))
    pt = (other, other_info, accepted(other))
    ready = []
    missing = 0
    for row in rows:
        complete = {}
        match = pt_rows.get((row["book"], row["page"]))
        gpu.check(
            match is None
            or (match["ref"]["sha256"], match["paragraphs"])
            == (row["ref"]["sha256"], row["paragraphs"]),
            f'Portuguese source differs {row["book"]}:{row["page"]}',
        )
        for lang in gpu.NEW:
            folder, plan, receipts = pt if lang == "pt" else main
            key = f'{row["book"]}:{row["page"]}:{lang}'
            if key not in receipts:
                missing += 1
                continue
            path = (
                folder / "editions" / row["book"] / "pages" / f'{row["page"]:05}' / (lang + ".json")
            )
            edition = c.read(path)
            fingerprint = c.digest(
                c.encode(
                    [plan["model"], plan["prompts"], row["ref"]["sha256"], row["paragraphs"], lang]
                )
            )
            gpu.check(
                receipts[key] == (c.digest(c.encode(edition)), fingerprint), "Stale approval " + key
            )
            complete[lang] = path
        if len(complete) == len(gpu.NEW):
            ready.append((row, complete))
    return info, ready, missing


def export(base, root, scope, inspect=False):
    info, ready, missing = inventory(base, scope)
    print(f"{scope}: {len(ready)} complete pages, {missing} unapproved translations", flush=True)
    if inspect:
        return
    gpu.check(ready and not missing, "Incomplete translations. No dataset written.")
    build_runtime(root)
    runtime = gpu.runtime(root / "runtime")
    pins = Path((Path.home() / ".config/babeling/catalog-mirror").read_text().strip()).resolve()
    mirror = next(d for d in pins.parents if (d / ready[0][0]["ref"]["key"]).is_file())
    shards = []
    dest = root / scope
    dest.mkdir(exist_ok=True)
    for i in range(0, len(ready), 32):
        pages = []
        for row, inputs in ready[i : i + 32]:
            editions = {k: c.read(v) if isinstance(v, Path) else v for k, v in inputs.items()}
            pages.append(make_page(row, mirror, editions))
        data = gpu.encode(pages)
        h = gpu.sha(data)
        name = f"{i:06}-{h[:16]}.json.gz"
        if not (dest / name).exists():
            gpu.pack(dest / name, pages)
        gpu.unpack(dest / name, h)
        shards.append(dict(file=name, digest=h, pages=len(pages)))
    manifest = dict(
        format=1,
        scope=scope,
        runtime=runtime,
        plan=info["sha256"],
        portuguese_plan=c.load_plan(c.PORTUGUESE / "full")[0]["sha256"],
        pages=len(ready),
        pairs=gpu.PAIRS,
        shards=shards,
    )
    path = dest / "manifest.json"
    gpu.check(
        not path.exists() or path.read_bytes() == gpu.encode(manifest),
        "Dataset changed. Choose a fresh export.",
    )
    gpu.atomic(path, gpu.encode(manifest))
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("smoke", "pilot", "full"))
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--base", type=Path, default=c.DEFAULT)
    parser.add_argument("--root", type=Path, default=DEFAULT)
    args = parser.parse_args()
    export(args.base, args.root, args.scope, args.inspect)
