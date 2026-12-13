import tempfile
import unittest
from pathlib import Path

import changes


DATA = Path(__file__).resolve().parent.parent / "data"


class CurrentDayChanges(unittest.TestCase):
    def test_real_reduction_and_removals_keep_notification_unknown(self):
        result = changes.build(DATA, "2026-12-11")
        order = result["SO900256"]
        self.assertEqual(order["summary"], "3 changed lines")
        self.assertEqual({line["kind"] for line in order["lines"]}, {"reduced", "removed"})
        self.assertEqual(order["notification"], ["not known"])
        pasta = next(line for line in order["lines"] if line["item"] == "PASTA ASST")
        self.assertEqual((pasta["ordered"], pasta["released"], pasta["picked"]), (4, 2, None))

    def test_added_line_and_unchanged_lines(self):
        result = changes.build(DATA, "2026-12-11")
        self.assertTrue(any(line["kind"] == "added" for order in result.values() for line in order["lines"]))
        self.assertNotIn("SO900143", result)

    def test_blank_quantity_is_not_inferred_as_a_change(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            (path / "p3_orders.csv").write_text(
                "order_no,partner_id,requested_date,status\nSO1,P-1,2026-12-11,Entered\n")
            (path / "p3_order_lines.csv").write_text(
                "order_no,description,cases_ordered,cases_released,cases_picked,line_result\n"
                "SO1,Milk,4,,,ok\n")
            self.assertEqual(changes.build(path, "2026-12-11"), {})


if __name__ == "__main__":
    unittest.main()
