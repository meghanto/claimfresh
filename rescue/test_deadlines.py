"""Contact recording, reply cutoffs and staff-controlled reservations."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app import App, Handler
import shared

DATA = Path(__file__).resolve().parents[1] / "data"


class ReplyWindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(DATA, Path(tmp.name) / "state.json")

    def public(self, offer):
        return Handler.public(SimpleNamespace(app=self.app), offer)

    def change_time(self, value):
        self.app.state["settings"]["plan_time"] = value
        self.app.save()

    def test_unsent_draft_holds_food_without_contact_history(self):
        offer = self.app.approve("P-040", "http://localhost")
        self.assertEqual(offer["status"], "draft")
        self.assertFalse(offer["respond_by"])
        self.assertFalse(self.app.respond(offer, offer["lines"]))
        self.assertFalse(self.app.mark_sent(offer, "made-up"))
        self.assertEqual(self.app.view()["learned"], [])
        self.assertEqual(sum(h["cases"] for h in self.app.held_and_blocked()[0]), 11)
        self.change_time("08:31")
        self.assertFalse(self.app.mark_sent(offer, "sms"))
        self.assertTrue(self.app.set_status(offer, "cancelled"))
        self.assertFalse(self.app.held_and_blocked()[0])

    def test_first_reply_at_deadline_rejected_even_before_manual_release(self):
        offer = self.app.approve("P-040", "http://localhost")
        self.assertTrue(self.app.mark_sent(offer, "phone"))
        self.change_time("08:30")
        self.assertEqual(self.public(offer)["status"], "overdue")
        self.assertFalse(self.app.respond(offer, offer["lines"]))
        self.assertFalse(self.app.extend(offer, "8:45 AM"))
        self.change_time("23:59")
        self.assertFalse(self.app.respond(offer, offer["lines"]))
        self.assertEqual(sum(h["cases"] for h in self.app.held_and_blocked()[0]), 11)
        self.assertTrue(self.app.set_status(offer, "expired"))
        self.assertFalse(self.app.held_and_blocked()[0])

    def test_send_and_extend_require_the_reviewed_time(self):
        offer = self.app.approve("P-024", "http://localhost")
        due = self.app.proposed_deadline(offer)
        self.change_time("07:10")
        self.assertFalse(self.app.mark_sent(offer, "email", due))
        due = self.app.proposed_deadline(offer)
        self.assertEqual(due, "8:40 AM")
        data = dict(action="send", offer=offer["id"], revision=shared.revision(offer),
                    nonce="contact-01234567890", channel="email", deadline=due)
        self.assertTrue(shared.decide(self.app, data)["ok"])
        self.assertTrue(shared.decide(self.app, data)["duplicate"])
        self.change_time("08:41")
        offer = self.app.state["offers"][0]
        self.assertEqual(offer["sent_at"], "07:10")
        self.assertFalse(self.app.respond(offer, offer["lines"]))
        self.assertFalse(self.app.extend(offer, "11:00 AM"))
        self.assertTrue(self.app.extend(offer, "8:56 AM"))
        self.assertEqual(self.public(offer)["status"], "sent")
        self.assertTrue(self.app.respond(offer, offer["lines"]))
        self.change_time("08:56")
        self.assertIsNone(self.app.room_to_change(offer))
        self.assertFalse(self.app.respond(offer, []))
