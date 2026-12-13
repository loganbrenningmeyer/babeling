"""Network-free expansion rehearsal with a fake Batch endpoint and Pilot reader."""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import expand_catalog as expansion
from catalog_boundaries import refine
from test_parallel_catalog import BatchDouble
from test_repair_catalog import align, edition

b = expansion.build
r = expansion.repair


class ExpansionTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def test_all_pairs_and_repair(self):
        langs = list(expansion.LANGUAGES)
        m = dict(source="en", languages=langs, pairs=[list(p) for p in combinations(langs, 2)],
                 pages=1, signature="fixture", model=b.luna_translation.MODEL)
        b.save(self.out/"manifest.json", m)
        b.save(b.edition_path(self.out, 0, "en"), edition("Hello"))
        req = r.source_request(r.TranslationResponsePayload.model_validate(edition("Hello")))
        book = expansion.coordinator.Book(self.out, [req], dict.fromkeys(langs[1:], "Translate"), m, [])

        def score(request):
            result = align(request)
            result.reader_alignment_version = 5
            return result

        api = BatchDouble()
        with patch("build_catalog.acceptance_errors", side_effect=[{0:"repair"}, {}, {}, {}, {}]), \
             patch("repair_catalog.retranslate", return_value=r.TranslationResponsePayload.model_validate(
                 edition("Hola"))) as retry:
            expansion.coordinator.run([book], api, score, 2, 100000, poll_seconds=0.01, keep_holds=True,
                                      verify_artifacts=expansion.verify_artifacts)
        retry.assert_called_once()
        self.assertEqual(b.read(self.out/"complete.json"), m)
        self.assertEqual(len(list((self.out/"pages/00001").glob("*.json"))), 15)
        with patch("repair_catalog.alignment_findings", side_effect=lambda a, q:
                   [r.Finding("unlinked_span", 0)] if q.src_lang=="es" and q.tgt_lang=="fr" else []), \
             patch("repair_catalog.review_slot_coverage", return_value={}) as review:
            r.audit_page(self.out, m, 0, True, {}, verify_overlaps=True)
            self.assertEqual({c.args[2:4] for c in review.call_args_list}, {("en","es"),("en","fr")})
        bad = b.edition_path(self.out, 0, "es-fr")
        data = b.read(bad)
        for version in (0, 3):
            b.save(bad, {**data, "readerAlignmentVersion": version})
            with self.assertRaisesRegex(ValueError, "stale version"):
                expansion.verify_artifacts(self.out, m)
        data["src"]["spaces"][0] = "  "
        b.save(bad, data)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            expansion.verify_artifacts(self.out, m)

    def test_pilot_model_and_group_guards(self):
        req = expansion.runtime.AlignRequest(src_lang="fr", tgt_lang="it", paragraphs=[
            dict(par_id=0, sentences=[dict(sent_id=0, source="La porte", target="La porta")])])
        result = align(req)
        worker = Mock()
        payload = result.model_dump(exclude={"reader_alignment_version"})
        worker.align.remote.return_value = payload
        with self.assertRaisesRegex(ValueError, "Unexpected alignment model"):
            expansion.runtime.score_with(worker, req, reader=expansion.pilot.MODEL)
        payload["reader_model"] = expansion.pilot.MODEL
        result = expansion.runtime.score_with(worker, req, reader=expansion.pilot.MODEL)
        expansion.check_alignment(req, result, "fixture")
        # Reciprocal individual edges, but not a complete reader unit.
        result.align.src_to_tgt[0].append(1)
        result.align.tgt_to_src[1].insert(0, 0)
        self.assertTrue(r.structurally_valid(result, req))
        with self.assertRaisesRegex(ValueError, "Inconsistent reader block"):
            expansion.check_alignment(req, result, "fixture")

    def test_boundaries(self):
        for lang, before, after in [
            ("es", ["¿Sí? ¡Claro! Viene."], ["¿Sí?", "¡Claro!", "Viene."]),
            ("fr", ["«Oui?»", "dit Jean."], ["«Oui?» dit Jean."]),
            ("it", ["«Sì!» «No!»"], ["«Sì!»", "«No!»"]),
            ("de", ["Dr.", "Bauer geht."], ["Dr. Bauer geht."]),
            ("en", ["Mrs.", "March went."], ["Mrs. March went."])]:
            req = r.source_request(r.TranslationResponsePayload.model_validate(edition(*before)))
            result = refine(req, " ".join(before), lang)
            self.assertEqual([s.source for s in result.paragraphs[0].sentences], after)

    def test_pending_and_unsubmitted_reservation(self):
        index = {self.out: {(0,"fr"): 15, (1,"fr"): 20}}
        pending = self.out/"pending.json"
        b.save(pending, [{"keys": [[0,"fr"]], "queue_units": 60}])
        self.assertEqual(expansion.reserved_tokens(index), 40)
        b.save(b.edition_path(self.out, 0, "fr"), {})
        self.assertEqual(expansion.reserved_tokens(index), 40)
        b.save(pending, [])
        self.assertEqual(expansion.reserved_tokens(index), 20)
        b.save(b.edition_path(self.out, 1, "fr"), {})
        self.assertEqual(expansion.reserved_tokens(index), 0)

    def test_guard_preserves_baseline(self):
        path = self.out/"meter.json"
        with patch("expand_catalog.metered", side_effect=[7,26]):
            expansion.Budget(path).check()
            guard = expansion.Budget(path)
            with self.assertRaises(RuntimeError):
                guard.check()
            with self.assertRaises(RuntimeError):
                guard.check()
