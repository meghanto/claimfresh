"""Checks on the rescue plan and the offer flow. Run:  python3 rescue/test_rescue.py"""
import tempfile
import unittest
from pathlib import Path

import claude_help
import engine
from app import App

DATA = Path(__file__).resolve().parent.parent / "data"


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = engine.load(DATA)
        cls.plan = engine.plan(cls.world, dict(engine.DEFAULTS))

    def test_urgent_food_matches_the_export(self):
        # These two figures follow shelf_life.csv. They change when the food bank puts in its own table.
        move = self.plan["move"]
        self.assertEqual(len(move), 15)
        self.assertEqual(sum(p["free"] for p in move), 431)
        self.assertTrue(all(0 <= p["days_left"] <= 2 for p in move))
        self.assertTrue(all(p["days_left"] < 0 for p in self.plan["past"]), "past-date food is never offered")

    def test_the_cutoff_uses_the_hfb_date_rule_when_a_label_matches(self):
        today = self.world["today"]
        for p in self.world["pallets"]:
            cutoff = engine.donation_cutoff(p)
            if cutoff is not None:
                self.assertEqual(p["days_left"], (cutoff - today).days)
        self.assertTrue(any(p["basis"] == engine.HFB_BASIS for p in self.world["pallets"]))
        self.assertTrue(any(p["basis"] == engine.RULE_BASIS for p in self.world["pallets"]))
        late = self.plan["past"][0]
        again = engine.plan(self.world, dict(engine.DEFAULTS), dates={late["id"]: 1})
        self.assertIn(late["id"], [p["id"] for p in again["past"]], "a staff look never brings back a past-cutoff pallet")
        self.assertNotIn(late["id"], [p["id"] for p in again["move"]])

    def test_missing_label_uses_category_estimate_and_has_no_hfb_cutoff(self):
        p = next(p for p in self.world["pallets"] if not p["label_date"]
                 and engine.guideline_key(p) and p["basis"] == engine.RULE_BASIS)
        self.assertIsNone(engine.donation_cutoff(p))
        self.assertEqual(engine.guideline(p)["status"], "no_date")
        self.assertIsNotNone(p["days_left"])

    def test_hfb_offsets_include_day_zero_and_exact_months(self):
        cases = [
            ("MILK 1/2 GAL", "Dairy", "Refrigerated", "2026-12-10", "2026-12-06"),
            ("EGGS", "Dairy", "Refrigerated", "2026-12-10", "2026-12-06"),
            ("CHEESE LOAF", "Dairy", "Refrigerated", "2026-12-10", "2026-12-08"),
            ("BREAD ASST", "Bakery", "Dry", "2026-12-10", "2026-12-12"),
            ("FROZEN MEALS ASST", "Frozen prepared", "Frozen", "2026-01-31", "2026-10-31"),
        ]
        for item, category, storage, label, expected in cases:
            p = {"item": item, "category": category, "storage": storage,
                 "label_date": label, "basis": "label", "donated": "2026-12-01"}
            self.assertEqual(engine.donation_cutoff(p), engine.date.fromisoformat(expected), item)
        day_zero = {"item": "FRESH MEAT", "category": "Meat / protein", "storage": "Refrigerated",
                    "label_date": "2026-12-10", "basis": "label", "donated": "2026-12-01"}
        self.assertEqual(engine.donation_cutoff(day_zero), engine.date.fromisoformat("2026-12-10"))

    def test_no_pallet_is_promised_twice(self):
        free = {p["id"]: p["free"] for p in self.plan["move"]}
        used = {}
        for o in self.plan["offers"]:
            for ln in o["lines"]:
                used[ln["pallet_id"]] = used.get(ln["pallet_id"], 0) + ln["cases"]
        self.assertTrue(all(used[k] <= free[k] for k in used))

    def test_confirmed_whole_pallet_rule_never_splits_a_new_offer(self):
        # The export has no split flag. This simulates the staff recording a
        # restriction for one pallet after confirming its handling rule.
        pallet = "PID487597"
        p = engine.plan(self.world, dict(engine.DEFAULTS, whole_pallet_ids=(pallet,)))
        lines = [line for offer in p["offers"] for line in offer["lines"]
                 if line["pallet_id"] == pallet]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["cases"], next(x for x in p["move"] if x["id"] == pallet)["free"])
        self.assertFalse(lines[0]["can_split"])

    def test_whole_pallet_with_committed_or_held_cases_is_never_reoffered(self):
        committed = "PID487689"  # 10 cases are already on an open order.
        p = engine.plan(self.world, dict(engine.DEFAULTS, whole_pallet_ids=(committed,)))
        self.assertNotIn(committed, [line["pallet_id"] for offer in p["offers"] for line in offer["lines"]])
        self.assertIn("committed or held", p["unplaced"][committed]["reason"])

        held = "PID487597"
        p = engine.plan(self.world, dict(engine.DEFAULTS, whole_pallet_ids=(held,)),
                        held=[{"pallet_id": held, "partner_id": "P-092", "cases": 1}])
        self.assertNotIn(held, [line["pallet_id"] for offer in p["offers"] for line in offer["lines"]])
        self.assertIn("committed or held", p["unplaced"][held]["reason"])

    def test_every_line_fits_the_partner(self):
        by_id = {p["id"]: p for p in self.plan["move"]}
        for o in self.plan["offers"]:
            pv = self.plan["view"][o["partner_id"]]
            self.assertNotEqual(pv["same_day"], "no")
            self.assertLessEqual(o["lbs"], pv["cap_all"] + 1, "never above 20 lb per household")
            for ln in o["lines"]:
                p = by_id[ln["pallet_id"]]
                self.assertFalse(p["storage"] == "Refrigerated" and not pv["cooler"])
                self.assertFalse(p["storage"] == "Frozen" and not pv["freezer"])
                last = self.world["today"].toordinal() + p["days_left"]
                self.assertTrue(any(d["date"].toordinal() <= last for d in pv["upcoming"]), "handed out in time")

    def test_the_plan_keeps_whichever_method_places_more(self):
        for lb in (5, 10, 15):
            s = dict(engine.DEFAULTS, lb_per_household=lb, lb_max_per_household=lb, lb_per_item=min(6, lb))
            p = engine.plan(self.world, s)
            placed = sum(ln["cases"] for o in p["offers"] for ln in o["lines"])
            self.assertEqual(placed, max(p["compare"]["joint_cases"], p["compare"]["single_cases"]))

    def test_food_for_today_only_rides_trips_that_exist_and_lands_an_hour_early(self):
        today, by_id = self.world["today"], {p["id"]: p for p in self.plan["move"]}
        seen_today = False
        for o in self.plan["offers"]:
            pv = self.plan["view"][o["partner_id"]]
            for ln in o["lines"]:
                _, d, via = engine.fit(by_id[ln["pallet_id"]], pv, today, engine.DEFAULTS)
                if d["date"] == today:
                    seen_today = True
                    # Staff, Dec 12: food bank trucks add no same-day trips; a partner's own extra trip can happen.
                    self.assertIn(via["kind"], engine.PLANNED | {"extra"})
                    if via["kind"] == "extra":
                        self.assertTrue(pv["own_vehicle"], "only a partner with its own vehicle drives in")
                    self.assertGreaterEqual(engine.minutes(d["start"]), via["arrives"] + 60)
                elif via["kind"] == "nextday":
                    self.assertTrue(pv["own_vehicle"], "only partners who collect at the dock")
        self.assertTrue(seen_today)

    def test_a_truck_run_that_has_left_takes_nothing_more(self):
        today = self.world["today"]
        def runs_used(now):
            s = dict(engine.DEFAULTS, plan_time=now)
            p = engine.plan(self.world, s)
            by_id = {x["id"]: x for x in p["move"]}
            out = []
            for o in p["offers"]:
                for ln in o["lines"]:
                    _, d, via = engine.fit(by_id[ln["pallet_id"]], p["view"][o["partner_id"]], today, s)
                    if via["kind"] == "delivery" and via["day"] == today:
                        out.append(via["leaves"])
            return out
        morning = runs_used("07:00")
        self.assertTrue(morning, "runs marked 8:00 or later can still take food at 7:00")
        self.assertTrue(all(leaves >= 7 * 60 for leaves in morning), "the 7:00 runs loaded at 6:45 and are gone")
        # After the last morning run, only the run moved to 1 PM is left.
        self.assertTrue(all(leaves >= 12 * 60 for leaves in runs_used("12:00")))
        self.assertEqual(runs_used("14:00"), [])

    def test_partners_are_filled_to_15_lb_before_any_goes_to_20(self):
        view = self.plan["view"]
        over = [o for o in self.plan["offers"] if o["lbs"] > view[o["partner_id"]]["cap_aim"] + 1]
        self.assertTrue(over, "with trips this scarce, some partners go above 15 lb")
        relaxed = engine.plan(self.world, dict(engine.DEFAULTS, same_day_extra_trips=True, lb_max_per_household=20))
        tight = engine.plan(self.world, dict(engine.DEFAULTS, same_day_extra_trips=True, lb_max_per_household=15))
        placed = lambda p: sum(ln["cases"] for o in p["offers"] for ln in o["lines"])
        self.assertGreaterEqual(placed(relaxed), placed(tight))

    def test_farther_partners_take_longer(self):
        view = self.plan["view"]
        self.assertTrue(all(5 <= v["miles"] <= 48 for v in view.values()))
        near, far = min(view.values(), key=lambda v: v["miles"]), max(view.values(), key=lambda v: v["miles"])
        self.assertLess(near["travel"], far["travel"])

    def test_switching_off_partner_drive_ins_leaves_only_planned_trips(self):
        p = engine.plan(self.world, dict(engine.DEFAULTS, next_day_pickups=False, same_day_extra_trips=False))
        self.assertTrue(p["offers"])
        self.assertTrue(all(ln["via"] in engine.PLANNED for o in p["offers"] for ln in o["lines"]))

    def test_food_arriving_at_1pm_never_goes_out_before_it_arrives(self):
        bread = dict(self.plan["move"][0], id="IN-T", item_code="IN-BREAD", item="BREAD", storage="Dry",
                     days_left=0, free=12, on_hand=12, promised=0, lb_case=20.0, incoming=True, at_dock=13 * 60)
        placed = 0
        for now in ("07:00", "10:00", "13:00"):
            s = dict(engine.DEFAULTS, plan_time=now)
            p = engine.plan(self.world, s, [bread])
            for o in p["offers"]:
                for ln in o["lines"]:
                    if ln["pallet_id"] != "IN-T":
                        continue
                    placed += 1
                    _, d, via = engine.fit(bread, p["view"][o["partner_id"]], self.world["today"], s)
                    self.assertEqual(d["date"], self.world["today"])
                    self.assertGreaterEqual(via["leaves"], 13 * 60, "never a trip that left before it arrived")
                    self.assertGreaterEqual(engine.minutes(d["start"]), via["arrives"] + 60)
        self.assertTrue(placed, "the afternoon market truck can still carry it")


