"""Regression tests for the shared coordinator desk and both CSV layouts."""
import tempfile
import unittest
from pathlib import Path

import refresh
import shared
from app import App

DATA = Path(__file__).resolve().parent.parent / "data"


class SharedDeskTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(DATA, Path(tmp.name) / "state.json")
        self.offer = self.app.approve("P-040", "http://localhost")
        self.assertTrue(self.app.mark_sent(self.offer, "email"))

    def request(self, action, **params):
        o = self.app.find(offer_id=self.offer["id"])
        return dict(offer=o["id"], action=action, revision=shared.revision(o),
                    nonce=f"test-retry-nonce-{self.app.state['version']}", initials="AB", **params)

    def test_retry_is_idempotent_and_stale_edit_refused(self):
        first = self.request("reply", lines=self.offer["lines"])
        stale = dict(self.request("expire"), nonce="another-coordinator")
        self.assertTrue(shared.decide(self.app, first)["ok"])
        version = self.app.state["version"]
        new = App(DATA, self.app.state_path)
        self.assertTrue(shared.decide(new, first)["duplicate"])
        self.assertIn("AB", shared.decide(new, stale)["error"])
        self.assertEqual(new.state["version"], version)
        self.assertEqual(new.state["offers"][0]["status"], "accepted")

    def test_clear_cannot_take_back_reassigned_cases(self):
        lines = [dict(l, cases=0) for l in self.offer["lines"]]
        self.assertTrue(shared.decide(self.app, self.request("reply", lines=lines))["ok"])
        pid = lines[0]["pallet_id"]
        free = next(p["free"] for p in self.app.plan()["move"] if p["id"] == pid)
        self.assertTrue(self.app.place_manually(pid, free, "market"))
        self.assertIn("error", shared.decide(self.app, self.request("clear")))
        self.assertEqual(self.app.state["offers"][0]["status"], "declined")

    def test_undo_removes_pull_and_requires_fresh_checks(self):
        for action, values in [("reply", dict(lines=self.offer["lines"])),
                               ("transport", dict(transport=True, receiving=True)),
                               ("confirm", {}), ("undo", {})]:
            self.assertTrue(shared.decide(self.app, self.request(action, **values))["ok"])
        self.assertFalse(self.app.view()["sheet"])
        self.assertIn("error", shared.decide(self.app, self.request("confirm")))
        self.assertTrue(shared.decide(self.app, self.request("clear"))["ok"])

    def test_both_six_and_seven_file_layouts(self):
        for include_history in (False, True):
            specs = list(refresh.SPECS if include_history else refresh.SPECS[:-1]) + [refresh.ORDER_LINES]
            payload = dict(version=self.app.state["version"], files=[
                dict(name=s.filename, text=(DATA/s.filename).read_text()) for s in specs])
            preview = refresh.update_plan(self.app, payload)
            self.assertFalse(preview["blockers"])
            self.assertEqual(len(preview["exports"]), len(specs))
            refresh.update_plan(self.app, dict(payload, token=preview["token"]), apply=True)
            self.assertTrue((self.app.data_dir / "p3_order_lines.csv").exists())
