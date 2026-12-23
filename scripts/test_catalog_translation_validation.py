import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from build_catalog import collect_batch, edition_path, save
from catalog_translation_validation import coverage_errors
from repair_catalog import source_request, TranslationResponsePayload


def edition(lines):
    return TranslationResponsePayload.model_validate({"paragraphs": [
        {"par_id": 0, "sentences": [{"sent_id": i, "target": text} for i, text in enumerate(lines)]}
    ]})


class ValidationTest(unittest.TestCase):
    def test_deliberate_vocative_tail(self):
        req = source_request(edition(["Mrs. Spencer says—oh, Mr. Cuthbert!", "Oh, Mr. Cuthbert!!"]))
        target = edition(["La señora Spencer dice... ¡Oh, señor Cuthbert!", "¡¡Oh, señor Cuthbert!!"])
        self.assertFalse(coverage_errors(req, target, "en", "es"))

    def test_fragment_boundaries(self):
        from catalog_boundaries import refine
        for lang, parts, expected in [
            ("es", ["En 272 ant.", "de J. C.", "Después."], ["En 272 ant. de J. C.", "Después."]),
            ("es", ["Pasen VV.", "RR.", "por aquí."], ["Pasen VV. RR. por aquí."]),
            ("es", ["El servidor de V.", "E., dijo."], ["El servidor de V. E., dijo."]),
            ("de", ["Verstehst", "du?", "Ja."], ["Verstehst du?", "Ja."]),
            ("fr", ["Que dit", "Votre Altesse?"], ["Que dit Votre Altesse?"]),
            ("en", ["Really? ’", "Tis true."], ["Really?", "’Tis true."]),
            ("de", ["Ich.", "Sie?"], ["Ich.", "Sie?"]),
        ]:
            req = refine(source_request(edition(parts)), " ".join(parts).replace("’ Tis", "’Tis"), lang)
            self.assertEqual([s.source for s in req.paragraphs[0].sentences], expected)

    def test_wrong_draft_cannot_authorize_rewrite(self):
        import catalog_translation_validation as v
        self.assertTrue(v.withdrawn_claim("The question is preserved; no coverage error."))
        claim = dict(contradiction=True, excerpt="Ihr", evidence="Wrong possessive.")
        passage = {"p1s1": ["my book", "mein Buch"]}
        with patch.object(v, "request_review", side_effect=[
                claim, dict(contradiction=False, evidence="", excerpt="")]) as call:
            self.assertEqual(v.confirmed_finding(passage, "p1s1", "en", "de", "Wrong"), "")
            self.assertEqual(call.call_count, 2)
        with patch.object(v, "request_review", return_value=claim):
            with self.assertRaisesRegex(ValueError, "absent"):
                v.confirmed_finding(passage, "p1s1", "en", "de", "Wrong")

    def test_suspicious_coverage_triggers_context_review(self):
        import catalog_translation_validation as v
        req = source_request(edition(["Yes.", "Why are you looking at me like that?", "Now?"]))
        self.assertEqual(set(v.passage_candidates(req, edition(["Ja.", "U", "Jetzt?"]))),
                         {"p1s1", "p1s2", "p1s3"})

    def test_boundary_continuations(self):
        from catalog_boundaries import refine
        for lang, parts in [("es", ["¿Le gusta a V.", "la casa?"]),
                            ("de", ["DES XX.", "JAHRHUNDERTS"]),
                            ("es", ["¡", "Esos también!"])]:
            req = refine(source_request(edition(parts)), " ".join(parts).replace("’ Tis", "’Tis"), lang)
            self.assertEqual([s.source for s in req.paragraphs[0].sentences], [" ".join(parts)])

    def test_displacement_and_isolated_blank(self):
        from repair_catalog import sentence_repair_scope
        req = source_request(edition(["One.", "Look!", "he whispered softly.", "Just look!"]))
        findings = {0: "p1s4: Blank translation: restore this source slot."}
        draft = edition(["Uno.", "¡Mira! susurró suavemente.", "¡Solo mira!", ""])
        self.assertEqual(sentence_repair_scope(req, draft, findings), {0: {1, 2, 3}})
        draft = edition(["Uno.", "¡Mira!", "susurró en voz baja.", ""])
        self.assertEqual(sentence_repair_scope(req, draft, findings), {0: {3}})

    def test_preserved_material_and_ordinary_copy(self):
        cipher = "a b c d e f g h i j k l m n o p q r s t u v w x y z"
        for parts in [[cipher], ["{27} Me dicas vriardâ de jorpoy, bus ne sino braco.", "– Proverbe bohémien."]]:
            self.assertFalse(coverage_errors(source_request(edition(parts)), edition(parts), "fr", "de"))
        clues = ["‘You,’ ‘your,’ ‘your,’ ‘life,’ ‘reason,’ ‘value,’ ‘keep away,’ ‘from the.’"]
        self.assertFalse(coverage_errors(source_request(edition(clues)), edition(clues), "en", "es"))
        prose = ["“You have seen the house and you know what is in it.”"]
        self.assertIn("repeats", coverage_errors(source_request(edition(prose)), edition(prose), "en", "de")[0])

    def test_repetition_and_retracted_claim(self):
        from catalog_translation_validation import withdrawn_claim
        src = source_request(edition(["dit-il, où allons-nous?", "où allons-nous?"]))
        tgt = edition(["Dijo. ¿Adónde vamos?", "¿Adónde vamos?"])
        self.assertFalse(coverage_errors(src, tgt))
        src.paragraphs[0].sentences[1].source = "Où êtes-vous?"
        self.assertIn("ends with", coverage_errors(src, tgt)[0])
        self.assertTrue(withdrawn_claim("Natural wording. No coverage error."))
        self.assertFalse(withdrawn_claim("No coverage error here, but the next clause is missing."))

    def test_nonblank_punctuation_slot(self):
        source = source_request(edition(["«"]))
        self.assertIn("Empty translation slot", coverage_errors(source, edition([""]))[0])
        self.assertFalse(coverage_errors(source, edition(["—"])))

    def test_prompt_policy_block_requires_manual_review(self):
        import httpx
        from openai import BadRequestError
        from build_catalog import review_reason

        response = httpx.Response(400, request=httpx.Request("POST", "https://example.org"))
        body = {"code": "invalid_prompt"}
        blocked = BadRequestError("Your prompt was flagged as potentially violating our usage policy.",
                                  response=response, body=body)
        self.assertIn("Manual review", review_reason(blocked))
        with self.assertRaises(BadRequestError):
            review_reason(BadRequestError("Malformed prompt", response=response, body=body))

    def test_blocked_review_is_local_to_one_page(self):
        import httpx
        from openai import BadRequestError
        source = source_request(edition(["Hello"]))
        job = SimpleNamespace(output_file_id="file")
        api = Mock()
        body = {"status":"completed", "output":[{"content":[{"type":"output_text","text":'{"p1s1":"Bonjour"}'}]}]}
        api.files.content.return_value.text = "\n".join(json.dumps({
            "custom_id":f"{i}:fr","response":{"status_code":200,"body":body}}) for i in range(2))
        error = BadRequestError("Request blocked.", response=httpx.Response(
            400, request=httpx.Request("POST","https://example.org")), body={"code":"invalid_response"})
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            save(out/"manifest.json", {"source":"en"})
            with patch("build_catalog.acceptance_errors", side_effect=[error,{}]) as review:
                for _ in range(2):
                    held = collect_batch(api, job, [[0,"fr"],[1,"fr"]], [source,source], out, keep_holds=True)
                    self.assertEqual(set(held), {(0,"fr")})
                self.assertEqual(review.call_count,2)
            self.assertTrue(edition_path(out,1,"fr").exists())
            self.assertFalse(edition_path(out,0,"fr").exists())
            self.assertTrue((out/".translation-review/00001-fr.json").exists())

    def test_participant_requires_confirmation(self):
        import catalog_translation_validation as validator
        source = source_request(edition(["Ton autre amie est là."]))
        target = edition(["Dein anderer Freund, der Mond, ist da."])
        claim = {"key": "p1s1", "excerpt": "Freund", "evidence": "gender mismatch"}
        with patch.object(validator, "role_slots", return_value={(0, 0)}), \
             patch.object(validator, "request_review", return_value={"errors": [claim]}), \
             patch.object(validator, "confirmed_finding", side_effect=[None, "verified"]):
            self.assertFalse(validator.referent_errors(source, target, "fr", "de"))
            self.assertIn("verified", validator.referent_errors(source, target, "fr", "de")[0])

    def test_passage_candidates(self):
        from catalog_translation_validation import passage_candidates
        def scan(left, right):
            return passage_candidates(source_request(edition(left)), edition(right))
        a = "uno dos tres cuatro cinco seis"
        b = "siete ocho nueve diez once doce"
        line = a + " " + b
        self.assertEqual(scan(["one"], [line+" "+line]), {"p1s1"})
        self.assertEqual(scan(["one", "two", "three"], [line, a, b]), {"p1s1","p1s2","p1s3"})
        self.assertFalse(scan([line, line], [line, line]))
        self.assertTrue(scan(["no"], ["non non non non non non non non non non non non"]))
        self.assertEqual(scan([line,"end"], ["fin",line]), {"p1s1","p1s2"})
        self.assertFalse(scan([line,"end"], [line,"fin"]))
        self.assertEqual(scan(["allá se precian casados"], ["allá se precian casados là si vantano i mariti"]), {"p1s1"})

    def test_cross_page_narration_needs_corroboration(self):
        from catalog_quotation_scope import mapped_span_patch
        source = ["“I waited.", "‘Go,’ I thought.", "I walked on."]
        target = ["«Esperé.", "‘Ve’, pensé.»", "Seguí caminando."]
        self.assertEqual(mapped_span_patch(source, target, "en", "es", "“My walk continued."),
                         {1: "‘Ve’, pensé."})
        for following in ("", "The narrator returned.", "“Yes,” said the other man."):
            self.assertFalse(mapped_span_patch(source, target, "en", "es", following))
        self.assertFalse(mapped_span_patch(source[:2]+["I walked on.”"], target, "en", "es"))

    def test_same_style_inner_quotes_require_surplus_outer_close(self):
        from catalog_quotation_scope import mapped_span_patch
        source = ["“Listen.", "‘Look!", "See!’", "Ready?”"]
        target = ["«Escucha.»", "«¡Mira!", "¡Ve!»", "¿Listo?»"]
        self.assertEqual(mapped_span_patch(source, target, "en", "es"),
                         {0: "«Escucha.", 1: "“¡Mira!", 2: "¡Ve!”"})
        target[0] = "«Escucha."
        self.assertFalse(mapped_span_patch(source, target, "en", "es"))

    def test_echo_question_punctuation_is_checked_locally(self):
        from catalog_translation_validation import review_duplicate_pairs
        req = source_request(edition(["—No.", "—¿No?", "—¡No!"]))
        with patch("catalog_translation_validation.request_review") as review:
            self.assertFalse(review_duplicate_pairs(req, edition(["No.", "No?", "No!"]), "es", "en"))
            review.assert_not_called()

    def test_separator_only_repair_keeps_neighbor_and_skips_generation(self):
        from repair_catalog import retranslate
        req = source_request(edition(["—", "Pourquoi?"]))
        original = edition(["Why?", "Why?"])
        with patch("repair_catalog.luna_translation.translate_segmented") as generate:
            result = retranslate(req, original, coverage_errors(req, original), "fr", "en")
            generate.assert_not_called()
            self.assertEqual(result, edition(["—", "Why?"]))

    def test_retry_preserves_restored_key_and_moves_to_new_cluster(self):
        from repair_catalog import retranslate
        req = source_request(edition(["One.", "Two.", "Three.", "Four."]))
        original = edition(["Due.", "Due.", "Quattro.", "Quattro."])
        received = []
        def translate(subset, instructions):
            ids = [s.sent_id for s in subset.paragraphs[0].sentences]
            received.append(ids)
            draft = original.model_copy(deep=True)
            draft.paragraphs[0].sentences = [draft.paragraphs[0].sentences[i] for i in ids]
            for sentence in draft.paragraphs[0].sentences:
                sentence.target = {0: "Uno.", 2: "Tre."}[sentence.sent_id]
            return draft
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=translate), \
                patch("repair_catalog.review_duplicate_pairs", side_effect=[{0: "p1s3: Three is missing."}, {}]), \
                patch("repair_catalog.review_repair", return_value={}):
            result = retranslate(req, original, {0: "p1s1: One is missing."}, "en", "it")
        self.assertEqual(received, [[0], [2]])
        self.assertEqual(result, edition(["Uno.", "Due.", "Tre.", "Quattro."]))

    def test_partial_reply_retries_only_blank_sentence(self):
        from repair_catalog import luna_translation, retranslate
        req = source_request(edition(["The door opened.", "She left."]))
        old = edition([".", "."])
        valid = edition(["Elle partit."])
        valid.paragraphs[0].sentences[0].sent_id = 1
        exc = luna_translation.BlankTranslationSlots({"p1s1": "La porte s’ouvrit.", "p1s2": ""}, ["p1s2"])
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=[exc, valid]) as generate, \
                patch("repair_catalog.review_repair", return_value={}):
            result = retranslate(req, old, {0: "Missing words."}, "en", "fr")
        self.assertEqual(result, edition(["La porte s’ouvrit.", "Elle partit."]))
        self.assertEqual([s.sent_id for s in generate.call_args.args[0].paragraphs[0].sentences], [1])

    def test_distinctive_clause_is_a_review_candidate_and_scope_is_local(self):
        from catalog_translation_validation import overlap_candidates
        from repair_catalog import sentence_repair_scope
        req = source_request(edition(["La rivière monte.", "Elle nous arrive aux genoux.", "Un bruit."]))
        draft = edition(["The river is rising; it already reaches up to our knees.",
                         "The water already reaches up to our knees!", "A noise."])
        self.assertEqual(overlap_candidates(req, draft), {0})
        self.assertEqual(sentence_repair_scope(req, draft, {0: "p1s1: The clause is duplicated."}), {0: {0}})

    def test_confirmed_cluster_expands_only_consecutive_equal_targets(self):
        from repair_catalog import sentence_repair_scope
        req = source_request(edition(["One.", "Two.", "Three.", "Four."]))
        draft = edition(["Un deux trois."] * 3 + ["Quatre."])
        self.assertEqual(sentence_repair_scope(req, draft, {0: "p1s1: Extra clauses."}), {0: {0,1,2}})

    def test_parenthetical_aside_can_follow_a_moved_closer(self):
        from catalog_quotation_scope import early_closes
        self.assertFalse(early_closes(["«Ascolta.", "» (Una pausa.) «Ancora."],
                                     ["“Listen.”", "(A pause.) “Again."], "it", "en"))

    def test_rendering_only_the_inner_voice_does_not_close_the_narrator(self):
        from catalog_quotation_scope import early_closes
        source = ["“‘Farewell,’", "I followed him."]
        self.assertFalse(early_closes(source, ["« Adieu. »", "Je le suivis."], "en", "fr"))
        self.assertTrue(early_closes(source, ["« “Adieu.” »", "Je le suivis."], "en", "fr"))

    def test_dash_led_outer_speech_can_contain_a_quoted_proverb(self):
        from catalog_quotation_scope import explicit_scope_patch
        source = ["“They say ‘Welcome.’", "Come!”", "He left."]
        target = ["—Dicen «Bienvenido».", "¡Ven!»", "Se fue."]
        self.assertEqual(explicit_scope_patch(source, target, "en", "es"), {1: "¡Ven!"})
        self.assertFalse(explicit_scope_patch(source, [target[0], "¡Ven!", target[2]], "en", "es"))

    def test_a_second_attributed_turn_uses_the_existing_dash_convention(self):
        from catalog_quotation_scope import explicit_scope_patch
        source = ["“Wait,” he said.", "“Listen.", "Come tomorrow.”"]
        target = ["—Espera —dijo.", "Escucha.»", "Ven mañana.»"]
        self.assertEqual(explicit_scope_patch(source, target, "en", "es"), {1: "—Escucha.", 2: "Ven mañana."})

    def test_review_key_in_translated_prose_is_rejected(self):
        req = source_request(edition(["Come back."]))
        for lang in ("en", "es", "fr", "it", "de"):
            with self.subTest(lang=lang):
                self.assertIn("internal sentence identifier",
                              coverage_errors(req, edition(["p5s1: revise this."]), "en", lang)[0])
        literal = source_request(edition(["p5s1."]))
        self.assertFalse(coverage_errors(literal, edition(["p5s1."])))

    def test_short_invocation_may_repeat_with_elided_subject(self):
        from catalog_translation_validation import attributed_echo
        self.assertTrue(attributed_echo("Dio te ne liberi!", "Te ne liberi!", "ripetè il Gatto.", "it"))
        self.assertFalse(attributed_echo("Never say that!", "Say that!", "repeated the Cat.", "en"))

    def test_attribution_with_two_adjacent_closers(self):
        from catalog_quotation_scope import doubled_attribution_close
        original = ["— Te ne liberi!", "— ripetè il Gatto."]
        self.assertEqual(doubled_attribution_close(original, ["“Heaven forbid!”", "” repeated the Cat."],
                                                  "it", "en"), {1: "repeated the Cat."})
        self.assertFalse(doubled_attribution_close(original, ["“Heaven forbid!”", "repeated the Cat."],
                                                 "it", "en"))

    def test_meaning_review_trigger_is_available_in_each_source_language(self):
        from catalog_translation_validation import meaning_slots
        for lang, text in {"en": "while alive", "de": "bei lebendigem Leib", "fr": "tout vif",
                           "it": "ancora vivo", "es": "aún vivo"}.items():
            self.assertIn((0, 0), meaning_slots(source_request(edition([text])), lang))

    def test_severe_omission_and_pagination_control(self):
        req = source_request(edition(["the duke challenged him " * 12]))
        self.assertIn("truncation", coverage_errors(req, edition(["No need."]))[0])
        self.assertFalse(coverage_errors(source_request(edition(["[pg!118] —"])), edition(["—"])))

    @patch("repair_catalog.review_repair", return_value={})
    def test_hold_and_then_accept_repaired_batch(self, review):
        source = source_request(edition(["He went home.", "They walked there together."]))
        body = {"status": "completed", "output": [{"content": [{"type": "output_text", "text":
                json.dumps({"p1s1": "Il est rentré.", "p1s2": "»"})}]}]}
        api = Mock()
        api.files.content.return_value.text = json.dumps({"custom_id": "0:fr", "response": {"status_code": 200, "body": body}})
        job = SimpleNamespace(output_file_id="file")
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            save(out/"manifest.json", {"source": "en"})
            with patch('repair_catalog.luna_translation.translate_segmented', return_value=edition(["Il est rentré.", "»"])) as call:
                self.assertIn((0, "fr"), collect_batch(api, job, [[0, "fr"]], [source], out))
                self.assertEqual(call.call_count, 2)
                self.assertFalse(edition_path(out, 0, "fr").exists())
            with patch('repair_catalog.luna_translation.translate_segmented',
                       return_value=edition(["Il est rentré.", "Ils y sont allés ensemble."])) as call:
                self.assertFalse(collect_batch(api, job, [[0,"fr"]], [source], out))
                self.assertTrue(edition_path(out, 0, "fr").exists())
                collect_batch(api, job, [[0,"fr"]], [source], out)
                self.assertEqual(call.call_count, 1)

    def test_french_split_rejoins_only_an_attached_hyphen(self):
        from binaryalign.tokenization import Segmenter
        from types import SimpleNamespace
        segmenter = Segmenter.__new__(Segmenter)
        def split(text, boundary):
            segmenter.nlp = lambda _: SimpleNamespace(sents=[
                SimpleNamespace(text=text[:boundary], start_char=0),
                SimpleNamespace(text=text[boundary:], start_char=boundary)])
            segmenter.nlp.lang = "fr"
            return segmenter.split_sents(text)
        self.assertEqual(split("Méfiez-vous !", 6), ["Méfiez-vous !"])
        self.assertEqual(split("Attention. -vous", 11), ["Attention.", "-vous"])

    def test_upload_pagination_preserves_text_for_sentence_repair(self):
        from binaryalign.tokenization import Segmenter
        segmenter = Segmenter.__new__(Segmenter)
        text = "Heading\r\n\r\nNeuvil. . . Puis;  encore.\r\nAnother verse."
        self.assertEqual(segmenter.split_pages(text), [text.replace("\r\n", "\n")])
        self.assertEqual(segmenter.split_pages("First.\n\nSecond.\n\nThird.", max_chars=10),
                         ["First.\n\nSecond.", "Third."])

    def test_large_catalog_page_uses_source_slices(self):
        from binaryalign.tokenization import Segmenter
        from build_catalog import catalog_pages
        segmenter = Segmenter.__new__(Segmenter)
        sentence = "Neuvil. . . puis;  encore!"
        paragraph = "  ".join([sentence] * 9)
        def sentences(window):
            return [piece.strip() for piece in re.findall(r"[^!]+!?|!", window) if piece.strip()]
        with patch("build_catalog.PAGE_CHARS", 39), patch.object(segmenter, "split_sents", side_effect=sentences):
            pages = list(catalog_pages(paragraph, segmenter))
            self.assertEqual("  ".join(pages), paragraph)
            self.assertTrue(all(page.endswith("encore!") for page in pages))
            self.assertEqual("".join(catalog_pages("x" * 500, segmenter)), "x" * 500)

    def test_punctuation_repairs_keep_neighboring_sentences_and_layout(self):
        from binaryalign.tokenization.segmenter import _repair_sentence_starts
        # | marks a model start. Expected strings also specify the entire
        # neighboring sentence, so moving an error to the next word fails.
        cases = [
            ("fr", "Avant. |Celui|-|ci arrive. |Après.", "Avant. |Celui-ci arrive. |Après.", None),
            ("fr", "Attention. |-vous", "Attention. |-vous", None),
            ("en", "Re|‑|enter Juliet. |Exit.", "Re‑enter Juliet. |Exit.", None),
            ("it", "Credo ch|’|io torni. |Forse.", "Credo ch’io torni. |Forse.", None),
            ("en", "‘Yes.’ |I left.", "‘Yes.’ |I left.", None),
            ("fr", "Les canons;  |formaient un tout. |Puis…", "Les canons;  formaient un tout. |Puis…", None),
            ("de", "Ein Vers, |Ein zweiter. |Ende.", "Ein Vers, Ein zweiter. |Ende.", None),
            ("de", "Ein Vers,\n|Ein zweiter.", "Ein Vers,\n|Ein zweiter.", None),
            ("en", "One;\n\n|Two", "One;\n\n|Two", None),
            ("it", "Sono due specie: |vi sono quelle rosse. |Fine.", "Sono due specie: vi sono quelle rosse. |Fine.", "Sono"),
            ("it", "Tipo di testo: |prosa", "Tipo di testo: |prosa", None),
            ("it", "Disse: |«Vieni.»", "Disse: |«Vieni.»", "Disse"),
            ("it", "Disse:\n|vieni.", "Disse:\n|vieni.", "Disse"),
            ("fr", "Neuvil. |. |. |Ensuite.", "Neuvil. . . |Ensuite.", None),
            ("fr", "Sous. |. |.sous son toit.", "Sous. . .sous son toit.", None),
            ("fr", "Avant. |. |. |.", "Avant. |. |. |.", None),
            ("fr", "Avant… |Ensuite.", "Avant… |Ensuite.", None),
            ("fr", "« |Qui vient ? |»", "« Qui vient ? »", None),
            ("fr", "— |Je viens. |Il part.", "— Je viens. |Il part.", None),
            ("fr", "—\n|Je viens.", "—\n|Je viens.", None),
            ("de", "Er ging. |»Sie bleibt.«", "Er ging. |»Sie bleibt.«", None),
            ("es", "Antes. |¡|Ay! |Después.", "Antes. |¡Ay! |Después.", None),
            ("es", "Antes. |¿|Vienes?", "Antes. |¿Vienes?", None),
            ("es", "¡Hola! |—Ven.", "¡Hola! |—Ven.", None),
        ]
        def offsets(marked):
            from itertools import accumulate
            return [0, *list(accumulate(map(len, marked.split("|"))))[:-1]]

        for lang, model, expected, verb in cases:
            with self.subTest(model=model):
                text = model.replace("|", "")
                self.assertEqual(text, expected.replace("|", ""))
                actual = _repair_sentence_starts(text, offsets(model), lang,
                                                 [] if verb is None else [text.index(verb)])
                self.assertEqual(actual, offsets(expected))

    def test_copied_prose_and_target_language_boilerplate(self):
        text = "The poor little thing sobbed again and they went on for some while in silence."
        req = source_request(edition([text]))
        self.assertIn("source-language", coverage_errors(req, edition([text]), "en", "de")[0])
        self.assertEqual(coverage_errors(req, edition([text]), "de", "en"), {})

    def test_moved_name_and_correct_slot(self):
        req = source_request(edition(["He visits daily.", "He is Godfrey Norton."]))
        self.assertIn("Godfrey Norton", coverage_errors(req, edition(
            ["Godfrey Norton viene diariamente.", "Es él."]))[0])
        self.assertFalse(coverage_errors(req, edition(["Viene diariamente.", "Es Godfrey Norton."])))

    def test_short_duplicates_across_paragraphs_require_contextual_confirmation(self):
        from catalog_translation_validation import acceptance_errors, duplicate_pairs
        source = edition(["GWENDOLEN."])
        target = edition(["Je m’en doutais."])
        for text, line in ((source, "I thought so."), (target, "Je m’en doutais.")):
            paragraph = edition([line]).paragraphs[0]
            paragraph.par_id = 1
            text.paragraphs.append(paragraph)
        req = source_request(source)
        self.assertEqual(list(duplicate_pairs(req, target)), [((0, 0), (1, 0))])
        keep = {"action": "keep", "evidence": "Correct dialogue."}
        repair = {"action": "repair", "evidence": "Missing speaker label."}
        with patch("catalog_translation_validation.request_review",
                   side_effect=[{"p1s1": repair, "p2s1": keep},
                                {"contradiction": True, "evidence": "Missing speaker label."}]) as review:
            self.assertEqual(acceptance_errors(req, target, "en", "fr"), {0: "p1s1: Missing speaker label."})
            self.assertEqual(review.call_count, 2)
            self.assertEqual(review.call_args_list[0].args[2]["required"], ["p1s1", "p2s1"])

    def test_overlapping_duplicates_get_separate_complete_verdicts(self):
        from catalog_translation_validation import review_duplicate_pairs
        req = source_request(edition(["Christine falls silent.", "Nothing!", "Nothing?"]))
        target = edition(["Rien !", "Rien !", "Rien ?"])
        keep = {"action": "keep", "evidence": "Correct exclamation or echo."}
        with patch("catalog_translation_validation.request_review", side_effect=[
                {"p1s1": {"action": "repair", "evidence": "Lost Christine."}, "p1s2": keep, "spill": []},
                {"contradiction": True, "evidence": "Lost Christine."},
                {"p1s2": keep, "p1s3": keep, "spill": []}]) as review:
            self.assertEqual(review_duplicate_pairs(req, target, "en", "fr"), {0: "p1s1: Lost Christine."})
            self.assertEqual([c.args[2]["required"] for c in review.call_args_list],
                             [["p1s1", "p1s2", "spill"], ["contradiction", "excerpt", "evidence"], ["p1s2", "p1s3", "spill"]])
        with patch("catalog_translation_validation.request_review", return_value={"p1s1": keep}):
            with self.assertRaisesRegex(ValueError, "verdict"):
                review_duplicate_pairs(req, target, "en", "fr")

    def test_repeated_dialogue_with_an_attached_speaker_label(self):
        req = source_request(edition(["WOYZECK: Immer zu!", "Immer zu!"]))
        self.assertIn("WOYZECK", coverage_errors(req, edition(["Keep going!", "Keep going!"]))[0])
        self.assertFalse(coverage_errors(req, edition(["WOYZECK: Keep going!", "Keep going!"])))
        req = source_request(edition(["I can do it!", "Can do it!"]))
        self.assertFalse(coverage_errors(req, edition(["Je peux le faire !"] * 2)))

    def test_cues_cover_dialogue_and_stage_directions_and_allow_translated_roles(self):
        req = source_request(edition(["ROXANE: Et ceci.", "CYRANO (ravi):", "LE PORTIER: Halte !"]))
        bad = edition(["And this.", "(Delighted):", "THE DOORKEEPER: Halt!"])
        findings = coverage_errors(req, bad, "fr", "en")[0]
        self.assertIn("ROXANE", findings)
        self.assertIn("CYRANO", findings)
        self.assertNotIn("PORTIER", findings)
        self.assertFalse(coverage_errors(req, edition(["Roxane: And this.", "Cyrano (delighted):",
                                                      "THE DOORKEEPER: Halt!"]), "fr", "en"))

    def test_duplicate_repair_cannot_write_other_sentences_in_same_paragraph(self):
        from repair_catalog import retranslate
        req = source_request(edition(["Can’t they?", "Can’t stand them.", "She looked at Tom.",
                                      "They would marry each other."]))
        old = edition(["Non la sopportano?", "Non la sopportano.", "Guardò Tom.", "Si sposerebbero."])
        def replace(subset, instructions):
            self.assertEqual([s.sent_id for s in subset.paragraphs[0].sentences], [1])
            self.assertIn("Si sposerebbero.", instructions)
            draft = old.model_copy(deep=True)
            sentence = draft.paragraphs[0].sentences[1]
            sentence.target = "Non li sopportano."
            draft.paragraphs[0].sentences = [sentence]
            return draft
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=replace), \
                patch("repair_catalog.review_repair", return_value={}), \
                patch("repair_catalog.quotation_errors", return_value={}):
            result = retranslate(req, old, {0: "p1s2: Check the referent."}, "en", "it")
        self.assertEqual([s.target for s in result.paragraphs[0].sentences],
                         ["Non la sopportano?", "Non li sopportano.", "Guardò Tom.", "Si sposerebbero."])

    def test_duplicate_retry_unlocks_only_a_confirmed_spill_neighbor(self):
        from repair_catalog import retranslate
        req = source_request(edition(["Elizabeth spoke.", "Good girl!", "I would be upset.", "Goodbye."]))
        old = edition(["Elisabetta parlò. Brava ragazza!", "Mi dispiacerebbe.", "Mi dispiacerebbe.", "Addio."])
        expected = ["Elisabetta parlò.", "Brava ragazza!", "Mi dispiacerebbe.", "Addio."]
        calls = []
        def replace(subset, instructions):
            ids = [s.sent_id for s in subset.paragraphs[0].sentences]
            calls.append(ids)
            draft = old.model_copy(deep=True)
            draft.paragraphs[0].sentences = [s for s in draft.paragraphs[0].sentences if s.sent_id in ids]
            for sentence in draft.paragraphs[0].sentences:
                sentence.target = expected[sentence.sent_id]
            return draft
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=replace), \
                patch("repair_catalog.review_repair", return_value={}):
            result = retranslate(req, old, {0: "p1s2: Restore the exclamation."}, "en", "it")
        self.assertEqual(calls, [[1], [0, 1]])
        self.assertEqual([s.target for s in result.paragraphs[0].sentences], expected)

    def test_natural_equivalence_and_intentional_repetition(self):
        from catalog_translation_validation import acceptance_errors
        with patch("catalog_translation_validation.request_review", return_value={
                k: {"action": "keep", "evidence": "Both express thanks."} for k in ("p1s1", "p1s2")}) as review:
            for lines in (["Merci.", "Merci."], ["Thanks.", "Thank you."]):
                req = source_request(edition(lines))
                self.assertEqual(acceptance_errors(req, edition(["Merci.", "Merci."]), "en", "fr"), {})
            self.assertEqual(review.call_count, 1)

    def test_overlap_is_reviewed_before_repair(self):
        from catalog_translation_validation import acceptance_errors
        req = source_request(edition(["Then a cry of alarm", "was heard in the distance."]))
        target = edition(["Entonces se oyó un grito muy fuerte y repentino de alarma.", "Se oyó a lo lejos."])
        with patch("catalog_translation_validation.review_repair", return_value={}) as reviewer:
            self.assertEqual(acceptance_errors(req, target, "en", "es"), {})
            reviewer.assert_called_once()

    def test_repair_review_sees_adjacent_paragraphs_and_retries_both(self):
        from repair_catalog import retranslate
        def with_paragraphs(lines):
            return TranslationResponsePayload.model_validate({"paragraphs": [
                {"par_id": i, "sentences": [{"sent_id": 0, "target": line}]} for i, line in enumerate(lines)]})
        req = source_request(with_paragraphs(["and the fury with which he proceeds", "this investigator?"]))
        old = with_paragraphs(["and the fury with which this investigator proceeds", "?"])
        still_bad = with_paragraphs(["and the fury with which this investigator proceeds", "this investigator?"])
        good = with_paragraphs(["and the fury with which he proceeds,", "this investigator?"])
        with patch("repair_catalog.luna_translation.translate_segmented", side_effect=[still_bad, good]) as translate, \
                patch("repair_catalog.review_repair", side_effect=[{0: "Repeated investigator."}, {}]) as review:
            result = retranslate(req, old, {1: "Punctuation."}, "es", "en")
        self.assertEqual(result, good)
        self.assertEqual(len(translate.call_args_list[0].args[0].paragraphs), 2)
        self.assertEqual(review.call_count, 2)

    def test_reviewer_refusal_keeps_page_out_of_alignment(self):
        from catalog_translation_validation import review_repair
        src = source_request(edition(["One sentence."]))
        tgt = edition(["Une phrase."])
        with patch("catalog_translation_validation.luna_translation.client") as client:
            client.return_value.responses.create.return_value = SimpleNamespace(status="incomplete")
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                review_repair(src, tgt, {0}, "en", "fr")

    def test_paid_review_cache_is_text_specific_and_read_only_audit_is_offline(self):
        from repair_catalog import audit_page
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = {"source": "en", "languages": ["en", "es"], "pairs": []}
            src = edition(["Then a cry of alarm", "was heard in the distance."])
            tgt = edition(["Entonces se oyó un grito muy fuerte y repentino de alarma.", "Se oyó a lo lejos."])
            save(edition_path(out, 0, "en"), src.model_dump())
            save(edition_path(out, 0, "es"), tgt.model_dump())
            with patch("repair_catalog.acceptance_errors", return_value={0: "Duplicated clause."}) as review:
                self.assertFalse(audit_page(out, manifest, 0, True, {}).translations)
                review.assert_not_called()
                for _ in range(2):
                    page = audit_page(out, manifest, 0, True, {}, verify_overlaps=True)
                    self.assertEqual(page.translations["es"], {0: "Duplicated clause."})
                review.assert_called_once()
                tgt.paragraphs[0].sentences[0].target += " ¡Atención!"
                save(edition_path(out, 0, "es"), tgt.model_dump())
                audit_page(out, manifest, 0, True, {}, verify_overlaps=True)
                self.assertEqual(review.call_count, 2)

    def test_early_quotation_is_screened_then_confirmed(self):
        from catalog_translation_validation import acceptance_errors, quotation_errors
        from catalog_quotation_scope import quote_candidates

        req = source_request(edition(['“I waited.', 'I heard him.”']))
        premature = edition(['„Ich wartete.“', 'Ich hörte ihn.'])
        good = edition(['„Ich wartete.', 'Ich hörte ihn.“'])
        self.assertEqual(quote_candidates(req, premature, 'en', 'de'), {0: [('p1s1', 'p1s2')]})
        self.assertEqual(quote_candidates(req, good, 'en', 'de'), {})
        with patch('catalog_translation_validation.luna_translation.client') as client:
            call = client.return_value.responses.create
            self.assertEqual(quotation_errors(req, good, 'en', 'de'), {})
            call.assert_not_called()
            call.return_value = SimpleNamespace(status='completed', output_text=json.dumps({
                'issues': [{'key': 'p1s1', 'evidence': 'Same speaker continues after closing.'}]
            }))
            self.assertIn('Explicit quotation scope:', acceptance_errors(req, premature, 'en', 'de')[0])
            call.assert_not_called()

    def test_reopened_quotes_and_english_speech_tags_stay_out_of_screen(self):
        from catalog_quotation_scope import early_closes
        self.assertEqual(early_closes(
            ['“Come!', 'she cried breathlessly.', '‘They are here.'],
            ['«¡Vamos!»', 'gritó sin aliento.', '«Ya están aquí.'], 'en', 'es'), set())
        self.assertEqual(early_closes(
            ['“I waited.', 'I heard him.”'],
            ['„Ich wartete.“', '„Ich hörte ihn.“'], 'en', 'de'), set())

    def test_nested_scope_preserves_inner_close_and_contractions(self):
        from catalog_quotation_scope import explicit_scope_patch
        src = ['“ ‘Charlotte’s letter begins here.', 'I shall wait.’',
               'He adds, ‘Come tomorrow.’', 'That is all.”']
        tgt = ['« “La lettera di Charlotte comincia qui.', 'Aspetterò.” »',
               'Poi aggiunge: “Vieni domani.”', 'È tutto.»']
        self.assertEqual(explicit_scope_patch(src, tgt, 'en', 'it'), {1: 'Aspetterò.”'})
        tgt[1] = 'Aspetterò.”'
        self.assertEqual(explicit_scope_patch(src, tgt, 'en', 'it'), {})

    def test_nested_scope_requires_a_complete_matching_structure(self):
        from catalog_quotation_scope import explicit_scope_patch
        # The speaker and the quoted writer both finish here.
        self.assertEqual(explicit_scope_patch(
            ['“ ‘Come tomorrow.’”', 'Then she left.'],
            ['« “Vieni domani.” »', 'Poi uscì.'], 'en', 'it'), {})
        # The paragraph ends before the actual outer closing boundary is visible.
        self.assertEqual(explicit_scope_patch(
            ['“ ‘Wait.’', 'She adds, ‘Listen.’'],
            ['“ ‘Aspetta.’”', 'Aggiunge: ‘Ascolta.’'], 'en', 'it'), {})

    def test_outer_quote_can_continue_beyond_the_page_around_inner_dialogue(self):
        from catalog_quotation_scope import explicit_scope_patch
        source = ['“‘Come back,’ he said.', 'Then I ran after him.']
        target = ['«“Torna”, disse.»', 'Poi gli corsi dietro.']
        self.assertEqual(explicit_scope_patch(source, target, 'en', 'it'), {0: '«“Torna”, disse.'})
        self.assertEqual(explicit_scope_patch(source, ['«Torna», disse.', target[1]], 'en', 'it'), {})

    def test_move_an_early_close_to_the_corroborated_end(self):
        from repair_catalog import retranslate
        from catalog_translation_validation import acceptance_errors
        src = source_request(edition(['“Yes.', 'I will wait here.”']))
        target = edition(['« Oui. »', 'Je vais attendre ici.'])
        with patch('catalog_translation_validation.luna_translation.client') as client:
            issues = acceptance_errors(src, target, 'en', 'fr')
            fixed = retranslate(src, target, issues, 'en', 'fr')
            self.assertEqual([s.target for s in fixed.paragraphs[0].sentences],
                             ['« Oui.', 'Je vais attendre ici.\u00a0»'])
            self.assertEqual(target.paragraphs[0].sentences[0].target, '« Oui. »')
            self.assertEqual(acceptance_errors(src, fixed, 'en', 'fr'), {})
            client.assert_not_called()

    def test_post_translation_quote_patch_revalidates_without_another_rewrite(self):
        from repair_catalog import retranslate
        from catalog_translation_validation import acceptance_errors
        req = source_request(edition(['“Yes.', 'I will wait here.”']))
        bad = edition(['« Oui. »', '.'])
        new = edition(['« Oui. »', 'Je vais attendre ici.'])
        with patch('repair_catalog.luna_translation.translate_segmented', return_value=new) as translate, \
                patch('repair_catalog.acceptance_errors', wraps=acceptance_errors) as check, \
                patch('repair_catalog.review_repair', return_value={}):
            fixed = retranslate(req, bad, {0: 'Missing words.'}, 'en', 'fr')
        translate.assert_called_once()
        check.assert_called_once_with(req, fixed, 'en', 'fr', '')
        self.assertEqual([s.target for s in fixed.paragraphs[0].sentences],
                         ['« Oui.', 'Je vais attendre ici.\u00a0»'])

    def test_quote_move_cannot_partially_edit_a_locked_span(self):
        from repair_catalog import apply_scope_punctuation
        req = source_request(edition(['“Yes.', 'I will wait here.”']))
        draft = edition(['« Oui. »', 'Je vais attendre ici.'])
        before = draft.model_copy(deep=True)
        self.assertEqual(apply_scope_punctuation(req, draft, 'en', 'fr', {0}, {'p1s1'}), set())
        self.assertEqual(draft, before)

    def test_dash_dialogue_drops_only_an_anchored_unmatched_final_closer(self):
        from catalog_quotation_scope import explicit_scope_patch
        source = ['“Wait,” he said.', '“I will stay.', 'Until morning.”']
        target = ['—Espera —dijo.', '—Me quedo.', 'Hasta mañana.»']
        self.assertEqual(explicit_scope_patch(source, target, 'en', 'es'), {2: 'Hasta mañana.'})
        target[1] = '—Me quedo en «casa.'
        self.assertEqual(explicit_scope_patch(source, target, 'en', 'es'), {})
        self.assertEqual(explicit_scope_patch(source[1:], ['—Me quedo.', 'Hasta mañana.»'],
                                              'en', 'es'), {})

    def test_sentence_tag_in_other_language_is_not_a_scope_patch(self):
        from catalog_quotation_scope import explicit_scope_patch
        self.assertEqual(explicit_scope_patch(['«Malédiction!', "s'écria Jean."],
                                              ['“Damn it!”', 'cried John.'], 'fr', 'en'), {})

    def test_colon_introduced_speech_and_split_exclamation(self):
        from catalog_quotation_scope import explicit_scope_patch
        source = ['Se dijo: «Son árboles.', 'Son hermosos.', '¡', 'Qué maravilla!»']
        target = ['He thought: “They are trees.', 'They are beautiful.”', '!', 'How wonderful!”']
        self.assertEqual(explicit_scope_patch(source, target, 'es', 'en'), {1: 'They are beautiful.'})

    def test_ambiguous_scope_cannot_trigger_free_text_retranslation(self):
        from repair_catalog import retranslate
        req = source_request(edition(['“‘Come here!’', 'she said.']))
        old = edition(['«Venez !»', 'dit-elle.'])
        with patch('repair_catalog.luna_translation.translate_segmented') as generate:
            with self.assertRaisesRegex(ValueError, "needs review"):
                retranslate(req, old, {0: 'Quotation scope: uncertain outer speaker'}, 'en', 'fr')
            generate.assert_not_called()

    def test_citation_receiving_prose_routes_to_translation_repair(self):
        req = source_request(edition(["II)."]))
        self.assertIn("citation", coverage_errors(req, edition(["and disdain to submit to her scales"]))[0])
        self.assertFalse(coverage_errors(req, edition(["II)."])))

    def test_quote_proposal_cannot_change_an_apostrophe_or_drop_narration(self):
        from catalog_translation_validation import propose_quote_marks
        req = source_request(edition(["She said she’d come."]))
        previous = edition(["«Elle dit qu’elle viendra.»"])
        for target in ("«Elle dit quelle viendra.", "«Elle dit."):
            with patch('catalog_translation_validation.request_review', return_value={'p1s1': target}):
                with self.assertRaisesRegex(ValueError, "changed words"):
                    propose_quote_marks(req, previous, "en", "fr", {0: "Early close"}, "")
        self.assertEqual(previous.paragraphs[0].sentences[0].target, "«Elle dit qu’elle viendra.»")

    def test_corroborated_close_respects_embedded_and_continued_quotes(self):
        from catalog_quotation_scope import corroborated_close
        source = ["— «La flota volvió.", "Atracamos al alba."]
        target = ["— “The fleet returned.”", "We docked at dawn."]
        self.assertEqual(corroborated_close(source, target, 0, "es", "en", "«Seguimos."),
                         "— “The fleet returned.")
        self.assertIsNone(corroborated_close(source, target, 0, "es", "en"))
        self.assertIsNone(corroborated_close(["“‘Come back.’", "I closed the door.”"],
                                             ["« Reviens. »", "Je fermai la porte. »"], 0, "en", "fr"))

    def test_edit_after_the_confirmed_boundary_cannot_clear_it(self):
        from repair_catalog import unchanged_quote_findings
        original = edition(['«First.»', 'Still speaking.', 'The end.»'])
        finding = {0: 'Quotation scope: p1s1: Quotation scope: the outer voice continues.'}
        self.assertEqual(unchanged_quote_findings(original, edition(['«First.»', 'Still speaking.', 'Changed later.']), finding), finding)
        self.assertEqual(unchanged_quote_findings(original, edition(['«First.', 'Still speaking.', 'The end.»']), finding), {})

    def test_an_edit_cannot_strip_the_inner_end_or_double_an_inverted_opener(self):
        from repair_catalog import lost_inner_close
        from catalog_punctuation import punctuation_patch
        req = source_request(edition(["“‘Precisely.’", "He opened his bag."]))
        before = edition(["«Exactamente».", "Abrió el bolso."])
        self.assertTrue(lost_inner_close(req, before, edition(["«Exactamente.", "Abrió el bolso."]), "en", "es"))
        self.assertFalse(lost_inner_close(req, before, edition(["—«Exactamente».", "Abrió el bolso."]), "en", "es"))
        self.assertEqual(punctuation_patch(["No mistake. ’", "Bout ship!"], ["Sin duda. ¡", "¡Virad!"], "es"),
                         {0: "Sin duda."})