class Guideline(unittest.TestCase):
    """Houston Food Bank's donation guideline, read from its PDF on Dec 12."""

    def pallet(self, **kw):
        today = engine.date(2026, 12, 11)
        p = dict({"item": "X", "category": "Produce", "storage": "Dry", "basis": "label", "days_left": 0}, **kw)
        if p["basis"] == "label":
            p["label_date"] = (today + engine.timedelta(days=p["days_left"])).isoformat()
        engine.apply_donation_cutoff(p, today)
        return p

    def test_a_past_date_is_not_always_outside_the_guideline(self):
        frozen = self.pallet(item="FROZEN MEALS ASST", category="Frozen prepared", storage="Frozen", days_left=-10)
        self.assertEqual(engine.guideline(frozen)["status"], "inside")       # 9 months past
        bread = self.pallet(item="BREAD ASST", category="Bakery", days_left=-2)
        self.assertEqual(engine.guideline(bread)["status"], "inside")        # 2 days past
        late = self.pallet(item="BREAD ASST", category="Bakery", days_left=-3)
        self.assertEqual(engine.guideline(late)["status"], "outside")
        cheese = self.pallet(item="TEFAP CHEESE LOAF 2#", category="Dairy", storage="Refrigerated", days_left=-11)
        self.assertEqual(engine.guideline(cheese)["status"], "outside")      # 2 to 3 days before

    def test_prepared_food_near_its_date_is_too_late_for_overflow(self):
        deli = self.pallet(item="DELI MEALS ASST", category="Deli / prepared", storage="Refrigerated", days_left=2)
        self.assertEqual(engine.guideline(deli)["status"], "outside")        # 4 to 6 days before

    def test_no_rule_for_produce_and_no_verdict_without_a_label_date(self):
        self.assertEqual(engine.guideline(self.pallet(item="BANANAS"))["status"], "none")
        est = self.pallet(item="MILK 1/2 GAL", category="Dairy", storage="Refrigerated",
                          basis="category shelf life (our estimate)", days_left=1)
        self.assertEqual(engine.guideline(est)["status"], "no_date")

    def test_date_assessment_keeps_estimates_and_missing_frozen_labels_in_review(self):
        world = engine.load(DATA)
        cut = next(p for p in world["pallets"] if p["item_code"] == "P1152" and not p["label_date"])
        frozen = next(p for p in world["pallets"] if p["storage"] == "Frozen" and not p["label_date"])
        matched = next(p for p in world["pallets"] if p.get("hfb_cutoff"))
        self.assertEqual(cut["date_assessment"]["confidence"], "proposed cut-produce window")
        self.assertEqual(frozen["date_assessment"]["status"], "hold")
        self.assertEqual(matched["date_assessment"]["confidence"], "guideline matched")


