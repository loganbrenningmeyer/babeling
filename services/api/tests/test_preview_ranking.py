import unittest

from babeling_nlp.preview_ranking import rank


def entry(lemma, pos, *glosses):
    return {
        "lemma": lemma,
        "pos": pos,
        "gloss_lang": "en",
        "direct": True,
        "ipa": None,
        "form_ipa": None,
        "senses": [
            {"id": f"{lemma}:{pos}:{i}", "gloss": g} for i, g in enumerate(glosses)
        ],
    }


class PreviewRankingTest(unittest.TestCase):
    def test_same_spelling_different_roles(self):
        entries = [
            entry("rapide", "noun", "river rapid", "express train"),
            entry("rapide", "adv", "quickly"),
            entry("rapide", "adj", "fast, rapid"),
        ]
        adj = rank(entries, ("ADJ", "rapide"), [("swift", "ADJ", "swift")], "en")
        self.assertEqual(adj["visible"], 1)
        self.assertEqual(adj["meanings"][0]["gloss"], "fast, rapid")
        self.assertEqual(len(adj["meanings"]), 4)
        noun = rank(entries, ("NOUN", "rapide"), [], "en")
        self.assertEqual(noun["visible"], 2)
        self.assertEqual([m["pos"] for m in noun["meanings"][:2]], ["noun", "noun"])

    def test_aligned_lemma_breaks_sense_tie_only_in_matching_language(self):
        entries = [entry("vol", "noun", "flight", "stealing, theft, robbery")]
        aligned = [("thefts", "NOUN", "theft")]
        preview = rank(entries, ("NOUN", "vol"), aligned, "en")
        self.assertEqual(preview["visible"], 1)
        self.assertIn("theft", preview["meanings"][0]["gloss"])
        fallback = rank(entries, ("NOUN", "vol"), aligned, "de")
        self.assertEqual(fallback["visible"], 2)
        self.assertEqual(fallback["meanings"][0]["gloss"], "flight")

    def test_inflection_usage_and_unmatched_tags(self):
        entries = [entry("suivre", "verb", "follow"), entry("être", "verb", "be")]
        self.assertEqual(
            rank(entries, ("AUX", "être"), [], "en")["meanings"][0]["lemma"], "être"
        )
        entries[0]["senses"][0]["tags"] = ["rare"]
        preview = rank(entries, ("", ""), [], "en")
        self.assertEqual(preview["visible"], 2)
        self.assertEqual(preview["meanings"][0]["lemma"], "être")
        mismatch = rank(
            [
                entry("voyons", "intj", "really", "yeah right"),
                entry("voir", "verb", "to see"),
            ],
            ("PROPN", "voyons"),
            [("Come", "VERB", "come"), ("now", "ADV", "now")],
            "en",
        )
        self.assertEqual(mismatch["visible"], 2)
        self.assertEqual(mismatch["meanings"][1]["lemma"], "voir")

    def test_direct_pronoun_overrides_paradigm_lemma(self):
        linked = entry("lui", "pron", "him, he, it")
        linked["direct"] = False
        direct = entry("elles", "pron", "they (female)")
        aligned = [("They", "PRON", "they")]
        source = ("PRON", "lui")
        preview = rank(
            [linked, direct, entry("elle", "noun", "a woman")], source, aligned, "en"
        )
        self.assertEqual(preview["visible"], 1)
        self.assertEqual([m["lemma"] for m in preview["meanings"]], ["elles", "elle"])
        self.assertEqual(
            rank([linked], source, aligned, "en")["meanings"][0]["lemma"], "lui"
        )

    def test_pronoun_translation_uses_surface_and_exact_gloss(self):
        entries = [entry("x", "pron", "he", "when they leave", "they (plural)")]
        preview = rank(entries, ("PRON", "x"), [("They", "PRON", "he")], "en")
        self.assertEqual(preview["meanings"][0]["gloss"], "they (plural)")
        self.assertEqual(preview["visible"], 1)

    def test_qualified_glosses_stay_distinct_but_paraphrases_collapse(self):
        noun = entry("père", "noun", "father (parent)", "father (clergyman)")
        self.assertEqual(
            rank([noun], ("NOUN", "père"), [("father", "NOUN", "father")], "en")[
                "visible"
            ],
            2,
        )
        verb = entry(
            "sembler",
            "verb",
            "to seem, to resemble, to look like",
            "to appear, to seem, to look",
        )
        card = rank([verb], ("VERB", "sembler"), [("seemed", "VERB", "seem")], "en")
        self.assertEqual(card["visible"], 1)
        self.assertEqual(len(card["meanings"]), 2)

    def test_roles_and_alignment(self):
        pron = entry("qui", "pron", "who, whom", "who, which, that")
        pron["senses"][1]["tags"] = ["relative"]
        card = rank([pron], ("PRON", "qui", "relative"), [("who", "PRON", "who")], "en")
        self.assertEqual(card["meanings"][0]["gloss"], "who, which, that")
        self.assertEqual(card["visible"], 1)
        verb = entry(
            "avoir",
            "verb",
            "to have",
            "to have (to), must",
            "used to form compound tenses",
        )
        for sense in verb["senses"][1:]:
            sense["tags"] = ["auxiliary"]
        card = rank(
            [verb], ("AUX", "avoir", "compound"), [("had", "AUX", "have")], "en"
        )
        self.assertEqual(card["meanings"][0]["gloss"], "used to form compound tenses")
        prep = entry("dès", "prep", "Audio (France): (file)", "from")
        self.assertEqual(len(rank([prep], ("ADP", "dès"), [], "en")["meanings"]), 1)


class PreloadTest(unittest.TestCase):
    def test_startup_and_reader_share_cached_models(self):
        from unittest.mock import patch
        from babeling_nlp import preview_ranking as ranking

        ranking._pipeline.cache_clear()
        self.addCleanup(ranking._pipeline.cache_clear)
        with patch.object(ranking.spacy, "load") as load:
            count, _ = ranking.preload_pipelines()
            self.assertEqual(count, len(ranking.NLP_LANGS))
            for language in ranking.NLP_LANGS:
                ranking.tag(language, [], [])
            self.assertEqual(load.call_count, count)

    def test_missing_language_does_not_block_other_languages(self):
        from unittest.mock import patch
        from babeling_nlp import preview_ranking as ranking

        ranking._pipeline.cache_clear()
        self.addCleanup(ranking._pipeline.cache_clear)
        def load(name, **kwargs):
            if name == ranking.NLP_LANGS["fr"]:
                raise OSError("missing model")
            return object()
        with patch.object(ranking.spacy, "load", side_effect=load), self.assertLogs(ranking.__name__):
            count, _ = ranking.preload_pipelines()
            self.assertEqual(count, len(ranking.NLP_LANGS) - 1)
            self.assertEqual(ranking.tag("fr", ["mot"], [""]), [("", "")])
