import fcntl
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from repair_catalog import (
    Finding, PENDING_REPAIR, artifact_hash, audit_page, edition_path, finish_repair, pair_request,
    read, repair_lock, repair_sentences, retranslate, save, stage_page,
)
from api.schemas.align import AlignResponse
from babeling_nlp.schemas.translate import TranslationResponsePayload


def edition(*sentences):
    return {"paragraphs": [{"par_id": 0, "sentences": [
        {"sent_id": i, "target": s} for i, s in enumerate(sentences)
    ]}]}


def align(request):
    sides = []
    for attribute in ("source", "target"):
        words, sent_ids, par_ids, sent_to_word, par_to_word = [], [], [], {}, {}
        sent_to_par, par_to_sent = {}, {}
        k = 0
        for paragraph in request.paragraphs:
            for sentence in paragraph.sentences:
                line = getattr(sentence, attribute).split()
                indices = list(range(len(words), len(words) + len(line)))
                words.extend(line)
                sent_ids.extend([k] * len(line))
                par_ids.extend([paragraph.par_id] * len(line))
                sent_to_word[k] = indices
                par_to_word.setdefault(paragraph.par_id, []).extend(indices)
                par_to_sent.setdefault(paragraph.par_id, []).append(k)
                sent_to_par[k] = paragraph.par_id
                k += 1
        sides.append(dict(words=words, spaces=[" "]*len(words), sent_ids=sent_ids, par_ids=par_ids,
                          sent_to_word_ids=sent_to_word, par_to_word_ids=par_to_word,
                          sent_to_par_ids=sent_to_par, par_to_sent_ids=par_to_sent))
    links = [(i, j) for left, right in zip(sides[0]["sent_to_word_ids"].values(), sides[1]["sent_to_word_ids"].values())
             for i, j in zip(left, right)]
    return AlignResponse.model_validate({"src": sides[0], "tgt": sides[1], "align": {
        "src_to_tgt": {i: [j] for i, j in links}, "tgt_to_src": {j: [i] for i, j in links},
    }})


def tokenizer(source, target, **_):
    return {"length": [len(a) + len(b) + 3 for a, b in zip(source, target, strict=True)]}


class CatalogRepairTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.book = Path(temp.name)
        self.manifest = {"source": "en", "languages": ["en", "fr", "es"], "pages": 1,
                         "pairs": [["en", "fr"], ["en", "es"], ["fr", "es"]]}
        self.source = edition("They arrived early.", "I doubt he saw me.")
        self.french = edition("Ils sont arrivés tôt.", "Je doute qu’il m’ait vu.")
        self.spanish = edition("Llegaron temprano.", "Dudo que me haya visto.")
        for lang, value in (("en", self.source), ("fr", self.french), ("es", self.spanish)):
            save(edition_path(self.book, 0, lang), value)
        self.editions = {lang: TranslationResponsePayload.model_validate(value)
                         for lang, value in (("en", self.source), ("fr", self.french), ("es", self.spanish))}
        for pair in self.manifest["pairs"]:
            save(edition_path(self.book, 0, "-".join(pair)), align(pair_request(self.editions, pair)).model_dump())

    def audit(self):
        return audit_page(self.book, self.manifest, 0, tokenizer, True, {"version": 1})

    def test_duplicate_only_rescores_pairs_using_changed_edition_and_resumes_journal(self):
        bad = edition("Ils sont arrivés tôt. Je doute qu’il m’ait vu. »", "Je doute qu’il m’ait vu. »")
        save(edition_path(self.book, 0, "fr"), bad)
        page = self.audit()
        self.assertEqual(set(page.translations), {"fr"})
        calls = []

        def score(request):
            calls.append((request.src_lang, request.tgt_lang))
            return align(request)

        files, receipts = stage_page(page, self.manifest, score, {"version": 1}, tokenizer,
                                     translate=lambda *_: self.editions["fr"])
        self.assertEqual(set(files), {"fr", "en-fr", "fr-es"})
        self.assertEqual(calls, [("en", "fr"), ("fr", "es")])
        save(self.book / PENDING_REPAIR, {"index": 0, "files": files, "receipts": receipts})
        # Simulate the first atomic file replacement having happened before interruption.
        save(edition_path(self.book, 0, "fr"), files["fr"])
        finish_repair(self.book, self.manifest)
        self.assertFalse((self.book / PENDING_REPAIR).exists())
        self.assertEqual(read(edition_path(self.book, 0, "fr")), self.french)
        self.assertFalse(self.audit().translations)
        self.assertEqual(set(self.audit().previously_scored), {"en-fr", "fr-es"})

    def test_long_sentence_detection_and_targeted_link_merge(self):
        request = pair_request(self.editions, ("en", "fr"))
        original = align(request)
        original.align.src_to_tgt.pop(3)
        original.align.tgt_to_src.pop(4)
        seen = []

        def partial(req):
            seen.extend(s.sent_id for p in req.paragraphs for s in p.sentences)
            return align(req)

        actual = repair_sentences(request, original, {1}, partial)
        self.assertEqual(seen, [1])
        self.assertEqual(actual.align.src_to_tgt[3], [4])
        self.assertEqual(actual.align.src_to_tgt[0], original.align.src_to_tgt[0])
        page = audit_page(self.book, self.manifest, 0, lambda *a, **kw: {"length": [22, 453]}, True, {})
        self.assertIn(Finding("over_256_subwords", 1, 453), page.pairs[("en", "fr")])

    def test_active_build_lock_disallows_apply_but_allows_read(self):
        with (self.book / ".lock").open("a") as active:
            fcntl.flock(active, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with repair_lock(self.book, apply=True) as locked:
                self.assertFalse(locked)
            with repair_lock(self.book, apply=False) as readable:
                self.assertTrue(readable)

    def test_alignment_receipt_fingerprint_survives_numeric_keys_on_disk(self):
        data = {"links": {2: [7], 12: [5]}}
        path = self.book / "alignment.json"
        save(path, data)
        self.assertEqual(artifact_hash(data), artifact_hash(read(path)))

    def test_retranslation_checks_duplicates_again_and_preserves_other_paragraphs(self):
        bad = edition("Ils sont arrivés tôt. Je doute qu’il m’ait vu. »", "Je doute qu’il m’ait vu. »")
        self.source["paragraphs"].append({"par_id": 1, "sentences": [{"sent_id": 0, "target": "Good night."}]})
        old_good = {"par_id": 1, "sentences": [{"sent_id": 0, "target": "Bonne nuit."}]}
        bad["paragraphs"].append(old_good)
        self.french["paragraphs"].append({"par_id": 1, "sentences": [{"sent_id": 0, "target": "Bonsoir."}]})
        save(edition_path(self.book, 0, "en"), self.source)
        save(edition_path(self.book, 0, "fr"), bad)
        page = self.audit()
        repaired = TranslationResponsePayload.model_validate(self.french)
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=[page.editions["fr"], repaired]) as call:
            result = retranslate(page.request, page.editions["fr"], page.translations["fr"], "en", "fr")
        self.assertEqual(call.call_count, 2)
        self.assertEqual(result.paragraphs[0], repaired.paragraphs[0])
        self.assertEqual(result.paragraphs[1].model_dump(), old_good)


if __name__ == "__main__":
    unittest.main()