class MultilingualBatchCollectionTest(unittest.TestCase):
    def test_three_new_editions_and_resume(self):
        lines = {
            "ja": "猫はベッドの上で眠った。",
            "ko": "고양이는 침대에서 잤다.",
            "ar": "نامت القطة على السرير.",
        }
        source = source_request(edition(["The cat slept on the bed."]))
        api = Mock()
        responses = []
        for lang, text in lines.items():
            content = {"type": "output_text", "text": json.dumps({"p1s1": text})}
            body = {"status": "completed", "output": [{"content": [content]}]}
            responses.append(json.dumps({"custom_id": f"0:{lang}", "response": {"status_code": 200, "body": body}}))
        api.files.content.return_value.text = "\n".join(reversed(responses))
        job = SimpleNamespace(output_file_id="offline")
        with TemporaryDirectory() as tmp, patch("babeling_nlp.luna_translation.client", side_effect=AssertionError):
            out = Path(tmp)
            save(out / "manifest.json", {"source": "en"})
            for _ in range(2):
                self.assertFalse(collect_batch(api, job, [(0, lang) for lang in lines], [source], out))
                for lang, text in lines.items():
                    saved = json.loads(edition_path(out, 0, lang).read_text())
                    self.assertEqual(saved, edition([text]).model_dump(mode="json"))
