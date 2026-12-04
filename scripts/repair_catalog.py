"""Audit or repair existing catalog page files without rerunning a book build."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
import fcntl
import hashlib
import json
from pathlib import Path

from build_catalog import PENDING_REPAIR, ROOT, edition_path, load_prompt, luna_translation, read, save
from api.schemas.align import AlignRequest, AlignResponse
from api.services.translation_pipeline import _adjacent_duplicate_issue, alignment_issue
from babeling_nlp.schemas.translate import TranslationRequestPayload, TranslationResponsePayload
from catalog_repair_alignment import local_score_worker

LEGACY_LIMIT = 256

MODEL_NAME = "microsoft/mdeberta-v3-base"
CHECKPOINT = ROOT / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"


@dataclass
class Finding:
    reason: str
    sentence: int | None = None
    tokens: int | None = None


@dataclass
class Page:
    request: TranslationRequestPayload
    editions: dict = field(default_factory=dict)
    alignments: dict = field(default_factory=dict)
    translations: dict = field(default_factory=dict)
    pairs: dict = field(default_factory=dict)
    previously_scored: list = field(default_factory=list)
    review: dict = field(default_factory=dict)
    pending: int = 0


def source_request(edition):
    return TranslationRequestPayload.model_validate({"paragraphs": [
        {"par_id": p.par_id, "sentences": [
            {"sent_id": s.sent_id, "source": s.target} for s in p.sentences
        ]} for p in edition.paragraphs
    ]})


def duplicate_paragraphs(request, edition):
    return {
        source.par_id: issue
        for source, target in zip(request.paragraphs, edition.paragraphs, strict=True)
        if (issue := _adjacent_duplicate_issue(
            TranslationRequestPayload(paragraphs=[source]),
            TranslationResponsePayload(paragraphs=[target]),
        ))
    }


def pair_request(editions, pair):
    a, b = pair
    return AlignRequest(src_lang=a, tgt_lang=b, paragraphs=[
        {"par_id": left.par_id, "sentences": [
            {"sent_id": s.sent_id, "source": s.target, "target": t.target}
            for s, t in zip(left.sentences, right.sentences, strict=True)
        ]} for left, right in zip(editions[a].paragraphs, editions[b].paragraphs, strict=True)
    ])


def compact(text):
    return "".join(text.split())


def pane_shape(side, expected):
    if len(side.words) != len(side.spaces) or len(side.words) != len(side.sent_ids) or len(side.words) != len(side.par_ids):
        return False
    words = []
    paragraphs = {}
    for sid, (par_id, sentence) in enumerate(expected):
        ids = side.sent_to_word_ids.get(sid, [])
        if ids != list(range(len(words), len(words) + len(ids))) or (ids and ids[-1] >= len(side.words)):
            return False
        if any(side.sent_ids[i] != sid or side.par_ids[i] != par_id for i in ids):
            return False
        if ids and side.sent_to_par_ids.get(sid) != par_id:
            return False
        span = [side.words[i] for i in ids]
        if compact("".join(span)) != compact(sentence):
            return False
        words.extend(span)
        paragraphs.setdefault(par_id, []).append(sid)
    if words != side.words or any(sid < 0 or sid >= len(expected) for sid in side.sent_to_word_ids):
        return False
    return side.par_to_sent_ids == paragraphs and all(
        side.par_to_word_ids.get(par_id, []) == [i for i, pid in enumerate(side.par_ids) if pid == par_id]
        for par_id in paragraphs
    )


def structurally_valid(alignment, req):
    src, tgt = alignment.src, alignment.tgt
    if not pane_shape(src, [(p.par_id, s.source) for p in req.paragraphs for s in p.sentences]):
        return False
    if not pane_shape(tgt, [(p.par_id, s.target) for p in req.paragraphs for s in p.sentences]):
        return False
    for left, right, links, inverse in (
        (src, tgt, alignment.align.src_to_tgt, alignment.align.tgt_to_src),
        (tgt, src, alignment.align.tgt_to_src, alignment.align.src_to_tgt),
    ):
        for i, matches in links.items():
            if i < 0 or i >= len(left.words) or len(set(matches)) != len(matches):
                return False
            for j in matches:
                if j < 0 or j >= len(right.words) or left.sent_ids[i] != right.sent_ids[j] or i not in inverse.get(j, []):
                    return False
    return True


def alignment_findings(alignment, request, tokenizer):
    if not structurally_valid(alignment, request):
        return [Finding("invalid_alignment")]
    n = sum(len(p.sentences) for p in request.paragraphs)
    findings, candidates = [], []
    src, tgt = alignment.src, alignment.tgt
    for sid in range(n):
        src_ids = src.sent_to_word_ids.get(sid, [])
        tgt_ids = tgt.sent_to_word_ids.get(sid, [])
        if not src_ids or not tgt_ids:
            continue
        a, b = [src.words[i] for i in src_ids], [tgt.words[i] for i in tgt_ids]
        candidates.append((sid, a, b))
        for side, ids, links in ((src, src_ids, alignment.align.src_to_tgt),
                                 (tgt, tgt_ids, alignment.align.tgt_to_src)):
            meaningful = [i for i in ids if any(c.isalnum() for c in side.words[i])]
            run = 0
            for i in meaningful:
                run = 0 if links.get(i) else run + 1
                if run >= 8 or (run >= 4 and run == len(meaningful)):
                    findings.append(Finding("unlinked_span", sid))
                    break
            else:
                continue
            break
    if candidates:
        lengths = tokenizer([a for _, a, _ in candidates], [b for _, _, b in candidates],
                            is_split_into_words=True, truncation=False, return_length=True, verbose=False)["length"]
        findings.extend(Finding("over_256_subwords", sid, size)
                        for (sid, _, _), size in zip(candidates, lengths, strict=True) if size > LEGACY_LIMIT)
    return findings


def artifact_hash(data):
    # Alignment maps have integer keys in memory and string keys on disk.
    normalized = json.loads(json.dumps(data, ensure_ascii=False))
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def save_state_path(book, index):
    return book / ".catalog-repair" / f"{index + 1:05}.json"


def audit_page(book, manifest, index, tokenizer, complete, score_identity):
    source = manifest["source"]
    original = TranslationResponsePayload.model_validate(read(edition_path(book, index, source)))
    page = Page(source_request(original), editions={source: original})
    receipt_path = save_state_path(book, index)
    receipts = read(receipt_path) if receipt_path.exists() else {}
    for lang in manifest["languages"]:
        if lang == source:
            continue
        path = edition_path(book, index, lang)
        if not path.exists():
            if complete:
                page.translations[lang] = {None: "missing_translation"}
            else:
                page.pending += 1
            continue
        try:
            edition = TranslationResponsePayload.model_validate(read(path))
        except (ValueError, OSError):
            page.translations[lang] = {None: "invalid_translation"}
            continue
        issue = alignment_issue(page.request, edition)
        if issue:
            page.translations[lang] = {None: issue}
            continue
        duplicates = duplicate_paragraphs(page.request, edition)
        if duplicates:
            page.translations[lang] = duplicates
        page.editions[lang] = edition
    for pair in map(tuple, manifest["pairs"]):
        key = "-".join(pair)
        path = edition_path(book, index, key)
        if not path.exists():
            if complete:
                page.pairs[pair] = [Finding("missing_alignment")]
            else:
                page.pending += 1
            continue
        if not all(lang in page.editions for lang in pair):
            continue  # Repairing the invalid edition will also regenerate this pair.
        try:
            data = read(path)
            alignment = AlignResponse.model_validate(data)
        except (ValueError, OSError):
            page.pairs[pair] = [Finding("invalid_alignment")]
            continue
        page.alignments[pair] = alignment
        request = pair_request(page.editions, pair)
        receipt = receipts.get(key)
        if (receipt and receipt["score"] == score_identity and
                receipt["files"] == artifact_hash([data, request.model_dump()])):
            page.previously_scored.append(key)
            if receipt["review"]:
                page.review[key] = receipt["review"]
            continue
        findings = alignment_findings(alignment, request, tokenizer)
        if findings:
            page.pairs[pair] = findings
    return page


def retranslate(request, previous, findings, src, tgt):
    prompt = load_prompt("translate_keyed.txt", src, tgt)
    feedback = " ".join(findings.values())
    for _ in range(2):
        try:
            draft = luna_translation.translate_segmented(request, f"{prompt}\n{feedback}")
        except luna_translation.InvalidTranslationPayload as exc:
            feedback = str(exc)
            continue
        issue = alignment_issue(request, draft)
        if issue:
            feedback = issue
            continue
        if previous is not None and None not in findings:
            draft = TranslationResponsePayload(paragraphs=[
                new if old.par_id in findings else old
                for old, new in zip(previous.paragraphs, draft.paragraphs, strict=True)
            ])
        duplicates = duplicate_paragraphs(request, draft)
        if duplicates:
            feedback = " ".join(duplicates.values())
            continue
        return draft
    raise ValueError(f"Could not produce a valid {tgt} repair: {feedback}")


def repair_sentences(request, old, sentence_ids, score):
    """Score only flagged sentences and fill gaps on the existing reader indices."""
    selected, global_id = [], 0
    for paragraph in request.paragraphs:
        sentences = []
        for sentence in paragraph.sentences:
            if global_id in sentence_ids:
                sentences.append(sentence)
            global_id += 1
        if sentences:
            selected.append(paragraph.model_copy(update={"sentences": sentences}))
    subset = request.model_copy(update={"paragraphs": selected})
    new = score(subset)
    if not structurally_valid(new, subset):
        raise ValueError("Scorer returned invalid sentence links")
    offsets = []
    for original, rescored in ((old.src, new.src), (old.tgt, new.tgt)):
        indices = [i for sid in sorted(sentence_ids) for i in original.sent_to_word_ids.get(sid, [])]
        if [original.words[i] for i in indices] != rescored.words:
            raise ValueError("Scored sentences use different word indices; review before replacing saved links")
        offsets.append(indices)
    src_ids, tgt_ids = offsets
    combined = old.model_copy(deep=True)
    for i, links in new.align.src_to_tgt.items():
        a = src_ids[i]
        for j in links:
            b = tgt_ids[j]
            if not old.align.src_to_tgt.get(a) or not old.align.tgt_to_src.get(b):
                forward = combined.align.src_to_tgt.setdefault(a, [])
                reverse = combined.align.tgt_to_src.setdefault(b, [])
                if b not in forward:
                    forward.append(b)
                    reverse.append(a)
    return combined


def stage_page(page, manifest, score, score_identity, tokenizer, translate=retranslate):
    source = manifest["source"]
    files, receipts = {}, {}
    for lang, findings in page.translations.items():
        edition = translate(page.request, page.editions.get(lang), findings, source, lang)
        page.editions[lang] = edition
        files[lang] = edition.model_dump()
    for pair in map(tuple, manifest["pairs"]):
        changed = any(lang in page.translations for lang in pair)
        if not changed and pair not in page.pairs:
            continue
        request = pair_request(page.editions, pair)
        findings = page.pairs.get(pair, [])
        if not changed and pair in page.alignments and findings and all(f.sentence is not None for f in findings):
            alignment = repair_sentences(request, page.alignments[pair], {f.sentence for f in findings}, score)
        else:
            alignment = score(request)
        if not structurally_valid(alignment, request):
            raise ValueError(f"Scorer returned invalid alignment for {'-'.join(pair)}")
        key = "-".join(pair)
        files[key] = alignment.model_dump(by_alias=True)
        review = [vars(f) for f in alignment_findings(alignment, request, tokenizer) if f.reason == "unlinked_span"]
        receipts[key] = {"score": score_identity, "files": artifact_hash([files[key], request.model_dump()]),
                         "review": review}
    return files, receipts


def finish_repair(book, manifest):
    journal = book / PENDING_REPAIR
    staged = read(journal)
    index, files, receipts = staged["index"], staged["files"], staged["receipts"]
    keys = set(manifest["languages"]) | {"-".join(pair) for pair in manifest["pairs"]}
    if not 0 <= index < manifest["pages"] or not files or set(files) - keys or manifest["source"] in files:
        raise ValueError("Invalid catalog repair journal")
    for key, data in files.items():
        save(edition_path(book, index, key), data)
    path = save_state_path(book, index)
    previous = read(path) if path.exists() else {}
    save(path, previous | receipts)
    journal.unlink()


@contextmanager
def repair_lock(book, apply):
    if not apply:
        yield True
        return
    with (book / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A catalog book bundle or a directory of book bundles")
    parser.add_argument("--apply", action="store_true", help="Repair completed, unlocked books; affected translations may use paid Luna calls")
    parser.add_argument("--report", type=Path, help="Write detailed findings to JSON")
    parser.add_argument("--limit", type=int, help="Stop after this many attempted repair pages")
    parser.add_argument("--alignment-only", action="store_true", help="Leave duplicate or missing translations for review and repair independent alignment files only")
    parser.add_argument("--backbone", default=MODEL_NAME)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    args = parser.parse_args()
    if args.limit is not None and (not args.apply or args.limit < 1):
        parser.error("--limit requires --apply and a positive number")
    if not args.output.is_dir():
        parser.error(f"Catalog directory does not exist: {args.output}")
    books = ([args.output] if (args.output / "manifest.json").is_file() else
             [p.parent for p in sorted(args.output.glob("*/manifest.json"))])
    if not books:
        parser.error("No catalog manifests found")
    with ExitStack() as workers:
        run(args, books, workers)


def run(args, books, workers):
    from transformers import AutoTokenizer
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    backbone = args.backbone
    if backbone == MODEL_NAME:
        try:
            backbone = snapshot_download(MODEL_NAME, local_files_only=True)
        except LocalEntryNotFoundError:
            pass
    tokenizer = AutoTokenizer.from_pretrained(backbone)
    identity = {"version": 1, "backbone": backbone}
    if args.checkpoint.is_file():
        stat = args.checkpoint.stat()
        identity.update(checkpoint=str(args.checkpoint.resolve()), size=stat.st_size, modified=stat.st_mtime_ns)
    scorer, attempted, errors = None, 0, 0
    reports = []
    for book in books:
        if args.limit is not None and attempted >= args.limit:
            break
        with repair_lock(book, args.apply) as locked:
            if not locked:
                print(f"{book.name}: busy, skipped", flush=True)
                reports.append({"book": book.name, "status": "busy"})
                continue
            manifest = read(book / "manifest.json")
            if manifest.get("format_version") != 1:
                raise ValueError(f"Unsupported manifest at {book}")
            marker = book / "complete.json"
            complete = marker.exists() and read(marker) == manifest
            if args.apply and not complete:
                print(f"{book.name}: build incomplete, skipped", flush=True)
                reports.append({"book": book.name, "status": "incomplete"})
                continue
            if (book / PENDING_REPAIR).exists():
                if not args.apply:
                    reports.append({"book": book.name, "status": "pending_repair"})
                    print(f"{book.name}: interrupted repair, resume with --apply", flush=True)
                    continue
                finish_repair(book, manifest)
            report = {"book": book.name, "status": "complete" if complete else "building", "pages": []}
            reports.append(report)
            totals = Counter(dict.fromkeys(("pending_files", "previously_scored", "review_files", "blocked_pages",
                                            "flagged_pages", "translation_files", "alignment_files", "repaired_pages"), 0))
            for index in range(manifest["pages"]):
                if args.limit is not None and attempted >= args.limit:
                    break
                try:
                    page = audit_page(book, manifest, index, tokenizer, complete, identity)
                except (OSError, ValueError) as exc:
                    if not complete and isinstance(exc, FileNotFoundError):
                        totals["pending_files"] += 1
                        continue
                    totals["blocked_pages"] += 1
                    errors += int(args.apply)
                    report["pages"].append({"page": index + 1, "error": f"Source audit failed: {exc}"})
                    print(f"{book.name} page {index + 1}: source audit failed: {exc}", flush=True)
                    continue
                totals["pending_files"] += page.pending
                totals["previously_scored"] += len(page.previously_scored)
                totals["review_files"] += len(page.review)
                if not page.pairs and not page.translations and not page.review:
                    continue
                totals["flagged_pages"] += int(bool(page.pairs or page.translations))
                totals["translation_files"] += len(page.translations)
                totals["alignment_files"] += len(page.pairs)
                item = {"page": index + 1, "translations": page.translations,
                        "alignments": {"-".join(k): [vars(f) for f in v] for k, v in page.pairs.items()},
                        "pairs_after_translation_repair": ["-".join(pair) for pair in manifest["pairs"]
                                                           if any(lang in page.translations for lang in pair)],
                        "review": page.review}
                report["pages"].append(item)
                if args.apply:
                    if args.alignment_only:
                        page.pairs = {pair: v for pair, v in page.pairs.items()
                                      if all(lang not in page.translations for lang in pair)}
                        page.translations = {}
                    if not page.pairs and not page.translations:
                        continue
                    if scorer is None:
                        scorer = workers.enter_context(local_score_worker(backbone, args.checkpoint))
                    attempted += 1
                    try:
                        files, receipts = stage_page(page, manifest, scorer, identity, tokenizer)
                    except (ValueError, RuntimeError) as exc:
                        errors += 1
                        item["error"] = str(exc)
                        print(f"{book.name} page {index + 1}: {exc}", flush=True)
                        continue
                    save(book / PENDING_REPAIR, {"index": index, "files": files, "receipts": receipts})
                    finish_repair(book, manifest)
                    item["repaired_files"] = sorted(files)
                    item["review"].update({k: v["review"] for k, v in receipts.items() if v["review"]})
                    totals["review_files"] += sum(bool(receipt["review"]) for receipt in receipts.values())
                    totals["repaired_pages"] += 1
                    print(f"{book.name} page {index + 1}: repaired {', '.join(sorted(files))}", flush=True)
            report["counts"] = dict(totals)
            print(f"{book.name} [{report['status']}]: {totals['flagged_pages']} flagged pages, "
                  f"{totals['translation_files']} translation files, {totals['alignment_files']} alignment files, "
                  f"{totals['pending_files']} pending files, {totals['review_files']} alignment files for review",
                  flush=True)
    if args.report:
        save(args.report, reports)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
