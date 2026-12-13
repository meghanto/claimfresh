"""Exercise the live desk against the synthetic Houston shift."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from app import App, Handler
import freshness
import refresh
import shared
from test_refresh import uploads


class Shift(App):
    minute = "07:00"
    date = "2026-12-11"

    def local_day(self):
        return self.date

    def local_time(self):
        return self.minute


class LiveTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "desk.json"
        self.data = Path(__file__).resolve().parents[1] / "data"
        self.app = Shift(self.data, self.path, live=True)

    def post(self, path, data):
        h = object.__new__(Handler)
        h.app, h.server, h.path = self.app, SimpleNamespace(), path
        h.body = lambda: data
        h.send = lambda body, status=200: (status, body)
        return h.post()

    def check(self, offer):
        code, result = self.post("/api/verify-inventory", {
            "offer_id": offer["id"], "version": self.app.state["version"], "checked": True,
            "source_key": freshness.summary(self.app)["source_key"], "initials": "MT"})
        self.assertEqual(code, 200, result)

    def accepted_offer(self, pid="P-040"):
        offer = self.app.approve(pid, "http://localhost")
        self.check(offer)
        self.app.mark_sent(offer, "sms")
        self.app.respond(offer, offer["lines"])
        self.assertEqual(offer["status"], "accepted")
        return offer

    def test_trip_cutoff_after_transport_checks(self):
        o = self.accepted_offer()
        self.app.minute = "08:29"
        self.app.keep_up()
        self.assertTrue(self.app.confirm_transport(o, True, True))
        self.app.minute = "08:30"
        self.app.keep_up()
        self.assertIn("8:30 AM", self.app.staff_offer(o)["trip_issue"])
        self.assertFalse(self.app.set_status(o, "confirmed"))
        code, _ = self.post("/api/offers/" + o["id"] + "/confirm", {})
        self.assertEqual(code, 409)
        code, _ = self.post("/api/decisions", {"offer": o["id"], "action": "confirm",
                            "revision": shared.revision(o), "nonce": "1234567890abcdef12345678"})
        self.assertEqual(code, 409)
        self.app.minute = "10:30"
        self.app.keep_up()
        self.assertFalse(self.app.confirm_transport(o, True, True))
        self.assertEqual(o["status"], "accepted")
        self.assertFalse(self.app.view()["sheet"])
        self.assertTrue(self.app.set_status(o, "cancelled"))

    def test_accepted_before_deadline_can_load_until_trip(self):
        o = self.accepted_offer("P-024")
        self.app.minute = "08:31"
        self.app.keep_up()
        self.assertTrue(self.app.confirm_transport(o, True, True))
        self.assertTrue(self.app.set_status(o, "confirmed"))
        self.app.minute = "11:00"
        self.app.keep_up()
        self.assertTrue(self.app.view()["sheet"])

    def test_mode_isolation_and_clock(self):
        for path, body in (("settings", {"plan_time":"06:30"}), ("settings", {"follow_clock":False}),
                           ("reset", {}), ("handoff/apply", {})):
            self.assertEqual(self.post("/api/" + path, body)[0], 409)
        self.app.save()
        with self.assertRaisesRegex(ValueError, "separate"):
            App(self.data, self.path)
        self.assertTrue(Shift(self.data, self.path, live=True).state["settings"]["follow_clock"])

    def test_stock_gate_and_stable_deadline(self):
        o = self.app.approve("P-024", "http://localhost")
        self.assertFalse(self.app.staff_offer(o)["message"])
        self.assertFalse(self.app.mark_sent(o, "sms"))
        self.check(o)
        before = self.app.staff_offer(o)
        self.assertTrue(before["message"])
        self.app.minute = "07:03"
        self.app.keep_up()
        self.assertEqual(self.app.proposed_deadline(o), before["proposed_deadline"])
        self.assertTrue(self.app.mark_sent(o, "sms", before["proposed_deadline"]))
        self.app.date = "2026-12-12"
        self.assertFalse(self.app.respond(o, []))
        self.assertIsNone(self.app.approve("P-040", "http://localhost"))
        self.assertEqual(self.post("/api/history", {})[0], 409)

    def test_live_cannot_clear_partner_reply(self):
        o = self.app.approve("P-040", "http://localhost")
        self.check(o)
        self.assertTrue(self.app.mark_sent(o, "sms"))
        self.assertTrue(self.app.respond(o, o["lines"]))
        result = shared.decide(self.app, {"action":"clear", "offer":o["id"],
            "nonce":"1234567890abcdef12345678", "revision":shared.revision(o)})
        self.assertIn("Live history", result["error"])
        self.assertEqual(o["status"], "accepted")
        correction = shared.decide(self.app, {"action":"correction", "offer":o["id"], "initials":"MT",
            "note":"Pickup confirmed by phone", "nonce":"abcdef1234567890abcdef12", "revision":shared.revision(o)})
        self.assertTrue(correction["ok"])
        updated = self.app.find(offer_id=o["id"])
        self.assertEqual(updated["lines"], o["lines"])
        self.assertEqual(updated["corrections"][0]["by"], "MT")

    def test_live_export_time_bound_to_preview(self):
        body = {"version":self.app.state["version"], "files":[{"name":n,"text":b.decode()} for n,b in uploads()]}
        for value in ("", "2026-12-10T06:30", "2026-12-11T08:30"):
            with self.assertRaises(refresh.RefreshError):
                refresh.update_plan(self.app, dict(body, exported_at=value))
        body["exported_at"] = "2026-12-11T06:30"
        body["token"] = refresh.update_plan(self.app, body)["token"]
        with self.assertRaises(refresh.RefreshError):
            refresh.update_plan(self.app, dict(body, exported_at="2026-12-11T06:31"), apply=True)
        refresh.update_plan(self.app, body, apply=True)
        self.assertEqual(freshness.summary(self.app)["as_of"], body["exported_at"])
