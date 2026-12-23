import json
import unittest
from unittest.mock import patch

from api.routes import guest_dictionary as guest


def pane(words):
    n = len(words)
    return dict(words=words, spaces=[" "] * (n - 1) + [""], sentIds=[0] * n, parIds=[0] * n,
                sentToParIds={0: 0}, sentToWordIds={0: list(range(n))}, parToSentIds={0: [0]},
                parToWordIds={0: list(range(n))})


def data(version=5):
    # "se dio cuenta" is one reciprocal unit for "realized".
    return dict(
        src=pane(["se", "dio", "cuenta", "."]), tgt=pane(["realized", "."]),
        align=dict(srcToTgt={0: [0], 1: [0], 2: [0], 3: [1]}, tgtToSrc={0: [0, 1, 2], 1: [3]}),
        readerAlignmentVersion=version,
    )


class GuestDictionaryTest(unittest.TestCase):
    def setUp(self):
        guest._lookup.cache_clear()
        self.addCleanup(guest._lookup.cache_clear)

    def test_groups_reader_units_on_the_studied_side(self):
        request = guest.dictionary_request(guest.reader_alignment(data()), swapped=True)
        self.assertEqual(request.study.words, ["se", "dio", "cuenta", "."])
        self.assertEqual(request.groups, {0: "se dio cuenta"})
        self.assertEqual(request.links[0], [0])

    def test_older_alignments_and_the_reference_side_have_no_groups(self):
        for version, swapped in ((0, True), (5, False)):
            alignment = guest.reader_alignment(data(version))
            self.assertEqual(guest.dictionary_request(alignment, swapped).groups, {})

    def test_display_extras_are_ignored(self):
        page = data()
        page["src"]["originalWords"] = {"1": "dió"}
        self.assertEqual(guest.reader_alignment(page).src.words[1], "dio")

    def test_lookup_uses_published_words_and_caches_per_page(self):
        with patch.object(guest, "published_page", return_value={"alignment": data()}), \
             patch.object(guest, "reader_preview", return_value={"words": {}, "groups": {}}) as lookup:
            for _ in range(2):
                response = guest.guest_dictionary("book", 1, "es", "en", swapped=True, db=None)
        lookup.assert_called_once()
        self.assertEqual(lookup.call_args.args[1:], ("es", "en"))
        self.assertEqual(json.loads(response.body), {"words": {}, "groups": {}})
        self.assertEqual(response.headers["cache-control"], "public, max-age=300")


if __name__ == "__main__":
    unittest.main()
