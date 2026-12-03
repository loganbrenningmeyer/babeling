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

MODEL = "gemini-3.5-flash-lite"
PAGE_CHARS = 1800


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


def translate(out, source, requests, prompts):
    # Keep the positional mapping for inline results alongside each remote job ID.
    pending = out / "pending.json"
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
                system_instruction=prompts[lang], response_mime_type="application/json",
                response_schema=TranslationResponsePayload,
                thinking_config=types.ThinkingConfig(thinking_level="minimal"),
            ),
        ) for i, lang in keys]
        job = client.batches.create(model=MODEL, src=inputs)
        jobs.append({"name": job.name, "keys": keys})
        save(pending, jobs)
        print(f"Submitted {job.name} ({len(keys)} translations)", flush=True)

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
                        continue
                    save(edition_path(out, i, lang), result.model_dump())
            else:
                failed.append("unexpected result count")
            jobs.remove(record)
            save(pending, jobs)
            if failed:
                raise SystemExit(f"{job.name}: {failed[0]}. Rerun to retry missing translations.")
        if jobs:
            time.sleep(30)


def align_pages(out, requests, pairs):
    for i in range(len(requests)):
        editions = {lang: read(edition_path(out, i, lang))["paragraphs"] for lang in LANGS}
        for src, tgt in pairs:
            path = edition_path(out, i, f"{src}-{tgt}")
            if path.exists():
                continue
            paragraphs = [
                {"par_id": left["par_id"], "sentences": [
                    {"sent_id": a["sent_id"], "source": a["target"], "target": b["target"]}
                    for a, b in zip(left["sentences"], right["sentences"], strict=True)
                ]} for left, right in zip(editions[src], editions[tgt], strict=True)
            ]
            result = align_reader(AlignRequest(paragraphs=paragraphs, src_lang=src, tgt_lang=tgt))
            save(path, result.model_dump(by_alias=True))
        print(f"Aligned page {i+1}/{len(requests)}", flush=True)


def build(args):
    out = args.output
    source = args.source
    pages, layout, assets = load_input(args.text, source)
    prompts = {lang: load_prompt("translate_segmented.txt", source, lang) for lang in LANGS if lang != source}
    requests = [build_translation_request(page, source) for page in pages]
    if not requests or any(not req.paragraphs for req in requests):
        raise SystemExit("No extractable text. Image-only scans require OCR before translation.")
    pairs = list(combinations([source, *prompts], 2))
    signature = hashlib.sha256(json.dumps([source, MODEL, prompts, [r.model_dump() for r in requests]],
                                          ensure_ascii=False).encode()).hexdigest()
    manifest = {"format_version": 1, "signature": signature, "source": source, "model": MODEL,
                "pages": len(pages), "languages": list(LANGS), "pairs": [list(p) for p in pairs]}
    state = out / "manifest.json"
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
    if args.prepare_only:
        print(f"Prepared {len(pages)} text pages in {out}.")
        return
    translate(out, source, requests, prompts)
    align_pages(out, requests, pairs)
    save(out / "complete.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", type=Path)
    parser.add_argument("--source", required=True, choices=LANGS)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prepare-only", action="store_true", help="Extract the book without calling providers.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "Another build is using this output directory.\n")
        build(args)


if __name__ == "__main__":
    main()
