"""Offline catalog expansion plan and explicitly bounded Luna Batch execution.

Never aligns or publishes. Read the curated mirror, preserving reader sentence IDs.
"""

import argparse
import csv
import fcntl
import gzip
import hashlib
import json
from pathlib import Path

from build_catalog import (
    ROOT,
    load_prompt,
    luna_translation,
    read,
    save,
    upload_batch,
    submit_batch,
)
from babeling_nlp.schemas.translate import TranslationRequestPayload
from catalog_translation_validation import acceptance_errors, coverage_errors

OLD = ("en", "de", "es", "fr", "it")
NEW = ("ar", "ko", "ja")
PORTUGUESE = ROOT / "work/catalog-portuguese"
PILOT = {
    "alice-in-wonderland": 3,
    "die-verwandlung": 12,
    "candide": 15,
    "don-quijote": 40,
    "i-promessi-sposi": 100,
}
DEFAULT = ROOT / "work/catalog-eight"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(root, ref):
    path = (root / ref["key"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError(path)
    data = path.read_bytes()
    if len(data) != ref["bytes"] or digest(data) != ref["sha256"]:
        raise ValueError(f"Mirror mismatch: {path}")
    return data


def source_slots(page, src, hide):
    panes = []
    for other in OLD:
        if other == src:
            continue
        key = f"{src}-{other}"
        reverse = page["directions"][key]["reverse"]
        alignment = page["alignments"][f"{other}-{src}" if reverse else key]
        panes.append(None if alignment is None else alignment["tgt" if reverse else "src"])
    if any(p != panes[0] for p in panes):
        raise ValueError("Source panes disagree")
    pane = panes[0]
    if not pane:
        if page["documents"][src]["pages"][0]["src_text"].strip():
            raise ValueError("Text has no frozen sentence map")
        return []
    ids = sorted(map(int, pane["parToSentIds"]))
    count, hidden = hide or (len(ids), [])
    if count != len(ids) or not set(hidden).issubset(range(count)):
        raise ValueError("Stale paragraph mask")
    paragraphs = []
    cursor = 0
    for index, pid in enumerate(ids):
        sentences = []
        for sid in pane["parToSentIds"][str(pid)]:
            words = pane["sentToWordIds"][str(sid)]
            if (
                not words
                or words != list(range(cursor, cursor + len(words)))
                or any(pane["parIds"][i] != pid or pane["sentIds"][i] != sid for i in words)
            ):
                raise ValueError("Broken sentence map")
            cursor += len(words)
            text = "".join(pane["words"][i] + pane["spaces"][i] for i in words).strip()
            if not text:
                raise ValueError("Blank source slot")
            sentences.append(dict(sent_id=sid, source=text))
        if index not in hidden:
            paragraphs.append(dict(par_id=pid, sentences=sentences))
    if cursor != len(pane["words"]):
        raise ValueError("Incomplete source")
    return paragraphs


def records(pilot, targets=NEW):
    pins_file = Path(
        (Path.home() / ".config/babeling/catalog-mirror").read_text().strip()
    ).resolve()
    pins = read(pins_file)
    root = next(d for d in pins_file.parents if (d / next(iter(pins.values()))["key"]).is_file())
    masks = read(ROOT / "work/content-live/plans.json")
    with (ROOT / "outputs/core-shelf/roster.csv").open(encoding="utf-8-sig") as f:
        roster = {
            r["ID"]: r["Original"]
            for r in csv.DictReader(f)
            if r["Shelf"] in ("Core", "Short reads")
        }
    if len(roster) != 64 or not PILOT.keys() <= roster.keys():
        raise ValueError("Unexpected roster")
    for book, src in roster.items():
        if pilot and book not in PILOT:
            continue
        manifest = json.loads(checked(root, pins[book]))
        if manifest["book"] != book or src not in OLD:
            raise ValueError(book)
        mask = masks[book]
        for n in sorted(map(int, manifest["pages"])):
            if (pilot and n != PILOT[book]) or n in mask["skip"]:
                continue
            ref = manifest["pages"][str(n)]
            page = json.loads(gzip.decompress(checked(root, ref)))
            doc = page["documents"][src]
            if (
                doc["original_lang"] != src
                or doc["catalog_book_id"] != book
                or doc["pages"][0]["page_number"] != n
            ):
                raise ValueError(f"Wrong page {book}/{n}")
            try:
                pars = source_slots(page, src, mask["hide"].get(str(n)))
            except Exception as exc:
                raise ValueError(f"{book}/{n}: {exc}") from exc
            if pars:
                yield dict(
                    book=book,
                    page=n,
                    src=src,
                    ref=ref,
                    paragraphs=pars,
                    targets=[t for t in targets if t not in page["documents"]],
                )


def prompt_digest(targets=NEW):
    return digest(encode([load_prompt("translate_keyed.txt", a, b) for a in OLD for b in targets]))


def lines(rows):
    for row in rows:
        req = TranslationRequestPayload(paragraphs=row["paragraphs"])
        for lang in row["targets"]:
            key = f'{row["book"]}:{row["page"]}:{lang}'
            prompt = load_prompt("translate_keyed.txt", row["src"], lang)
            body = luna_translation.request_body(req, prompt)
            yield dict(custom_id=key, method="POST", url="/v1/responses", body=body)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def prepare(out, pilot, targets=NEW):
    out.mkdir(parents=True, exist_ok=True)
    temp = out / "plan.tmp"
    count = jobs = slots = 0
    books = set()
    with temp.open("wb") as f:
        for row in records(pilot, targets):
            if not row["targets"]:
                continue
            f.write(encode(row))
            books.add(row["book"])
            count += 1
            jobs += len(row["targets"])
            slots += sum(len(p["sentences"]) for p in row["paragraphs"])
    if pilot and (jobs != 5 * len(targets) or count != 5):
        raise ValueError("Expected five pilot pages with all requested translations")
    info = dict(
        pilot=pilot,
        books=len(books),
        pages=count,
        requests=jobs,
        slots=slots,
        sha256=digest(temp.read_bytes()),
        model=luna_translation.MODEL,
        prompts=prompt_digest(targets),
    )
    if (out / "manifest.json").exists() and read(out / "manifest.json") != info:
        raise ValueError("Plan changed. Use a fresh directory.")
    temp.replace(out / "plan.jsonl")
    save(out / "manifest.json", info)
    print(info)


def load_plan(out):
    info = read(out / "manifest.json")
    data = (out / "plan.jsonl").read_bytes()
    if digest(data) != info["sha256"]:
        raise ValueError("Corrupted plan")
    rows = [json.loads(line) for line in data.splitlines()]
    if any("pt" in row["targets"] for row in rows) and any(
        row["targets"] != ["pt"] for row in rows
    ):
        raise ValueError("Portuguese needs a dedicated plan")
    return info, rows


def plan_prompts(rows):
    return prompt_digest(("pt",)) if rows and rows[0]["targets"] == ["pt"] else prompt_digest()


def submit(base, out, limit):
    info, rows = load_plan(out)
    if info["model"] != luna_translation.MODEL or info["prompts"] != plan_prompts(rows):
        raise ValueError("Replan after prompt/model changes")
    if info["pilot"] != (out.name == "pilot") or info["requests"] != sum(
        len(r["targets"]) for r in rows
    ):
        raise ValueError("Unexpected plan scope or request count")
    if not 1 <= limit <= 1000:
        raise ValueError("Choose a limit from 1 to 1000")
    jobs = base / "jobs"
    jobs.mkdir(exist_ok=True)
    reserved = {}
    for path in jobs.glob("*/job.json"):
        reserved.update(read(path)["reserved"])
    selected = []
    keys = {}
    for row in rows:
        for lang in row["targets"]:
            key = f'{row["book"]}:{row["page"]}:{lang}'
            fingerprint = digest(
                encode(
                    [info["model"], info["prompts"], row["ref"]["sha256"], row["paragraphs"], lang]
                )
            )
            if key in reserved:
                if reserved[key] != fingerprint:
                    raise ValueError(f"Changed input for {key}")
                continue
            selected.append({**row, "targets": [lang]})
            keys[key] = fingerprint
            if len(keys) >= limit:
                break
        if len(keys) >= limit:
            break
    if not keys:
        print("No unreserved work")
        return
    data = b"".join(map(encode, lines(selected)))
    if len(data) > 90_000_000:
        raise ValueError("Reduce the request limit")
    folder = jobs / digest(data)
    # A failed upload has no Batch job and may safely be retried. Once job.json
    # exists, the reservation is authoritative even if create timed out.
    folder.mkdir(exist_ok=True)
    if (folder / "job.json").exists():
        raise ValueError("Job already reserved")
    (folder / "requests.jsonl").write_bytes(data)
    save(folder / "sources.json", selected)
    state = dict(
        reserved=keys, plan=info["sha256"], sources=digest((folder / "sources.json").read_bytes())
    )
    path = folder / "job.json"
    client = luna_translation.client().with_options(max_retries=0)
    state["file"] = upload_batch(client, data)
    save(path, state)
    job = submit_batch(client, state["file"])
    state["id"] = job.id
    save(path, state)
    print(job.id, job.status, len(keys), len(data), flush=True)


def collect(folder, api):
    state = read(folder / "job.json")
    if "id" not in state:
        raise RuntimeError(f"Reconcile input file {state['file']} before retrying submission")
    path = folder / "result.json"
    if path.exists():
        return read(path)
    job = api.batches.retrieve(state["id"])
    if job.id != state["id"] or job.input_file_id != state["file"]:
        raise ValueError("Batch input mismatch")
    report = dict(
        id=job.id,
        status=job.status,
        counts=job.request_counts.model_dump() if job.request_counts else {},
    )
    save(folder / "status.json", report)
    if job.status not in ("completed", "failed", "cancelled", "expired"):
        return report
    if job.errors:
        save(folder / "errors.json", job.errors.model_dump())
    responses = {}
    for kind, fid in (("output", job.output_file_id), ("error", job.error_file_id)):
        if not fid:
            continue
        data = api.files.content(fid).text
        (folder / f"{kind}.jsonl").write_text(data, encoding="utf8")
        for line in data.splitlines():
            item = json.loads(line)
            key = item["custom_id"]
            if key not in state["reserved"] or key in responses:
                raise ValueError(f"Unexpected or duplicate result: {key}")
            responses[key] = item
    usage = dict(input_tokens=0, output_tokens=0)
    drafts = {}
    held = {}
    if digest((folder / "sources.json").read_bytes()) != state["sources"]:
        raise ValueError("Damaged job sources")
    for row in read(folder / "sources.json"):
        (lang,) = row["targets"]
        key = f'{row["book"]}:{row["page"]}:{lang}'
        item = responses.get(key, {})
        response = item.get("response") or {}
        if response.get("status_code") != 200:
            held[key] = item.get("error") or f'No successful output ({response.get("status_code")})'
            continue
        body = response["body"]
        for name in usage:
            usage[name] += body["usage"][name]
        req = TranslationRequestPayload(paragraphs=row["paragraphs"])
        try:
            edition = luna_translation.decode(req, body)
        except luna_translation.InvalidTranslationPayload as exc:
            held[key] = str(exc)
            continue
        findings = coverage_errors(req, edition, row["src"], lang)
        if findings:
            held[key] = findings
            continue
        drafts[key] = edition.model_dump()
    report.update(usage=usage, held=held, structural_pass=len(drafts))
    save(folder / "drafts.json", drafts)
    report["drafts_sha256"] = digest((folder / "drafts.json").read_bytes())
    save(path, report)
    return report


def review(base, folder, limit):
    """Run editorial checks only on explicitly collected drafts, retaining any holds."""
    from types import SimpleNamespace
    from catalog_translation_validation import review_provider
    from babeling_nlp.schemas.translate import TranslationResponsePayload

    info = read(folder / "job.json")
    result = read(folder / "result.json")
    if digest((folder / "drafts.json").read_bytes()) != result["drafts_sha256"]:
        raise ValueError("Drafts changed after collection")
    drafts = read(folder / "drafts.json")
    sources = read(folder / "sources.json")
    path = folder / "review.json"
    decisions = read(path) if path.exists() else {}
    cache = folder / "editorial"
    if digest((folder / "sources.json").read_bytes()) != info["sources"]:
        raise ValueError("Source hash mismatch")

    def cached(**kwargs):
        file = cache / (digest(encode(kwargs)) + ".json")
        if not file.exists():
            if len(list(cache.glob("*.json"))) >= limit:
                raise RuntimeError(
                    "Editorial call limit reached. Review the job before raising it."
                )
            response = luna_translation.client().responses.create(**kwargs)
            save(
                file,
                dict(
                    status=response.status,
                    output_text=response.output_text,
                    usage=response.usage.model_dump(),
                ),
            )
        return SimpleNamespace(**read(file))

    following = {}
    if (base / "full" / "manifest.json").is_file():
        _, plan = load_plan(base / "full")
        for a, b in zip(plan, plan[1:]):
            if a["book"] == b["book"]:
                following[(a["book"], a["page"], a["ref"]["sha256"])] = b["paragraphs"][0][
                    "sentences"
                ][0]["source"]
    token = review_provider.set(cached)
    try:
        for row in sources:
            (lang,) = row["targets"]
            key = f'{row["book"]}:{row["page"]}:{lang}'
            if key not in drafts:
                continue
            target = (
                base / "editions" / row["book"] / "pages" / f'{row["page"]:05}' / (lang + ".json")
            )
            checksum = digest(encode(drafts[key]))
            if key in decisions:
                entry = decisions[key]
                if checksum != entry["checksum"] or (
                    not entry["issues"] and read(target) != drafts[key]
                ):
                    raise ValueError(f"Changed translation: {key}")
                continue
            req = TranslationRequestPayload(paragraphs=row["paragraphs"])
            edition = TranslationResponsePayload.model_validate(drafts[key])
            neighbor = following.get((row["book"], row["page"], row["ref"]["sha256"]), "")
            issues = acceptance_errors(req, edition, row["src"], lang, next_source=neighbor)
            if not issues:
                if target.exists() and read(target) != drafts[key]:
                    raise ValueError(f"Refusing to replace {target}")
                save(target, drafts[key])
            decisions[key] = dict(checksum=checksum, issues=issues)
            save(path, decisions)
    finally:
        review_provider.reset(token)
    calls = [read(p)["usage"] for p in cache.glob("*.json")]
    return dict(
        accepted=sum(not d["issues"] for d in decisions.values()),
        held=list(result["held"]) + [k for k, v in decisions.items() if v["issues"]],
        reviews=len(calls),
        usage={k: sum(c[k] for c in calls) for k in ("input_tokens", "output_tokens")},
    )


def reconcile(base, api, job_id):
    """Recover a lost create response using the exact uploaded file ID."""
    remote = api.batches.retrieve(job_id)
    matches = [
        p for p in (base / "jobs").glob("*/job.json") if read(p)["file"] == remote.input_file_id
    ]
    if len(matches) != 1:
        raise ValueError("No unique reservation for that file")
    state = read(matches[0])
    if state.get("id", job_id) != job_id or remote.id != job_id:
        raise ValueError("Conflicting batch identity")
    save(matches[0], {**state, "id": job_id})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("plan", "submit", "collect", "review", "status", "reconcile")
    )
    parser.add_argument("--scope", choices=("pilot", "full"), default="pilot")
    locations = parser.add_mutually_exclusive_group()
    locations.add_argument("--base", type=Path, default=DEFAULT)
    locations.add_argument("--portuguese", action="store_true", help="Use the separate Brazilian Portuguese plan and ledger")
    parser.add_argument(
        "--limit", type=int, help="maximum new batch requests or total editorial calls per job"
    )
    parser.add_argument("--job", help="batch id for collection or editorial review")
    args = parser.parse_args()
    base = (PORTUGUESE if args.portuguese else args.base).resolve()
    portuguese = base == PORTUGUESE.resolve()
    base.mkdir(exist_ok=True, parents=True)
    out = base / args.scope
    with (base / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "plan":
            return prepare(out, args.scope == "pilot", ("pt",) if portuguese else NEW)
        if args.action == "submit":
            if not args.limit:
                parser.error("Set an explicit request limit")
            return submit(base, out, args.limit)
        if args.action != "status" and not args.job:
            parser.error("Specify a batch ID")
        if args.action == "reconcile":
            return reconcile(base, luna_translation.client(), args.job)
        for path in sorted((base / "jobs").glob("*/job.json")):
            job = read(path)
            folder = path.parent
            if args.action == "status":
                print(job.get("id", "reconcile " + job["file"]), len(job["reserved"]), folder.name)
            elif args.job == job.get("id"):
                if args.action == "collect":
                    print(collect(folder, luna_translation.client()))
                else:
                    print(review(base, folder, args.limit or 0))
                return
        if args.action != "status":
            parser.error("Unknown batch ID")


if __name__ == "__main__":
    main()
