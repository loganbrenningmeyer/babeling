import unittest

from integrate_campaign import claims, components, project, unique_units


class CampaignTest(unittest.TestCase):
    def setUp(self):
        self.row = {
            "location": ["book", 0, "en", 0],
            "words": ["original"],
            "paragraph": {"tokens": [0, 10]},
            "sentences": [{"tokens": [0, 5]}, {"tokens": [5, 10]}],
        }

    def test_repartition(self):
        new, removed = project(self.row, [{"tokens": [3, 10]}, {"tokens": [0, 3]}])
        self.assertEqual(removed, self.row["sentences"])
        self.assertEqual(new["words"], self.row["words"])
        self.assertEqual(new["paragraph"]["state"], "blocked")

    def test_invalid(self):
        for spans in [
            [[0, 2]],
            [[1, 5]],
            [[0, 3], [4, 5]],
            [[0, 4], [3, 5]],
            [[0, 11]],
        ]:
            with self.assertRaises(AssertionError):
                project(self.row, [{"tokens": t} for t in spans])

    def test_accepted(self):
        self.row["sentences"][0]["take"] = ["sentence-v1", 1, "sha"]
        with self.assertRaises(AssertionError):
            project(self.row, [{"tokens": [0, 10]}])

    def test_dependencies(self):
        def entry(k, v, u):
            return {
                "id": k,
                "voice": v,
                "block": "",
                "alternatives": [{"members": [{"units": u}]}],
            }

        a = entry("a", "v", [1, 1])
        self.assertEqual(unique_units(a["alternatives"][0]), [1])
        groups = components(
            [a, entry("b", "v", [1, 2]), entry("c", "v", [2]), entry("d", "w", [1])]
        )
        self.assertEqual(groups["a"], groups["c"])
        self.assertNotEqual(groups["a"], groups["d"])

    def test_page_reset(self):
        ms = [
            {"location": ["book", page, "en", 0], "tokens": t}
            for page, t in enumerate([[8, 10], [0, 4]])
        ]
        self.assertEqual(len(claims(ms)), 2)
