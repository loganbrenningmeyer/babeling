import itertools
import unittest
from unittest.mock import patch

from test_catalog_translation_validation import edition
from repair_catalog import source_request
from api.languages_generated import CATALOG_BUILD_LANGS
from catalog_punctuation import punctuation_patch
from catalog_quotation_scope import inner_pairs, mapped_span_patch, QUOTES
from catalog_translation_validation import NEGATIVE_REPLY, review_duplicate_pairs, context_candidates


# Exercise the pending edition without enabling it in the production catalog.
LANGS = set(CATALOG_BUILD_LANGS) | {"pt"}


class CatalogLanguageMatrixTest(unittest.TestCase):
    def test_all_supported_directions(self):
        role = {"pt": "outra motorista", "ja": "別の運転手", "ko": "또 다른 운전사", "ar": "سائق آخر",
                "en": "another bad driver", "es": "otra mala conductora", "fr": "une autre conductrice",
                "de": "ein anderer Fahrer", "it": "un altro conducente"}
        for src, tgt in itertools.permutations(LANGS, 2):
            with self.subTest(src=src, tgt=tgt):
                req = source_request(edition([NEGATIVE_REPLY[src]+".", NEGATIVE_REPLY[src]+"?"]))
                ans = edition([NEGATIVE_REPLY[tgt]+".", NEGATIVE_REPLY[tgt]+"?"])
                with patch("catalog_translation_validation.request_review") as api:
                    self.assertFalse(review_duplicate_pairs(req, ans, src, tgt))
                    api.assert_not_called()
                self.assertEqual(context_candidates(source_request(edition([role[src]])),
                                                    edition([role[tgt]]), src, tgt), {0})
                self.assertEqual(punctuation_patch(["[ A.", "]"], ["[ B.]", "]"], tgt), {0: "[ B."})
                self.assertFalse(punctuation_patch(["[ A.]", "B."], ["[ B.]", "A."], tgt))
                self.assertEqual(punctuation_patch(["Test?"], ["Test?"], tgt),
                                 {0: "¿Test?"} if tgt == "es" else {})
                so = QUOTES[src][0]
                si = inner_pairs(src, so)[0]
                to = QUOTES[tgt][0]
                ti = inner_pairs(tgt, to)[0]
                source = [so[0]+si[0]+"A.", "B."+si[1], "C."+so[1]]
                faulty = [to[0]+"A.", "B."+to[1], "C."+to[1]]
                expected = {0: to[0]+(" " if tgt == "fr" else "")+ti[0]+"A.", 1: "B."+ti[1]}
                self.assertEqual(mapped_span_patch(source, faulty, src, tgt), expected)
                self.assertFalse(mapped_span_patch(source, [expected[0], expected[1], faulty[2]], src, tgt))
                self.assertFalse(mapped_span_patch(source, faulty[:2]+["C."], src, tgt))

    def test_inverted_question_can_span_several_slots(self):
        text = ["¿Quién", "de todos", "Vendrá?"]
        self.assertFalse(punctuation_patch(["Who", "of them", "Will come?"], text, "es"))

    def test_literal_neighbor_excerpt_cannot_unlock_a_correct_neighbor(self):
        from catalog_translation_validation import review_duplicate_pairs
        req = source_request(edition(["Where?", "A key fell.", "Silence."]))
        target = edition(["¿Dónde?", "Silencio.", "Silencio."])
        verdict = {"p1s2": {"action": "repair", "evidence": "The falling key is missing."},
                   "p1s3": {"action": "keep", "evidence": "Silence is correct."},
                   "spill": [{"key": "p1s1", "origin": "p1s2", "source_excerpt": "key",
                              "target_excerpt": "Dónde", "evidence": "Alleged spill."}]}
        with patch("catalog_translation_validation.request_review", side_effect=[
                verdict, {"contradiction": True, "evidence": "Missing key."},
                {"contradiction": False, "evidence": "The question is correct."}]):
            self.assertEqual(review_duplicate_pairs(req, target, "en", "es"), {0: "p1s2: Missing key."})


