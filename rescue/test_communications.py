import re
import unittest
from unittest.mock import patch
from pathlib import Path

import communications
import engine


DATA = Path(__file__).resolve().parent.parent / "data"


class CommunicationsTest(unittest.TestCase):
    @patch("claude_help._ask")
    def test_language_review_limits_input_and_rejects_changed_numbers(self, ask):
        view = {"order_comments": [{"order_no": "A", "comment": "Necesitamos 8 cajas."}]}
        ask.return_value = {"text": "Requests 8 cases."}
        self.assertEqual(communications.language_review(view, "comment", "A"), "Requests 8 cases.")
        self.assertEqual(ask.call_args.args[1], "Necesitamos 8 cajas.")
        ask.return_value = {"text": "Requests 9 cases."}
        with self.assertRaises(ValueError):
            communications.language_review(view, "comment", "A")

    def test_already_handled_requests_are_separate(self):
        rows = communications.build(self.world, [], DATA, 3, [
            dict(id="X", item="MILK", category="Dairy", days_left=3, free=5,
                 going=[dict(state="accepted", cases=2)], location="R1")])["order_comments"]
        self.assertTrue(any(r["possibly_handled"] for r in rows))
        self.assertTrue(any(r["matches"] for r in rows))
        self.assertFalse(any(r["matches"] and r["possibly_handled"] for r in rows))
        self.assertTrue(all("3 cases" in m for r in rows for m in r["matches"]))

    @classmethod
    def setUpClass(cls):
        cls.world = engine.load(DATA)
        cls.plan = engine.plan(cls.world, dict(engine.DEFAULTS))
        cls.out = communications.build(cls.world, cls.plan["offers"], DATA, 3)

    def test_every_offer_has_two_quantity_preserving_drafts(self):
        self.assertEqual({d["partner_id"] for d in self.out["drafts"]},
                         {o["partner_id"] for o in self.plan["offers"]})
        for draft in self.out["drafts"]:
            self.assertTrue(draft["english"].startswith("Subject:"))
            self.assertIn("YES", draft["english"])
            self.assertIn("PASS", draft["spanish"])
            self.assertEqual(re.findall(r"\d+(?:\.\d+)?", draft["english"]),
                             re.findall(r"\d+(?:\.\d+)?", draft["spanish"]))

    def test_comment_reader_keeps_partner_words_and_does_not_allocate(self):
        rows = communications.read_order_comments(DATA, self.world["today"], 3)
        self.assertTrue(rows)
        for row in rows:
            self.assertNotIn("ClaimFresh allocation", row["comment"])
            self.assertNotIn("offer", " ".join(row["flags"]).lower())
            self.assertTrue(row["order_no"].startswith("SO"))

    def test_call_first_and_unknown_are_explicit(self):
        statuses = {d["same_day"] for d in self.out["drafts"]}
        self.assertTrue(statuses <= {"yes", "call first", "unknown"})


if __name__ == "__main__":
    unittest.main()
