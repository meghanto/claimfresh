import tempfile
import unittest
from pathlib import Path

import order_checks


DATA = Path(__file__).resolve().parent.parent / "data"


class OrderChecksTest(unittest.TestCase):
    def test_picked_frozen_cases_block_and_time_is_context_only(self):
        row = next(item for item in order_checks.build(DATA, "2026-12-11")
                   if item["order_no"] == "SO900430")
        self.assertEqual(row["id"], "order:SO900430")
        self.assertTrue(row["blocking"])
        self.assertEqual(row["cases"], 9)
        self.assertIn("FISH FILLET FRZ: 6 frozen cases picked", row["lines"])
        self.assertIn("FROZEN MEALS ASST: 3 frozen cases picked", row["lines"])
        self.assertIn("Partner chose 10:00; driver window is 07:00-09:00", row["lines"])

    def test_blank_release_is_review_not_a_picked_or_released_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "p3_orders.csv").write_text(
                "order_no,partner_id,requested_date,status,comment_box,time_partner_chose\n"
                "SO1,P-1,2026-12-11,Entered,no freezer space,10:00\n")
            (directory / "p3_order_lines.csv").write_text(
                "order_no,description,storage,cases_ordered,cases_released,cases_picked\n"
                "SO1,Frozen peas,Frozen,4,,\n")
            row = order_checks.build(directory, "2026-12-11")[0]
            self.assertFalse(row["blocking"])
            self.assertEqual(row["cases"], 0)
            self.assertIn("release outcome blank", row["lines"][0])
            self.assertIn("still processing", row["detail"])

    def test_explicit_zero_release_does_not_create_a_freezer_review(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "p3_orders.csv").write_text(
                "order_no,partner_id,requested_date,status,comment_box\n"
                "SO1,P-1,2026-12-11,Entered,no freezer space\n")
            (directory / "p3_order_lines.csv").write_text(
                "order_no,description,storage,cases_ordered,cases_released,cases_picked\n"
                "SO1,Frozen peas,Frozen,4,0,0\n")
            self.assertEqual(order_checks.build(directory, "2026-12-11"), [])

    def test_missing_optional_exports_are_safe(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(order_checks.build(temp, "2026-12-11"), [])


if __name__ == "__main__":
    unittest.main()