class MultilingualCatalogTest(unittest.TestCase):
    def test_repeated_distances_keep_both_original_units(self):
        from catalog_translation_validation import meaning_errors
        req = source_request(edition(["A hundred miles!", "All those miles."]))
        bad = edition(["Cento e cinquenta quilômetros!", "Todos esses quilômetros."])
        reasons = meaning_errors(req, bad, "en", "pt")[0]
        self.assertIn("p1s1", reasons)
        self.assertIn("p1s2", reasons)
        good = edition(["Cem milhas!", "Todas essas milhas."])
        self.assertFalse(meaning_errors(req, good, "en", "pt"))

    def test_portuguese_time_and_foreign_front_matter(self):
        from catalog_translation_validation import plain_time_interval, portuguese_copy_candidate
        self.assertTrue(plain_time_interval("only three days ago", "três dias atrás", "en", "pt"))
        self.assertFalse(plain_time_interval("only three days ago", "há apenas três dias", "en", "pt"))
        note = "Esta edição em português já está disponível para todos os leitores."
        self.assertFalse(portuguese_copy_candidate(note, note, "es", "pt"))
        copied = "El hombre que vivía con su hermano en Madrid regresó ayer."
        self.assertIn(0, context_candidates(source_request(edition([copied])), edition([copied]), "es", "pt"))


    def test_acceptance_and_real_omissions(self):
        from catalog_translation_validation import acceptance_errors, coverage_errors
        from catalog_boundaries import refine

        lines = {
            "pt": "O gato dormia na cama.",
            "en": "The cat slept on the bed.",
            "de": "Die Katze schlief auf dem Bett.",
            "fr": "Le chat dormait sur le lit.",
            "es": "El gato dormía en la cama.",
            "it": "Il gatto dormiva sul letto.",
            "ar": "نَامَتِ الْقِطَّةُ عَلَى السَّرِيرِ.",
            "ko": "고양이는 침대에서 잤다.",
            "ja": "猫はベッドの上で眠った。",
        }
        self.assertEqual(set(lines), set(LANGS))
        for src, tgt in itertools.permutations(lines, 2):
            with self.subTest(src=src, tgt=tgt), patch(
                "catalog_translation_validation.request_review", side_effect=AssertionError
            ):
                req = refine(source_request(edition([lines[src]])), lines[src], src)
                ans = edition([lines[tgt]])
                self.assertEqual(acceptance_errors(req, ans, src, tgt), {})
                self.assertEqual(ans.paragraphs[0].sentences[0].target, lines[tgt])
                self.assertIn(0, coverage_errors(req, edition(["…"]), src, tgt))

    def test_japanese_length_and_direction(self):
        from catalog_translation_validation import coverage_errors, passage_candidates

        en = ("At the end of a very long day the little boy opened the door to the house "
              "and saw his older sister sitting quietly by the window with a book in her hands.")
        ja = "長い一日の終わりに少年が家の扉を開けると姉が本を手に窓辺に静かに座っているのが見えた。"
        req = source_request(edition([en]))
        self.assertFalse(coverage_errors(req, edition([ja]), "en", "ja"))
        self.assertFalse(passage_candidates(req, edition([ja])))
        self.assertIn("truncation", coverage_errors(req, edition(["少年。"]), "en", "ja")[0])
        note = "This file is encoded in Japanese. Your computer must be Japanese-capable to read it."
        req = source_request(edition([note]))
        self.assertFalse(coverage_errors(req, edition([note]), "ja", "en"))
        self.assertIn(0, coverage_errors(req, edition(["このファイルは日本語でエンコードされています。"]), "ja", "en"))

    def test_recency_and_role_labels(self):
        from catalog_translation_validation import meaning_slots, plain_time_interval, coverage_errors
        for lang, recent, plain, line in [
            ("pt", "há apenas três dias", "há três dias", "REI: Volte!"),
            ("ja", "ほんの三日前に", "三日前に", "王：戻れ！"),
            ("ar", "قبل ثلاثة أيام فقط", "قبل ثلاثة أيام", "الملك: ارجع!"),
            ("ko", "불과 사흘 전", "삼 일 전", "왕: 돌아와!"),
        ]:
            with self.subTest(lang=lang):
                req = source_request(edition([recent]))
                self.assertTrue(meaning_slots(req, lang))
                self.assertTrue(plain_time_interval("only three days ago", plain, "en", lang))
                self.assertFalse(plain_time_interval("only three days ago", recent, "en", lang))
                req = source_request(edition([line]))
                self.assertIn(0, coverage_errors(req, edition(["Return!"]), lang, "en"))
                self.assertFalse(coverage_errors(req, edition(["KING: Return!"]), lang, "en"))
                self.assertFalse(coverage_errors(source_request(edition(["KING: Return!"])), edition([line]), "en", lang))

    def test_native_questions_and_punctuation(self):
        from catalog_translation_validation import lexical_words
        self.assertEqual(lexical_words("كِتَابٌ"), ("كتاب",))
        self.assertEqual(punctuation_patch(["（甲", "）"], ["（乙）", "）"], "ja"), {0: "（乙"})
        for lang, line in [("ja", "「どこへ行く？」"), ("ar", "«أين تذهب؟»"), ("ko", "“어디 가니?”")]:
            with self.subTest(lang=lang):
                self.assertEqual(context_candidates(source_request(edition([line])), edition(["You go."]), lang, "en"), {0})

    def test_borrowed_name_does_not_excuse_copy(self):
        from catalog_translation_validation import coverage_errors

        source = "Alice는 오늘 아침 친구와 함께 기차를 타고 서울에 도착했다."
        req = source_request(edition([source]))
        self.assertIn(0, coverage_errors(req, edition([source]), "ko", "en"))
        self.assertFalse(coverage_errors(req, edition(["Alice arrived in Seoul by train with a friend this morning."]), "ko", "en"))
