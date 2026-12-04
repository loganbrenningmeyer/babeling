"""Build a resumable five-language reader bundle from text, EPUB, or PDF."""
import argparse
import fcntl
import hashlib
import json
import mimetypes
import os
import sys
import textwrap
import time
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ("services/api", "packages/babeling-nlp", "packages/binaryalign"):
    sys.path.insert(0, str(ROOT / package / "src"))
os.environ.setdefault("BABELING_PROMPTS_DIR", str(ROOT / "services/api/prompts"))

from google import genai
from google.genai import types

from api.config import LANGS
from api.schemas.align import AlignRequest
from api.services.aligner import align_reader
from api.services.gemini import load_prompt
from api.services.segmenter import get_segmenter
from api.services.translation_pipeline import alignment_issue, build_translation_request
from api.utils import strip_control_chars
from babeling_nlp.schemas.translate import TranslationResponsePayload

from babeling_nlp import luna_translation

LEGACY_MODEL = "gemini-3.5-flash-lite"
PAGE_CHARS = 1800
PENDING_REPAIR = ".catalog-repair-pending.json"


def catalog_pages(text, segmenter):
    for page in segmenter.split_pages(text, max_chars=PAGE_CHARS):
        if len(page) <= 2 * PAGE_CHARS:
            yield page
            continue
        # Plain-text exports sometimes contain a whole chapter without blank lines.
        # Bound the request size before passing it to spaCy or Gemini.
        for paragraph in segmenter.split_pars(page):
            parts = []
            length = 0
            for sentence in segmenter.split_sents_punct(paragraph):
                for piece in textwrap.wrap(sentence, width=PAGE_CHARS):
                    if parts and length + len(piece) + 1 > PAGE_CHARS:
                        yield " ".join(parts)
                        parts = []
                        length = 0
                    parts.append(piece)
                    length += len(piece) + 1
            if parts:
                yield " ".join(parts)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_input(path, source):
    suffix = path.suffix.lower()
    segmenter = get_segmenter(source)
    if suffix not in (".pdf", ".epub"):
        text = strip_control_chars(path.read_text(encoding="utf-8-sig"))
        return list(catalog_pages(text, segmenter)), None, {}

    contents = path.read_bytes()
    if suffix == ".epub":
        from api.parsing.epub import EpubParser
        doc = EpubParser().build_document(epub_bytes=contents)
        imported = doc.build_pages(max_chars=PAGE_CHARS)
    else:
        from api.parsing.pdf import PdfParser
        doc = PdfParser().build_document(pdf_bytes=contents)
        imported = doc.pages

    pages = []
    layout = {"title": doc.title, "author": doc.author, "language": doc.language,
              "sha256": hashlib.sha256(contents).hexdigest(), "pages": [], "images": {}}
    for number, page in enumerate(imported, 1):
        text = (strip_control_chars(page.get_page_text()) or "").strip()
        first = len(pages) + 1
        if len(text) > PAGE_CHARS * 2:
            pages.extend(catalog_pages(text, segmenter))
        elif text:
            pages.append(text)
        layout["pages"].append({
            "source_page": getattr(page, "page_number", number), "section": page.section_title,
            "section_key": page.section_key, "catalog_pages": list(range(first, len(pages) + 1)),
            "blocks": [asdict(block) for block in page.blocks],
        })

    assets = {}
    def asset(data, media_type):
        if not data:
            return None
        extension = mimetypes.guess_extension(media_type or "application/octet-stream") or ".bin"
        name = "images/" + hashlib.sha256(data).hexdigest() + extension
        assets[name] = data
        return name

    for key, image in doc.images.items():
        layout["images"][key] = asset(image.data, image.media_type)
    layout["cover"] = asset(doc.cover_bytes, doc.cover_media_type)
    return pages, layout, assets


def edition_path(out, page, lang):
    return out / "pages" / f"{page + 1:05}" / f"{lang}.json"


