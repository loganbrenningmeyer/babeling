"""Build a resumable five-language reader bundle from text, EPUB, or PDF."""
import argparse
import fcntl
from openai import BadRequestError
import hashlib
import json
import mimetypes
import os
import re
import sys
import time
from contextlib import nullcontext
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ("services/api", "packages/babeling-nlp", "packages/binaryalign"):
    sys.path.insert(0, str(ROOT / package / "src"))
os.environ.setdefault("BABELING_PROMPTS_DIR", str(ROOT / "services/api/prompts"))

from google import genai
from google.genai import types

from api.languages_generated import CATALOG_BUILD_LANGS as LANGS
from api.schemas.align import AlignRequest
from api.services.aligner import align_reader
from api.services.gemini import load_prompt
from api.services.segmenter import get_segmenter
from api.services.translation_pipeline import alignment_issue, build_translation_request
from api.utils import strip_control_chars
from babeling_nlp.schemas.translate import TranslationResponsePayload

from catalog_translation_validation import acceptance_errors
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
            start = 0
            while len(paragraph) - start > 2 * PAGE_CHARS:
                # Bound model input even for a chapter with no blank lines.
                window = paragraph[start:start + 2 * PAGE_CHARS]
                sentences = segmenter.split_sents(window)
                cut = 0
                cursor = 0
                for sentence in sentences[:-1]:
                    cursor = window.index(sentence, cursor) + len(sentence)
                    if cursor > PAGE_CHARS:
                        cut = cut or cursor
                        break
                    cut = cursor
                if not cut:
                    # An exceptionally long sentence still needs a page cap.
                    gaps = list(re.finditer(r"\s+", window[:PAGE_CHARS + 1]))
                    cut = gaps[-1].end() if gaps else PAGE_CHARS
                yield paragraph[start:start + cut].strip()
                start += cut
                while start < len(paragraph) and paragraph[start].isspace():
                    start += 1
            if start < len(paragraph):
                yield paragraph[start:]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def epub_section_tree(doc):
    return {section.key: {"depth": section.depth, "parent_key": section.parent_key}
            for section in doc.sections}


def load_input(path, source, *, hybrid=True):
    suffix = path.suffix.lower()
    segmenter = get_segmenter(source)
    if suffix not in (".pdf", ".epub"):
        text = strip_control_chars(path.read_text(encoding="utf-8-sig"))
        return list(catalog_pages(text, segmenter)), None, {}

    contents = path.read_bytes()
    if suffix == ".epub":
        from api.parsing.epub import EpubParser
        from catalog_pagination import References, paginate
        from catalog_boundaries import refine
        tracker = References(contents, path.with_suffix(".pagination.json")) if hybrid else None
        doc = EpubParser(pagination=tracker).build_document(epub_bytes=contents)
        refs = tracker.resolve(doc) if tracker else {}

        def sentences(text):
            request = refine(build_translation_request(text, source), text, source)
            return [s.source for p in request.paragraphs for s in p.sentences]

        imported = paginate(doc, refs, sentences, PAGE_CHARS)
    else:
        from api.parsing.pdf import PdfParser
        doc = PdfParser().build_document(pdf_bytes=contents)
        imported = doc.pages

    pages = []
    layout = {"title": doc.title, "author": doc.author, "language": doc.language,
              "sha256": hashlib.sha256(contents).hexdigest(), "pages": [], "images": {}}
    if suffix == ".epub":
        layout["sections"] = epub_section_tree(doc)
        if tracker:
            layout["pagination"] = {"version": 1, "sections": refs, "removed": tracker.removed}
    offsets = {}
    for number, page in enumerate(imported, 1):
        text = (strip_control_chars(page.get_page_text()) or "").strip()
        first = len(pages) + 1
        mapped = suffix == ".epub" and refs.get(page.section_key)
        if len(text) > PAGE_CHARS * 2 and not mapped:
            pages.extend(catalog_pages(text, segmenter))
        elif text:
            pages.append(text)
        layout["pages"].append({
            "source_page": getattr(page, "page_number", number), "section": page.section_title,
            "section_key": page.section_key, "catalog_pages": list(range(first, len(pages) + 1)),
            "blocks": [asdict(block) for block in page.blocks],
        })

        if suffix == ".epub" and refs:
            start = offsets.get(page.section_key, 0)
            offsets[page.section_key] = start + len("".join(text.split()))
            layout["pages"][-1]["section_offset"] = start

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


def following_sentence(requests, index):
    if index+1 >= len(requests):
        return ""
    return next((s.source for p in requests[index+1].paragraphs for s in p.sentences), "")


