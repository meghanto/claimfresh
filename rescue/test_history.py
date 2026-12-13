"""Session undo preserves later replies, IDs and the audit trail."""
from pathlib import Path
import tempfile
import unittest

from app import App
from history import History, action, snapshot


class EditHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(Path(__file__).resolve().parents[1] / "data", Path(tmp.name) / "desk.json")
        self.history = History()

    def draft(self):
        before = snapshot(self.app)
        offer = self.app.approve("P-040", "http://localhost")
        self.history.record(before, "draft", self.app)
        return offer

    def move(self, direction):
        return self.history.move({"version": self.history.version, "direction": direction}, self.app)

    def test_multiple_edits_and_branch_after_undo(self):
        offer = self.draft()
        before = snapshot(self.app)
        offer["message"] = "Edited"
        self.app.save()
        self.history.record(before, "message edit", self.app)
        self.assertEqual(self.move("undo")["undo"], "draft")
        self.assertNotEqual(self.app.state["offers"][0]["message"], "Edited")
        self.assertEqual(self.move("undo")["redo"], "draft")
        self.assertFalse(self.app.state["offers"])
        self.assertEqual(self.move("redo")["redo"], "message edit")
        self.assertEqual(self.move("redo")["redo"], "")
        self.assertEqual(self.app.state["offers"][0]["message"], "Edited")
        self.move("undo")
        self.move("undo")
        self.assertNotEqual(self.draft()["id"], offer["id"])
        self.assertIn("error", self.move("redo"))
        self.assertTrue(any("Undo" in entry["text"] for entry in self.app.state["log"]))

    def test_newer_save_blocks_undo(self):
        offer = self.draft()
        self.assertTrue(self.app.mark_sent(offer, "sms", self.app.proposed_deadline(offer)))
        self.assertIn("error", self.move("undo"))
        self.assertEqual(self.app.state["offers"][0]["status"], "sent")


    def test_reset_can_be_reversed_without_reusing_an_offer_id(self):
        offer = self.draft()
        before = snapshot(self.app)
        self.app.reset()
        self.history.record(before, "reset", self.app)
        self.move("undo")
        self.assertEqual(self.app.state["offers"][0]["id"], offer["id"])
        self.assertGreaterEqual(self.app.state["seq"], before[0]["seq"])
        self.move("redo")
        self.assertFalse(self.app.state["offers"])

    def test_automatic_clock_ticks_preserve_history(self):
        self.draft()
        self.app.state["settings"]["plan_time"] = "07:01"
        self.app.save(clock_tick=True)
        self.assertEqual(self.history.sync(self.app)["undo"], "draft")
        self.assertEqual(self.move("undo")["redo"], "draft")

    def test_recorded_actions_are_reversible(self):
        for route in ["api/fulfillment", "api/reset", "api/offer/token/respond",
                      "api/handoff/apply", "api/exports/apply", "api/trucks/driver/in"]:
            self.assertTrue(action(route.split("/"), {}, self.app))
        self.assertEqual(action(["api","settings"], {"plan_time":"09:00"}, self.app), "clock change")
        offer = self.draft()
        before = snapshot(self.app)
        self.assertTrue(self.app.mark_sent(offer, "sms", self.app.proposed_deadline(offer)))
        self.history.record(before, "send record", self.app)
        self.assertEqual(self.move("undo")["redo"], "send record")
        self.assertEqual(self.app.state["offers"][0]["status"], "draft")
        self.move("redo")
        self.assertEqual(self.app.state["offers"][0]["status"], "sent")

    def test_planning_undo_remains_unrestricted(self):
        offer = self.draft()
        before = snapshot(self.app)
        self.assertTrue(self.app.mark_sent(offer, "sms", self.app.proposed_deadline(offer)))
        self.history.record(before, "send record", self.app)
        self.assertEqual(self.move("undo")["redo"], "send record")

    def test_live_handoff_starts_a_new_correction_history(self):
        import freshness
        self.app.local_day = lambda: self.app.world["today"].isoformat()
        self.app.local_time = lambda: "07:00"
        self.app.state["live"] = True
        offer = self.draft()
        self.assertTrue(freshness.verify(self.app, {"version": self.app.state["version"], "checked": True,
            "source_key": freshness.summary(self.app)["source_key"], "initials": "AB", "offer_id": offer["id"]})["ok"])
        before = snapshot(self.app)
        self.assertTrue(self.app.mark_sent(offer, "sms", self.app.proposed_deadline(offer)))
        self.history.record(before, "send record", self.app)
        state = self.history.sync(self.app)
        self.assertFalse(state["undo"])
        self.assertEqual(state["boundary"], "send record")
        self.assertIn("live handoff", self.move("undo")["error"])
        # A new local draft becomes an independently reversible correction.
        before = snapshot(self.app)
        self.app.approve("P-060", "http://localhost")
        self.history.record(before, "draft", self.app)
        self.assertEqual(self.move("undo")["redo"], "draft")

    def test_live_boundary_categories(self):
        self.app.state["live"] = True
        for label in ("partner reply", "warehouse record", "decision import", "export change",
                      "reset", "release", "transport checks", "pull approval"):
            self.history.undo.append(("draft", snapshot(self.app)))
            self.history.record(snapshot(self.app), label, self.app)
            self.assertFalse(self.history.undo, label)
            self.assertEqual(self.history.boundary, label)