def translate_legacy(out, source, requests, prompts, retry=0):
    # Keep the positional mapping for inline results alongside each remote job ID.
    pending = out / "pending.json"
    repairs_path = out / "translation-repairs.json"
    repairs = read(repairs_path) if repairs_path.exists() else {}
    jobs = read(pending) if pending.exists() else []
    submitted = {tuple(key) for job in jobs for key in job["keys"]}
    missing = [(i, lang) for i in range(len(requests)) for lang in prompts
               if (i, lang) not in submitted and not edition_path(out, i, lang).exists()]
    if not jobs and not missing:
        return
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    for start in range(0, len(missing), 100):
        keys = missing[start:start + 100]
        inputs = [types.InlinedRequest(
            contents=[types.Content(role="user", parts=[types.Part(text=requests[i].model_dump_json())])],
            config=types.GenerateContentConfig(
                system_instruction=prompts[lang] + repairs.get(f"{i}:{lang}", ""),
                response_mime_type="application/json",
                response_schema=TranslationResponsePayload,
                thinking_config=types.ThinkingConfig(thinking_level="minimal"),
            ),
        ) for i, lang in keys]
        job = client.batches.create(model=LEGACY_MODEL, src=inputs)
        jobs.append({"name": job.name, "keys": keys})
        save(pending, jobs)
        print(f"Submitted {job.name} ({len(keys)} translations)", flush=True)

    validation_failed = False
    while jobs:
        for record in list(jobs):
            job = client.batches.get(name=record["name"])
            state = job.state.value
            if state in ("JOB_STATE_FAILED", "JOB_STATE_EXPIRED", "JOB_STATE_CANCELLED"):
                jobs.remove(record)
                save(pending, jobs)
                raise SystemExit(f"{job.name}: {state}. Rerun to submit missing pages.")
            if state not in ("JOB_STATE_SUCCEEDED", "JOB_STATE_PARTIALLY_SUCCEEDED"):
                continue
            results = job.dest.inlined_responses if job.dest else None
            keys = record["keys"]
            failed = []
            if results and len(results) == len(keys):
                for (i, lang), item in zip(keys, results):
                    try:
                        if item.error or not item.response:
                            raise ValueError(str(item.error))
                        result = TranslationResponsePayload.model_validate_json(item.response.text or "")
                        issue = alignment_issue(requests[i], result)
                        if issue:
                            raise ValueError(issue)
                    except ValueError as error:
                        failed.append(f"page {i+1} {source}→{lang}: {error}")
                        repairs[f"{i}:{lang}"] = (
                            "\nA previous result failed validation. Return every input paragraph and sentence "
                            "in the original order with the exact IDs, including headings and fragments."
                        )
                        continue
                    save(edition_path(out, i, lang), result.model_dump())
            else:
                failed.append("unexpected result count")
            jobs.remove(record)
            save(pending, jobs)
            if failed:
                save(repairs_path, repairs)
                validation_failed = True
                print(f"{job.name}: {len(failed)} rejected result(s); first: {failed[0]}", flush=True)
        if jobs:
            time.sleep(30)
    if validation_failed:
        if retry >= 2:
            raise SystemExit("Some translations still failed validation. Correct or retry the missing pages.")
        translate_legacy(out, source, requests, prompts, retry + 1)


def translation_batch(requests, prompts, keys, retry):
    lines = []
    for i, lang in keys:
        prompt = prompts[lang]
        if retry:
            prompt += "\nReturn the complete translation with every required key and a nonblank target."
        lines.append(json.dumps({
            "custom_id": f"{i}:{lang}", "method": "POST", "url": "/v1/responses",
            "body": luna_translation.request_body(requests[i], prompt),
        }, ensure_ascii=False))
    return ("\n".join(lines) + "\n").encode()


def upload_batch(api, data):
    return api.files.create(file=("translations.jsonl", data, "application/jsonl"), purpose="batch").id


def submit_batch(api, file_id):
    return api.batches.create(input_file_id=file_id, endpoint="/v1/responses", completion_window="24h")


def collect_batch(api, job, keys, requests, out):
    expected = {f"{i}:{lang}": (i, lang) for i, lang in keys}
    if job.output_file_id:
        output = api.files.content(job.output_file_id)
        for line in output.text.splitlines():
            item = json.loads(line)
            i, lang = expected.pop(item["custom_id"])
            response = item.get("response") or {}
            if response.get("status_code") != 200:
                continue
            try:
                result = luna_translation.decode(requests[i], response["body"])
            except luna_translation.InvalidTranslationPayload as exc:
                print(f"Rejected page {i+1} ({lang}): {exc}", flush=True)
                continue
            save(edition_path(out, i, lang), result.model_dump())


def translate(out, source, requests, prompts, retry=0):
    """Resume OpenAI Batch jobs by custom ID; files may arrive in any order."""
    pending = out / "pending.json"
    jobs = read(pending) if pending.exists() else []
    submitted = {tuple(key) for job in jobs for key in job["keys"]}
    missing = [(i, lang) for i in range(len(requests)) for lang in prompts
               if (i, lang) not in submitted and not edition_path(out, i, lang).exists()]
    if not jobs and not missing:
        return
    api = luna_translation.client()
    for start in range(0, len(missing), 100):
        keys = missing[start:start + 100]
        data = translation_batch(requests, prompts, keys, retry)
        job = submit_batch(api, upload_batch(api, data))
        jobs.append({"name": job.id, "keys": keys})
        save(pending, jobs)
        print(f"Submitted {job.id} ({len(keys)} translations)", flush=True)
    while jobs:
        for record in list(jobs):
            job = api.batches.retrieve(record["name"])
            if job.status not in ("completed", "expired", "cancelled", "failed"):
                continue
            collect_batch(api, job, record["keys"], requests, out)
            jobs.remove(record)
            save(pending, jobs)
            if job.status != "completed":
                raise SystemExit(f"{job.id}: {job.status}. Resume to translate missing pages.")
        if jobs:
            time.sleep(30)
    if any(not edition_path(out, i, lang).exists() for i in range(len(requests)) for lang in prompts):
        if retry >= 2:
            raise SystemExit("Some translations failed. Inspect the batch results and resume missing pages.")
        translate(out, source, requests, prompts, retry + 1)