def review_reason(exc):
    """Only a policy block is page-local. Propagate invalid request/schema errors."""
    if isinstance(exc, BadRequestError):
        if exc.code == "invalid_prompt" and "flagged as potentially violating our usage policy" in str(exc).lower():
            return "OpenAI flagged the prompt (invalid_prompt). Manual review required."
        if exc.code != "invalid_response" or "request blocked" not in str(exc).lower():
            raise exc
        return "OpenAI blocked the response (invalid_response). Manual review required."
    return str(exc)


def collect_batch(api, job, keys, requests, out, on_page=None, keep_holds=False):
    held = {}
    expected = {f"{i}:{lang}": (i, lang) for i, lang in keys}
    if job.output_file_id:
        output = api.files.content(job.output_file_id)
        for line in output.text.splitlines():
            item = json.loads(line)
            i, lang = expected.pop(item["custom_id"])
            review = out / ".translation-review" / f"{i+1:05}-{lang}.json"
            if keep_holds and review.exists():
                held[i, lang] = read(review)["reason"]
                continue
            if edition_path(out, i, lang).exists():
                continue  # Replaying a collected job must preserve accepted editions.
            response = item.get("response") or {}
            if response.get("status_code") != 200:
                continue
            try:
                result = luna_translation.decode(requests[i], response["body"])
                findings = {}
            except luna_translation.BlankTranslationSlots as exc:
                # Keep usable batch keys and give only the blank slots to the repairer.
                paragraphs, findings = [], {}
                for par in requests[i].paragraphs:
                    sentences = []
                    reasons = []
                    for sentence in par.sentences:
                        key = f"p{par.par_id+1}s{sentence.sent_id+1}"
                        if key in exc.missing:
                            reasons.append(f"{key}: Blank translation: restore this source slot.")
                        sentences.append({"sent_id": sentence.sent_id,
                                          "target": "" if key in exc.missing else exc.draft[key]})
                    paragraphs.append({"par_id": par.par_id, "sentences": sentences})
                    if reasons:
                        findings[par.par_id] = "\n".join(reasons)
                result = TranslationResponsePayload(paragraphs=paragraphs)
            except luna_translation.InvalidTranslationPayload as exc:
                print(f"Rejected page {i+1} ({lang}): {exc}", flush=True)
                continue
            source = read(out / "manifest.json")["source"]
            try:
                if on_page:
                    on_page("Validating", i, lang)
                next_source = following_sentence(requests, i)
                findings = findings or acceptance_errors(requests[i], result, source, lang, next_source)
                if findings:
                    from repair_catalog import retranslate
                    if on_page:
                        on_page("Repairing", i, lang)
                    def record_attempt(number, editable, reason):
                        save(out / ".translation-review" / "attempts" / f"{i+1:05}-{lang}-{number}.json",
                             {"editable": sorted(editable), "reason": reason})
                    result = retranslate(requests[i], result, findings, source, lang,
                                         next_source=next_source, record_attempt=record_attempt)
                    findings = acceptance_errors(requests[i], result, source, lang, next_source)
                    if findings:
                        raise ValueError(f"Full page still has findings after repair: {findings}")
            except (ValueError, BadRequestError) as exc:
                reason = review_reason(exc)
                held[i, lang] = reason
                save(review, {"draft": result.model_dump(), "findings": findings, "reason": reason})
                print(f"{out.name}: held page {i+1} ({lang}): {reason}", flush=True)
                continue
            save(edition_path(out, i, lang), result.model_dump())
            if on_page:
                on_page("Accepted", i, lang)
            (out / ".translation-review" / f"{i+1:05}-{lang}.json").unlink(missing_ok=True)
    return held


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
    held = {}
    while jobs:
        for record in list(jobs):
            job = api.batches.retrieve(record["name"])
            if job.status not in ("completed", "expired", "cancelled", "failed"):
                continue
            held.update(collect_batch(api, job, record["keys"], requests, out))
            jobs.remove(record)
            save(pending, jobs)
            if job.status != "completed":
                raise SystemExit(f"{job.id}: {job.status}. Resume to translate missing pages.")
        if jobs:
            time.sleep(30)
    if held:
        raise SystemExit(f"Pages need translation review: {held}")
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
    from repair_catalog import alignment_findings
    request = AlignRequest(paragraphs=paragraphs, src_lang=src, tgt_lang=tgt)
    result = score(request)
    findings = alignment_findings(result, request)
    if any(f.reason == "invalid_alignment" for f in findings):
        raise ValueError(f"Alignment does not match the accepted text for page {i+1} ({src}-{tgt})")
    if findings:
        # Queue before the alignment write. A resumed build must see the same review work.
        save(out / ".pending-span-audit" / f"{i+1:05}-{src}-{tgt}.json", {"index": i})
    save(path, result.model_dump(by_alias=True))


def finish_span_audit(out, manifest, score):
    """Review newly scored sparse pages once all editions and pairs are stable."""
    queued = {}
    for path in sorted((out / ".pending-span-audit").glob("*.json")):
        queued.setdefault(read(path)["index"], []).append(path)
    for index, markers in queued.items():
        finish_span_audit_page(out, manifest, score, index, markers)


