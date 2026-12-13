#!/usr/bin/env python3
"""ClaimFresh: a small web app for placing short-life food.

    python3 rescue/app.py            then open http://localhost:8765

Reads the food bank's exports from data/. Keeps its own notes (offers, replies,
incoming food) in rescue/state.json. It never writes to Primarius or any other
food bank system, and it sends nothing: staff copy each message and send it
themselves.
"""
import argparse
import history
import freshness
import copy
import json
import os
import secrets
import statistics
import threading
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import advisor
import claude_help
import engine
import refresh
import shared
import review
import communications
import access
import handoff
import holds
import changes
import fulfillment
import offline

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent / "design"  # Civic Console: one stylesheet and the OpenMoji pictograms
DESIGN_KINDS = {".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
# The coordinator's office line, shown on the partner page as a call button. Blank until staff set it:
#   RESCUE_COORDINATOR_PHONE="..." python3 rescue/app.py
PHONE = os.environ.get("RESCUE_COORDINATOR_PHONE", "").strip()


def clock_minutes(text):
    """'7:45 AM' -> 465. None when the text is not a time."""
    try:
        hm, half = str(text).split()
        h, m = (int(x) for x in hm.split(":"))
        return (h % 12 + (12 if half.upper() == "PM" else 0)) * 60 + m
    except ValueError:
        return None
STATIC = HERE / "static"
LOCK = threading.RLock()


class App:
    FILES = ("p1_inventory_on_hand.csv", "shared_partners.csv", "shared_distribution_calendar.csv",
             "p3_orders.csv", "p3_delivery_sheets.csv", "p1_store_pickups_week.csv", "p3_order_lines.csv")

    def __init__(self, data_dir, state_path, today=None, *, live=False):
        self.data_dir, self.state_path, self.today = Path(data_dir), Path(state_path), today
        # Preserve the bundled source even when a persisted refresh selects a
        # copied export folder.  Refresh can then offer a reviewed return path.
        self.original_data_dir, self.original_today = self.data_dir, self.today
        self.state = {"seq": 0, "version": 0, "offers": [], "incoming": [], "log": [], "dates": {}, "manual": [],
                      "rolled": {}, "orders": [], "locks": {}, "settings": dict(engine.DEFAULTS)}
        if self.state_path.exists():
            try:
                self.state.update(json.loads(self.state_path.read_text()))
            except (json.JSONDecodeError, OSError) as err:
                raise ValueError("Cannot read the saved desk. Check the state file before restarting.") from err
            if bool(self.state.get("live")) != live:
                raise ValueError("Planning and Live use separate records. Choose another --state file.")
        self.state["live"] = live
        if live:
            self.state["settings"].update(follow_clock=True, plan_time=self.local_time())
        limits = self.state["settings"].get("surplus_limits", {})
        self.state["settings"] = {**engine.DEFAULTS, **{k: v for k, v in self.state["settings"].items()
                                                         if k in self.ON_THE_PAGE}}
        self.state["settings"]["surplus_limits"] = limits
        snapshot = self.state.get("snapshot")
        if snapshot:
            self.data_dir = self.state_path.parent / Path(snapshot["folder"]).name
            self.today = snapshot["day"]
        self._cache = (None, None)
        self.load_exports()

    def stamps(self):
        return {n: (self.data_dir / n).stat().st_mtime for n in self.FILES if (self.data_dir / n).exists()}

    def load_exports(self):
        """Read the exports. Called at the start and again whenever a file in data/ changes."""
        self.world = engine.load(self.data_dir, self.today)
        holds.load(self)
        self.order_changes = changes.build(self.data_dir, self.world["today"])
        retail = [p for p in self.world["pallets"] if p["source"] == "Retail rescue" and p["lb_case"] > 0]
        by_cat = defaultdict(list)
        for p in retail or self.world["pallets"]:
            by_cat[(p["category"], p["storage"])].append(p["lb_case"])
        self.world["case_lb"] = {k: round(statistics.median(v), 1) for k, v in by_cat.items()}
        # What the retail trucks due today usually bring: the same stores, same weekday, last week.
        life = defaultdict(list)
        for p in retail:
            if p["export_days_left"] is not None and p[engine.SYSTEM_DATE]:
                life[(p["category"], p["storage"])].append(
                    p["export_days_left"] + (self.world["today"] - engine.date.fromisoformat(p[engine.SYSTEM_DATE])).days)
        self.retail_life = {k: max(0, round(statistics.median(v))) for k, v in life.items()}
        self.trucks = self.expected_trucks()
        self.base_trips = {pid: list(ts) for pid, ts in self.world["trips"].items()}
        self.seen = self.stamps()
        self.compose_trips()

    def compose_trips(self):
        """Trips from the export, plus orders staff recorded since."""
        trips = defaultdict(list, {pid: list(ts) for pid, ts in self.base_trips.items()})
        for o in self.state["orders"]:
            trips[o["partner_id"]].append({"day": engine.date.fromisoformat(o["day"]), "order_no": o["id"],
                                           "kind": o["kind"], "time": o["time"], "status": "Entered",
                                           "window": "", "driver": ""})
        self.world["trips"] = trips
        self._cache = (None, None)

    @staticmethod
    def local_day():
        return datetime.now(ZoneInfo("America/Chicago")).date().isoformat()

    @staticmethod
    def local_time():
        return datetime.now(ZoneInfo("America/Chicago")).strftime("%H:%M")

    def keep_up(self):
        """Keep planning: pick up a changed export, and follow the clock if asked."""
        if self.stamps() != self.seen:
            before_orders = {t["order_no"] for ts in self.base_trips.values() for t in ts}
            before_pallets = {p["id"] for p in self.world["pallets"]}
            self.load_exports()
            orders = len({t["order_no"] for ts in self.base_trips.values() for t in ts} - before_orders)
            pallets = len({p["id"] for p in self.world["pallets"]} - before_pallets)
            freshness.record_import(self)
            self.log(f"A new export was loaded: {orders} new orders and {pallets} new pallets. The plan was redone.")
            self.save()
        if self.state.get("live"):
            self.state["settings"]["follow_clock"] = True
        if self.state["settings"].get("follow_clock"):
            now = self.local_time()
            if now != self.state["settings"]["plan_time"]:
                self.state["settings"]["plan_time"] = now
                self.save(clock_tick=True)

    def no_home(self):
        return sum(u["cases"] for u in self.plan()["unplaced"].values())

    def add_order(self, partner_id, kind, day_offset, time):
        if partner_id not in self.world["partners"] or engine.minutes(str(time)) is None:
            return None
        before = self.no_home()
        day = self.world["today"] + engine.timedelta(days=max(0, min(7, int(engine.num(day_offset)))))
        order = {"id": self.next_id("NEW"), "partner_id": partner_id, "day": day.isoformat(),
                 "kind": "delivery" if kind == "delivery" else "pickup", "time": str(time)[:5]}
        self.state["orders"].append(order)
        self.compose_trips()
        self.state["version"] += 1
        gained = before - self.no_home()
        self.log(f"A new order came in: {partner_id}, {order['kind']} {engine.nice_date(day, self.world['today'])} "
                 f"at {engine.clock(order['time'])}. The plan was redone"
                 + (f" and {gained} more cases have a home." if gained > 0 else "; no more cases found a home."),
                 partner_id)
        self.save()
        return order

    ON_THE_PAGE = ("plan_time", "lb_max_per_household", "lb_per_item", "horizon", "same_day_extra_trips",
                   "next_day_pickups", "follow_clock", "whole_pallet_ids", "whole_pallet_item_codes")
    SHELF = {"Bakery": ("Bakery", "Dry"), "Produce": ("Produce", "Refrigerated"), "Dairy": ("Dairy", "Refrigerated"),
             "Deli / prepared": ("Deli / prepared", "Refrigerated"), "Meat / protein": ("Meat / protein", "Frozen")}

    def expected_trucks(self):
        """Today's store-pickup trucks from the delivery sheet, with what the same
        stores gave on the same weekday in the pickup log."""
        log_path = self.data_dir / "p1_store_pickups_week.csv"
        log = engine.read_csv(log_path) if log_path.exists() else []
        weekday = engine.DAY[self.world["today"].weekday()]
        by_driver = defaultdict(list)
        for stop in self.world["store_stops"]:
            by_driver[stop["driver"]].append(stop)
        trucks = []
        for driver, stops in sorted(by_driver.items()):
            going = {s["store"] for s in stops if not s["note"].lower().startswith("skipped")}
            lbs = defaultdict(float)
            for r in log:
                if r["store_id"] in going and r["weekday"][:3] == weekday and r["category_as_entered"] in self.SHELF:
                    lbs[r["category_as_entered"]] += engine.num(r["pounds"])
            load = []
            for cat, pounds in sorted(lbs.items(), key=lambda kv: -kv[1]):
                key = self.SHELF[cat]
                case_lb = self.world["case_lb"].get(key, 20)
                # The cutoff is hard: food entered today never outlasts its category's shelf life.
                guess = self.retail_life.get(key, self.world["shelf_life"].get(key, 2))
                load.append({"category": key[0], "storage": key[1], "lbs": round(pounds),
                             "cases": max(1, round(pounds / case_lb)), "lbs_per_case": case_lb,
                             "days_left": min(guess, self.world["shelf_life"].get(key, guess))})
                load[-1]["decide_now"] = load[-1]["days_left"] <= 5
            trucks.append({"driver": driver, "when": stops[0]["when"] or "today", "stores": len(going),
                           "skipped": len(stops) - len(going),
                           "extra_bread": sum("extra bread" in s["note"] for s in stops), "load": load})
        return trucks

    def orders_ahead(self):
        """Orders that give a trip inside the window the plan looks at."""
        today, ahead = self.world["today"], self.state["settings"]["look_ahead"]
        ts = [t for v in self.world["trips"].values() for t in v if 0 <= (t["day"] - today).days <= ahead]
        return {"all": len(ts), "pickups": sum(t["kind"] == "pickup" for t in ts),
                "deliveries": sum(t["kind"] == "delivery" for t in ts),
                "open": sum(t["status"] in ("Entered", "Reviewed") for t in ts)}

    def roll_in(self, driver):
        truck = next((t for t in self.trucks if t["driver"] == driver), None)
        if truck is None or driver in self.state["rolled"]:
            return False
        now = self.state["settings"]["plan_time"]
        self.state["rolled"][driver] = now
        for item in truck["load"]:
            if not item["decide_now"]:
                continue  # long enough life for the normal ordering portal
            self.add_incoming({"item": f"{item['category'].split(' /')[0].upper()} OFF {driver.upper()}'S TRUCK",
                               "category": item["category"], "storage": item["storage"], "cases": item["cases"],
                               "lbs_per_case": item["lbs_per_case"], "days_left": item["days_left"],
                               "arrives": now, "from_store": f"{truck['stores']} stores"}, quiet=True)
        self.log(f"{driver}'s truck rolled in at {engine.clock(now)} with food from {truck['stores']} stores. "
                 "It joined the plan.")
        self.save()
        return True

    # ---------------------------------------------------------------- state

    def save(self, clock_tick=False):
        base = getattr(self, "clock_base", self.state["version"])
        self.state["version"] += 1
        self.clock_base = base if clock_tick else self.state["version"]
        self.clock_end = self.state["version"]
        tmp = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.state_path)

    def log(self, text, partner_id=""):
        self.state["log"].append({"at": self.local_time(), "text": text, "partner_id": partner_id})

    def next_id(self, prefix):
        self.state["seq"] += 1
        return f"{prefix}-{self.state['seq']:03d}"

    def held_and_blocked(self):
        held, blocked, asked = [], set(), set()
        for o in self.state["offers"]:
            took_all = (o["status"] in ("accepted", "confirmed")
                        and all(ln["accepted"] == ln["cases"] for ln in o["lines"]))
            if o["status"] != "cancelled" and not took_all:
                # Waiting, declined, silent, or took less than offered: not asked again today.
                # A partner who took everything can be offered food that arrives later.
                asked.add(o["partner_id"])
            for ln in o["lines"]:
                pair = (ln["pallet_id"], o["partner_id"])
                if o["status"] in ("draft", "sent"):
                    held.append({"pallet_id": ln["pallet_id"], "partner_id": o["partner_id"], "cases": ln["cases"]})
                elif o["status"] in ("accepted", "confirmed"):
                    if ln["accepted"]:
                        held.append({"pallet_id": ln["pallet_id"], "partner_id": o["partner_id"],
                                     "cases": ln["accepted"]})
                    if ln["accepted"] < ln["cases"]:
                        blocked.add(pair)
                elif o["status"] in ("declined", "expired"):
                    blocked.add(pair)
        for m in self.state["manual"]:  # food staff placed themselves, by phone or another way
            held.append({"pallet_id": m["pallet_id"], "partner_id": "", "cases": m["cases"]})
        return held, blocked, asked

    def plan(self):
        if self._cache[0] != self.state["version"]:
            held, blocked, asked = self.held_and_blocked()
            self._cache = (self.state["version"], engine.plan(
                self.world, self.state["settings"], self.state["incoming"], held, blocked, asked,
                self.state["dates"], self.state["locks"]))
        return self._cache[1]

    def set_surplus(self, pid, pounds, version):
        self.keep_up()
        if version != self.state["version"] or pid not in self.world["partners"]:
            return "The plan changed. Review the current partner list."
        if pounds is not None and (type(pounds) is not int or not 0 <= pounds <= 1000000):
            return "Enter a whole number of pounds, or clear the field for the estimate."
        limits = self.state["settings"].setdefault("surplus_limits", {})
        if pounds is None:
            limits.pop(pid, None)
        else:
            limits[pid] = pounds
        self.log(f"{pid} surplus limit changed to " + ("the household estimate" if pounds is None else f"{pounds} lb"), pid)
        self.save()
        return None

    def reserved_summary(self):
        """Existing offers retain their quantities when a planning limit changes."""
        stock = {p["id"]: p for p in self.world["pallets"] + self.state["incoming"]}
        totals = {}
        for o in self.state["offers"]:
            if o["status"] not in ("draft", "sent", "accepted", "confirmed"):
                continue
            row = totals.setdefault(o["partner_id"], {"cases": 0, "lbs": 0, "pending": False})
            row["pending"] |= o["status"] in ("draft", "sent")
            for line in o["lines"]:
                count = line["cases"] if o["status"] in ("draft", "sent") else line["accepted"]
                pallet = stock.get(line["pallet_id"])
                row["cases"] += count
                row["lbs"] += count * (pallet["lb_case"] if pallet else line["lbs"] / line["cases"])
        for row in totals.values():
            row["lbs"] = round(row["lbs"], 1)
        return totals

    def protected_pallets(self):
        ids = {r["pallet_id"] for r in self.held_and_blocked()[0]}
        ids.update(self.state["dates"])
        ids.update(self.state["settings"].get("whole_pallet_ids", ()))
        for lock in self.state["locks"].values():
            ids.update(lock)
        return ids

    def set_whole(self, pallet_id, whole, version):
        self.keep_up()
        if version != self.state["version"] or type(whole) is not bool:
            return "Refresh the plan and review the current pallet."
        p = next((p for p in self.plan()["move"] if p["id"] == pallet_id), None)
        if not p:
            return "This pallet is no longer in the plan."
        if any(h["pallet_id"] == pallet_id for h in self.held_and_blocked()[0]) or any(
                lock.get(pallet_id) for lock in self.state["locks"].values()):
            return "Review existing offers, placements and locked quantities before changing this pallet."
        settings = self.state["settings"]
        ids = set(settings.get("whole_pallet_ids", []))
        if not whole and pallet_id not in ids:
            return "Check the product’s split rule before changing this pallet."
        (ids.add if whole else ids.discard)(pallet_id)
        settings["whole_pallet_ids"] = sorted(ids)
        self.log(f"{pallet_id}: " + ("whole pallet only" if whole else "case splits allowed"))
        self.save()

    def adjust_offer(self, pid, quantities, version):
        """Validate the entire proposal before replacing any previous lock."""
        self.keep_up()
        if version != self.state["version"]:
            return "Plan changed. Reopen this offer to review the current quantities."
        locks = dict(self.state["locks"])
        if quantities is None and pid in locks:
            del locks[pid]
        else:
            offer = next((o for o in self.plan()["offers"] if o["partner_id"] == pid), None)
            if not offer or not isinstance(quantities, dict):
                return "Review a current proposal first."
            allowed = {l["pallet_id"] for l in offer["lines"]} | set(locks.get(pid, {}))
            if set(quantities) != allowed or any(type(v) is not int or v < 0 for v in quantities.values()):
                return "Use whole case counts for the listed pallets."
            if not any(quantities.values()):
                return "Keep at least one case in this offer."
            if any(not l.get("can_split", True) and quantities[l["pallet_id"]] not in (0, l["cases"])
                   for l in offer["lines"]):
                return "A whole pallet must be offered in full or left out."
            locks[pid] = quantities
            held, blocked, asked = self.held_and_blocked()
            trial = engine.plan(self.world, self.state["settings"], self.state["incoming"],
                                held, blocked, asked, self.state["dates"], locks)
            if trial["lock_errors"]:
                return next(iter(trial["lock_errors"].values()))
        self.state["locks"] = locks
        self.log(f"{pid} allocation " + ("locked" if pid in locks else "unlocked") +
                 ". Replanned the remaining cases.", pid)
        self.save()
        return None

    # ---------------------------------------------------------------- what the page shows

    def use_by(self, p):
        d = p["days_left"]
        if d is None:
            return "Check label", "No planning date"
        word = "today" if d <= 0 else "by tomorrow" if d == 1 else f"within {d} days"
        return word, {engine.HFB_BASIS: f"HFB · {p.get('hfb_cutoff', '')}",
                      "label": "Label · verify", "checked by staff today": "checked by staff today",
                      engine.RULE_BASIS: "Category estimate"}.get(
            p["basis"], "Staff estimate")

    @staticmethod
    def basis_kind(p):
        return {engine.HFB_BASIS: "guideline", "label": "label", "checked by staff today": "staff"}.get(p["basis"], "estimate")

    def pallet_json(self, p):
        word, basis = self.use_by(p)
        notes = []
        if self.basis_kind(p) == "estimate":
            notes.append("No recorded label date. Check the pallet and shorten the cutoff if needed.")
        if p["incoming"]:
            notes.append("Reported by staff. Not in Primarius yet")
        if p["posted"]:
            notes.append("On the ordering portal: check Primarius before promising it")
        if p["sorted_on"]:
            notes.append(f"Sorted box: the donation date on record ({p['donated']}) is older than the food")
        if p["location"] == "DOCK":
            notes.append("Still on the dock")
        return {"id": p["id"], "item": p["item"], "category": p["category"], "storage": p["storage"],
                "source": p["source"], "days_left": p["days_left"], "use_by": word, "basis": basis,
                "on_hand": p["on_hand"], "promised": p["promised"], "free": p["free"],
                "can_split": engine.can_split(p, self.state["settings"]),
                "date_assessment": p.get("date_assessment") or engine.date_assessment(p),
                "lbs": round(p["free"] * p["lb_case"]), "location": p["location"], "notes": notes,
                "incoming": p["incoming"], "basis_kind": self.basis_kind(p), "guideline": engine.guideline(p)}

    def view(self):
        self.keep_up()
        pl = self.plan()
        by_id = {p["id"]: p for p in pl["move"]}
        going = defaultdict(list)
        for o in pl["offers"]:
            for ln in o["lines"]:
                going[ln["pallet_id"]].append({"partner_id": o["partner_id"], "cases": ln["cases"], "state": "proposed"})
        for o in self.state["offers"]:
            for ln in o["lines"]:
                if o["status"] in ("draft", "sent"):
                    going[ln["pallet_id"]].append({"partner_id": o["partner_id"], "cases": ln["cases"], "state": "offered"})
                elif o["status"] in ("accepted", "confirmed") and ln["accepted"]:
                    going[ln["pallet_id"]].append({"partner_id": o["partner_id"], "cases": ln["accepted"],
                                                   "state": o["status"]})
        for m in self.state["manual"]:
            going[m["pallet_id"]].append({"partner_id": m["how"], "cases": m["cases"], "state": "manual"})
        pallets = []
        for p in pl["move"]:
            j = self.pallet_json(p)
            j["going"] = going[p["id"]]
            j["unplaced"] = pl["unplaced"].get(p["id"])
            pallets.append(j)
        offers = []
        for o in pl["offers"]:
            lines = [{**ln, "item": by_id[ln["pallet_id"]]["item"], "storage": by_id[ln["pallet_id"]]["storage"],
                      "use_by": self.use_by(by_id[ln["pallet_id"]])[0],
                      "verify_rule": self.basis_kind(by_id[ln["pallet_id"]]) == "label",
                      "estimated": self.basis_kind(by_id[ln["pallet_id"]]) == "estimate"} for ln in o["lines"]]
            offers.append({**o, "lines": lines, "order_hold": holds.blocked(self, o)})

        lbs = {"proposed": 0, "offered": 0, "accepted": 0, "manual": 0, "none": 0}
        cases = dict(lbs)
        for p in pl["move"]:
            for g in going[p["id"]]:
                key = "accepted" if g["state"] in ("accepted", "confirmed") else g["state"]
                lbs[key] += g["cases"] * p["lb_case"]
                cases[key] += g["cases"]
            if p["id"] in pl["unplaced"]:
                lbs["none"] += pl["unplaced"][p["id"]]["lbs"]
                cases["none"] += pl["unplaced"][p["id"]]["cases"]

        trip_lbs = {"planned": 0, "new": 0}
        for o in offers:
            for ln in o["lines"]:
                trip_lbs["planned" if ln["via"] in engine.PLANNED else "new"] += ln["lbs"]
        everything = {p["id"]: p for p in self.world["pallets"] + self.state["incoming"]}
        date_changes = [{"id": k, "item": everything[k]["item"],
                         "now": "past its date" if v < 0 else "longer than 2 days" if v > 2 else
                                ["today only", "through tomorrow", "within 2 days"][v]}
                        for k, v in self.state["dates"].items() if k in everything]

        history = defaultdict(lambda: {"offers": 0, "accepted_cases": 0, "offered_cases": 0, "declined": 0,
                                       "no_reply": 0, "waiting": 0})
        for o in self.state["offers"]:
            if o["status"] == "draft" or (o["status"] == "cancelled" and not o.get("sent_at")):
                continue
            h = history[o["partner_id"]]
            h["offers"] += 1
            h["offered_cases"] += sum(ln["cases"] for ln in o["lines"])
            h["accepted_cases"] += sum(ln["accepted"] or 0 for ln in o["lines"])
            h["declined"] += o["status"] == "declined"
            h["no_reply"] += o["status"] == "expired"
            h["waiting"] += o["status"] == "sent"
        learned = []
        for pid, h in sorted(history.items()):
            p = self.world["partners"][pid]
            learned.append({"partner_id": pid, "type": p["type"], "town": p["town"],
                            "on_file": p["same_day"], **h})

        sheet = []
        for o in self.state["offers"]:
            if o["status"] == "confirmed" and not self.past_cutoff(o) and not holds.blocked(self, o):
                for ln in o["lines"]:
                    if ln["accepted"]:
                        p = by_id.get(ln["pallet_id"]) or next(
                            (x for x in self.world["pallets"] + self.state["incoming"] if x["id"] == ln["pallet_id"]), {})
                        sheet.append({"offer_id": o["id"], "partner_id": o["partner_id"], "label": o["label"], "how": o["trip_text"],
                                      "order": o.get("order"),
                                      "pallet_id": ln["pallet_id"], "location": p.get("location", ""),
                                      "item": ln["item"], "storage": ln["storage"], "cases": ln["accepted"],
                                      "checked": True, "note": o.get("reply_note", "")})
        sheet.sort(key=lambda r: (r["location"], r["partner_id"]))
        fulfillment.annotate(self, sheet)

        today = self.world["today"]
        conflicts = []
        for p in self.world["pallets"]:
            days = p["days_left"]
            if not p["promised"] or days is None:
                continue
            adjusted = min(days, self.state["dates"].get(p["id"], days))
            if adjusted < 0:
                conflicts.append({"id": p["id"], "item": p["item"], "location": p["location"],
                                  "promised": p["promised"], "days": -adjusted,
                                  "basis": "Staff cutoff" if adjusted < days else self.use_by(p)[1]})
        checks = []
        for p in self.world["pallets"] + self.state["incoming"]:
            assessment = p.get("date_assessment") or engine.date_assessment(p)
            days = self.state["dates"].get(p["id"], p["days_left"])
            if not p["on_hand"]:
                continue
            overdue = days is not None and days < 0
            needs_review = assessment["status"] == "review" and (
                days is None or days <= self.state["settings"]["horizon"] or p["item_code"] == "P1152")
            if overdue or needs_review or assessment["status"] == "hold":
                row = self.pallet_json(dict(p, days_left=days))
                if overdue:
                    row["date_assessment"] = dict(assessment, text="Past planning cutoff. Keep off new offers. " + assessment["text"])
                checks.append(row)
        review.enrich(self, pl, pallets)
        communication = communications.build(self.world, offers, self.data_dir, self.state["settings"]["look_ahead"], pallets)
        if self.state.get("live"):
            communication["drafts"] = []  # Live messages belong only to checked reservations.
        return {
            "plan_id": handoff._plan_id(self),
            "live": bool(self.state.get("live")), "source": freshness.summary(self),
            "calendar_review": review.calendar_review(self, pallets),
            "markets": review.markets(self),
            **communication,
            "checks": checks, "export_day": today.isoformat(),
            "today_orders": holds.orders(self), "holds": holds.build(self, checks),
            "has_order_lines": self.has_lines,
            "order_changes": self.order_changes,
            "fulfillment_started": list(self.state.get("fulfillment", {})),
            "partner_towns": {pid: p["town"] for pid, p in self.world["partners"].items()},
            "conflicts": conflicts,
            "capacity": {pid: pv["cap_all"] for pid, pv in pl["view"].items()},
            "reserved": self.reserved_summary(),
            "version": self.state["version"],
            "today": f"{engine.DAY[today.weekday()]}, {today:%b} {today.day}",
            "plan_time": engine.clock(self.state["settings"]["plan_time"]),
            "trucks_start": engine.clock(self.state["settings"]["trucks_start"]),
            "settings": self.state["settings"], "claude": claude_help.status(),
            "numbers": {"pallets": len(pl["move"]), "cases": sum(p["free"] for p in pl["move"]),
                        "lbs": round(sum(p["free"] * p["lb_case"] for p in pl["move"])),
                        "past": len(pl["past"]), "partners_in_window": len(pl["view"]),
                        "lbs_by": {k: round(v) for k, v in lbs.items()}, "cases_by": cases,
                        "trip_lbs": trip_lbs},
            "date_changes": date_changes,
            "locks": self.state["locks"], "lock_errors": pl["lock_errors"],
            "compare": pl["compare"], "pallets": pallets,
            "past": [self.pallet_json(p) for p in pl["past"]],
            "proposed": offers, "offers": [self.staff_offer(o)
                                              for o in reversed(self.state["offers"])],
            "incoming": [self.pallet_json(p) for p in self.state["incoming"]],
            "learned": learned, "sheet": sheet, "log": list(reversed(self.state["log"]))[:40],
            "spoiled_signs": list(engine.SPOILED_SIGNS),
            "orders_ahead": self.orders_ahead(), "new_orders": list(reversed(self.state["orders"])),
            "partner_ids": sorted(self.world["partners"]),
            "days": [{"offset": i, "label": engine.nice_date(today + engine.timedelta(days=i), today)}
                     for i in range(self.state["settings"]["look_ahead"] + 1)],
            "trucks": [{**t, "rolled_in": engine.clock(self.state["rolled"][t["driver"]])
                        if t["driver"] in self.state["rolled"] else ""} for t in self.trucks],
            "categories": [{"category": c, "storage": s, "case_lb": self.world["case_lb"].get((c, s), 20),
                            "days": self.world["shelf_life"].get((c, s), 3)} for c, s in self.world["categories"]],
        }

    # ---------------------------------------------------------------- actions

    def message(self, offer, base_url):
        when = offer["when"]
        lines = "\n".join(
            f"- {ln['cases']} case{'s' if ln['cases'] != 1 else ''} of {ln['item']} ({ln['storage'].lower()}), "
            f"about {ln['lbs']:,} lb, "
            f"planned distribution {ln['use_by']}"
            + (" by our estimate, so please check it when you collect" if ln.get("estimated") else "")
            + (f". It reaches our dock around {ln['arrives']}" if ln.get("arrives") else "")
            for ln in offer["lines"])
        how = {
            "pickup": "We can add it to the order you are already collecting at our dock.",
            "delivery": "If our dispatcher confirms room, it would come on the truck already bringing your order.",
            "truck": "It would come on the truck that drops your market pallets.",
            "nextday": "It would need to be collected at our dock in Conroe on a morning before your distribution.",
            "extra": "It would need an extra trip to our dock in Conroe today.",
        }[offer["trip_kind"]]
        order_no = (offer.get("order") or {}).get("order_no")
        if order_no:
            how += f" These cases are in addition to order {order_no}."
        return (
            f"Hello,\n\nWe have short-life food available for your distribution {when}:\n\n{lines}\n\n{how}\n\n"
            f"Please answer by {offer['respond_by']} at this link. You can take all of it, a smaller amount, "
            f"or decline:\n{base_url}/partner?t={offer['token']}\n\n"
            "Thank you,\n[Your name], Montgomery County Food Bank")

    def approve(self, partner_id, base_url, review_version=None):
        if self.state.get("live") and not freshness.summary(self)["day_ok"]:
            return None
        current = self.view()
        if review_version is not None and review_version != current["version"]:
            return None
        group = next((o for o in current["proposed"] if o["partner_id"] == partner_id), None)
        if group is None or group["order_hold"] or partner_id in current["lock_errors"]:
            return None
        return self._approve_group(group, base_url)

    def _approve_group(self, group, base_url):
        partner_id = group["partner_id"]
        offer = {
            "id": self.next_id("OF"), "token": secrets.token_urlsafe(24), "partner_id": partner_id,
            "label": group["label"], "type": group["type"], "town": group["town"], "status": "draft",
            "when": group["when"], "trip_kind": group["trip"]["kind"], "trip_text": group["trip"]["text"],
            "order": group["trip"].get("order"),
            "respond_by": "", "latest_reply": group["latest_reply"], "base_url": base_url,
            "lines": [{**ln, "accepted": None} for ln in group["lines"]],
            "reply_note": "", "read_by": "",
            "transport_confirmed": False, "receiving_confirmed": False,
        }
        offer["subject"] = "Same-day food available: Montgomery County Food Bank"
        offer["message"] = self.draft_message(offer)
        self.state["offers"].append(offer)
        self.state["locks"].pop(partner_id, None)
        self.log(f"Staff reserved {sum(ln['cases'] for ln in offer['lines'])} cases for a draft to {partner_id}.", partner_id)
        self.save()
        return offer

    def minutes_left(self, offer):
        due = clock_minutes(offer["respond_by"])
        now = engine.minutes(self.state["settings"]["plan_time"])
        if offer.get("sent_day") and self.state["settings"]["follow_clock"] and offer["sent_day"] != datetime.now(ZoneInfo("America/Chicago")).date().isoformat():
            return 0
        return due - now if due is not None and now is not None else None

    def overdue(self, offer):
        left = self.minutes_left(offer)
        return offer["status"] == "sent" and (left is None or left <= 0)

    def proposed_deadline(self, offer):
        settings = self.state["settings"]
        now = engine.minutes(settings["plan_time"])
        limit = offer.get("latest_reply")
        if now is None or limit is None or now >= limit or self.past_cutoff(offer) or holds.blocked(self, offer):
            return ""
        if freshness.valid(self, offer):
            # The deadline in a message already opened in a mail app must not drift on every tick.
            deadline = self.state["freshness"]["verified"][offer["id"]]["deadline"]
            return deadline if now < clock_minutes(deadline) <= limit else ""
        extension = offer["status"] == "sent"
        if extension and offer.get("sent_day") and settings["follow_clock"] and offer["sent_day"] != datetime.now(ZoneInfo("America/Chicago")).date().isoformat():
            return ""
        if extension and not self.overdue(offer):
            return ""
        end = min(limit, now + (15 if extension else settings["answer_minutes"]))
        return engine.clock(f"{end // 60:02}:{end % 60:02}")

    def draft_message(self, offer):
        if self.state.get("live") and not freshness.valid(self, offer):
            return ""
        deadline = self.proposed_deadline(offer)
        return self.message(dict(offer, respond_by=deadline), offer["base_url"]) if deadline else ""

    def staff_offer(self, offer):
        row = dict(offer, past_cutoff=self.past_cutoff(offer), order_hold=holds.blocked(self, offer),
                   trip_issue=self.trip_issue(offer),
                   revision=shared.revision(offer), overdue=self.overdue(offer),
                   minutes_left=self.minutes_left(offer), proposed_deadline="")
        if offer["status"] == "draft" or row["overdue"]:
            row["proposed_deadline"] = self.proposed_deadline(offer)
        if offer["status"] == "draft":
            row["inventory_verified"] = freshness.valid(self, offer)
            row["message"] = self.draft_message(offer)
        return row

    def mark_sent(self, offer, channel, deadline=None):
        if self.state.get("live") and not freshness.valid(self, offer):
            return False
        if offer["status"] != "draft" or channel not in ("email", "sms", "phone", "other"):
            return False
        due = self.proposed_deadline(offer)
        if not due or (deadline is not None and deadline != due):
            return False
        now = self.state["settings"]["plan_time"]
        offer.update(status="sent", channel=channel, sent_at=now, respond_by=due,
                     sent_day=datetime.now(ZoneInfo("America/Chicago")).date().isoformat())
        offer["message"] = self.message(offer, offer["base_url"])
        self.log(f"Staff recorded contact by {channel} at {now}. Reply due by {due}.", offer["partner_id"])
        self.save()
        return True

    def extend(self, offer, deadline):
        if not self.overdue(offer) or not deadline or deadline != self.proposed_deadline(offer):
            return False
        offer["respond_by"] = deadline
        offer["message"] = self.message(offer, offer["base_url"])
        self.log(f"Staff extended the response window to {deadline}.", offer["partner_id"])
        self.save()
        return True

    def find(self, offer_id=None, token=None):
        return next((o for o in self.state["offers"] if o["id"] == offer_id or (token and o["token"] == token)), None)

    def past_cutoff(self, offer):
        if self.state.get("live") and not freshness.summary(self)["day_ok"]:
            return True
        """An existing link cannot authorize a pallet whose cutoff has passed."""
        if offer["status"] not in ("draft", "sent", "accepted", "confirmed"):
            return False
        past = {p["id"] for p in self.plan()["past"]}
        past.update(p["id"] for p in self.world["pallets"] + self.state["incoming"]
                    if p["storage"] == "Frozen" and not p.get("label_date"))
        return any(ln["pallet_id"] in past for ln in offer["lines"]
                   if offer["status"] in ("draft", "sent") or ln.get("accepted"))

    def room_to_change(self, offer):
        """A partner who accepted may change the answer until the answer time (design review, Dec 12).
        Returns the most they may now take of each pallet, or None when the answer is final.
        Taking more depends on what is still free. Once staff have checked Primarius, the partner calls."""
        if offer["status"] != "accepted" or self.past_cutoff(offer):
            return None
        if (self.minutes_left(offer) or 0) <= 0:
            return None
        free = {p["id"]: p["free"] for p in self.plan()["move"]}
        taken = defaultdict(int)
        for h in self.held_and_blocked()[0]:
            taken[h["pallet_id"]] += h["cases"]
        return {ln["pallet_id"]: min(ln["cases"], (ln["accepted"] or 0)
                                     + max(0, free.get(ln["pallet_id"], 0) - taken[ln["pallet_id"]]))
                for ln in offer["lines"]}

    def respond(self, offer, lines, note="", read_by="the partner's page"):
        room = self.room_to_change(offer)
        if self.overdue(offer) or self.past_cutoff(offer) or (offer["status"] != "sent" and room is None):
            return False
        changed = offer["status"] != "sent"
        want = {ln["pallet_id"]: int(ln.get("cases") or 0) for ln in lines}
        for ln in offer["lines"]:
            if not ln.get("can_split", True):
                amount = want.get(ln["pallet_id"], 0)
                if amount not in (0, ln["cases"]) or (room and amount > room[ln["pallet_id"]]):
                    return False
        for ln in offer["lines"]:
            most = room[ln["pallet_id"]] if room else ln["cases"]
            ln["accepted"] = max(0, min(most, want.get(ln["pallet_id"], 0)))
        took, asked = sum(ln["accepted"] for ln in offer["lines"]), sum(ln["cases"] for ln in offer["lines"])
        offer["status"] = "accepted" if took else "declined"
        offer["transport_confirmed"] = False
        offer["receiving_confirmed"] = False
        offer["reply_note"], offer["read_by"] = note, read_by
        if read_by == "the partner's page":
            offer["updated_by"] = "the partner"
        self.log(f"{offer['partner_id']} " + ("changed their answer and " if changed else "")
                 + (f"accepted {took} of {asked} cases" if took else "declined")
                 + (f": \"{note}\"" if note else "") + ". The plan was redone for what is left.", offer["partner_id"])
        self.save()
        return True

    def trip_issue(self, offer):
        """Recheck the loading window, independently of the partner's reply deadline."""
        if offer["status"] != "accepted":
            return ""
        now = engine.minutes(self.local_time() if self.state.get("live") else self.state["settings"]["plan_time"])
        limits = [line.get("handoff_by", offer.get("latest_reply"))
                  for line in offer["lines"] if line.get("accepted")]
        if now is None or not limits or None in limits:
            return "Trip time unavailable"
        end = min(limits)
        if now >= end:
            return "Trip cutoff passed · " + engine.clock(f"{end // 60:02d}:{end % 60:02d}")
        return ""

    def set_status(self, offer, status):
        if status == "confirmed" and (self.trip_issue(offer) or holds.blocked(self, offer)):
            return False
        if status == "confirmed" and not (offer.get("transport_confirmed") and offer.get("receiving_confirmed")):
            return False
        ok = {"confirmed": ("accepted",), "expired": ("sent",), "cancelled": ("draft", "sent", "accepted")}[status]
        if offer["status"] not in ok or (status == "confirmed" and self.past_cutoff(offer)):
            return False
        offer["status"] = status
        self.log({"confirmed": f"Staff checked Primarius and confirmed {offer['partner_id']}'s food for the warehouse",
                  "expired": f"No reply from {offer['partner_id']}. The plan was redone without them",
                  "cancelled": f"Staff withdrew the offer to {offer['partner_id']}"}[status], offer["partner_id"])
        self.save()
        return True

    def confirm_transport(self, offer, transport, receiving):
        if offer["status"] != "accepted" or self.past_cutoff(offer) or self.trip_issue(offer):
            return False
        offer["transport_confirmed"] = bool(transport)
        offer["receiving_confirmed"] = bool(receiving)
        self.save()
        return True

    def add_incoming(self, f, quiet=False):
        cases = max(0, int(engine.num(f.get("cases"))))
        lb_case = max(0.1, engine.num(f.get("lbs_per_case"), 20))
        pallet = {
            "id": self.next_id("IN"), "item_code": "IN-" + (f.get("item") or "food")[:12].upper(),
            "item": (f.get("item") or "Incoming food")[:60], "category": f.get("category") or "Bakery",
            "storage": f.get("storage") if f.get("storage") in claude_help.STORAGE else "Dry",
            "source": "Retail rescue" + (f" ({f['from_store']})" if f.get("from_store") else ""),
            "days_left": max(0, int(engine.num(f.get("days_left"), 1))),
            "basis": "category shelf life (our estimate)",
            "label_date": "", "on_hand": cases, "promised": 0, "free": cases, "lb_case": lb_case,
            "location": "Arriving " + engine.clock(f.get("arrives") or "") if f.get("arrives") else "On its way",
            "posted": False, "sorted_on": "", "donated": "", "received": "", "incoming": True,
            "at_dock": engine.minutes(f.get("arrives") or ""),
        }
        # The cutoff is hard: food entered today never outlasts its category's shelf life.
        life = self.world["shelf_life"].get((pallet["category"], pallet["storage"]))
        if life is not None:
            pallet["days_left"] = min(pallet["days_left"], life)
        self.state["incoming"].append(pallet)
        if not quiet:
            action = "Held for label review." if pallet["storage"] == "Frozen" else "It joined the plan."
            self.log(f"Staff reported incoming food: {cases} cases of {pallet['item']}. {action}")
            self.save()
        return pallet

    def set_date(self, pallet_id, days):
        if days == "reset":
            self.state["dates"].pop(pallet_id, None)
            self.log(f"Staff put {pallet_id} back to its estimated date")
        else:
            days = max(-1, min(3, int(engine.num(days))))
            p = next((x for x in self.world["pallets"] + self.state["incoming"] if x["id"] == pallet_id), None)
            # The cutoff is hard (staff, Dec 12): a look at the pallet can bring its date in, never push it out.
            if p is None or p["days_left"] is None or days >= p["days_left"]:
                self.log(f"Staff tried to move {pallet_id} past its cutoff. The cutoff is hard, so nothing changed.")
                self.save()
                return False
            self.state["dates"][pallet_id] = days
            self.log(f"Staff looked at {pallet_id} and brought its date in. The plan was redone.")
        self.save()
        return True

    def place_manually(self, pallet_id, cases, how):
        p = next((x for x in self.plan()["move"] if x["id"] == pallet_id), None)
        held = sum(h["cases"] for h in self.held_and_blocked()[0] if h["pallet_id"] == pallet_id)
        cases = engine.num(cases)
        if not p or not 0 < cases <= p["free"] - held or cases != int(cases):
            return False
        cases = int(cases)
        if not engine.can_split(p, self.state["settings"]) and cases != p["on_hand"]:
            return False
        how = (str(how).strip() or "placed by staff")[:60]
        self.state["manual"].append({"pallet_id": pallet_id, "cases": cases, "how": how})
        self.log(f"Staff placed {cases} cases of {p['item']} another way: {how}")
        self.save()
        return True

    def reset(self):
        self.state.pop("fulfillment", None)
        self.state.pop("hold_reviews", None)
        self.state.update({"seq": 0, "offers": [], "incoming": [], "log": [], "dates": {}, "manual": [], "rolled": {},
                           "orders": [], "locks": {},
                           "settings": dict(engine.DEFAULTS)})
        self.compose_trips()
        self.save()


