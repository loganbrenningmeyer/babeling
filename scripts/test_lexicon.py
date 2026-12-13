import gzip
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from babeling_nlp import define
from scripts.lexicon import evidence, policy, project, publish, resolve, stage


class ImportTests(unittest.TestCase):
    def test_partition_to_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            parts, raw, claims, links = [
                root / p for p in ("parts", "raw", "claims", "links")
            ]
            for path in (parts, raw, claims, links):
                path.mkdir()
            for ed in stage.LANGS:
                archive = root / f"{ed}-extract.jsonl.gz"
                with gzip.open(archive, "wt") as f:
                    for lang in stage.LANGS:
                        for word in ["Polish", "polish"]:
                            record = {
                                "lang_code": lang,
                                "word": word,
                                "pos": "noun",
                                "sounds": [
                                    {"ipa": "/wrong/", "form": "other"},
                                    {"ipa": "/right/"},
                                ],
                                "senses": [
                                    {
                                        "glosses": ["root", word],
                                        "examples": [
                                            {"text": "abc", "translation": "xyz"}
                                        ],
                                    },
                                    {"form_of": [{"word": "absent"}]},
                                ],
                                "forms": [
                                    {"form": "polishes"},
                                    {"form": "table", "tags": ["table-tags"]},
                                ],
                            }
                            print(json.dumps(record), file=f)
                with self.assertRaises(ValueError):
                    stage.stage_one((ed, root, parts, "invalid"))
                stage.stage_one((ed, root, parts, stage.checksum(archive)))
            evidence.extract(("en", parts, raw))
            project.project(("en", raw, claims))
            resolve.resolve(("en", claims, links))
            with sqlite3.connect(raw / "en.sqlite") as db:
                self.assertEqual(
                    db.execute(
                        "select distinct translation from dict_examples"
                    ).fetchall(),
                    [("xyz",)],
                )
            with sqlite3.connect(claims / "en.sqlite") as db:
                rows = db.execute(
                    "select spelling,ipa,senses_json from entries"
                ).fetchall()
                self.assertEqual(len(rows), 10)
                for spelling, ipa, data in rows:
                    self.assertEqual(ipa, "right")
                    self.assertEqual([x["gloss"] for x in json.loads(data)], [spelling])
            with sqlite3.connect(links / "en.sqlite") as db:
                self.assertEqual(
                    db.execute("select form,lemma from links").fetchall(),
                    [("polishes", "polish")],
                )

            # Exercise the publisher's actual joins and reader lookup. The
            # miniature corpus cannot satisfy the full production word list.
            from unittest.mock import patch
            (raw / "sources.json").write_text("{}")
            raw.rename(root / "evidence")
            claims.rename(root / "classified")
            links.rename(root / "final-links")
            with patch.object(publish, "LANGS", ("en",)), patch.object(publish, "fixtures"):
                publish.publish(root)
            with patch.object(define, "DB_PATH", root / "definitions.sqlite"):
                matches = define.get_definition_candidates("polishes", "en")
                self.assertEqual({entry["lemma"] for entry in matches}, {"polish"})
                self.assertEqual({entry["ipa"] for entry in matches}, {"right"})
                self.assertEqual(define.dictionary_preview(matches, "en")["gloss"], "")

    def test_inflection_noise(self):
        self.assertEqual(
            policy.classify(
                "de", "fr", "travailler", "verb", {"pronouns": ["je"]}, "je"
            ),
            "subject",
        )
        self.assertEqual(
            policy.classify("es", "es", "cebra", "noun", {"tags": ["plural"]}, "casas"),
            "conflicting plural",
        )
        self.assertEqual(
            resolve.compatible("de", "ich", "du", "pron", "table", set()),
            "person mismatch",
        )
        self.assertIsNone(
            resolve.compatible("de", "mir", "ich", "pron", "table", set())
        )
        self.assertEqual(
            resolve.compatible("en", "go", "vado", "verb", "foreign check", set()),
            "translation risk",
        )

    def test_unambiguous_bridge_only(self):
        def follow(*paths):
            return resolve.follow("de", "lesenden", "lesend", "adj", lambda _: paths)

        self.assertEqual(follow(("lesen", "verb")), "lesen")
        self.assertIsNone(follow(("lesen", "verb"), ("other", "adj")))
        self.assertIsNone(follow(("lesenden", "adj"), ("lesen", "noun")))

    def test_related_words_and_fragments(self):
        for lang, pos, word, form, tags, record_tags, reason in [
            (
                "it",
                "noun",
                "uomo",
                "donne",
                ["feminine", "plural"],
                ["masculine"],
                "counterpart",
            ),
            (
                "it",
                "noun",
                "uomo",
                "uomini",
                ["masculine", "plural"],
                ["masculine"],
                "table",
            ),
            (
                "de",
                "adj",
                "größten",
                "größer",
                ["comparative"],
                ["form-of"],
                "inflected paradigm",
            ),
            ("fr", "noun", "nom fondamental", "aux", ["plural"], [], "fragment"),
        ]:
            with self.subTest(word=word, form=form):
                _, _, links = policy.claims(
                    lang,
                    lang,
                    word,
                    pos,
                    [{"glosses": ["definition"]}],
                    [{"form": form, "tags": tags}],
                    [],
                    record_tags,
                )
                self.assertEqual(links[0][2], reason)

    def test_missing_definition_is_not_a_gloss(self):
        for text in (
            "Définition manquante ou à compléter. (Ajouter)",
            "definizione mancante; se vuoi, aggiungila tu",
        ):
            definitions, _, links = policy.claims(
                "fr",
                "fr",
                "test",
                "noun",
                [{"glosses": [text]}],
                [{"form": "tests"}],
                [],
            )
            self.assertEqual(definitions, [])
            self.assertEqual(links[0][:3], ("tests", "test", "table"))
            self.assertEqual(
                policy.cleaned_gloss("Espèce de poisson marin. " + text),
                "Espèce de poisson marin.",
            )
            self.assertEqual(policy.cleaned_gloss("(di tubi) " + text), "")
            definitions, _, _ = policy.claims(
                "fr",
                "fr",
                "test",
                "noun",
                [{"glosses": [text]}, {"glosses": ["actual meaning"]}],
                [],
                [],
            )
            self.assertEqual(definitions[0]["ordinal"], 1)

    def test_remove_editor_prompt_from_examples_only(self):
        with sqlite3.connect(":memory:") as db:
            db.executescript(publish.SCHEMA)
            data = [
                {
                    "gloss": "meaning",
                    "examples": [
                        "Définition manquante ou à compléter. (Ajouter)…",
                        "a real example",
                    ],
                }
            ]
            db.execute(
                "insert into dict_entries values ('fr','mot','noun','fr',1,'mot',null,?)",
                (json.dumps(data, ensure_ascii=False),),
            )
            publish.clean_examples(db)
            result = json.loads(
                db.execute("select senses_json from dict_entries").fetchone()[0]
            )[0]
            self.assertEqual(result["examples"], ["a real example"])
            self.assertEqual(result["example_indices"], [1])
