import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import freshness
from app import App


DATA = Path(__file__).resolve().parents[1] / "data"


class FreshnessTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = App(DATA, Path(self.temp.name) / "state.json")
        self.app.local_day = lambda: self.app.world["today"].isoformat()
        self.app.local_time = lambda: "07:00"
        self.app.state["live"] = True
        self.offer = self.app.approve("P-040", "http://localhost")

    def verify(self, **extra):
        data = {"version": self.app.state["version"], "offer_id": self.offer["id"],
                "checked": True, "source_key": freshness.summary(self.app)["source_key"], "initials": "AB"}
        data.update(extra)
        return freshness.verify(self.app, data)

    def test_attestation_is_short_lived_and_auditable(self):
        self.assertTrue(self.verify()["ok"])
        self.assertTrue(freshness.valid(self.app, self.offer))
        record = self.app.state["freshness"]["verified"][self.offer["id"]]
        with patch("freshness._now", return_value=freshness._now() + timedelta(minutes=16)):
            self.assertFalse(freshness.valid(self.app, self.offer))
        self.assertIn("checked Primarius inventory", self.app.state["log"][-1]["text"])

    def test_quantity_reservation_or_source_change_invalidates(self):
        self.assertTrue(self.verify()["ok"])
        self.offer["lines"][0]["cases"] -= 1
        self.assertFalse(freshness.valid(self.app, self.offer))
        self.offer["lines"][0]["cases"] += 1
        self.assertTrue(self.verify()["ok"])
        freshness.record_import(self.app)
        self.assertFalse(freshness.valid(self.app, self.offer))

    def test_rejects_planning_mode_stale_source_and_wrong_day(self):
        self.app.state.pop("live")
        self.assertIn("live operation", self.verify()["error"])
        self.app.state["live"] = True
        self.assertIn("source changed", self.verify(source_key="old")["error"])
        self.app.local_day = lambda: "2026-12-12"
        self.assertIn("not today", self.verify()["error"])

    def test_summary_and_import_have_no_file_timestamp_claim(self):
        first = freshness.summary(self.app)
        self.assertEqual(first["last_import"], "")
        self.assertEqual(first["as_of"], "Not recorded")
        second = freshness.record_import(self.app)
        self.assertTrue(second["last_import"])
        self.assertNotEqual(first["source_key"], second["source_key"])