class Handler(BaseHTTPRequestHandler):
    @property
    def edits(self):
        if not hasattr(self.server, "edits"):
            self.server.edits = history.History()
        return self.server.edits

    def track_edit(self, parts, data):
        label = history.action(parts, data, self.app)
        if label:
            self.edits.sync(self.app)
            self.pending_edit = history.snapshot(self.app), label

    app = None
    access_settings = access.Settings("", "", "", "")

    def log_message(self, *args):
        pass

    def send(self, body, status=200, kind="application/json", keep=0):
        pending = getattr(self, "pending_edit", None)
        self.pending_edit = None
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        if pending and status == 200 and self.app.state["version"] != pending[0][0]["version"]:
            self.edits.record(*pending, self.app)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", f"max-age={keep}" if keep else "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return {}

    def base_url(self):
        return self.access_settings.public_url.rstrip("/") or f"http://localhost:{self.server.server_port}"

    def public(self, o):
        """What a partner may see: their own offer, nothing about anyone else."""
        room = self.app.room_to_change(o)
        status = "cancelled" if self.app.past_cutoff(o) else o["status"]
        if status == "sent" and self.app.overdue(o):
            status = "overdue"
        return {"planning": not self.app.state.get("live"), "label": o["label"], "status": status, "when": o["when"], "respond_by": o["respond_by"],
                "order_no": (o.get("order") or {}).get("order_no"),
                "how": o["trip_kind"], "can_change": room is not None, "phone": PHONE,
                "lines": [{**{k: ln[k] for k in ("pallet_id", "item", "storage", "cases", "lbs", "use_by", "accepted")},
                           "estimated": bool(ln.get("estimated")), "can_split": ln.get("can_split", True),
                           "max": room[ln["pallet_id"]] if room else ln["cases"]} for ln in o["lines"]]}

    def do_GET(self):
        if access.gate(self, self.access_settings):
            return
        path = self.path.split("?")[0]
        with LOCK:
            if self.app.state.get("live") and path in ("/offline.html", "/api/handoff/offer-drafts.txt"):
                return self.send({"error": "Live messages require a checked reservation."}, 409)
            if path == "/offline.html":
                body = offline.render(offline.snapshot(self.app.view(), handoff._plan_id(self.app)))
                return self.send(body.encode(), kind="text/html; charset=utf-8")
            if path.startswith("/api/handoff/"):
                try:
                    body, mime = handoff.artifact(self.app, path.rsplit("/", 1)[1])
                except handoff.HandoffError as err:
                    return self.send({"error": str(err)}, 404)
                return self.send(body.encode() if isinstance(body, str) else body, kind=mime)
            if path == "/api/state":
                self.app.keep_up()
                if self.headers.get("If-None-Match") == f'"{self.app.state["version"]}"':
                    self.send_response(304)
                    self.end_headers()
                    return
                return self.send({**self.app.view(), "edits": self.edits.sync(self.app)})
            if path.startswith("/api/offer/"):
                self.app.keep_up()
                o = self.app.find(token=path.split("/")[3])
                return self.send(self.public(o)) if o else self.send({"error": "This offer link is not valid"}, 404)
        if path.startswith("/design/"):  # the shared stylesheet and pictograms, and nothing else
            f = (DESIGN / path[len("/design/"):]).resolve()
            if f.suffix in DESIGN_KINDS and DESIGN.resolve() in f.parents and f.is_file():
                return self.send(f.read_bytes(), kind=DESIGN_KINDS[f.suffix], keep=3600)
            return self.send({"error": "not found"}, 404)
        name = {"/": "index.html", "/partner": "partner.html"}.get(path)
        if path in ("/operations.js", "/operations.css", "/convenience.js", "/convenience.css", "/exports.js",
                    "/desk-tools.js", "/desk-tools.css", "/communications.js", "/shared.js", "/handoff.js", "/staff.css",
                    "/holds.js", "/holds.css", "/search.js", "/search.css", "/changes.js", "/language.js", "/language.css", "/history.js",
                    "/es-secondary.js", "/es-shift.js"):
            kind = "text/css" if path.endswith(".css") else "text/javascript"
            return self.send((STATIC / path[1:]).read_bytes(), kind=kind + "; charset=utf-8")
        if name and (STATIC / name).exists():
            page = (STATIC / name).read_bytes()
            if name == "index.html" and self.csrf:
                page = page.replace(b'name="cf-csrf" content=""', b'name="cf-csrf" content="' + self.csrf.encode() + b'"')
            return self.send(page, kind="text/html; charset=utf-8")
        self.send({"error": "not found"}, 404)

    def do_POST(self):
        try:
            if access.gate(self, self.access_settings):
                return
            if self.headers.get_content_type() != "application/json":
                return self.send({"error": "Expected JSON."}, 415)
            if not 0 <= int(self.headers.get("Content-Length", "0")) <= 32 * 1024**2:
                return self.send({"error": "Request is too large."}, 413)
            self.post()
        except Exception:  # Never echo SDK exception details to the browser.
            self.send({"error": "The request failed. Refresh the plan and try again."}, 500)

    def ask(self, data):
        # A network call must never block the partner reply queue. The assistant
        # works on a private snapshot even if the coordinator changes the plan.
        if not isinstance(data, dict) or set(data) != {"question"}:
            return self.send({"error": "Send one question about the plan."}, 400)
        with LOCK:
            self.app.keep_up()
            snapshot = copy.deepcopy(self.app)
        try:
            result = advisor.answer(snapshot, data["question"])
        except ValueError as err:
            return self.send({"error": str(err)}, 400)
        with LOCK:
            self.app.keep_up()
            result["stale"] = result["version"] != self.app.state["version"]
        return self.send(result)

    def post(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        if self.app.state.get("live"):
            with LOCK:
                self.app.keep_up()
                if parts[:2] != ["api", "exports"] and not freshness.summary(self.app)["day_ok"]:
                    return self.send({"error": "Live is paused. Load today's exports before continuing."}, 409)
                if parts == ["api", "reset"] or parts[:2] == ["api", "handoff"]:
                    return self.send({"error": "Live records cannot be reset or replaced by offline decisions."}, 409)
        if parts == ["api", "verify-inventory"]:
            data = self.body()
            with LOCK:
                self.app.keep_up()
                result = freshness.verify(self.app, data)
                return self.send(result, 200 if result.get("ok") else 409)
        if parts == ["api", "history"]:
            data = self.body()
            with LOCK:
                self.app.keep_up()
                result = self.edits.move(data if isinstance(data, dict) else {}, self.app)
                return self.send(result, 409 if "error" in result else 200)
        if parts == ["api", "fulfillment"]:
            data = self.body()
            with LOCK:
                self.app.keep_up()
                self.track_edit(parts, data)
                result = fulfillment.update(self.app, data)
            return self.send(result, 200 if result.get("ok") else 409)
        if parts == ["api", "holds"]:
            data = self.body()
            with LOCK:
                self.track_edit(parts, data)
                result = holds.update(self.app, data)
            return self.send(result, 200 if result.get("ok") else 409)
        if parts == ["api", "language"]:
            data = self.body()
            with LOCK:
                view = self.app.view()
                if not isinstance(data, dict) or data.get("version") != view["version"]:
                    return self.send({"error": "Plan changed. Reopen this record."}, 409)
            try:
                text = communications.language_review(view, data.get("kind"), data.get("key"))
            except (RuntimeError, ValueError) as err:
                return self.send({"error": str(err)}, 400)
            with LOCK:
                if self.app.view()["version"] != view["version"]:
                    return self.send({"error": "Plan changed. Reopen this record."}, 409)
            return self.send({"text": text})
        if parts in (["api", "handoff", "preview"], ["api", "handoff", "apply"]):
            data = self.body()
            if not isinstance(data, dict):
                return self.send({"error": "Choose a decision CSV."}, 400)
            with LOCK:
                args = (self.app, data.get("text"), data.get("version"))
                try:
                    if parts[-1] == "preview":
                        return self.send(handoff.preview_import(*args))
                    self.track_edit(parts, data)
                    return self.send(handoff.apply_import(*args, data.get("token"), self.base_url()))
                except handoff.HandoffError as err:
                    return self.send({"error": str(err)}, 409)
        if parts in (["api", "exports", "preview"], ["api", "exports", "apply"]):
            if self.headers.get_content_type() != "application/json" or not 0 < int(self.headers.get("Content-Length", 0)) <= 32 * 1024**2:
                return self.send({"error": "Choose six or seven CSV exports under 32 MB combined."}, 400)
            payload = self.body()
            with LOCK:
                try:
                    self.app.keep_up()
                    self.track_edit(parts, payload)
                    result = refresh.update_plan(self.app, payload, apply=parts[-1] == "apply")
                except refresh.RefreshError as error:
                    return self.send({"error": str(error)}, 400)
                return self.send(result)
        if parts == ["api", "ask"]:
            if self.headers.get_content_type() != "application/json" or int(self.headers.get("Content-Length", 0)) > 8192:
                return self.send({"error": "Send a short question as JSON."}, 400)
            return self.ask(self.body())
        data = self.body()
        app = self.app
        if len(parts) == 4 and parts[:2] == ["api", "offers"] and parts[3] == "preview-reply":
            with LOCK:
                app.keep_up()
                offer = app.find(offer_id=parts[2])
                if not offer or offer["status"] != "sent" or app.overdue(offer):
                    return self.send({"error": "This offer is no longer waiting for a reply."}, 409)
                lines = copy.deepcopy(offer["lines"])
                token = offer["token"]
                revision = shared.revision(offer)
            text = str(data.get("text", "")).strip()
            if not text or len(text) > 2000 or advisor.PRIVATE.search(text):
                return self.send({"error": "Use a short synthetic reply without contacts, keys or links."}, 400)
            read = claude_help.read_reply(text, lines)
            return self.send({**read, "token": token, "revision": revision})
        with LOCK:
            app.keep_up()
            self.track_edit(parts, data)
            if parts == ["api", "decisions"]:
                if not isinstance(data, dict):
                    return self.send({"error": "Invalid decision."}, 400)
                result = shared.decide(app, data)
                return self.send(result, 200 if result.get("ok") else 409)
            if parts == ["api", "surplus"]:
                if not isinstance(data.get("partner_id"), str) or "pounds" not in data:
                    return self.send({"error": "Choose a partner and limit."}, 400)
                error = app.set_surplus(data["partner_id"], data["pounds"], data.get("version"))
                return self.send({"error": error} if error else {"ok": True}, 409 if error else 200)
            if parts == ["api", "allocation"]:
                pid = data.get("partner_id")
                if not isinstance(pid, str) or "cases" not in data:
                    return self.send({"error": "Choose a partner and quantities."}, 400)
                error = app.adjust_offer(pid, data["cases"], data.get("version"))
                return self.send({"error": error} if error else {"ok": True}, 409 if error else 200)
            if parts[:2] == ["api", "offers"] and len(parts) == 2:
                o = app.approve(data.get("partner_id"), self.base_url(), data.get("review_version"))
                return self.send(o or {"error": "The plan changed. Review the latest offer before reserving cases."}, 200 if o else 409)
            if parts[:2] == ["api", "offers"] and len(parts) == 4:
                o = app.find(offer_id=parts[2])
                if not o:
                    return self.send({"error": "No such offer"}, 404)
                if parts[3] == "message":
                    o["message"] = str(data.get("message", ""))[:4000]
                    app.save()
                    return self.send(o)
                if parts[3] in ("transport", "confirm") and app.trip_issue(o):
                    return self.send({"ok": False, "error": app.trip_issue(o)}, 409)
                if parts[3] == "transport":
                    if data.get("version", app.state["version"]) != app.state["version"]:
                        return self.send({"ok": False}, 409)
                    ok = app.confirm_transport(o, data.get("transport") is True,
                                                data.get("receiving") is True)
                    return self.send({"ok": ok, "transport_confirmed": o.get("transport_confirmed", False),
                                      "receiving_confirmed": o.get("receiving_confirmed", False)}, 200 if ok else 409)
                if parts[3] == "record-reply":
                    if o["status"] != "sent" or data.get("token") != o["token"]:
                        return self.send({"error": "The offer changed. Review its latest status."}, 409)
                    lines = data.get("lines", [])
                    if len(lines) != len(o["lines"]) or any(
                        ln.get("pallet_id") != original["pallet_id"] or type(ln.get("cases")) is not int
                        or not 0 <= ln["cases"] <= original["cases"]
                        for ln, original in zip(lines, o["lines"])
                    ):
                        return self.send({"error": "Check the quantities for every item."}, 400)
                    ok = app.respond(o, lines, str(data.get("note", ""))[:2000], "staff-reviewed reply")
                    if not ok:
                        return self.send({"error": "Review the current offer. Whole pallets must be accepted in full or declined."}, 409)
                    return self.send({"ok": ok})
                if parts[3] in ("confirm", "expire", "cancel"):
                    ok = app.set_status(o, {"confirm": "confirmed", "expire": "expired", "cancel": "cancelled"}[parts[3]])
                    return self.send({"ok": ok})
            if parts[:2] == ["api", "offer"] and len(parts) == 4 and parts[3] == "respond":
                o = app.find(token=parts[2])
                if not o:
                    return self.send({"error": "This offer link is not valid"}, 404)
                ok = app.respond(o, data.get("lines", []), str(data.get("note", ""))[:300])
                return self.send({"ok": ok, **self.public(o)})
            if parts == ["api", "intake", "parse"]:
                return self.send(claude_help.read_note(str(data.get("text", ""))[:2000], app.world))
            if parts[:2] == ["api", "trucks"] and len(parts) == 4 and parts[3] == "in":
                return self.send({"ok": app.roll_in(parts[2].replace("%20", " "))})
            if parts == ["api", "orders"]:
                o = app.add_order(data.get("partner_id"), data.get("kind"), data.get("day", 0), data.get("time", ""))
                return self.send(o or {"error": "Pick a partner and a time"}, 200 if o else 400)
            if parts[:2] == ["api", "orders"] and len(parts) == 4 and parts[3] == "delete":
                if any(o["status"] in ("draft", "sent", "accepted", "confirmed") and
                       (o.get("order") or {}).get("order_no") == parts[2] for o in app.state["offers"]):
                    return self.send({"error": "An active offer uses this order. Review it before removing the trip."}, 409)
                app.state["orders"] = [o for o in app.state["orders"] if o["id"] != parts[2]]
                app.compose_trips()
                app.save()
                return self.send({"ok": True})
            if parts == ["api", "incoming"]:
                return self.send(app.pallet_json(app.add_incoming(data)))
            if parts[:2] == ["api", "incoming"] and len(parts) == 4 and parts[3] == "delete":
                if parts[2] in app.protected_pallets():
                    return self.send({"error": "This arrival has a reservation, placement or staff rule. Review it before removing."}, 409)
                app.state["incoming"] = [p for p in app.state["incoming"] if p["id"] != parts[2]]
                app.save()
                return self.send({"ok": True})
            if parts[:2] == ["api", "pallets"] and len(parts) == 4:
                if parts[3] == "whole":
                    error = app.set_whole(parts[2], data.get("whole"), data.get("version"))
                    return self.send({"error": error} if error else {"ok": True}, 409 if error else 200)
                if parts[3] == "date":
                    return self.send({"ok": app.set_date(parts[2], data.get("days_left"))})
                if parts[3] == "manual":
                    return self.send({"ok": app.place_manually(parts[2], data.get("cases"), data.get("how", ""))})
            if parts == ["api", "settings"]:
                if app.state.get("live") and {"set_now", "follow_clock", "plan_time"}.intersection(data):
                    return self.send({"error": "Live always follows Houston time."}, 409)
                for k in ("lb_max_per_household", "lb_per_item", "horizon"):
                    if k in data:
                        app.state["settings"][k] = max(0, min(200, int(engine.num(data[k]))))
                for k in ("same_day_extra_trips", "next_day_pickups", "follow_clock"):
                    if k in data:
                        app.state["settings"][k] = bool(data[k])
                if data.get("set_now") is True or data.get("follow_clock") is True:
                    app.state["settings"]["plan_time"] = app.local_time()
                    app.state["settings"]["follow_clock"] = data.get("follow_clock") is True
                elif engine.minutes(str(data.get("plan_time", ""))) is not None:
                    app.state["settings"]["follow_clock"] = False
                    app.state["settings"]["plan_time"] = str(data["plan_time"])[:5]
                app.save()
                return self.send(app.state["settings"])
            if parts == ["api", "reset"]:
                app.reset()
                return self.send({"ok": True})
        self.send({"error": "not found"}, 404)


def main():
    ap = argparse.ArgumentParser(description="ClaimFresh web app")
    ap.add_argument("--data", default=HERE.parent / "data", help="folder holding the exports")
    ap.add_argument("--live", action="store_true", help="Use a separate live desk with Houston time and inventory checks")
    ap.add_argument("--state", help="where the app keeps its own notes")
    ap.add_argument("--today", default=None, help="planning date, YYYY-MM-DD (default: read from the exports)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="Bind address. Non-local access requires authentication and an HTTPS origin.")
    ap.add_argument("--ask-key", action="store_true", help="prompt privately for an Anthropic API key for this run instead of using ANTHROPIC_API_KEY")
    a = ap.parse_args()
    Handler.access_settings = access.Settings.from_env()
    try:
        access.validate_deployment(a.host, Handler.access_settings)
        if Handler.access_settings.public_url:
            access.public_partner_url(Handler.access_settings, "", "check")
            if not Handler.access_settings.ready:
                ap.error("Set staff credentials before configuring a public address.")
    except ValueError as err:
        ap.error(str(err))
    if a.ask_key:
        import getpass
        import sys
        if not sys.stdin.isatty():
            ap.error("--ask-key requires an interactive terminal")
        key = getpass.getpass("Anthropic API key (hidden, this run only): ").strip()
        if not key:
            ap.error("No key entered. Omit --ask-key to run offline.")
        os.environ["ANTHROPIC_API_KEY"] = key
        os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
    if a.live and a.today:
        ap.error("Live uses the export day. Omit --today.")
    state_path = a.state or HERE / ("live-state.json" if a.live else "state.json")
    try:
        Handler.app = App(a.data, state_path, a.today, live=a.live)
    except ValueError as err:
        ap.error(str(err))
    server = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"ClaimFresh is running at http://localhost:{a.port}  (Ctrl+C to stop)")
    connection = claude_help.status()
    print("Claude: " + (connection["via"] + " configured" if connection["on"] else "off. " + connection["why"]))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
