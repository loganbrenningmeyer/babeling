import unittest

from scripts.lexicon.arabic import extract_page, plain


class ArabicExtraction(unittest.TestCase):
    def test_legacy_headings_and_section_boundaries(self):
        text = """<!--house-->== {{اللغة|إنجليزية}} ==
* [[منزل]]
* [[بيت|بَيْت]]
=== أمثلة ===
# مثال
== [[فرنسية]] ==
=== اسم ===
# [[باب]]<ref>reference</ref>
"""
        rows = list(extract_page("house", text))
        self.assertEqual(
            [(x["lang_code"], x["senses"][0]["glosses"][0]) for x in rows],
            [("en", "منزل"), ("en", "بَيْت"), ("fr", "باب")],
        )
        self.assertEqual(plain("بَـيْت"), "بيت")

    def test_unknown_template_and_plural(self):
        text = """{{إنكليزية}}
=== اسم ===
# {{جمع - مفردها |[[tree]]}}
# {{مرادفات|شجرة}}
#: مثال
"""
        rows = list(extract_page("trees", text))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["senses"][0]["form_of"], [{"word": "tree"}])
