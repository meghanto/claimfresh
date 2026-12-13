import tempfile
import unittest
from pathlib import Path

import engine
import review
from app import App

DATA = Path(__file__).resolve().parent.parent / "data"


class CoordinatorReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = App(DATA, Path(self.temp.name) / "state.json")

    def reviewed(self):
        plan = self.app.plan()
        items = []
        for pallet in plan["move"]:
            item = self.app.pallet_json(pallet)
            item["unplaced"] = plan["unplaced"].get(pallet["id"])
            items.append(item)
        self.assertIsNone(review.enrich(self.app, plan, items))
        return plan, items

    def live_cases(self):
        held = {}
        for row in self.app.held_and_blocked()[0]:
            held[row["pallet_id"]] = held.get(row["pallet_id"], 0) + row["cases"]
        return {p["id"]: max(0, p["free"] - held.get(p["id"], 0))
                for p in self.app.plan()["move"]}

    def test_calendar_review_uses_only_current_plan_and_live_cases(self):
        view = self.app.view()
        self.assertNotIn("comparison", view)
        expected = self.live_cases()
        for row in view["calendar_review"]:
            self.assertIn(row["id"], expected)
            self.assertEqual(row["cases"], expected[row["id"]])
            self.assertGreater(row["cases"], 0)

    def test_approval_removes_exact_cases_from_calendar_review(self):
        before = {r["id"]: r["cases"] for r in self.app.view()["calendar_review"]}
        proposal = next(group for group in self.app.view()["proposed"] if group["partner_id"] == "P-040")
        offer = self.app.approve("P-040", "http://localhost")
        self.assertIsNotNone(offer)
        after = {r["id"]: r["cases"] for r in self.app.view()["calendar_review"]}
        for line in proposal["lines"]:
            if line["pallet_id"] not in before:
                continue
            expected = before[line["pallet_id"]] - line["cases"]
            if expected:
                self.assertEqual(after[line["pallet_id"]], expected)
            else:
                self.assertNotIn(line["pallet_id"], after)

    def test_calendar_active_cutoff_uses_current_staff_day_count(self):
        row = self.app.view()["calendar_review"][0]
        self.app.state["dates"][row["id"]] = 0
        self.app.save()
        changed = next(r for r in self.app.view()["calendar_review"] if r["id"] == row["id"])
        self.assertEqual(changed["active"], self.app.world["today"].isoformat())

    def test_backups_are_really_feasible(self):
        self.app.state["settings"]["same_day_extra_trips"] = False
        self.app.state["settings"]["next_day_pickups"] = False
        self.app.compose_trips()
        _plan, items = self.reviewed()
        item = next(p for p in items if p["unplaced"] and p["backups"])
        source = next(p for p in self.app.plan()["move"] if p["id"] == item["id"])
        for backup in item["backups"]:
            score, _dist, trip = engine.fit(source, self.app.plan()["view"][backup["partner_id"]],
                                            self.app.world["today"], self.app.state["settings"])
            self.assertIsNotNone(score)
            self.assertEqual(backup["trip"], trip["text"])

    def test_last_distribution_is_inside_active_cutoff(self):
        _plan, items = self.reviewed()
        for item in items:
            if item["last_distribution_date"]:
                source = next(p for p in self.app.plan()["move"] if p["id"] == item["id"])
                self.assertLessEqual(engine.date.fromisoformat(item["last_distribution_date"]),
                                     self.app.world["today"] + engine.timedelta(days=source["days_left"]))


if __name__ == "__main__":
    unittest.main()
