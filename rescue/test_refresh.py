import tempfile
import unittest
from pathlib import Path

import refresh
from app import App


DATA = Path(__file__).resolve().parents[1] / "data"


def uploads():
    return [(spec.filename, (DATA / spec.filename).read_bytes()) for spec in refresh.SPECS]


class RefreshTest(unittest.TestCase):
    def test_stages_any_filename_order_without_touching_source(self):
        source = (DATA / "p1_inventory_on_hand.csv").read_bytes()
        with tempfile.TemporaryDirectory() as parent:
            staged = refresh.stage_uploads(list(reversed(uploads())), parent)
            self.addCleanup(staged.discard)
            self.assertEqual(staged.planning_date.isoformat(), "2026-12-11")
            self.assertEqual(len(staged.exports), 6)
            self.assertEqual((staged.directory / "p1_inventory_on_hand.csv").read_bytes(), source)
            self.assertEqual((DATA / "p1_inventory_on_hand.csv").read_bytes(), source)

    def test_rejects_missing_or_duplicate_export(self):
        with self.assertRaisesRegex(refresh.RefreshError, "Missing required exports"):
            refresh.stage_uploads(uploads()[:-1])
        copied = uploads() + [("copy.csv", (DATA / "p1_inventory_on_hand.csv").read_bytes())]
        with self.assertRaisesRegex(refresh.RefreshError, "Two files"):
            refresh.stage_uploads(copied)

    def test_rejects_unsafe_inventory_before_staging(self):
        bad = uploads()
        bad[0] = ("inventory.csv", b"pallet_id,item_description,storage,cases_on_hand,lbs,location,cases_on_open_orders,received_date\nPID1,A,Dry,-1,1,D,0,2026-12-11\n")
        with self.assertRaisesRegex(refresh.RefreshError, "cannot be negative"):
            refresh.stage_uploads(bad)

    def test_rejects_unknown_columns(self):
        with self.assertRaisesRegex(refresh.RefreshError, "Could not identify"):
            refresh.stage_uploads([("unknown.csv", b"one,two\n1,2\n")] + uploads()[1:])


class OperationalWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state.json"
        self.app = App(DATA, self.path)
        self.body = {"version": 0, "files": [{"name": name, "text": data.decode()}
                                             for name, data in uploads()]}

    def test_preview_and_restart_preserve_approved_offer(self):
        offer = self.app.approve("P-040", "http://localhost")
        self.assertTrue(self.app.mark_sent(offer, "email"))
        self.body["version"] = self.app.state["version"]
        result = refresh.update_plan(self.app, self.body)
        self.assertFalse(result["blockers"])
        self.assertEqual(self.app.data_dir, DATA)
        self.assertFalse(list(self.path.parent.glob("claimfresh-exports-*")))
        self.body["token"] = result["token"]
        refresh.update_plan(self.app, self.body, apply=True)
        app = App(DATA, self.path)
        self.assertEqual(app.data_dir, self.app.data_dir)
        self.assertNotEqual(app.data_dir, DATA)
        self.assertEqual(app.find(token=offer["token"])["status"], "sent")
        self.assertEqual(app.view()["numbers"]["cases_by"]["offered"], 11)

    def test_changed_files_and_stale_previews_cannot_apply(self):
        self.body["token"] = refresh.update_plan(self.app, self.body)["token"]
        self.body["files"][0]["text"] += "\n"
        with self.assertRaisesRegex(refresh.RefreshError, "changed"):
            refresh.update_plan(self.app, self.body, apply=True)
        self.app.approve("P-040", "http://localhost")
        with self.assertRaisesRegex(refresh.RefreshError, "plan changed"):
            refresh.update_plan(self.app, self.body, apply=True)
        self.body["version"] = self.app.state["version"]
        inventory = self.body["files"][0]
        inventory["text"] = inventory["text"].replace("C-15-3", "C-15-9")
        preview = refresh.update_plan(self.app, self.body)
        self.assertTrue(preview["blockers"])
        self.assertFalse(preview["token"])
        self.assertEqual(self.app.data_dir, DATA)

    def test_no_partial_whole_pallet_across_staff_and_partner_flows(self):
        app = self.app
        pid = "PID487597"
        self.assertIsNone(app.set_whole(pid, True, 0))
        self.assertFalse(app.place_manually(pid, 1, "market"))
        app = App(DATA, self.path)
        view = app.view()
        proposal = next(o for o in view["proposed"] if any(l["pallet_id"] == pid for l in o["lines"]))
        partner = proposal["partner_id"]
        quantities = {l["pallet_id"]: l["cases"] for l in proposal["lines"]}
        self.assertTrue(app.adjust_offer(partner, dict(quantities, **{pid: 1}), view["version"]))
        offer = app.approve(partner, "http://localhost")
        self.assertTrue(app.mark_sent(offer, "email"))
        self.assertFalse(app.respond(offer, [{"pallet_id": pid, "cases": 1}]))
        self.assertEqual(offer["status"], "sent")
        self.assertTrue(app.set_whole(pid, False, app.state["version"]))
        self.assertTrue(app.respond(offer, [{"pallet_id": pid, "cases": quantities[pid]}]))

    def test_frozen_arrival_is_visible_only_in_checks(self):
        row = self.app.add_incoming({"item": "Frozen sample", "storage": "Frozen", "cases": 20})
        view = self.app.view()
        self.assertNotIn(row["id"], {p["id"] for p in view["pallets"]})
        self.assertIn(row["id"], {p["id"] for p in view["checks"] if p["date_assessment"]["status"] == "hold"})

    def test_review_local_entries_once_and_bind_choices_to_preview(self):
        app = self.app
        keep = app.add_incoming({"item": "Milk", "storage": "Refrigerated", "category": "Dairy", "cases": 5})
        bread = app.add_incoming({"item": "Bread", "storage": "Dry", "category": "Bakery", "cases": 50})
        app.add_order("P-040", "pickup", 0, "08:30")
        order = app.state["orders"][0]
        self.body["version"] = app.state["version"]
        for f in self.body["files"]:
            for old, new in [("PID487623", "PID900001"), ("SO900596", "SO999991")]:
                line = next((r for r in f["text"].splitlines() if r.startswith(old + ",")), None)
                if line:
                    f["text"] += "\n" + line.replace(old, new) + "\n"
        first = refresh.update_plan(app, self.body)
        self.assertFalse(first["token"])
        self.assertEqual(len(first["reviews"]), 3)
        choices = {bread["id"]: "PID900001", order["id"]: "SO999991", keep["id"]: "keep"}
        self.body["choices"] = choices
        result = refresh.update_plan(app, self.body)
        self.assertFalse(result["blockers"])
        self.assertEqual(len(app.state["incoming"]), 2)
        self.body["token"] = result["token"]
        with self.assertRaisesRegex(refresh.RefreshError, "changed"):
            refresh.update_plan(app, dict(self.body, choices={**choices, bread["id"]: "keep"}), apply=True)
        refresh.update_plan(app, self.body, apply=True)
        saved = App(DATA, self.path)
        self.assertEqual(saved.state["orders"], [])
        self.assertEqual(saved.state["incoming"], [keep])
        self.assertEqual(sum(p["id"] == "PID900001" for p in saved.world["pallets"]), 1)
        self.assertEqual(sum(t["order_no"] == "SO999991" for t in saved.world["trips"]["P-040"]), 1)

    def test_cannot_retire_a_locally_placed_arrival(self):
        row = self.app.add_incoming({"item": "Bread", "storage": "Dry", "category": "Bakery", "cases": 50})
        self.assertTrue(self.app.place_manually(row["id"], 3, "market"))
        self.body["version"] = self.app.state["version"]
        self.body["choices"] = {row["id"]: "PID487623"}
        with self.assertRaises(refresh.RefreshError):
            refresh.update_plan(self.app, self.body)
        self.assertEqual(self.app.state["incoming"], [row])


if __name__ == "__main__":
    unittest.main()
