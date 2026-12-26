import unittest
from unittest.mock import patch

import controller
from billing_first import running


class PriorityTests(unittest.TestCase):
    def test_rate(self):
        gpu = dict(id="gpu", name="RTX 3090 (24 GB)", prices=[
            dict(priority="batch", price=".09"), dict(priority="low", price=".127")])
        with patch.object(controller, "api", return_value=dict(items=[gpu])):
            self.assertEqual(controller.price("low"), ("gpu", .127))
            self.assertEqual(controller.price(), ("gpu", .09))
            gpu["prices"][1]["price"] = ".128"
            with self.assertRaises(ValueError):
                controller.price("low")

    def test_lifecycle(self):
        self.assertEqual(running([(0, False), (15, True), (20, False),
                                  (30, True), (31, True)], 0, 40), 15)
        self.assertEqual(running([], 0, 40), 0)
