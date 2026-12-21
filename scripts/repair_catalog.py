"""Audit or repair existing catalog page files without rerunning a book build."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
import fcntl
import hashlib
import json
import re
from pathlib import Path

from build_catalog import PENDING_REPAIR, ROOT, edition_path, load_prompt, luna_translation, read, save
from api.schemas.align import AlignRequest, AlignResponse
from api.services.translation_pipeline import adjacent_duplicate_pair, alignment_issue
from babeling_nlp.schemas.translate import TranslationRequestPayload, TranslationResponsePayload
from catalog_translation_validation import acceptance_errors, context_candidates, coverage_errors, duplicate_pairs, lexical_words, meaning_errors, meaning_slots, overlap_candidates, overlap_evidence, quotation_errors, referent_errors, review_duplicate_pairs, review_repair, speaker_slots
from catalog_translation_validation import passage_candidates, propose_quote_marks, repair_coverage_passage, review_slot_coverage
from catalog_punctuation import page_punctuation
from catalog_quotation_scope import QUOTES, inner_pairs, nested_delimiters, corroborated_close, quote_candidates, scope_edits
from catalog_repair_alignment import local_score_worker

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
    next_source: str = ""


def source_request(edition):
    return TranslationRequestPayload.model_validate({"paragraphs": [
        {"par_id": p.par_id, "sentences": [
            {"sent_id": s.sent_id, "source": s.target} for s in p.sentences
        ]} for p in edition.paragraphs
    ]})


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


def alignment_findings(alignment, request):
    if not structurally_valid(alignment, request):
        return [Finding("invalid_alignment")]
    n = sum(len(p.sentences) for p in request.paragraphs)
    findings = []
    src, tgt = alignment.src, alignment.tgt
    for sid in range(n):
        src_ids = src.sent_to_word_ids.get(sid, [])
        tgt_ids = tgt.sent_to_word_ids.get(sid, [])
        if not src_ids or not tgt_ids:
            continue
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
    return findings


def artifact_hash(data):
    # Alignment maps have integer keys in memory and string keys on disk.
    normalized = json.loads(json.dumps(data, ensure_ascii=False))
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def save_state_path(book, index):
    return book / ".catalog-repair" / f"{index + 1:05}.json"


def audit_page(book, manifest, index, complete, score_identity, *, verify_overlaps=False):
    source = manifest["source"]
    original = TranslationResponsePayload.model_validate(read(edition_path(book, index, source)))
    page = Page(source_request(original), editions={source: original})
    following = edition_path(book, index+1, source)
    if following.exists():
        page.next_source = next((s["target"] for p in read(following)["paragraphs"] for s in p["sentences"]), "")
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
        issues = coverage_errors(page.request, edition, source, lang)
        if not issues and verify_overlaps:
            suspects = overlap_candidates(page.request, edition)
            if (suspects or passage_candidates(page.request, edition) or meaning_slots(page.request, source) or context_candidates(page.request, edition, source, lang) or any(duplicate_pairs(page.request, edition))
                    or quote_candidates(page.request, edition, source, lang)
                    or scope_edits(page.request, edition, source, lang, page.next_source)):
                cache = book / ".translation-overlap-review" / f"{index+1:05}-{lang}.json"
                signature = artifact_hash([21, page.next_source, luna_translation.MODEL, source, lang,
                                           original.model_dump(), edition.model_dump()])
                saved = read(cache) if cache.exists() else {}
                if saved.get("signature") == signature:
                    issues = {int(k): v for k, v in saved["issues"].items()}
                else:
                    issues = acceptance_errors(page.request, edition, source, lang, page.next_source)
                    save(cache, {"signature": signature, "issues": issues})
        if issues:
            page.translations[lang] = issues
        page.editions[lang] = edition
    sparse = {}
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
            findings = [Finding(**f) for f in receipt["review"]]
            if findings:
                page.review[key] = receipt["review"]
        else:
            findings = alignment_findings(alignment, request)
            if findings:
                page.pairs[pair] = findings
        if verify_overlaps:
            ids = {f.sentence for f in findings if f.reason == "unlinked_span"}
            for lang in pair:
                if ids and lang != source and lang not in page.translations:
                    sparse.setdefault(lang, set()).update(ids)
    # Cross-translation gaps can implicate either edition. Review each once,
    # always against the original, never against a second translation.
    for lang, ids in sparse.items():
        slots = [f"p{p.par_id+1}s{s.sent_id+1}" for p in page.request.paragraphs for s in p.sentences]
        focus = {k for i, k in enumerate(slots) if i in ids}
        request = pair_request(page.editions, (source, lang))
        signature = artifact_hash([3, luna_translation.MODEL, request.model_dump(), sorted(focus)])
        cache = book / ".alignment-coverage-review" / f"{index+1:05}-{source}-{lang}.json"
        saved = read(cache) if cache.exists() else {}
        if saved.get("signature") == signature:
            issues = {int(k): v for k, v in saved["issues"].items()}
        else:
            issues = review_slot_coverage(page.request, page.editions[lang], source, lang, focus)
            save(cache, {"signature": signature, "issues": issues})
        if issues:
            page.translations[lang] = issues
    return page


def sentence_repair_scope(request, previous, findings, already_editable=()):
    """A duplicate or explicit cue with keyed findings needs only those sentence slots."""
    candidates = set(speaker_slots(request)) | set(already_editable)
    candidates.update(key for pair in duplicate_pairs(request, previous) for key in pair)
    candidates.update(key for left, right, _ in overlap_evidence(request, previous) for key in (left, right))
    scoped = {}
    for pid, reason in findings.items():
        matches = [re.match(r"p(\d+)s(\d+):", line) for line in reason.splitlines()]
        if not matches or not all(matches):
            continue
        keys = {(int(m[1])-1, int(m[2])-1) for m in matches}
        spill_only = all(re.match(r"p\d+s\d+: (?:Blank translation|Duplicate spill|Verified adjacent clause|Verified coverage|Participant identity|Meaning):", line) for line in reason.splitlines())
        if all(p == pid for p, _ in keys) and (keys & candidates or spill_only):
            scoped[pid] = {sid for _, sid in keys}
    # A blank can be the end of a left shift. Look back for a merged
    # translation only if realigning the intervening lengths improves fit.
    slots = [(p.par_id, a.sent_id, len(lexical_words(a.source)), len(lexical_words(b.target)))
             for p, q in zip(request.paragraphs, previous.paragraphs, strict=True)
             for a, b in zip(p.sentences, q.sentences, strict=True)]
    for end, (pid, sid, words, count) in enumerate(slots):
        if count or sid not in scoped.get(pid, ()):
            continue
        par = next(p for p in request.paragraphs if p.par_id == pid)
        # Sentence IDs are page-wide and can have gaps after exclusions.
        position = next(i for i, a in enumerate(par.sentences) if a.sent_id == sid)
        source = par.sentences[position].source
        if not words:
            if re.fullmatch(r"[¡¿«“„‘]+", source.strip()) and end+1 < len(slots) and slots[end+1][0] == pid:
                scoped[pid].add(slots[end+1][1])
            continue
        if position and source.isupper() and re.search(r"\b[IVXLCDM]+\.$", par.sentences[position-1].source):
            scoped[pid].add(par.sentences[position-1].sent_id)
            continue
        options = []
        for start in range(max(0, end-15), end):
            span = slots[start:end+1]
            if any(not a or not b for _, _, a, b in span[:-1]):
                continue
            lengths = [a for _, _, a, _ in span]
            targets = [b for _, _, _, b in span]
            if targets[0] < lengths[0] + max(2, lengths[1] * .45):
                continue
            direct = sum(abs(a-b) for a, b in zip(lengths, targets))
            shifted = sum(abs(a-b) for a, b in zip([sum(lengths[:2]), *lengths[2:]], targets[:-1]))
            if shifted <= direct * .55:
                options.append((direct-shifted, -start))
        if options:
            for p, s, _, _ in slots[-max(options)[1]:end+1]:
                if p not in findings or p in scoped:
                    scoped.setdefault(p, set()).add(s)
    # Repair an entire run of three or more identical target slots together
    # when the sources differ and at least one member is independently flagged.
    run = []
    for left, right in [*duplicate_pairs(request, previous), (None, None)]:
        if run and run[-1] != left:
            if len(run) >= 3 and any(s in scoped.get(p, ()) for p, s in run):
                for p, s in run:
                    scoped.setdefault(p, set()).add(s)
            run = []
        if left is not None:
            if not run:
                run.append(left)
            run.append(right)
    return scoped


def apply_scope_punctuation(request, edition, src, tgt, paragraphs, editable=None, next_source=""):
    """Apply complete, source-supported quote patches within the allowed sentence keys."""
    applied = set()
    while True:
        edits = scope_edits(request, edition, src, tgt, next_source)
        progress = False
        for p in edition.paragraphs:
            patch = edits.get(p.par_id)
            if p.par_id not in paragraphs or not patch:
                continue
            keys = {f"p{p.par_id+1}s{p.sentences[i].sent_id+1}" for i in patch}
            if editable is not None and not keys <= editable:
                continue
            for i, text in patch.items():
                p.sentences[i].target = text
            applied.add(p.par_id)
            progress = True
        if not progress:
            return applied


def unchanged_quote_findings(before, after, findings):
    """A confirmed boundary cannot be repaired solely by editing text later in the turn."""
    unchanged = {}
    for left, right in zip(before.paragraphs, after.paragraphs, strict=True):
        pid = left.par_id
        if pid not in findings:
            continue
        prefix_equal = True
        for i, (a, b) in enumerate(zip(left.sentences, right.sentences, strict=True)):
            prefix_equal = prefix_equal and a.target == b.target
            if not prefix_equal:
                break
            if i and f"p{pid+1}s{left.sentences[i-1].sent_id+1}: Quotation scope:" in findings[pid]:
                unchanged[pid] = findings[pid]
    return unchanged


def lost_inner_close(request, before, after, src, tgt):
    """An edited standalone quotation inside a continuing account still needs its inner end."""
    if before is None:
        return {}
    closers = {close for outer in QUOTES[tgt] for _, close in [outer, *inner_pairs(tgt, outer)]}
    issues = {}
    for p, old, new in zip(request.paragraphs, before.paragraphs, after.paragraphs, strict=True):
        for s, a, b in zip(p.sentences, old.sentences, new.sentences, strict=True):
            pair = nested_delimiters(s.source, src)
            if a.target == b.target or not pair or not s.source.rstrip().endswith(pair[1][1]):
                continue
            if (a.target.rstrip(" .!?…")[-1:] in closers and b.target.rstrip(" .!?…")[-1:] not in closers
                    and b.target.lstrip(" —–").startswith(tuple(o for o, _ in QUOTES[tgt]))):
                issues[p.par_id] = f"p{p.par_id+1}s{s.sent_id+1}: preserve the inner speaker’s closing mark before the enclosing account continues."
    return issues


def retranslate(request, previous, findings, src, tgt, *, next_source="", record_attempt=None, translate=None):
    translate = translate or luna_translation.translate_segmented
    if previous is not None and findings and all(
        ": Verified coverage:" in line for reason in findings.values() for line in reason.splitlines()
    ):
        return repair_coverage_passage(request, previous, findings, src, tgt, next_source)
    input_edition = previous
    original_boundaries = {}
    boundary_baseline = None
    boundary_findings = {}
    separators = {(p.par_id, s.sent_id): s.source.strip() for p in request.paragraphs
                  for s in p.sentences if s.source.strip() in ("—", "–")}
    def restore_local_marks(draft):
        for _, sentence, text in page_punctuation(request, draft, tgt):
            sentence.target = text
        for p in draft.paragraphs:
            for s in p.sentences:
                mark = separators.get((p.par_id, s.sent_id))
                if mark and lexical_words(s.target):
                    s.target = mark
    if previous is not None and any("paired punctuation" in v or "dialogue separator" in v for v in findings.values()):
        previous = previous.model_copy(deep=True)
        restore_local_marks(previous)
        findings = acceptance_errors(request, previous, src, tgt, next_source)
        if not findings:
            return previous
    if previous is not None and findings and all("quotation scope:" in v.lower() for v in findings.values()):
        revised = previous.model_copy(deep=True)
        applied = apply_scope_punctuation(request, revised, src, tgt, findings, next_source=next_source)
        unresolved = set(findings) - applied
        remaining = {pid: findings[pid] for pid in unresolved}
        if not unresolved:
            remaining = acceptance_errors(request, revised, src, tgt, next_source)
        if remaining and any("quotation scope:" in reason.lower() for reason in remaining.values()):
            boundaries = quote_candidates(request, revised, src, tgt)
            suspect = {pid for pid, reason in remaining.items() if "quotation scope:" in reason.lower()}
            if not suspect <= boundaries.keys():
                raise ValueError("Quotation scope needs review: no supported boundary")
            keys = {f"p{p.par_id+1}s{s.sent_id+1}" for p in request.paragraphs if p.par_id in suspect
                    for s in p.sentences}
            boundary_baseline, boundary_findings = revised, remaining.copy()
            coverage = review_slot_coverage(request, revised, src, tgt, keys)
            if coverage:
                original_boundaries = {pid: boundaries[pid] for pid in suspect}
                # A translated clause may have crossed the quotation boundary.
                # Restore its words first, then recheck the original boundary.
                remaining = {pid: reason for pid, reason in remaining.items() if pid not in suspect}
                remaining.update(coverage)
            else:
                local = revised.model_copy(deep=True)
                for i, (p, q) in enumerate(zip(request.paragraphs, local.paragraphs, strict=True)):
                    if p.par_id not in suspect:
                        continue
                    left = [s.source for s in p.sentences]
                    right = [s.target for s in q.sentences]
                    later = request.paragraphs[i+1:i+2]
                    continuation = later[0].sentences[0].source if later and later[0].sentences else next_source
                    by_key = {f"p{p.par_id+1}s{s.sent_id+1}": j for j, s in enumerate(p.sentences)}
                    for key, _ in boundaries[p.par_id]:
                        j = by_key[key]
                        edit = corroborated_close(left, right, j, src, tgt, continuation)
                        if edit is not None:
                            right[j] = edit
                            q.sentences[j].target = edit
                feedback = ""
                for attempt in range(2):
                    try:
                        proposal = (local if attempt == 0 and local != revised else
                                    propose_quote_marks(request, revised, src, tgt, remaining, next_source, feedback))
                    except ValueError as exc:
                        if str(exc) != "Quotation proposal changed words or other punctuation" or attempt:
                            raise
                        feedback = str(exc)
                        continue
                    still_open = review_repair(request, proposal, suspect, src, tgt, quotation_only=True,
                                               boundaries={pid: boundaries[pid] for pid in suspect})
                    still_open.update(unchanged_quote_findings(revised, proposal, remaining))
                    if proposal != revised and not still_open:
                        revised = proposal
                        break
                    feedback = " ".join(still_open.values()) or "The proposed edit did not change the disputed boundary."
                else:
                    raise ValueError("Quotation scope needs review: " + feedback)
                remaining = acceptance_errors(request, revised, src, tgt, next_source)
                if any("quotation scope:" in reason.lower() for reason in remaining.values()):
                    raise ValueError("Page needs review after quotation repair: " + " ".join(remaining.values()))
        remaining.update(lost_inner_close(request, input_edition, revised, src, tgt))
        if not remaining:
            return revised
        previous, findings = revised, remaining
    prompt = load_prompt("translate_keyed.txt", src, tgt)
    feedback = " ".join(findings.values())
    changed = set(findings) if previous is not None and None not in findings else {p.par_id for p in request.paragraphs}
    scoped = sentence_repair_scope(request, previous, findings) if previous is not None else {}
    if "Blank translation:" in feedback:
        feedback += (" Check for a sequence shifted into earlier entries. Split any merged entry "
                     "and move each subsequent translation back to its own source key exactly once.")
    fully_scoped = bool(scoped) and changed <= scoped.keys()
    changed.update(scoped)
    if previous is not None:
        # Verse and dialogue fragments can continue into an adjoining paragraph.
        # Include its source when an edge slot lost all of its translated words.
        for i, (p, t) in enumerate(zip(request.paragraphs, previous.paragraphs, strict=True)):
            if p.par_id in scoped or p.par_id not in findings or not p.sentences:
                continue
            for j, edge in ((i-1, 0), (i+1, -1)):
                if 0 <= j < len(request.paragraphs) and lexical_words(p.sentences[edge].source) and not lexical_words(t.sentences[edge].target):
                    changed.add(request.paragraphs[j].par_id)
    # Some EPUBs split a hyphenated expression across stable reader keys.
    # Keep the two halves editable together so each can receive a lexical fragment.
    fragments = [(p.par_id, p.sentences[i-1].sent_id, s.sent_id) for p in request.paragraphs
                 for i, s in enumerate(p.sentences) if i and re.match(r"^\s*[-‐‑]\w", s.source)]
    baseline = {(p.par_id, s.sent_id): lexical_words(s.target) for p in previous.paragraphs for s in p.sentences} if previous is not None and fragments else {}
    for pid, left, right in fragments:
        if f"p{pid+1}s{right+1}: source words received only punctuation" in findings.get(pid, ""):
            feedback += (f" Source keys p{pid+1}s{left+1} and p{pid+1}s{right+1} form one split expression. "
                         "Translate them together using a natural multiword equivalent. Divide its actual "
                         "words across both keys in reading order. Use whole target words, never pieces of one word. Neither entry can contain punctuation alone.")
            if pid in scoped:
                scoped[pid].update((left, right))
    scope_boundaries = {
        pid: pairs for pid, pairs in quote_candidates(request, previous, src, tgt).items()
        if "quotation scope:" in findings.get(pid, "").lower()
    } if previous is not None else {}
    scope_boundaries.update(original_boundaries)
    failures = set()
    partial = None
    for attempt in range(4):
        selected = [p.model_copy(update={"sentences": [s for s in p.sentences if s.sent_id in scoped[p.par_id]]})
                    if p.par_id in scoped else p for p in request.paragraphs if p.par_id in changed]
        subset = request.model_copy(update={"paragraphs": selected})
        editable = {f"p{p.par_id+1}s{s.sent_id+1}" for p in selected for s in p.sentences}
        try:
            instructions = (f"{prompt}\n{feedback}\nRead the boundary on both sides. Preserve each main verb and named referent "
                            "under its own source key wherever natural. Preserve who each reference denotes. Use an idiomatic neutral construction when personal gender is unspecified. If a clause spans keys, continue it across the keys.")
            if previous is not None:
                context = {f"p{p.par_id+1}s{s.sent_id+1}": [s.source, t.target]
                           for p, q in zip(request.paragraphs, previous.paragraphs, strict=True)
                           for s, t in zip(p.sentences, q.sentences, strict=True)}
                instructions += ("\nThe following source and existing translation are passage data. "
                                 "Make the smallest change that fixes the finding. Preserve all other details, pronouns and addressees already supported by the source. Use the passage as context. Return only the keys requested in the input. "
                                 "Restore any missing speaker label using the target-language role or title and the original personal name. A split verse line may use a participle or a different grammatical construction to keep both keys natural together. "
                                 "Resolve pronouns using the translated antecedent.\n" +
                                 json.dumps(context, ensure_ascii=False))
            if scope_boundaries:
                instructions += ("\nRepair the outer quotation scope. Keep the outer opening mark and "
                                 "carry its scope across the continuation keys. If they contain dialogue "
                                 "within the outer quotation, use distinct inner marks. Match the extent "
                                 "shown in the source, even when it continues beyond this paragraph. "
                                 "Preserve the speaker and the words assigned to each key.")
            if attempt:
                instructions += "\nBefore writing, allocate each clause to its own source key. Never fill a later key with just quotation marks to compensate for moving its words earlier."
            if partial is not None:
                parts = []
                for p in selected:
                    sentences = []
                    for sentence in p.sentences:
                        key = f"p{p.par_id+1}s{sentence.sent_id+1}"
                        text = partial.draft[key]
                        if key in partial.missing:
                            one = subset.model_copy(update={"paragraphs": [p.model_copy(update={"sentences": [sentence]})]})
                            translated = translate(one, instructions)
                            if alignment_issue(one, translated):
                                raise luna_translation.InvalidTranslationPayload("Invalid single-slot translation.")
                            text = translated.paragraphs[0].sentences[0].target
                            partial.draft[key] = text
                            partial.missing.remove(key)
                        sentences.append({"sent_id": sentence.sent_id, "target": text})
                    parts.append({"par_id": p.par_id, "sentences": sentences})
                draft = TranslationResponsePayload(paragraphs=parts)
                partial = None
            else:
                draft = translate(subset, instructions)
        except luna_translation.InvalidTranslationPayload as exc:
            feedback = str(exc)
            if partial is None and isinstance(exc, luna_translation.BlankTranslationSlots):
                partial = exc
            if record_attempt:
                record_attempt(attempt+1, editable, feedback)
            signature = (frozenset(editable), feedback)
            if signature in failures:
                break
            failures.add(signature)
            continue
        issue = alignment_issue(subset, draft)
        if issue:
            feedback = issue
            if record_attempt:
                record_attempt(attempt+1, editable, feedback)
            if attempt >= 1:
                break
            continue
        if previous is not None and None not in findings:
            replacements = {(p.par_id, s.sent_id): s.target for p in draft.paragraphs for s in p.sentences}
            draft = previous.model_copy(deep=True)
            for p in draft.paragraphs:
                for s in p.sentences:
                    if (p.par_id, s.sent_id) in replacements:
                        s.target = replacements[p.par_id, s.sent_id]
        restore_local_marks(draft)
        # Deterministic punctuation fixes have their own source evidence, including
        # fixes in paragraphs outside the lexical rewrite. Revalidate the full merge.
        patched = apply_scope_punctuation(request, draft, src, tgt,
                                          {p.par_id for p in request.paragraphs}, next_source=next_source)
        issues = acceptance_errors(request, draft, src, tgt, next_source) if patched else coverage_errors(request, draft, src, tgt)
        if fragments and baseline:
            words = {(p.par_id, s.sent_id): lexical_words(s.target) for p in draft.paragraphs for s in p.sentences}
            for pid, left, right in fragments:
                first, second = words[pid, left], words[pid, right]
                original_words = baseline[pid, left] + baseline[pid, right]
                if first and second and first[-1] + second[0] in original_words:
                    issues[pid] = (f"p{pid+1}s{right+1}: source words received only punctuation or pieces of a "
                                   "single word. Choose a different complete multiword expression.")
        if not patched and not issues:
            issues = review_duplicate_pairs(request, draft, src, tgt)
        if not patched and not issues:
            issues = referent_errors(request, draft, src, tgt) or meaning_errors(request, draft, src, tgt)
        if not issues:
            review_options = {"editable": editable, "check_edges": True} if scoped else {"check_edges": True}
            issues = review_repair(request, draft, changed, src, tgt, **review_options)
        if not issues:
            if scope_boundaries:
                issues = review_repair(request, draft, scope_boundaries, src, tgt,
                                       quotation_only=True, boundaries=scope_boundaries)
            else:
                issues = quotation_errors(request, draft, src, tgt, next_source=next_source)
        issues.update(lost_inner_close(request, input_edition, draft, src, tgt))
        if boundary_baseline is not None:
            issues.update(unchanged_quote_findings(boundary_baseline, draft, boundary_findings))
        if issues:
            if scoped:
                # Correct a confirmed spill into a locked neighbor only when its other
                # endpoint is already editable. The rest of the paragraph stays locked.
                spill = adjacent_duplicate_pair(request, draft)
                if spill:
                    pid, left, right = spill
                    if pid in scoped and scoped[pid].intersection((left, right)):
                        scoped[pid].update((left, right))
            if previous is not None:
                writable = ((p.par_id, s.sent_id) for p in selected for s in p.sentences)
                verified = sentence_repair_scope(request, draft, issues, writable)
                if verified and verified.keys() == issues.keys():
                    scoped = verified
                    changed = set(verified)
                    fully_scoped = True
                elif fully_scoped:
                    for pid, ids in verified.items():
                        scoped.setdefault(pid, set()).update(ids)
                        changed.add(pid)
                if fully_scoped:
                    previous = draft
            if not fully_scoped:
                changed.update(issues)
            feedback = " ".join(issues.values())
            for pid, left, right in fragments:
                if f"p{pid+1}s{right+1}: source words received only punctuation" in issues.get(pid, ""):
                    if previous is not None and set(issues) == {pid} and len(issues[pid].splitlines()) == 1:
                        previous = draft
                        scoped = {pid: {left, right}}
                        changed = {pid}
                        fully_scoped = True
                    feedback += (" Choose a multiword equivalent for the split source expression. "
                                 "Put lexical words in each half and retain its punctuation.")
            if record_attempt:
                record_attempt(attempt+1, editable, feedback)
            signature = (frozenset(editable), feedback)
            if signature in failures:
                break
            failures.add(signature)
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


def stage_page(page, manifest, score, score_identity, translate=retranslate):
    source = manifest["source"]
    files, receipts = {}, {}
    for lang, findings in page.translations.items():
        options = {"next_source": page.next_source} if page.next_source else {}
        edition = translate(page.request, page.editions.get(lang), findings, source, lang, **options)
        if edition != page.editions.get(lang):
            files[lang] = edition.model_dump()
        page.editions[lang] = edition
    for pair in map(tuple, manifest["pairs"]):
        changed = any(lang in files for lang in pair)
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
        review = [vars(f) for f in alignment_findings(alignment, request) if f.reason == "unlinked_span"]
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
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    backbone = args.backbone
    if backbone == MODEL_NAME:
        try:
            backbone = snapshot_download(MODEL_NAME, local_files_only=True)
        except LocalEntryNotFoundError:
            pass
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
                    page = audit_page(book, manifest, index, complete, identity,
                                      verify_overlaps=args.apply and not args.alignment_only)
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
                        files, receipts = stage_page(page, manifest, scorer, identity)
                    except (ValueError, RuntimeError) as exc:
                        errors += 1
                        item["error"] = str(exc)
                        print(f"{book.name} page {index + 1}: {exc}", flush=True)
                        continue
                    if not files:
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
