import unittest

from arabic_policy import OMAR, STUDIO

from .limits import qwen_budget, route, silma_budget
from .stage2a import quantiles, select


class BudgetTests(unittest.TestCase):
    def test_reference_specific_clamp(self):
        text = "س" * 365
        self.assertTrue(silma_budget(text, OMAR)["fits"])
        self.assertFalse(silma_budget(text, STUDIO)["fits"])
        self.assertEqual(
            route(
                "ar", STUDIO, {"holds": []}, {"spoken": text, "holds": ["long_prompt"]}
            )[0],
            "limit_hold",
        )

    def test_reserve_last_attempt(self):
        cases = [silma_budget("س" * n, STUDIO) for n in range(335, 365)]
        self.assertTrue(
            any(x["total_frames"][0] <= 4096 and not x["fits"] for x in cases)
        )

    def test_qwen(self):
        self.assertEqual(qwen_budget("pt", "a" * 400)["reject_at_seconds"], 163.69)
        self.assertFalse(qwen_budget("pt", "a" * 2000)["fits"])
        self.assertEqual(qwen_budget("ja", "猫" * 135)["max_new_tokens"], 2048)
        self.assertEqual(
            route(
                "ja",
                "test",
                {"holds": []},
                {"holds": [], "spoken": "猫", "alternate": "ね" * 150},
            )[0],
            "edge_probe",
        )

    def test_protected(self):
        p = {"spoken": "a" * 300, "holds": ["long_prompt"]}
        self.assertEqual(route("pt", "v", {"holds": []}, p)[0], "long_probe")
        self.assertEqual(
            route("pt", "v", {"holds": ["source_corruption"]}, p)[0], "text_hold"
        )
        p["holds"].append("check_neighbor")
        self.assertEqual(route("pt", "v", {"holds": []}, p)[0], "text_hold")

    def test_strata(self):
        cases = {i: {"spoken": "a" * i, "prompt_sha": str(i)} for i in range(1, 8)}
        self.assertEqual(
            [len(x["spoken"]) for x in select({"control": cases})], [1, 4, 7]
        )
        self.assertEqual(quantiles(list(cases))["50"], 4)
