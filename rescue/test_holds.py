import tempfile
import unittest
from pathlib import Path

from app import App
import holds

DATA = Path(__file__).resolve().parents[1] / "data"


class StaffChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(DATA, Path(tmp.name) / "state.json")

    def request(self, issue, status="resolved"):
        return dict(id=issue["id"], signature=issue["signature"], version=self.app.state["version"],
                    status=status, owner="AB", note="Verified substitution in source", verified=True)

    def test_resolve_is_conditional_persistent_and_reopens_on_new_evidence(self):
        app = self.app
        row = next(r for r in app.view()["holds"] if r["id"] == "order:SO900430")
        req = self.request(row)
        self.assertIn("error", holds.update(app, dict(req, verified=False)))
        self.assertIn("error", holds.update(app, dict(req, note="")))
        self.assertTrue(holds.update(app, req)["ok"])
        self.assertIn("error", holds.update(app, req))
        app = App(DATA, app.state_path)
        self.assertEqual(holds.record(app, app.order_checks[0])["status"], "resolved")
        app.order_checks[0]["cases"] += 1
        self.assertEqual(holds.record(app, app.order_checks[0])["status"], "open")

    def test_hold_gates_only_linked_order_and_warehouse_release(self):
        app = self.app
        issue = dict(app.order_checks[0], id="order:SO900596", order_no="SO900596", partner_id="P-040")
        app.order_checks = [issue]
        self.assertIsNone(app.approve("P-040", "http://localhost"))
        self.assertTrue(any(not g["order_hold"] for g in app.view()["proposed"]))
        row = next(r for r in app.view()["holds"] if r["kind"] == "order")
        self.assertTrue(holds.update(app, self.request(row))["ok"])
        offer = app.approve("P-040", "http://localhost")
        self.assertTrue(app.mark_sent(offer, "email"))
        self.assertTrue(app.respond(offer, offer["lines"]))
        self.assertTrue(app.confirm_transport(offer, True, True))
        self.assertTrue(app.set_status(offer, "confirmed"))
        self.assertTrue(app.view()["sheet"])
        self.assertTrue(holds.update(app, self.request(row, "open"))["ok"])
        self.assertFalse(app.view()["sheet"])

    def test_pallet_review_never_creates_a_placement_or_order_link(self):
        app = self.app
        before = app.view()
        row = next(r for r in before["holds"] if r.get("overdue"))
        self.assertNotIn("order_no", row)
        self.assertTrue(holds.update(app, self.request(row))["ok"])
        self.assertEqual(before["proposed"], app.view()["proposed"])
        self.assertFalse(app.view()["sheet"])

    def test_today_orders_include_only_current_local_entries(self):
        app = self.app
        for offset in (0, 1):
            app.add_order("P-040", "pickup", offset, "10:00")
        ids = {row["order_no"] for row in app.view()["today_orders"]}
        self.assertIn(app.state["orders"][0]["id"], ids)
        self.assertNotIn(app.state["orders"][1]["id"], ids)
        self.assertIn("SO900430", ids)
        self.assertNotIn("SO900581", ids)