class Offers(unittest.TestCase):
    def setUp(self):
        self.app = App(DATA, Path(tempfile.mkdtemp()) / "state.json")

    def send(self, offer):
        self.assertTrue(self.app.mark_sent(offer, "email"))

    def test_decline_frees_the_food_and_never_asks_that_partner_again(self):
        first = self.app.view()["proposed"][0]
        offer = self.app.approve(first["partner_id"], "http://x")
        self.send(offer)
        pallets = {ln["pallet_id"] for ln in offer["lines"]}
        held = self.app.view()
        self.assertFalse(any(o["partner_id"] == first["partner_id"] and
                             pallets & {ln["pallet_id"] for ln in o["lines"]} for o in held["proposed"]))
        self.app.respond(offer, [])  # decline everything
        after = self.app.view()
        self.assertEqual(self.app.find(offer["id"])["status"], "declined")
        for o in after["proposed"]:
            if o["partner_id"] == first["partner_id"]:
                self.assertFalse(pallets & {ln["pallet_id"] for ln in o["lines"]})
        total = sum(ln["cases"] for o in after["proposed"] for ln in o["lines"])
        self.assertEqual(total + after["numbers"]["cases_by"]["none"], after["numbers"]["cases"],
                         "every free case is planned or flagged")

    def test_released_order_keeps_base_cases_out_of_add_on(self):
        o = self.app.approve("P-032", "http://x")
        self.send(o)
        self.assertEqual(o["order"], {"order_no": "SO900463", "ordered": 65, "status": "Released"})
        self.assertIn("SO900463", o["message"])
        self.assertEqual(sum(l["cases"] for l in o["lines"]), 27)
        self.assertTrue(self.app.respond(o, [dict(o["lines"][0], cases=3)]))
        self.assertFalse(self.app.set_status(o, "confirmed"))
        self.assertTrue(self.app.confirm_transport(o, True, True))
        self.assertTrue(self.app.set_status(o, "confirmed"))
        sheet = self.app.view()["sheet"]
        self.assertEqual(sum(row["cases"] for row in sheet), 3)
        self.assertEqual(sheet[0]["order"]["order_no"], "SO900463")

    def test_commitment_alert_includes_fully_promised_stock(self):
        rows = self.app.view()["conflicts"]
        self.assertEqual(sum(r["promised"] for r in rows), 23)
        p = next(p for p in self.app.world["pallets"] if p["id"] == rows[0]["id"])
        p["free"] = 0
        self.app.save()
        self.assertIn(p["id"], [r["id"] for r in self.app.view()["conflicts"]])

    def test_surplus_limit_persists_and_zero_excludes_partner(self):
        app = self.app
        pid = "P-040"
        v = app.view()
        self.assertIsNone(app.set_surplus(pid, 100, v["version"]))
        app = App(DATA, app.state_path)
        offer = next(o for o in app.view()["proposed"] if o["partner_id"] == pid)
        self.assertLessEqual(offer["lbs"], 100)
        self.assertIsNone(app.set_surplus(pid, 0, app.view()["version"]))
        self.assertFalse(any(o["partner_id"] == pid for o in app.view()["proposed"]))
        self.assertIsNone(app.set_surplus(pid, None, app.view()["version"]))
        self.assertEqual(app.view()["capacity"][pid], v["capacity"][pid])

    def test_lock_replans_remaining_cases_survives_reload_and_is_consumed_once(self):
        app = self.app
        state = app.view()
        offer = next(o for o in state["proposed"] if o["partner_id"] == "P-040")
        q = {l["pallet_id"]: l["cases"] for l in offer["lines"]}
        q[offer["lines"][0]["pallet_id"]] -= 1
        self.assertIsNone(app.adjust_offer("P-040", q, state["version"]))
        app = App(DATA, app.state_path)
        v = app.view()
        self.assertEqual(v["numbers"]["cases_by"]["proposed"], 431)
        self.assertEqual(v["locks"]["P-040"], q)
        self.assertTrue(app.adjust_offer("P-040", None, state["version"]))
        for p in v["pallets"]:
            self.assertLessEqual(sum(g["cases"] for g in p["going"]), p["free"])
        approved = app.approve("P-040", "http://x")
        self.assertEqual({l["pallet_id"]: l["cases"] for l in approved["lines"]}, q)
        self.assertFalse(app.view()["locks"])
        self.assertEqual(app.view()["numbers"]["cases_by"]["offered"], 10)

    def test_lock_rejects_invalid_quantities_and_releases_on_unlock(self):
        app = self.app
        v = app.view()
        proposal = v["proposed"][0]
        pid = proposal["partner_id"]
        q = {l["pallet_id"]: l["cases"] for l in proposal["lines"]}
        pal = next(iter(q))
        for bad in (-1, 1.5, 100000, True):
            self.assertTrue(app.adjust_offer(pid, {**q, pal: bad}, v["version"]))
            self.assertFalse(app.state["locks"])
        q[pal] = 0
        self.assertIsNone(app.adjust_offer(pid, q, v["version"]))
        self.assertIsNone(app.adjust_offer(pid, None, app.view()["version"]))
        self.assertEqual(app.view()["proposed"], v["proposed"])

    def test_reviewed_offer_cannot_be_approved_after_replanning(self):
        view = self.app.view()
        pid = view["proposed"][0]["partner_id"]
        self.app.save()
        self.assertIsNone(self.app.approve(pid, "http://x", view["version"]))
        self.assertEqual(self.app.state["offers"], [])
        self.assertIsNotNone(self.app.approve(pid, "http://x", self.app.view()["version"]))

    def test_shortened_cutoff_blocks_existing_links_and_confirmation(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                app = App(DATA, Path(tempfile.mkdtemp()) / "state.json")
                offer = app.approve(app.view()["proposed"][0]["partner_id"], "http://x")
                self.assertTrue(app.mark_sent(offer, "email"))
                if accepted:
                    self.assertTrue(app.respond(offer, offer["lines"]))
                app.set_date(offer["lines"][0]["pallet_id"], -1)
                self.assertTrue(app.view()["offers"][0]["past_cutoff"])
                self.assertFalse(app.respond(offer, offer["lines"]))
                self.assertFalse(app.set_status(offer, "confirmed"))
                self.assertEqual(app.view()["sheet"], [])
                self.assertTrue(app.set_status(offer, "cancelled"))

    def test_partial_accept_keeps_what_was_taken(self):
        first = self.app.view()["proposed"][0]
        offer = self.app.approve(first["partner_id"], "http://x")
        self.send(offer)
        ln = offer["lines"][0]
        self.app.respond(offer, [{"pallet_id": ln["pallet_id"], "cases": 1}])
        v = self.app.view()
        self.assertEqual(v["numbers"]["cases_by"]["accepted"], 1)
        self.assertTrue(self.app.confirm_transport(offer, True, True))
        self.assertTrue(self.app.set_status(self.app.find(offer["id"]), "confirmed"))
        self.assertEqual(len(self.app.view()["sheet"]), 1)

    def test_transport_and_receiving_confirmation_gate_warehouse_sheet(self):
        offer = self.app.approve(self.app.view()["proposed"][0]["partner_id"], "http://x")
        self.send(offer)
        self.assertTrue(self.app.respond(offer, offer["lines"]))
        self.assertEqual(self.app.view()["sheet"], [])
        self.assertFalse(self.app.set_status(offer, "confirmed"))
        self.assertTrue(self.app.confirm_transport(offer, True, False))
        self.assertFalse(self.app.set_status(offer, "confirmed"))
        self.assertTrue(self.app.confirm_transport(offer, True, True))
        self.assertTrue(self.app.set_status(offer, "confirmed"))
        self.assertTrue(self.app.view()["sheet"])

    def test_amended_reply_clears_transport_confirmation(self):
        offer = self.app.approve(self.app.view()["proposed"][0]["partner_id"], "http://x")
        self.send(offer)
        self.assertTrue(self.app.respond(offer, offer["lines"]))
        self.assertTrue(self.app.confirm_transport(offer, True, True))
        self.assertTrue(self.app.respond(offer, [{"pallet_id": ln["pallet_id"], "cases": 1}
                                                 for ln in offer["lines"]]))
        self.assertFalse(offer["transport_confirmed"])
        self.assertFalse(offer["receiving_confirmed"])
        self.assertFalse(self.app.set_status(offer, "confirmed"))

    def test_an_accepted_answer_can_change_until_the_answer_time_and_not_after(self):
        first = self.app.view()["proposed"][0]
        offer = self.app.approve(first["partner_id"], "http://x")
        self.send(offer)
        ln = offer["lines"][0]
        self.app.respond(offer, [{"pallet_id": ln["pallet_id"], "cases": 1}])
        room = self.app.room_to_change(offer)
        self.assertIsNotNone(room, "before the answer time the partner may still change the answer")
        most = room[ln["pallet_id"]]
        self.assertTrue(1 <= most <= ln["cases"], "more only where food is still free, never above the offer")
        self.assertTrue(self.app.respond(offer, [{"pallet_id": ln["pallet_id"], "cases": ln["cases"] + 50}]))
        self.assertEqual(offer["lines"][0]["accepted"], most)
        self.app.state["settings"]["plan_time"] = "23:59"
        self.assertIsNone(self.app.room_to_change(offer), "after the answer time the answer is final")
        self.assertFalse(self.app.respond(offer, []))
        self.assertEqual(offer["lines"][0]["accepted"], most)

    def test_an_answer_staff_have_checked_is_final(self):
        first = self.app.view()["proposed"][0]
        offer = self.app.approve(first["partner_id"], "http://x")
        self.send(offer)
        self.app.respond(offer, [{"pallet_id": ln["pallet_id"], "cases": ln["cases"]} for ln in offer["lines"]])
        self.assertTrue(self.app.confirm_transport(offer, True, True))
        self.assertTrue(self.app.set_status(offer, "confirmed"))
        self.assertIsNone(self.app.room_to_change(offer), "once staff have checked Primarius, the partner calls")
        self.assertFalse(self.app.respond(offer, []))

    def test_staff_can_correct_a_date_and_record_food_placed_by_phone(self):
        v = self.app.view()
        est = next(p for p in v["pallets"] if p["basis_kind"] == "estimate")
        self.assertFalse(self.app.set_date(est["id"], 3), "the cutoff is hard: a date is never pushed out")
        self.assertIn(est["id"], [p["id"] for p in self.app.view()["pallets"]])
        self.assertTrue(self.app.set_date(est["id"], -1))  # staff looked: it is past its date, so it leaves the board
        after = self.app.view()
        self.assertNotIn(est["id"], [p["id"] for p in after["pallets"]])
        self.assertEqual(after["numbers"]["cases"], v["numbers"]["cases"] - est["free"])
        other = after["pallets"][0]
        self.assertTrue(self.app.place_manually(other["id"], 5, "mobile market"))
        self.assertEqual(self.app.view()["numbers"]["cases_by"]["manual"], 5)

    def test_a_retail_truck_rolling_in_at_3pm_is_planned_onto_later_trips(self):
        self.app.state["settings"]["plan_time"] = "15:00"
        self.app.save()
        self.assertTrue(self.app.roll_in("Driver E"))
        self.assertFalse(self.app.roll_in("Driver E"), "a truck rolls in once")
        v = self.app.view()
        landed = [p for p in v["pallets"] if p["incoming"]]
        self.assertTrue(landed)
        self.assertTrue(all(p["days_left"] <= 5 for p in landed), "long-life food is left to the ordering portal")
        self.assertTrue(any(p["going"] for p in landed))
        pl = self.app.plan()
        by_id = {p["id"]: p for p in pl["move"]}
        for o in pl["offers"]:
            for ln in o["lines"]:
                if by_id[ln["pallet_id"]]["incoming"]:
                    _, d, via = engine.fit(by_id[ln["pallet_id"]], pl["view"][o["partner_id"]],
                                           self.app.world["today"], self.app.state["settings"])
                    self.assertGreaterEqual(via["leaves"], 15 * 60, "only trips that leave after it rolled in")

    def test_a_new_order_is_a_new_trip_and_the_plan_is_redone(self):
        before = self.app.no_home()
        with_trip = set(self.app.base_trips)
        partner = next(p for p in sorted(self.app.plan()["view"]) if p not in with_trip
                       and self.app.plan()["view"][p]["cooler"])
        order = self.app.add_order(partner, "pickup", 0, "09:00")
        self.assertIsNotNone(order)
        trips = self.app.plan()["view"][partner]["trips"]
        self.assertTrue(any(t["kind"] == "pickup" and t["leaves"] == 9 * 60 for t in trips))
        self.assertLessEqual(self.app.no_home(), before, "a new trip never strands more food")
        self.assertIsNone(self.app.add_order("P-999", "pickup", 0, "09:00"), "unknown partner")

    def test_a_changed_export_is_picked_up_without_a_restart(self):
        import os, shutil
        folder = Path(tempfile.mkdtemp())
        for name in App.FILES:
            shutil.copy(DATA / name, folder / name)
        app = App(folder, folder / "state.json")
        total = app.view()["numbers"]["cases"]
        rows = (folder / "p1_inventory_on_hand.csv").read_text().splitlines()
        urgent_id = app.view()["pallets"][0]["id"]
        kept = [r for r in rows if not r.startswith(urgent_id + ",")]
        (folder / "p1_inventory_on_hand.csv").write_text("\n".join(kept) + "\n")
        os.utime(folder / "p1_inventory_on_hand.csv", (1, 1))
        self.assertLess(app.view()["numbers"]["cases"], total)

    def test_incoming_food_joins_the_plan(self):
        before = self.app.view()["numbers"]["cases"]
        self.app.add_incoming({"item": "Bread racks", "category": "Bakery", "storage": "Dry", "cases": 12,
                               "lbs_per_case": 20, "days_left": 1, "from_store": "S-11", "arrives": "13:00"})
        self.assertEqual(self.app.view()["numbers"]["cases"], before + 12)

    def test_incoming_food_never_outlasts_its_category_shelf_life(self):
        life = self.app.world["shelf_life"][("Bakery", "Dry")]
        p = self.app.add_incoming({"item": "Bread racks", "category": "Bakery", "storage": "Dry", "cases": 4,
                                   "lbs_per_case": 20, "days_left": life + 30})
        self.assertEqual(p["days_left"], life)

    def test_free_text_is_read_without_claude(self):
        note = claude_help._note_by_rules("S-11 extra bread, 12 trays, back by 1pm", self.app.world)
        self.assertEqual((note["category"], note["cases"], note["from_store"], note["arrives"]),
                         ("Bakery", 12, "S-11", "13:00"))
        lines = [{"pallet_id": "A", "cases": 10, "item": "x", "storage": "Dry"}]
        self.assertEqual(claude_help._reply_by_rules("sorry, can't today", lines)["lines"][0]["cases"], 0)
        self.assertEqual(claude_help._reply_by_rules("we can take 4", lines)["lines"][0]["cases"], 4)


if __name__ == "__main__":
    unittest.main()
