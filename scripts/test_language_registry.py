"""Offline checks for the shared manifest and the independently packaged consumers."""

import json
import unittest

from scripts.generate_languages import ROOT, render, validate


class RegistryBuild(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "config/languages.json").read_text())

    def test_checked_in_modules(self):
        for name, contents in render(self.rows):
            with self.subTest(name=name):
                self.assertEqual(
                    (ROOT / name).read_text(),
                    contents,
                    "Run scripts/generate_languages.py",
                )

    def test_packaged_models(self):
        docker = (ROOT / "services/api/Dockerfile").read_text()
        for row in self.rows:
            if row["segmenter"]["engine"] == "spacy":
                self.assertIn(row["segmenter"]["model"] + "-", docker)

    def test_reject_invalid_registration(self):
        with self.assertRaises(ValueError):
            validate(self.rows + self.rows[:1])
        self.rows[0]["capabilities"].append("unknown")
        with self.assertRaises(ValueError):
            validate(self.rows)
