import tempfile
import unittest
from pathlib import Path

import fulfillment
from app import App

DATA = Path(__file__).resolve().parents[1] / "data"


class FulfillmentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = App(DATA, Path(temp.name) / "state.json")
        self.offer = self.app.approve("P-040", "http://localhost")
        self.assertTrue(self.app.mark_sent(self.offer, "email", self.app.proposed_deadline(self.offer)))
        self.assertTrue(self.app.respond(self.offer, self.offer["lines"]))
        self.assertTrue(self.app.confirm_transport(self.offer, True, True))
        self.assertTrue(self.app.set_status(self.offer, "confirmed"))

    def request(self, **change):
        value = {"offer_id": self.offer["id"], "version": self.app.state["version"],
                 "status": "staged", "initials": "AB", "note": "", "lines": [
                     {"pallet_id": line["pallet_id"], "actual": line["accepted"], "exception": ""}
                     for line in self.offer["lines"]]}
        value.update(change)
        return value

    def test_stage_and_annotate_do_not_change_acceptance(self):
        accepted = [line["accepted"] for line in self.offer["lines"]]
        self.assertTrue(fulfillment.update(self.app, self.request())["ok"])
        self.assertTrue(fulfillment.started(self.app, self.offer["id"]))
        sheet = fulfillment.annotate(self.app, [{"offer_id": self.offer["id"], "pallet_id": self.offer["lines"][0]["pallet_id"]}])
        self.assertEqual(sheet[0]["fulfillment"]["status"], "staged")
        self.assertEqual([line["accepted"] for line in self.offer["lines"]], accepted)

    def test_completed_handoff_cannot_be_reopened(self):
        self.assertTrue(fulfillment.update(self.app, self.request(status="complete"))["ok"])
        self.assertIn("already complete", fulfillment.update(self.app, self.request())["error"])

    def test_short_count_requires_line_reason_and_exception_status(self):
        request = self.request()
        request["lines"][0]["actual"] -= 1
        self.assertIn("error", fulfillment.update(self.app, request))
        request["lines"][0]["exception"] = "One case damaged at rack"
        self.assertIn("error", fulfillment.update(self.app, request))
        request["status"] = "exception"
        self.assertTrue(fulfillment.update(self.app, request)["ok"])

    def test_stale_and_unconfirmed_offers_cannot_be_recorded(self):
        request = self.request(version=self.app.state["version"] - 1)
        self.assertIn("error", fulfillment.update(self.app, request))
        other = App(DATA, self.app.state_path)
        other.state["offers"][0]["status"] = "accepted"
        other.save()
        self.assertIn("error", fulfillment.update(other, self.request(version=other.state["version"])))

    def test_open_order_hold_blocks_warehouse_record(self):
        self.app.order_checks = [dict(id="order:SO900596", order_no="SO900596", partner_id="P-040",
                                      blocking=True)]
        self.offer["order"] = {"order_no": "SO900596"}
        self.assertIn("error", fulfillment.update(self.app, self.request()))
