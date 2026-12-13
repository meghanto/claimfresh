"""Checks for the read-only coordinator scenarios."""
import copy
import tempfile
import unittest
from pathlib import Path

from app import App
import scenarios

DATA = Path(__file__).resolve().parent.parent / "data"


class Scenarios(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(DATA, Path(self.tmp.name) / "state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_briefing_does_not_tell_staff_to_wait_for_a_closed_link(self):
        offer = self.app.approve("P-040", "http://x")
        self.assertTrue(self.app.mark_sent(offer, "email"))
        self.app.set_date(offer["lines"][0]["pallet_id"], -1)
        answer = scenarios.run(self.app, {"action": "briefing"})
        self.assertIn("past cutoff", answer["summary"])
        self.assertIn("Waiting for 0 replies", " ".join(answer["facts"]))

    def test_default_and_no_extra_trips(self):
        current = scenarios.run(self.app, {"action": "briefing"})
        changed = scenarios.run(self.app, {"action": "no_extra_trips"})
        self.assertIn("431", " ".join(current["facts"]))
        self.assertIn("397", changed["summary"])

    def test_decline_preserves_existing_holds_and_state(self):
        first = self.app.plan()["offers"][0]
        offer = self.app.approve(first["partner_id"], "http://example.test")
        self.assertTrue(self.app.mark_sent(offer, "email"))
        before = copy.deepcopy(self.app.state)
        out = scenarios.run(self.app, {"action": "decline", "partner_id": "P-040"})
        self.assertEqual(before, self.app.state)
        self.assertIn("11 pending", " ".join(out["facts"]))
        self.assertIn("431", out["summary"])
        self.assertEqual("sent", self.app.state["offers"][0]["status"])

    def test_partial_capacity_and_departure_are_hypothetical(self):
        before = copy.deepcopy(self.app.state)
        def simulate(**kw):
            out = scenarios.run(self.app, dict(action="partner_limits", partner_id="P-040", **kw))
            return " ".join(out["facts"])
        self.assertIn("3 new cases would", simulate(max_cases=3))
        self.assertIn("0 new cases would", simulate(leave_by="08:00"))
        self.assertIn("11 new cases would", simulate(leave_by="08:45"))
        self.assertEqual(before, self.app.state)

    def test_incoming_reuses_shelf_life_and_never_saves(self):
        before = copy.deepcopy(self.app.state)
        out = scenarios.run(self.app, dict(action="incoming", item="Bread", category="Bakery",
                            storage="Dry", cases=20, lbs_per_case=25, days_left=10, arrives="14:00"))
        self.assertIn("cutoff in 3 days", " ".join(out["facts"]))
        self.assertEqual(before, self.app.state)
        self.assertFalse(self.app.state_path.exists())

    def test_bad_ids_and_incomplete_incoming_need_clarification(self):
        with self.assertRaisesRegex(ValueError, "cannot find partner"):
            scenarios.run(self.app, {"action": "decline", "partner_id": "P-999"})
        with self.assertRaisesRegex(ValueError, "provide an item"):
            scenarios.run(self.app, {"action": "incoming", "item": "Bread"})

    def test_scenarios_do_not_mutate_app(self):
        before = copy.deepcopy(self.app.state)
        scenarios.run(self.app, {"action": "bottlenecks"})
        scenarios.run(self.app, {"action": "explain", "pallet_id": "PID487623"})
        scenarios.run(self.app, {"action": "partner_limits", "partner_id": "P-040", "no_cooler": True})
        self.assertEqual(before, self.app.state)


if __name__ == "__main__":
    unittest.main()
