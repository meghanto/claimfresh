"""Regression tests for the reviewed spreadsheet decision transfer."""
import csv
import io
import tempfile
import unittest
from pathlib import Path

from app import App
import handoff


DATA = Path(__file__).resolve().parent.parent / "data"


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App(DATA, Path(self.tmp.name) / "state.json")

    def proposal_rows(self):
        """A blank exported worksheet, with two staff-entered replies."""
        plan_id = handoff._plan_id(self.app)
        groups = self.app.view()["proposed"]
        selected = {"P-040", "P-042"}
        rows = [{"record_type": "meta", "plan_id": plan_id,
                 "plan_day": self.app.world["today"].isoformat()}]
        for group in groups:
            for index, line in enumerate(group["lines"]):
                selected_reply = group["partner_id"] in selected
                # The first reply deliberately accepts fewer cases on one line.
                accepted = line["cases"]
                if group["partner_id"] == "P-040" and index == 0:
                    accepted -= 1
                rows.append({
                    "record_type": "proposal", "plan_id": plan_id,
                    "plan_day": self.app.world["today"].isoformat(),
                    "transfer_id": "proposal:" + group["partner_id"],
                    "partner_id": group["partner_id"],
                    "status": "accepted" if selected_reply else "",
                    "pallet_id": line["pallet_id"], "offered_cases": line["cases"],
                    "accepted_cases": accepted if selected_reply else "",
                    "transport_confirmed": "0", "receiving_confirmed": "0",
                    "sent_channel": "other" if selected_reply else "",
                    "respond_by": group["answer_by"] if selected_reply else "",
                    "note": "Reviewed from the offline desk" if selected_reply else "",
                    "read_by": "AB" if selected_reply else "",
                })
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=handoff.FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()

    @staticmethod
    def rewrite_rows(text, change):
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
        for row in rows:
            change(row)
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=handoff.FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()

    def test_two_reviewed_replies_import_together_and_second_import_skips_them(self):
        text = self.proposal_rows()
        version = self.app.state["version"]
        preview = handoff.preview_import(self.app, text, version)
        self.assertEqual({row["partner_id"] for row in preview["eligible"]}, {"P-040", "P-042"})
        result = handoff.apply_import(self.app, text, version, preview["token"], "http://localhost")
        self.assertEqual(result["imported"], 2)
        offers = {offer["partner_id"]: offer for offer in self.app.state["offers"]}
        self.assertEqual({"P-040", "P-042"}, set(offers))
        self.assertEqual(offers["P-040"]["status"], "accepted")
        self.assertEqual(offers["P-040"]["lines"][0]["accepted"], 3)

        repeat = handoff.preview_import(self.app, text, self.app.state["version"])
        self.assertEqual(repeat["eligible"], [])
        self.assertEqual(len(repeat["skipped"]), 2)

    def test_preview_token_rejects_a_changed_spreadsheet(self):
        text = self.proposal_rows()
        preview = handoff.preview_import(self.app, text, self.app.state["version"])
        changed = self.rewrite_rows(
            text, lambda row: row.update(note="A changed comment")
            if row["partner_id"] == "P-040" else None)
        with self.assertRaisesRegex(handoff.HandoffError, "stale"):
            handoff.apply_import(self.app, changed, self.app.state["version"], preview["token"], "http://localhost")

    def test_changed_plan_rejects_a_preview(self):
        text = self.proposal_rows()
        preview = handoff.preview_import(self.app, text, self.app.state["version"])
        self.app.log("A coordinator changed the plan.")
        self.app.save()
        with self.assertRaisesRegex(handoff.HandoffError, "stale"):
            handoff.apply_import(self.app, text, self.app.state["version"], preview["token"], "http://localhost")

    def test_confirmed_transfer_requires_both_staff_checks(self):
        text = self.rewrite_rows(
            self.proposal_rows(), lambda row: row.update(status="confirmed")
            if row["partner_id"] == "P-040" else None)
        with self.assertRaisesRegex(handoff.HandoffError, "without both staff checks"):
            handoff.preview_import(self.app, text, self.app.state["version"])

    def test_draft_transfer_cannot_carry_a_reply(self):
        text = self.rewrite_rows(
            self.proposal_rows(), lambda row: row.update(status="draft", accepted_cases="")
            if row["partner_id"] == "P-040" else None)
        preview = handoff.preview_import(self.app, text, self.app.state["version"])
        self.assertIn("P-040", {row["partner_id"] for row in preview["eligible"]})
        bad = self.rewrite_rows(text, lambda row: row.update(accepted_cases="1")
                                  if row["partner_id"] == "P-040" else None)
        with self.assertRaisesRegex(handoff.HandoffError, "reply before it was sent"):
            handoff.preview_import(self.app, bad, self.app.state["version"])


if __name__ == "__main__":
    unittest.main()