def finish_span_audit_page(out, manifest, score, index, markers, *, commit_lock=None):
    """Review a single queued page; concurrent pages share the book's repair journal."""
    from repair_catalog import audit_page, finish_repair, stage_page
    identity = {"stage": "catalog-build", "signature": manifest["signature"]}
    page = audit_page(out, manifest, index, True, identity, verify_overlaps=True)
    if page.pending or len(page.editions) != len(manifest["languages"]):
        raise ValueError(f"{out.name} page {index+1}: incomplete during final alignment review")
    if any(issue.reason != "unlinked_span" for found in page.pairs.values() for issue in found):
        raise ValueError(f"{out.name} page {index+1}: missing or invalid alignment during final review")
    if page.translations:
        # Every pair involving the repaired edition is regenerated by stage_page.
        page.pairs = {}
        files, receipts = stage_page(page, manifest, score, identity)
        if files:
            with commit_lock or nullcontext():
                save(out / PENDING_REPAIR, {"index": index, "files": files, "receipts": receipts,
                                            "build_signature": manifest["signature"]})
                finish_repair(out, manifest)
            # The new wording and new links may have a different sparse span.
            verified = audit_page(out, manifest, index, True, identity, verify_overlaps=True)
            if verified.translations or verified.pending or any(
                issue.reason != "unlinked_span" for found in verified.pairs.values() for issue in found
            ):
                raise ValueError(f"{out.name} page {index+1}: unresolved after sparse-span repair")
    for path in markers:
        path.unlink()


def align_pages(out, requests, pairs):
    for i in range(len(requests)):
        for src, tgt in pairs:
            align_pair(out, i, src, tgt)
        print(f"Aligned page {i+1}/{len(requests)}", flush=True)


def resume_build_repair(out):
    journal = out / PENDING_REPAIR
    if journal.exists():
        from repair_catalog import finish_repair
        manifest = read(out / "manifest.json")
        if read(journal).get("build_signature") == manifest["signature"]:
            finish_repair(out, manifest)

def prepare_book(out, text, source, targets=None, *, all_pairs=False):
    resume_build_repair(out)
    if (out / PENDING_REPAIR).exists():
        raise ValueError(f"{out}: finish the interrupted repair with repair_catalog.py --apply")
    state = out / "manifest.json"
    hybrid = not state.exists() or "pagination_version" in read(state)
    pages, layout, assets = load_input(text, source, hybrid=hybrid)
    model = read(state)["model"] if state.exists() else luna_translation.MODEL
    if model not in (LEGACY_MODEL, luna_translation.MODEL):
        raise SystemExit(f"Unknown catalog translation model: {model}")
    prompt_file = "translate_segmented.txt" if model == LEGACY_MODEL else "translate_keyed.txt"
    prompts = {lang: load_prompt(prompt_file, source, lang) for lang in (targets or LANGS) if lang != source}
    requests = [build_translation_request(page, source) for page in pages]
    if all_pairs:
        from catalog_boundaries import refine
        requests = [refine(req, page, source) for req, page in zip(requests, pages, strict=True)]
    if not requests or any(not req.paragraphs for req in requests):
        raise SystemExit("No extractable text. Image-only scans require OCR before translation.")
    pairs = [(source, t) for t in targets] if targets and not all_pairs else list(combinations([source, *prompts], 2))
    signature = hashlib.sha256(json.dumps([source, model, prompts, [r.model_dump() for r in requests]],
                                          ensure_ascii=False).encode()).hexdigest()
    manifest = {"format_version": 1, "signature": signature, "source": source, "model": model,
                "pages": len(pages), "languages": [source, *targets] if targets else list(LANGS), "pairs": [list(p) for p in pairs]}
    if layout is not None:
        if "pagination" in layout:
            from catalog_pagination import link_references
            link_references(layout, requests)
            manifest["pagination_version"] = layout["pagination"]["version"]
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
    finish_span_audit(out, manifest, align_reader)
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
    parser.add_argument("--catalog-id", help="Publish the completed bundle under this launch catalog ID.")
    args = parser.parse_args()
    entry = None
    if args.catalog_id:
        if not args.import_only:
            parser.error("--catalog-id requires --import-only")
        entry = next((item for item in read(Path(__file__).with_name("launch_catalog.json"))
                      if item["id"] == args.catalog_id), None)
        if not entry or not all(entry.get(key) for key in ("title", "author", "genres")):
            parser.error("Add title, author and genres to the launch catalog entry first.")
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

            documents = import_catalog(args.output, args.text, args.user_id, entry)
            print("Imported reader document IDs:", json.dumps(documents), flush=True)


if __name__ == "__main__":
    main()
