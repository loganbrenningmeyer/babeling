import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import Integer, JSON, MetaData, create_engine
from sqlalchemy.orm import Session, sessionmaker
from api.services import review_choices

from api.database.models import (
    AppUser, Document, DocumentImage, DocumentPage, DocumentSection, EditorialCover, GlossaryItem, UserDocuments,
)
from api.routes.annotate import annotate
from api.routes.glossary_items import save_glossary
from api.schemas.annotate import AnnotateRequest
from api.schemas.glossary_items import GlossarySaveRequest


class BookmarkTargets(unittest.TestCase):
    @patch("api.routes.glossary_items.resolve_and_lock", side_effect=lambda db, row: row.form)
    def test_phrase_first_word_and_legacy_anchor(self, resolve):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        schema = MetaData()
        for model in (AppUser, Document, DocumentImage, DocumentPage, DocumentSection,
                      UserDocuments, GlossaryItem):
            model.__table__.to_metadata(schema).c.id.type = Integer()
        for column in ("examples", "context_alignment"):
            schema.tables["glossary_items"].c[column].type = JSON()
        EditorialCover.__table__.to_metadata(schema)
        schema.create_all(engine)
        with Session(engine) as db:
            user = AppUser(clerk_user_id="reader")
            doc = Document(title="Test", src_text="something", src_text_hash="hash",
                           src_lang="en", source_kind="txt", total_pages=1)
            db.add_all([user, doc])
            db.flush()
            page = DocumentPage(document_id=doc.id, src_text="something", page_number=1)
            db.add_all([page, UserDocuments(user_id=user.id, document_id=doc.id)])
            db.commit()

            def save(ids, anchor):
                words = ["quelque", "chose"]
                form = " ".join(words[i] for i in ids)
                part = dict(words=words, spaces=[" ", ""], global_word_ids=[4, 5],
                            highlighted_local_word_ids=ids)
                pair = dict(src=part, tgt=part)
                req = GlossarySaveRequest(
                    src_lang="en", tgt_lang="fr", usage=dict(explanation="", examples=[]),
                    definition=dict(form=form, lemma=form, pos_lemma="noun", pos_form="noun",
                                    ipa_lemma=None, ipa_form=None, gloss=form,
                                    src_sentence="something", tgt_sentence="quelque chose",
                                    src_paragraph="something", tgt_paragraph="quelque chose",
                                    document_id=doc.id, page_id=page.id, sent_id=0, par_id=0,
                                    word_id=anchor, context_alignment=dict(sentence=pair, paragraph=pair)))
                return save_glossary(req, db, user)

            legacy = save([1], 4)
            phrase = save([0, 1], 4)
            first = save([0], 4)
            self.assertEqual(len({r.glossary_item_id for r in (legacy, phrase, first)}), 3)
            for ids, anchor, expected in [([1], 5, legacy), ([0], 4, first), ([0, 1], 4, phrase)]:
                again = save(ids, anchor)
                self.assertTrue(again.already_exists)
                self.assertEqual(again.glossary_item_id, expected.glossary_item_id)

            # One job per committed occurrence, even after duplicate POSTs.
            choices = ["one", "two", "three"]
            with patch.object(review_choices, "SessionLocal", sessionmaker(engine)), patch.object(
                review_choices, "generate_both", side_effect=[(choices, choices), TimeoutError(), (None, None)]
            ) as generate:
                self.assertTrue(review_choices.process_one())
                self.assertTrue(review_choices.process_one())
                self.assertTrue(review_choices.process_one())
                self.assertFalse(review_choices.process_one())
                self.assertCountEqual([call.args[0]["sentence"] for call in generate.call_args_list],
                                      ["quelque [chose]", "[quelque chose]", "[quelque] chose"])
                db.expire_all()
                rows = db.query(GlossaryItem).all()
                self.assertTrue(all(row.review_due_at is None for row in rows))
                self.assertEqual([row.blank_choices for row in rows if row.blank_choices], [choices])
                self.assertEqual([row.review_choices for row in rows if row.review_choices], [choices])

    @patch("api.routes.annotate.get_definition_candidates", return_value=[])
    @patch("api.routes.annotate.generate_card")
    def test_component_and_expression_targets(self, generate, candidates):
        def pane(words):
            return dict(words=words, spaces=[" "] * len(words), sent_ids=[0] * len(words),
                        par_ids=[0] * len(words))

        for words, ids, expected in [(["en", "pensez", "-vous"], [1], "pensez"),
                                     (["quelque", "chose"], [0, 1], "quelque chose")]:
            req = AnnotateRequest(src_lang="en", tgt_lang="fr", src=pane(["think"]),
                                  tgt=pane(words), tgt_idx=1, selection_ids=ids, partner_ids=[0],
                                  tgt_to_src={0: [0], 1: [0]}, dictionary_first=True,
                                  whole_expression=len(ids) > 1)
            generate.return_value = dict(
                definition=dict(form=expected, lemma="penser" if len(ids) == 1 else "chose",
                                pos_lemma="verb", pos_form="verb", gloss="test", ipa_lemma="", ipa_form=""),
                usage=dict(explanation="", examples=[]))
            result = annotate(req, SimpleNamespace(headers={})).definition
            self.assertEqual(candidates.call_args.args[0], expected)
            self.assertEqual(result.lemma, "penser" if len(ids) == 1 else expected)
            self.assertIsNone(result.learning_index)

    @patch("api.routes.annotate.get_definition_candidates", return_value=[])
    @patch("api.routes.annotate.generate_card")
    def test_pronoun_save_keeps_hyphen_in_sentence_only(self, generate, candidates):
        for verb, pronoun in [("pensez", "vous"), ("écriai", "je")]:
            req = AnnotateRequest(
                src_lang="en", tgt_lang="fr", dictionary_first=True, tgt_idx=1,
                src=dict(words=["you"], spaces=[""], sent_ids=[0], par_ids=[0]),
                tgt=dict(words=[verb, "-" + pronoun], spaces=["", ""], sent_ids=[0, 0], par_ids=[0, 0]),
                selection_ids=[1], tgt_to_src={1: [0]})
            generate.return_value = dict(
                definition=dict(form=pronoun, lemma=pronoun, pos_lemma="pron", pos_form="pron",
                                gloss="test", ipa_lemma="", ipa_form=""),
                usage=dict(explanation="", examples=[]))
            result = annotate(req, SimpleNamespace(headers={})).definition
            self.assertEqual(candidates.call_args.args[0], pronoun)
            self.assertEqual(generate.call_args.kwargs["tgt_word"], pronoun)
            self.assertEqual(generate.call_args.kwargs["tgt_marked_sent"],
                             f"{verb}-<TARGET>{pronoun}</TARGET>")
            self.assertEqual(result.tgt_sentence, f"{verb}-{pronoun}")
