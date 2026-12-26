import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import rehearse


class CatalogScheduling(unittest.TestCase):
    def test_unrelated_passages_can_continue(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            plans = [
                {
                    "language": "pt",
                    "step": i,
                    "spoken": str(i),
                    "review_only": True,
                    "allow_split": False,
                    "batch_size": 1,
                    "budgets": {"v": ("", {"fits": True})},
                    "target": None,
                    "alternate": None,
                }
                for i in (1, 2)
            ]
            with (
                patch.object(rehearse, "profiles", return_value={"v": {}}),
                patch.object(rehearse.expansion, "references", return_value={}),
                patch.object(
                    rehearse, "lookup", side_effect=lambda *a: a[-1]["spoken"]
                ),
                patch.object(rehearse, "render_jobs") as render,
                patch.object(
                    rehearse, "dispatch", side_effect=lambda db, i: {"request": i}
                ) as dispatch,
            ):
                rehearse.run_plans(home, plans, "qwen", {})
                with sqlite3.connect(home / "trial.db") as db:
                    db.execute("update request set state='quarantine' where id=1")
                render.reset_mock()
                rehearse.run_plans(home, plans, "qwen", {})
                render.assert_not_called()
                rehearse.run_plans(home, plans, "qwen", {}, independent=True)
                self.assertEqual(dispatch.call_args.args[1], 2)
            plans[1]["review_only"] = False
            with self.assertRaises(ValueError):
                rehearse.run_plans(home, plans, "qwen", {}, independent=True)
