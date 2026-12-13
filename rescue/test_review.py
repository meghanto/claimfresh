import tempfile
import unittest
from pathlib import Path

import engine
import review
from app import App

DATA = Path(__file__).resolve().parent.parent / "data"


class ProductRuleReview(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = App(DATA, Path(self.temp.name) / "state.json")

    def test_reference_window_and_calendar_gaps(self):
        result = self.app.comparison
        self.assertEqual(len(result["offers"]), 53)
        self.assertEqual(len({row[0] for row in result["offers"]}), 21)
        self.assertEqual(len(result["requests"]), 12)
        self.assertEqual(len(result["checks"]), 27)
        rows = review.calendar_review(self.app)
        early = [row for row in rows if row["gap"]]
        self.assertEqual((len(rows), sum(r["cases"] for r in rows)), (36, 1254))
        self.assertEqual((len(early), sum(r["cases"] for r in early)), (16, 540))

    def reviewed(self):
        plan = self.app.plan()
        items = []
        for pallet in plan["move"]:
            item = self.app.pallet_json(pallet)
            item["unplaced"] = plan["unplaced"].get(pallet["id"])
            items.append(item)
        return plan, items, review.enrich(self.app, plan, items)

    def test_rules_are_explanatory_only(self):
        before = self.app.plan()
        _plan, items, summary = self.reviewed()
        after = self.app.plan()
        self.assertEqual(before["offers"], after["offers"])
        self.assertIn("Morning Move", summary["source"])
        salad = next(p for p in self.app.world["pallets"] if p["item_code"] == "P1152")
        self.assertEqual(review.rule_details(salad)["pickup_window_days"], 2)
        self.assertIn("Cut produce", review.rule_details(salad)["summary"])

    def test_frozen_and_mixed_details(self):
        world = engine.load(DATA)
        frozen = next(p for p in world["pallets"] if p["storage"] == "Frozen" and not p["label_date"])
        mixed = next(p for p in world["pallets"] if p["item_code"] == "M3000")
        self.assertTrue(review.rule_details(frozen)["needs_label"])
        self.assertTrue(review.rule_details(mixed)["mixed_pallet"])
        self.assertTrue(review.rule_details(mixed)["split_confirmed"])

    def test_backups_are_really_feasible(self):
        self.app.state["settings"]["same_day_extra_trips"] = False
        self.app.state["settings"]["next_day_pickups"] = False
        self.app.compose_trips()
        _plan, items, _summary = self.reviewed()
        item = next(p for p in items if p["unplaced"] and p["backups"])
        source = next(p for p in self.app.plan()["move"] if p["id"] == item["id"])
        for backup in item["backups"]:
            score, _dist, trip = engine.fit(source, self.app.plan()["view"][backup["partner_id"]],
                                            self.app.world["today"], self.app.state["settings"])
            self.assertIsNotNone(score)
            self.assertEqual(backup["trip"], trip["text"])

    def test_last_distribution_is_inside_active_cutoff(self):
        _plan, items, _summary = self.reviewed()
        for item in items:
            if item["last_distribution_date"]:
                source = next(p for p in self.app.plan()["move"] if p["id"] == item["id"])
                self.assertLessEqual(engine.date.fromisoformat(item["last_distribution_date"]),
                                     self.app.world["today"] + engine.timedelta(days=source["days_left"]))


if __name__ == "__main__":
    unittest.main()
