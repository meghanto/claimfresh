"""Session undo preserves later replies, IDs and the audit trail."""
import copy
from pathlib import Path
import tempfile
import unittest

from app import App
from history import History, action


class EditHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(Path(__file__).resolve().parents[1] / "data", Path(tmp.name) / "desk.json")
        self.history = History()

    def draft(self):
        before = copy.deepcopy(self.app.state)
        offer = self.app.approve("P-040", "http://localhost")
        self.history.record("tab", before, "draft", self.app)
        return offer

    def move(self, direction):
        return self.history.move("tab", {"version": self.history.version, "direction": direction}, self.app)

    def test_multiple_edits_and_branch_after_undo(self):
        offer = self.draft()
        before = copy.deepcopy(self.app.state)
        offer["message"] = "Edited"
        self.app.save()
        self.history.record("tab", before, "message edit", self.app)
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

    def test_external_actions_are_not_reversible(self):
        for route in ["api/fulfillment", "api/reset", "api/offer/token", "api/handoff/apply"]:
            self.assertIsNone(action(route.split("/"), {}, self.app))
        self.assertIsNone(action(["api","settings"], {"plan_time":"09:00"}, self.app))
