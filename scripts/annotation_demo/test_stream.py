import json
import unittest

from scripts.annotation_demo.server import previews


class StreamTest(unittest.TestCase):
    def test_each_field_arrives_once_and_only_when_complete(self):
        pair = {"fr": "L’avocat", "en": "The lawyer"}
        data = dict(lemma="avocat", pos_form="noun", gloss='a "lawyer"', explanation="Résumé",
                    examples=[pair, pair])
        encoded = json.dumps(data)
        sent = set()
        events = [event for end in range(1, len(encoded) + 1)
                  for event in previews(encoded[:end], sent)]
        self.assertEqual(events, [
            {"definition": {k: data[k] for k in ("lemma", "pos_form", "gloss")}},
            {"usage": "Résumé"}, {"example": pair}, {"example": pair},
        ])