def align_pair(out, i, src, tgt, score=align_reader):
    path = edition_path(out, i, f"{src}-{tgt}")
    if path.exists():
        return
    editions = {lang: read(edition_path(out, i, lang))["paragraphs"] for lang in (src, tgt)}
    paragraphs = [
        {"par_id": left["par_id"], "sentences": [
            {"sent_id": a["sent_id"], "source": a["target"], "target": b["target"]}
            for a, b in zip(left["sentences"], right["sentences"], strict=True)
        ]} for left, right in zip(editions[src], editions[tgt], strict=True)
    ]
    result = score(AlignRequest(paragraphs=paragraphs, src_lang=src, tgt_lang=tgt))
    save(path, result.model_dump(by_alias=True))


def align_pages(out, requests, pairs):
    for i in range(len(requests)):
        for src, tgt in pairs:
            align_pair(out, i, src, tgt)
        print(f"Aligned page {i+1}/{len(requests)}", flush=True)


def prepare_book(out, text, source, targets=None):
    if (out / PENDING_REPAIR).exists():
        raise ValueError(f"{out}: finish the interrupted repair with repair_catalog.py --apply")
    pages, layout, assets = load_input(text, source)
    state = out / "manifest.json"
    model = read(state)["model"] if state.exists() else luna_translation.MODEL
    if model not in (LEGACY_MODEL, luna_translation.MODEL):
        raise SystemExit(f"Unknown catalog translation model: {model}")
    prompt_file = "translate_segmented.txt" if model == LEGACY_MODEL else "translate_keyed.txt"
    prompts = {lang: load_prompt(prompt_file, source, lang) for lang in (targets or LANGS) if lang != source}
    requests = [build_translation_request(page, source) for page in pages]
    if not requests or any(not req.paragraphs for req in requests):
        raise SystemExit("No extractable text. Image-only scans require OCR before translation.")
    pairs = [(source, t) for t in targets] if targets else list(combinations([source, *prompts], 2))
    signature = hashlib.sha256(json.dumps([source, model, prompts, [r.model_dump() for r in requests]],
                                          ensure_ascii=False).encode()).hexdigest()
    manifest = {"format_version": 1, "signature": signature, "source": source, "model": model,
                "pages": len(pages), "languages": [source, *targets] if targets else list(LANGS), "pairs": [list(p) for p in pairs]}
    if layout is not None:
        manifest["source_layout"] = "layout.json"
        manifest["source_file_sha256"] = layout["sha256"]
    if state.exists():
        if read(state) != manifest:
            raise SystemExit("Input or build settings differ. Choose another output directory.")
    elif any(p.name != ".lock" for p in out.iterdir()):
        raise SystemExit("Choose an empty output directory for a new book.")
    else:
        save(state, manifest)
    if layout is not None:
        for name, data in assets.items():
            path = out / name
            path.parent.mkdir(exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(data)
            temporary.replace(path)
        save(out / "layout.json", layout)
    for i, request in enumerate(requests):
        original = {"paragraphs": [
            {"par_id": par.par_id, "sentences": [{"sent_id": s.sent_id, "target": s.source}
                                                 for s in par.sentences]} for par in request.paragraphs]}
        save(edition_path(out, i, source), original)
    return requests, prompts, manifest


def build(args):
    out, source = args.output, args.source
    requests, prompts, manifest = prepare_book(out, args.text, source)
    model = manifest["model"]
    if args.prepare_only:
        print(f"Prepared {len(requests)} text pages in {out}.")
        return
    translator = translate_legacy if model == LEGACY_MODEL else translate
    translator(out, source, requests, prompts)
    align_pages(out, requests, manifest["pairs"])
    save(out / "complete.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", type=Path)
    parser.add_argument("--source", required=True, choices=LANGS)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-only", action="store_true", help="Extract the book without calling providers.")
    mode.add_argument("--files-only", action="store_true", help="Build the bundle without importing into PostgreSQL.")
    mode.add_argument("--import-only", action="store_true", help="Import the completed bundle, waiting for an active build.")
    parser.add_argument("--user-id", type=int, help="Also add the five editions to this app user's library.")
    args = parser.parse_args()
    write_db = not (args.prepare_only or args.files_only)
    if write_db and not os.environ.get("DATABASE_URL"):
        parser.error("Set DATABASE_URL for catalog import, or use --files-only.")
    if args.user_id is not None and not write_db:
        parser.error("--user-id requires database import.")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if args.import_only else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "Another build is using this output directory.\n")
        if not args.import_only:
            build(args)
        if write_db:
            if not (args.output / "complete.json").exists():
                parser.exit(1, "No completed bundle yet. Resume the build first.\n")
            from catalog_database import import_catalog

            documents = import_catalog(args.output, args.text, args.user_id)
            print("Imported reader document IDs:", json.dumps(documents), flush=True)


if __name__ == "__main__":
    main()
