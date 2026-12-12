"""Checks on the pairing rules. Run:  python3 retail-pairing/test_pairing.py"""
import csv
import tempfile
import unittest
from pathlib import Path

import pairing


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp())
        cls.plan, cls.shortlist, cls.current, cls.bench = pairing.main(["--out", str(cls.out)])

    def test_days_are_read(self):
        self.assertEqual(pairing.parse_days("Mon-Fri"), {0, 1, 2, 3, 4})
        self.assertEqual(pairing.parse_days("Tue,Thu,Sat"), {1, 3, 5})
        self.assertEqual(pairing.parse_days("Daily (meals in house)"), set(range(7)))
        self.assertEqual(pairing.parse_days("Mon-Fri lunch"), {0, 1, 2, 3, 4})
        self.assertEqual(pairing.parse_days("Monthly (see calendar)"), set())
        self.assertIsNone(pairing.parse_days("whenever"))
        self.assertEqual(pairing.fmt_days({0, 1, 2, 3, 5}), "Mon-Thu, Sat")

    def test_wait_until_next_distribution(self):
        self.assertEqual(pairing.wait_days(5, {0, 1, 2, 3, 4}), 2)  # Sat pickup, open Mon-Fri
        self.assertEqual(pairing.wait_days(2, {2}), 0)

    def test_every_truck_route_store_appears_once(self):
        ids = [i["store"]["id"] for i in self.plan]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(not i["store"]["partners"] for i in self.plan))

    def test_staff_rules_hold_in_the_plan(self):
        stores_per_partner = {}
        for i in self.plan:
            covered = []
            for e in i["chosen"]:
                p = e["partner"]
                self.assertGreaterEqual(len(p["days"]), 3, "hands out food 3+ days a week")
                if i["store"]["cold"] > 0:
                    self.assertTrue(p["cooler"], "cold food needs a cooler")
                self.assertNotEqual(e["tier"], "different town")
                stores_per_partner.setdefault(p["id"], set(p["stores"])).add(i["store"]["id"])
                covered += e["days"]
            if i["chosen"]:
                # one partner per morning, and every pickup morning is covered
                self.assertEqual(sorted(covered), i["store"]["days"])
                self.assertLessEqual(len(i["chosen"]), 2)
            else:
                self.assertTrue(i["reason"])
        self.assertTrue(all(len(v) <= 2 for v in stores_per_partner.values()))

    def test_no_partner_is_given_more_than_its_limit(self):
        load = {}
        for i in self.plan:
            for e in i["chosen"]:
                p = e["partner"]
                load[p["id"]] = load.get(p["id"], p["lbs"]) + e["lbs"]
                self.assertLessEqual(load[p["id"]] / p["families"], p["ceiling"] + 1e-9)

    def test_files_are_written_for_staff(self):
        rows = list(csv.DictReader(open(self.out / "proposed_pairings.csv")))
        self.assertEqual(len(rows), len(self.plan))
        self.assertTrue(all(r["staff_decision"] == "" for r in rows), "the decision is left to staff")
        for name in ("candidate_shortlist.csv", "current_pairings_check.csv", "where_partners_are_needed.csv",
                     "outreach_drafts.md", "pairing_review.html"):
            self.assertTrue((self.out / name).stat().st_size > 0, name)


if __name__ == "__main__":
    unittest.main()
