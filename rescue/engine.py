"""Same-day food rescue: what needs to move, who can take it, and one joint plan.

Pure logic, standard library only. It reads the food bank's exports and
returns proposals. It never writes to any food bank system.
"""
import calendar
import csv
import re
import statistics
from collections import defaultdict, deque
from datetime import date, timedelta
from pathlib import Path

DEFAULTS = {
    "horizon": 2,             # on-hand food with this many days left or fewer is on the board
    "look_ahead": 3,          # days of trips and distributions considered (Friday reaches Monday)
    # From food bank staff, Dec 12: about 15 to 20 lb of fresh food per household.
    # The plan fills every partner to 15 lb first, and goes up to 20 only for
    # food that would otherwise have no home.
    "lb_per_household": 15,
    "lb_max_per_household": 20,
    "lb_per_item": 6,         # of that, the most of any one item (our assumption)
    "plan_time": "07:00",     # the time now
    # From food bank staff, Dec 12: food bank trucks are the limit, so they add
    # no new same-day trips; trucks start moving at 6 AM, load in 15 minutes,
    # serve at most two big partners and come back, so each run leaves at the
    # time on its sheet; food is dropped at least an hour before a distribution.
    "drop_lead_minutes": 60,
    "load_minutes": 15,
    "trucks_start": "06:00",
    # From food bank staff, Dec 12 (about 2 PM): a partner's own extra trip to
    # the dock the same day can happen. Staff do not call partners today
    # because they are understaffed; the offer link stands in for the call.
    "same_day_extra_trips": True,
    "follow_clock": False,     # keep "time now" on the real clock, so the plan keeps up as runs leave
    # Our assumptions, for staff to replace.
    "next_day_pickups": True,  # a partner that collects at the dock can come on a later morning
    "mph": 40,                 # average speed, to turn miles into minutes
    "dock_opens": "08:00",
    "last_delivery_by": "12:00",  # when a delivery has no window on a sheet yet
    "unload_minutes": 20,         # at an earlier stop on the same run
    "answer_minutes": 90,      # partners get this long to answer an offer
    # The supplied exports do not say which pallets can be split. Food-bank
    # staff can put IDs or item codes here after confirming a handling rule.
    # Empty keeps the sample plan's existing case-level behavior.
    "whole_pallet_ids": (),
    "whole_pallet_item_codes": (),
}
PLANNED = {"pickup", "delivery", "truck"}  # trips that already exist
# Value of placing one pound, by days left. The gaps are larger than any
# partner score, so the shortest-dated food always wins a contested slot.
URGENCY = {0: 300, 1: 200, 2: 100}
COLD = {"Refrigerated", "Frozen"}
PLACE = 5000
OVER_AIM = 30  # small cost per pound above 15 lb per household: less than the value of placing any food
MIN_LINE = 3  # cases; smaller lines are folded into a bigger one where there is room
DAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Team policy: apply Houston Food Bank's donation deadline to the code date.
# A missing code date or unmatched category requires a separate staff check.
SYSTEM_DATE = "donated"   # from the team, Dec 12: the donation date on record is the date in the system
HFB_BASIS = "Houston Food Bank donation cutoff"
RULE_BASIS = "date in the system + category shelf life"


# Houston Food Bank's donation guidelines (Sept 2025): how close to, or how far
# past, the code date it still accepts a donated item. The third field is days
# needed before the code date. None selects calendar months from MONTHS_AFTER.
# Ranges use the latest eligible day. Month-based limits use the calendar
# below, including month-end clamping. Staff still decide food safety.
MONTHS_AFTER = {"frozen": 9, "dry": 8, "cereal": 2, "canned": 24,
                "condiments": 9, "drinks": 6, "water": 12}
HFB = {
    "frozen": ("Frozen meats and foods", "accepted up to 9 months past the code date", None),
    "fresh_meat": ("Fresh meats", "accepted before or on the code date", 0),
    "milk": ("Milk", "accepted 4 to 6 days before the code date", 4),
    "eggs": ("Eggs", "accepted 4 to 6 days before the code date", 4),
    "prepared": ("Prepared salads, foods and dips", "accepted 4 to 6 days before the code date", 4),
    "cheese": ("Cheese", "accepted 2 to 3 days before the code date", 2),
    "chilled": ("Refrigerated juices, teas and processed refrigerated foods", "accepted 2 days before the code date", 2),
    "bread": ("Bread", "accepted up to 2 days past the code date", -2),
    "dry": ("Dried groceries", "accepted up to 8 months past the code date", None),
    "cereal": ("Cereal", "accepted up to 2 months past the code date", None),
    "canned": ("Canned goods", "accepted up to 24 months past the code date", None),
    "condiments": ("Condiments", "accepted up to 9 months past the code date", None),
    "drinks": ("Drinks", "accepted up to 6 months past the code date", None),
    "water": ("Water", "accepted up to 12 months past the code date", None),
}
SPOILED_SIGNS = ("a change in smell or texture", "dairy that smells of vinegar or has separated into clumps",
                 "cans that bulge, leak or have rust, or seals that have popped", "packaging that is not sealed")


def guideline_key(p):
    """Match the product rows represented in the supplied export."""
    item, cat, storage = p["item"].upper(), p["category"], p["storage"]
    key = None
    if storage == "Frozen":
        key = "frozen"
    elif cat == "Deli / prepared":
        key = "prepared"
    elif cat == "Dairy":
        key = "milk" if "MILK" in item else "eggs" if "EGG" in item else "cheese" if "CHEESE" in item else "chilled"
    elif cat == "Meat / protein":
        key = "fresh_meat"
    elif cat == "Bakery":
        key = "bread" if "BREAD" in item else None
    elif cat == "Dry grocery":
        key = ("canned" if "CAN" in item else "cereal" if ("CEREAL" in item or "OATS" in item)
               else "condiments" if ("OIL" in item or "PEANUT BUTTER" in item) else "dry")
    elif cat == "Beverages":
        key = "water" if "WATER" in item else "drinks"
    return key


def donation_cutoff(p):
    key = guideline_key(p)
    if key is None or not p.get("label_date"):
        return None
    label = date.fromisoformat(p["label_date"][:10])
    if key in MONTHS_AFTER:
        year, month = divmod(label.month - 1 + MONTHS_AFTER[key], 12)
        year += label.year
        month += 1
        return date(year, month, min(label.day, calendar.monthrange(year, month)[1]))
    return label - timedelta(days=HFB[key][2])


def apply_donation_cutoff(p, today):
    """Apply the matched rule once, before any staff adjustment to days_left."""
    cutoff = donation_cutoff(p)
    if cutoff is None:
        return False
    p["hfb_cutoff"] = cutoff.isoformat()
    p["days_left"] = p["hfb_days_left"] = (cutoff - today).days
    p["basis"] = HFB_BASIS
    return True


def guideline(p):
    """Keep the source deadline separate from a staff-shortened planning date."""
    key = guideline_key(p)
    if key is None:
        return {"status": "none", "row": "", "rule": "",
                "text": "No matching guideline. Staff must check the product and date."}
    row, rule, _ = HFB[key]
    if p.get("hfb_cutoff"):
        cutoff = p["hfb_cutoff"]
        return {"status": "inside" if p["hfb_days_left"] >= 0 else "outside",
                "row": row, "rule": rule, "cutoff": cutoff,
                "text": f"{row} · Code date {p['label_date']}. Donation cutoff {cutoff} ({rule})."}
    return {"status": "no_date", "row": row, "rule": rule,
            "text": f"No recorded code date. Check the label before offering. {row} — {rule}."}


def date_assessment(p):
    """Explain the planning date without treating an estimate as a food-safety rule.

    `status` is deliberately separate from `guideline()`: the latter is the
    Houston Food Bank donation reference, while this is the action ClaimFresh
    should present to the coordinator before an offer goes out.
    """
    key = guideline_key(p)
    if p["storage"] == "Frozen" and not p.get("label_date"):
        return {"status": "hold", "confidence": "needs label",
                "text": "Frozen food has no recorded label date. Check the label before offering it."}
    if p.get("hfb_cutoff"):
        return {"status": "ready", "confidence": "guideline matched",
                "text": "Planning cutoff comes from the Houston Food Bank donation guideline."}
    if p.get("label_date"):
        return {"status": "review", "confidence": "label date only",
                "text": "A label date is recorded, but no matching donation guideline was found. Staff must check the product."}
    if p.get("item_code") == "P1152":
        return {"status": "review", "confidence": "proposed cut-produce window",
                "text": f"Bagged salad received {p.get('received') or 'on an unknown date'}. "
                        "Check the label and handling history before relying on the category estimate. "
                        "Shorten the cutoff if needed."}
    if key:
        return {"status": "review", "confidence": "estimated shelf life",
                "text": "No label date is recorded. The planning date is an estimate and needs a label check before offering."}
    return {"status": "review", "confidence": "estimated shelf life",
            "text": "The planning date is an export estimate. Staff must check the product and date before offering."}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def num(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def clock(t):
    """'13:00' -> '1:00 PM'."""
    try:
        h, m = (int(x) for x in t.split(":")[:2])
    except (ValueError, AttributeError):
        return t or ""
    return f"{(h - 1) % 12 + 1}:{m:02d} {'AM' if h < 12 else 'PM'}"


def minutes(t):
    try:
        h, m = (int(x) for x in t.split(":")[:2])
        return h * 60 + m
    except (ValueError, AttributeError):
        return None


def nice_date(d, today):
    if d == today:
        return "today"
    if d == today + timedelta(days=1):
        return "tomorrow"
    return f"{DAY[d.weekday()]} {d:%b} {d.day}"


# ------------------------------------------------------------------ loading

def load(data_dir, today=None, miles_path=None, shelf_path=None):
    """Read the exports into one dictionary the rest of the code works from."""
    data_dir = Path(data_dir)
    inv = read_csv(data_dir / "p1_inventory_on_hand.csv")
    pallets = []
    for r in inv:
        on_hand = int(num(r.get("cases_on_hand")))
        promised = int(num(r.get("cases_on_open_orders")))
        days = r.get("est_days_left", "")
        pallets.append({
            "id": r["pallet_id"], "item_code": r.get("item_code", ""), "item": r.get("item_description", ""),
            "category": r.get("category", ""), "storage": r.get("storage", "Dry"), "source": r.get("source", ""),
            "days_left": int(num(days)) if days not in ("", None) else None,
            "basis": r.get("est_basis", ""), "label_date": r.get("date_on_label", ""),
            "on_hand": on_hand, "promised": promised, "free": max(0, on_hand - promised),
            "lb_case": (num(r.get("lbs")) / on_hand) if on_hand else 0.0,
            "location": r.get("location", ""), "posted": r.get("posted_to_portal", "") == "yes",
            "sorted_on": r.get("sorted_on", ""), "donated": r.get("donation_date_on_record", ""),
            "received": r.get("received_date", ""), "incoming": False,
        })
    cal = read_csv(data_dir / "shared_distribution_calendar.csv")
    if today is None:
        received = [p["received"] for p in pallets if p["received"]]
        floor = max(received) if received else ""
        days_in_cal = sorted({r["date"] for r in cal if r["date"] >= floor})
        today = date.fromisoformat(days_in_cal[0]) if days_in_cal else date.today()
    elif isinstance(today, str):
        today = date.fromisoformat(today)

    partners = {}
    for r in read_csv(data_dir / "shared_partners.csv"):
        partners[r["partner_id"]] = {
            "id": r["partner_id"], "label": re.sub(r"^P-(\d+)$", r"Partner \1", r["partner_id"]), "type": r.get("type", ""),
            "zip": r.get("zip", ""), "town": r.get("town", ""),
            "cooler": r.get("has_cooler", "") == "yes", "freezer": r.get("has_freezer", "") == "yes",
            "cold_pallets": num(r.get("cold_storage_pallets")), "dry_pallets": num(r.get("dry_storage_pallets")),
            "same_day": (r.get("can_take_same_day_offer") or "").strip().lower() or "unknown",
            "gets_food_by": r.get("gets_food_by", ""),
        }
    dists = defaultdict(list)
    for r in cal:
        dists[r["partner_id"]].append({
            "date": date.fromisoformat(r["date"]), "type": r.get("distribution_type", ""),
            "start": r.get("start_time", ""), "drop": r.get("food_drop_time", ""),
            "households": int(num(r.get("expected_households"))),
            "pallets_planned": r.get("pallets_planned", ""),
            "cancelled": r.get("cancelled", "") == "yes", "cancel_reason": r.get("cancel_reason", ""),
        })
    pickups, deliveries = {}, {}
    orders_path = data_dir / "p3_orders.csv"
    if orders_path.exists():
        for o in read_csv(orders_path):
            comment = o.get("comment_box", "")
            if (o.get("partner_id") in partners and re.search(r"\bfreezer\b", comment, re.I)
                    and re.search(r"\b(no|full|dont|don't)\b", comment, re.I)):
                partners[o["partner_id"]]["freezer_warning"] = o["order_no"]
            if o.get("requested_date") == today.isoformat() and o.get("delivery_or_pickup") == "Pickup":
                pickups[o["partner_id"]] = {"order_no": o["order_no"], "time": o.get("time_partner_chose", ""),
                                            "status": o.get("status", "")}
    sheets_path = data_dir / "p3_delivery_sheets.csv"
    if sheets_path.exists():
        for s in read_csv(sheets_path):
            if s.get("date") == today.isoformat() and s.get("stop_type") == "Delivery":
                deliveries[s["who"]] = {"window": s.get("window_given", ""), "driver": s.get("driver", ""),
                                        "order_no": s.get("order_no", "")}
    miles_path = Path(miles_path) if miles_path else Path(__file__).resolve().parent / "zip_miles.csv"
    miles = {r["zip"]: num(r["miles_from_warehouse"]) for r in read_csv(miles_path)} if miles_path.exists() else {}
    trips, stops, runs = defaultdict(list), [], defaultdict(list)
    if orders_path.exists():
        for o in read_csv(orders_path):
            if (o.get("requested_date") or "") >= today.isoformat():
                trips[o["partner_id"]].append({
                    "day": date.fromisoformat(o["requested_date"]), "order_no": o["order_no"],
                    "ordered": int(num(o["total_cases_ordered"])) if o.get("total_cases_ordered") else None,
                    "kind": "pickup" if o.get("delivery_or_pickup") == "Pickup" else "delivery",
                    "time": o.get("time_partner_chose", ""), "status": o.get("status", ""), "window": "", "driver": ""})
    if sheets_path.exists():
        for sh in read_csv(sheets_path):
            if sh.get("date", "") < today.isoformat():
                continue
            if sh.get("stop_type") == "Delivery":
                t = next((t for t in trips[sh["who"]] if t["order_no"] == sh.get("order_no")), None)
                if t is None:
                    t = {"day": date.fromisoformat(sh["date"]), "order_no": sh.get("order_no", ""), "kind": "delivery",
                         "time": "", "status": "", "window": "", "driver": ""}
                    trips[sh["who"]].append(t)
                t.update(kind="delivery", window=sh.get("window_given", ""), driver=sh.get("driver", ""),
                         note=sh.get("handwritten_note", ""))
                # One run: the same driver, day and marked time. Staff say at most two big partners.
                t["run"] = (sh["date"], t["driver"], t["window"], "moved" in t["note"].lower())
                runs[t["run"]].append(sh["who"])
            elif sh.get("date") == today.isoformat():
                stops.append({"store": sh["who"], "driver": sh.get("driver", ""), "when": sh.get("window_given", ""),
                              "note": sh.get("handwritten_note", "")})
    weights = [num(r.get("lbs")) for r in inv if num(r.get("lbs")) > 0]
    # Category shelf life, in days from the date in the system. The food bank's table
    # goes in shelf_life.csv. Without the file, fall back to the medians of the
    # export's own estimates.
    shelf_path = Path(shelf_path) if shelf_path else Path(__file__).resolve().parent / "shelf_life.csv"
    if shelf_path.exists():
        shelf = {(r["category"], r["storage"]): int(num(r["shelf_life_days"]))
                 for r in read_csv(shelf_path) if (r.get("shelf_life_days") or "").strip()}
    else:
        life = defaultdict(list)
        for p in pallets:
            if p["days_left"] is not None and p["basis"].startswith("category") and p[SYSTEM_DATE]:
                life[(p["category"], p["storage"])].append(
                    p["days_left"] + (today - date.fromisoformat(p[SYSTEM_DATE])).days)
        shelf = {k: round(statistics.median(v)) for k, v in life.items()}
    # The hard cutoff for each pallet. "days_left" counts from today to that cutoff.
    for p in pallets:
        p["export_days_left"] = p["days_left"]  # original estimate for retail arrival history
        if apply_donation_cutoff(p, today):
            continue
        if p["label_date"]:
            p["days_left"] = (date.fromisoformat(p["label_date"][:10]) - today).days
            p["basis"] = "label"
            continue
        days = shelf.get((p["category"], p["storage"]))
        if days is None or not p[SYSTEM_DATE]:
            p["days_left"] = None  # no cutoff is known, so it never goes on the board
            continue
        p["days_left"] = (date.fromisoformat(p[SYSTEM_DATE][:10]) + timedelta(days=days) - today).days
        p["basis"] = RULE_BASIS
    # Donation-cutoff and label-date branches above return early. Fill their
    # coordinator-facing assessment after all dates have been resolved.
    for p in pallets:
        p["date_assessment"] = date_assessment(p)
    return {
        "today": today, "pallets": pallets, "partners": partners, "dists": dists,
        "pickups": pickups, "deliveries": deliveries, "miles": miles, "trips": trips, "store_stops": stops,
        "runs": runs,
        "pallet_lb": statistics.median(weights) if weights else 900.0,
        "shelf_life": shelf,
        "categories": sorted({(p["category"], p["storage"]) for p in pallets}),
    }


# ------------------------------------------------------------------ who can take it

def urgent(world, settings, extra=(), dates=None):
    """Pallets with free cases and few days left, plus everything staff reported
    as it rolled in. Pallets past their cutoff are kept apart and never offered.
    `dates` holds days-left figures a staff member set after looking at the pallet.
    The cutoff is hard, so a staff figure can pull a date in and never push it out."""
    move, past = [], []
    for p in list(world["pallets"]) + list(extra):
        if p["storage"] == "Frozen" and not p.get("label_date"):
            continue
        if dates and p["id"] in dates and p["days_left"] is not None and dates[p["id"]] < p["days_left"]:
            p = dict(p, days_left=dates[p["id"]], basis="checked by staff today")
        if p["free"] <= 0 or p["days_left"] is None:
            continue
        if p["days_left"] < 0:
            past.append(p)
        elif p["days_left"] <= settings["horizon"] or p["incoming"]:
            move.append(p)
    move.sort(key=lambda p: (p["days_left"], -p["free"] * p["lb_case"], p["id"]))
    past.sort(key=lambda p: (p["days_left"], p["id"]))
    return move, past


NEXT_DAY = {"kind": "nextday", "points": 15,
            "text": "No trip planned: the partner would collect at the dock on a later morning"}
EXTRA = {"kind": "extra", "points": 10, "text": "No trip planned: the partner would make an extra trip to the dock today"}


def partner_view(world, settings):
    """For each partner: how far it is, the trips it already has, the
    distributions still ahead of it, and how much it can take.

    Times are minutes counted from midnight today, so 8:30 tomorrow is 1440 + 510.
    """
    today, out = world["today"], {}
    now = minutes(settings["plan_time"]) or 0
    far = max(world["miles"].values(), default=48)
    load, ahead = settings["load_minutes"], settings["look_ahead"]
    for pid, p in world["partners"].items():
        upcoming = sorted((d for d in world["dists"].get(pid, [])
                           if not d["cancelled"] and today <= d["date"] <= today + timedelta(days=ahead)
                           and not (d["date"] == today and (minutes(d["start"]) or 0) < now)),
                          key=lambda d: (d["date"], d["start"]))
        if not upcoming:
            continue
        miles = world["miles"].get(p["zip"], far)  # an unknown ZIP is treated as the farthest
        travel = round(miles / settings["mph"] * 60)
        # A planned trip has `leaves` (the latest the food can be at the dock
        # to ride it) and `arrives` (when it reaches the partner's site).
        trips = []
        for d in upcoming:
            drop = minutes(d["drop"])
            if d["type"] == "Mobile market" and drop is not None:
                off = (d["date"] - today).days * 1440
                trips.append({"kind": "truck", "points": 40, "day": d["date"], "only": d["date"],
                              "leaves": off + drop - travel - load, "arrives": off + drop,
                              "text": f"Food bank truck already drops this market's pallets "
                                      f"{nice_date(d['date'], today)} at {clock(d['drop'])}"})
        for t in world["trips"].get(pid, []):
            off = (t["day"] - today).days * 1440
            if not 0 <= off <= ahead * 1440:
                continue
            when = nice_date(t["day"], today)
            if t["kind"] == "pickup":
                at = minutes(t["time"])
                if at is None:
                    continue
                picked = t["status"] == "Picked"
                trips.append({"kind": "pickup", "points": 50 if picked else 60, "day": t["day"],
                              "order": {k: t.get(k) for k in ("order_no", "ordered", "status")},
                              "leaves": off + at, "arrives": off + at + load + travel,
                              "text": f"Already collecting order {t['order_no']} at the dock {when} at {clock(t['time'])}"
                                      + (" (order already picked, so this is an add-on)" if picked else "")})
            else:
                # A truck serves at most two big partners and comes back, so each
                # run leaves at the start of the window on its sheet and needs 15
                # minutes to load (staff). A handwritten "Moved to 1pm" moves the run.
                # A delivery not on a sheet yet is assumed to leave when trucks start.
                start = end = None
                if t["window"]:
                    start, end = (minutes(x) for x in (t["window"].split("-") + [""])[:2])
                moved = re.search(r"moved to (\d{1,2})(?::(\d\d))?\s*(am|pm)", (t.get("note") or "").lower())
                if moved:
                    start = int(moved.group(1)) % 12 * 60 + (720 if moved.group(3) == "pm" else 0) + int(moved.group(2) or 0)
                    end = start + 120
                if start is None or end is None:
                    start, arrive = minutes(settings["trucks_start"]) or 360, minutes(settings["last_delivery_by"]) or 720
                else:
                    # Drive time from the warehouse, plus unloading at any nearer partner on the same run.
                    others = [q for q in world["runs"].get(t.get("run"), []) if q != pid]
                    nearer = sum(1 for q in others
                                 if world["miles"].get(world["partners"].get(q, {}).get("zip"), far) < miles)
                    arrive = start + travel + nearer * (settings["unload_minutes"] + 15)
                trips.append({"kind": "delivery", "points": 40, "day": t["day"],
                              "order": {k: t.get(k) for k in ("order_no", "ordered", "status", "note")},
                              "leaves": off + start - load, "arrives": off + arrive,
                              "text": f"Food bank truck already going there {when}, leaving about "
                                      f"{clock(f'{start // 60:02d}:{start % 60:02d}')}"
                                      + (f" ({t['driver']})" if t["driver"] else "")
                                      + ": ask dispatch if there is room"})
        trips = sorted((t for t in trips if t["leaves"] >= now), key=lambda t: t["leaves"])
        households = sum(d["households"] for d in upcoming)
        market = any(d["type"] == "Mobile market" for d in upcoming)
        out[pid] = {
            **p, "upcoming": upcoming, "trips": trips, "households": households, "market": market,
            "miles": miles, "travel": travel, "own_vehicle": p["gets_food_by"].startswith("Pickup"),
            "cap_cold": None if market else p["cold_pallets"] * world["pallet_lb"],
            "cap_dry": None if market else p["dry_pallets"] * world["pallet_lb"],
            "cap_all": settings.get("surplus_limits", {}).get(pid, households * settings["lb_max_per_household"]),
            "cap_aim": households * min(settings["lb_per_household"], settings["lb_max_per_household"]),
            "cap_item": households * settings["lb_per_item"],
        }
    return out


def fit(pallet, pv, today, settings):
    """Can this partner use this pallet in time? Returns (points, distribution, trip)
    or (None, reason, None).

    Food only moves on a trip that already exists, because trucks are the
    limit and new same-day trips don't work (staff). It must be at the site an
    hour before the doors open (staff). Timing is worked out for this pallet:
    food that rolls in at 3 PM cannot ride a truck that left at 6 AM, but it
    can ride tomorrow's. The partner list's same-day column is a small tiebreak
    only: in the sample it is invented, and in real life it is mostly blank.
    """
    if pv["same_day"] == "no":
        return None, "says no to unplanned loads", None
    if pallet["storage"] == "Refrigerated" and not pv["cooler"]:
        return None, "no cooler", None
    if pallet["storage"] == "Frozen" and not pv["freezer"]:
        return None, "no freezer", None
    if pallet["storage"] == "Frozen" and pv.get("freezer_warning"):
        return None, "verify freezer space with partner · " + pv["freezer_warning"], None
    now = minutes(settings["plan_time"]) or 0
    at_dock = max(now, pallet.get("at_dock") or 0)
    lead, load, travel = settings["drop_lead_minutes"], settings["load_minutes"], pv["travel"]
    last = today + timedelta(days=max(0, pallet["days_left"]))
    best, in_time = None, False
    for d in pv["upcoming"]:
        if d["date"] > last:
            continue
        in_time = True
        gap = (d["date"] - today).days
        start = gap * 1440 + (minutes(d["start"]) or 0)
        ways = [t for t in pv["trips"] if t["leaves"] >= at_dock and start >= t["arrives"] + lead
                and t.get("only", d["date"]) == d["date"]]
        if pv["own_vehicle"]:
            if gap == 0 and settings["same_day_extra_trips"]:
                arrive = max(now + settings["answer_minutes"] + travel, at_dock) + load + travel
                if start >= arrive + lead:
                    ways.append(dict(EXTRA, leaves=at_dock, arrives=arrive, day=today))
            if gap > 0 and settings["next_day_pickups"]:
                arrive = 1440 + (minutes(settings["dock_opens"]) or 480) + load + travel
                if start >= arrive + lead:
                    ways.append(dict(NEXT_DAY, leaves=1440, arrives=arrive, day=today + timedelta(days=1)))
        for via in ways:
            # A coordinator's what-if can restrict a partner to leaving the
            # dock by a given time today. Site arrival includes the drive back.
            if (pv.get("dock_leave_by") is not None and via["kind"] in ("pickup", "extra", "nextday")
                    and via["arrives"] - travel > pv["dock_leave_by"]):
                continue
            points = via["points"] + {"yes": 10, "call first": 5}.get(pv["same_day"], 0) + {0: 20, 1: 10}.get(gap, 5)
            if best is None or (points, -via["leaves"]) > (best[0], -best[2]["leaves"]):
                best = (points, d, via)
    if best is None:
        return None, ("no trip that can get it there an hour before the doors open" if in_time
                      else "hands out food too late"), None
    return best


class Room:
    """How many pounds each partner can still take: by storage, by household, by item."""

    def __init__(self, view):
        self.view = view
        self.cold = {k: v["cap_cold"] for k, v in view.items()}
        self.dry = {k: v["cap_dry"] for k, v in view.items()}
        self.all = {k: v["cap_all"] for k, v in view.items()}
        self.item = defaultdict(lambda: None)

    def _item(self, pid, code):
        if self.item[(pid, code)] is None:
            self.item[(pid, code)] = self.view[pid]["cap_item"]
        return self.item[(pid, code)]

    def left(self, pid, pallet):
        store = self.cold[pid] if pallet["storage"] in COLD else self.dry[pid]
        lims = [self.all[pid], self._item(pid, pallet["item_code"])]
        if store is not None:
            lims.append(store)
        return max(0.0, min(lims))

    def left_soft(self, pid, pallet):
        """Room when tidying up small lines: storage and the per-household
        ceiling are firm, and the per-item figure may be passed."""
        store = self.cold[pid] if pallet["storage"] in COLD else self.dry[pid]
        soft = self.all[pid]
        return max(0.0, soft if store is None else min(soft, store))

    def take(self, pid, pallet, lbs):
        self._item(pid, pallet["item_code"])
        self.item[(pid, pallet["item_code"])] -= lbs
        self.all[pid] -= lbs
        which = self.cold if pallet["storage"] in COLD else self.dry
        if which[pid] is not None:
            which[pid] -= lbs


# ------------------------------------------------------------------ joint allocation

class Flow:
    """Min-cost flow by successive shortest paths. Small graphs only."""

    def __init__(self):
        self.to, self.cap, self.cost, self.adj, self.ids = [], [], [], [], {}

    def node(self, key):
        if key not in self.ids:
            self.ids[key] = len(self.adj)
            self.adj.append([])
        return self.ids[key]

    def edge(self, a, b, cap, cost):
        a, b = self.node(a), self.node(b)
        self.adj[a].append(len(self.to)); self.to.append(b); self.cap.append(cap); self.cost.append(cost)
        self.adj[b].append(len(self.to)); self.to.append(a); self.cap.append(0); self.cost.append(-cost)
        return len(self.to) - 2

    def run(self, s, t):
        s, t = self.node(s), self.node(t)
        n = len(self.adj)
        while True:
            dist, prev, queued = [None] * n, [-1] * n, [False] * n
            dist[s] = 0
            q = deque([s])
            while q:
                u = q.popleft()
                queued[u] = False
                for e in self.adj[u]:
                    v = self.to[e]
                    if self.cap[e] > 0 and (dist[v] is None or dist[u] + self.cost[e] < dist[v]):
                        dist[v], prev[v] = dist[u] + self.cost[e], e
                        if not queued[v]:
                            queued[v] = True
                            q.append(v)
            if dist[t] is None or dist[t] >= 0:
                return
            push, v = float("inf"), t
            while v != s:
                e = prev[v]
                push = min(push, self.cap[e])
                v = self.to[e ^ 1]
            v = t
            while v != s:
                e = prev[v]
                self.cap[e] -= push
                self.cap[e ^ 1] += push
                v = self.to[e ^ 1]


def can_split(pallet, settings):
    """Whether staff have confirmed this pallet may be offered by case.

    There is no split field in the supplied Primarius export. The default is
    therefore deliberately permissive for the sample, while a confirmed ID or
    item-code rule makes the restriction enforceable everywhere in the plan.
    """
    return (pallet["id"] not in set(settings.get("whole_pallet_ids", ()))
            and pallet.get("item_code", "") not in set(settings.get("whole_pallet_item_codes", ())))


def allocate(move, view, today, settings, held=(), blocked=frozenset(), joint=True, asked=frozenset()):
    """Place free cases with partners. `held` are cases already offered or
    accepted; `blocked` are (pallet, partner) pairs that said no; `asked` are
    partners who already have an offer today, so nobody is asked twice.

    joint=True solves all pallets together. joint=False is the one-pallet-at-a-
    time method, kept so the two can be compared honestly.
    """
    room = Room(view)
    by_id = {p["id"]: p for p in move}
    free = {p["id"]: p["free"] for p in move}
    held_pallets = {h["pallet_id"] for h in held if h.get("cases", 0) > 0}
    for h in held:
        p = by_id.get(h["pallet_id"])
        if p is None:
            continue
        free[p["id"]] = max(0, free[p["id"]] - h["cases"])
        if h["partner_id"] in view:
            room.take(h["partner_id"], p, h["cases"] * p["lb_case"])

    options = {}  # (pallet, partner) -> (points, distribution)
    why_not = defaultdict(lambda: defaultdict(int))
    for p in move:
        for pid, pv in view.items():
            # A whole-only pallet must remain intact. A committed or held
            # portion makes a new offer impossible, rather than offering the
            # physically incomplete remainder as though it were a whole pallet.
            if not can_split(p, settings) and (p["promised"] or p["id"] in held_pallets):
                why_not[p["id"]]["whole pallet already has committed or held cases"] += 1
                continue
            if pid in asked or (p["id"], pid) in blocked:
                why_not[p["id"]]["already asked today"] += 1
                continue
            points, d, via = fit(p, pv, today, settings)
            if points is None:
                why_not[p["id"]][d] += 1
            else:
                options[(p["id"], pid)] = (points, d, via)

    cases = defaultdict(int)  # (pallet, partner) -> cases
    # Whole-only pallets are assigned first and only when one partner has room
    # for every currently free case. This keeps the restriction valid before
    # the case-level min-cost flow consumes their capacity.
    whole = [p for p in move if not can_split(p, settings) and free[p["id"]] > 0
             and not p["promised"] and p["id"] not in held_pallets]
    for p in sorted(whole, key=lambda x: (x["days_left"], len([1 for pal, _ in options if pal == x["id"]]), x["id"])):
        count = free[p["id"]]
        ranked = sorted((pid for pal, pid in options if pal == p["id"]),
                        key=lambda pid: (-options[(p["id"], pid)][0], pid))
        pid = next((candidate for candidate in ranked
                    if room.left(candidate, p) + 1e-6 >= count * p["lb_case"]), None)
        if pid is not None:
            cases[(p["id"], pid)] = count
            free[p["id"]] = 0
            room.take(pid, p, count * p["lb_case"])
    if joint:
        g = Flow()
        edges = {}
        for p in move:
            if not can_split(p, settings):
                continue
            if free[p["id"]] > 0 and p["lb_case"] > 0:
                g.edge("S", ("p", p["id"]), int(free[p["id"]] * p["lb_case"]), 0)
        for (pal, pid), (points, _, _) in options.items():
            p = by_id[pal]
            if not can_split(p, settings):
                continue
            if free[pal] <= 0 or p["lb_case"] <= 0:
                continue
            # PLACE makes any extra pound placed worth more than any reshuffle, so the
            # plan first places as much as it can, then prefers urgent food and good trips.
            value = PLACE + URGENCY.get(p["days_left"], 50) + points
            edges[(pal, pid)] = g.edge(("p", pal), ("i", pid, p["item_code"]), 10 ** 9, -value)
        seen = set()
        for (pal, pid) in edges:
            p = by_id[pal]
            store = "cold" if p["storage"] in COLD else "dry"
            if ("i", pid, p["item_code"]) not in seen:
                seen.add(("i", pid, p["item_code"]))
                g.edge(("i", pid, p["item_code"]), ("s", pid, store), int(room._item(pid, p["item_code"])), 0)
            if ("s", pid, store) not in seen:
                seen.add(("s", pid, store))
                lim = room.cold[pid] if store == "cold" else room.dry[pid]
                g.edge(("s", pid, store), ("a", pid), 10 ** 9 if lim is None else int(max(0, lim)), 0)
            if ("a", pid) not in seen:
                seen.add(("a", pid))
                left = max(0, room.all[pid])
                aim = max(0, min(left, view[pid]["cap_aim"] - (view[pid]["cap_all"] - room.all[pid])))
                g.edge(("a", pid), "T", int(aim), 0)                # up to the usual amount
                g.edge(("a", pid), "T", int(left - aim), OVER_AIM)  # above it, only if nothing else can take the food
        if edges:
            g.run("S", "T")
        for (pal, pid), e in edges.items():
            p = by_id[pal]
            n = int(g.cap[e ^ 1] / p["lb_case"] + 1e-6)
            n = min(n, free[pal], int(room.left(pid, p) / p["lb_case"] + 1e-6))
            if n > 0:
                cases[(pal, pid)] = n
                free[pal] -= n
                room.take(pid, p, n * p["lb_case"])

    # One pallet at a time, most urgent first. In joint mode this only tops up
    # the whole cases that rounding left behind.
    for p in move:
        if not can_split(p, settings):
            continue
        if free[p["id"]] <= 0 or p["lb_case"] <= 0:
            continue
        ranked = sorted((pid for (pal, pid) in options if pal == p["id"]),
                        key=lambda pid: (-cases[(p["id"], pid)], -options[(p["id"], pid)][0], pid))
        for pid in ranked:
            n = min(free[p["id"]], int(room.left(pid, p) / p["lb_case"] + 1e-6))
            if n > 0:
                cases[(p["id"], pid)] += n
                free[p["id"]] -= n
                room.take(pid, p, n * p["lb_case"])
            if free[p["id"]] <= 0:
                break

    # Splitting a pallet many ways costs the warehouse time. Fold lines of one
    # or two cases into a partner already taking that pallet, where it has room.
    if joint:
        for n, pal, pid in sorted((n, pal, pid) for (pal, pid), n in cases.items() if 0 < n < MIN_LINE):
            p = by_id[pal]
            lbs = n * p["lb_case"]
            others = sorted((q for (pl, q), m in cases.items() if pl == pal and q != pid and m >= MIN_LINE),
                            key=lambda q: (-cases[(pal, q)], q))
            for q in others:
                if room.left_soft(q, p) >= lbs:
                    room.take(q, p, lbs)
                    room.take(pid, p, -lbs)
                    cases[(pal, q)] += n
                    cases[(pal, pid)] = 0
                    break

    lines = [{"pallet_id": pal, "partner_id": pid, "cases": n, "lbs": round(n * by_id[pal]["lb_case"]),
              "can_split": can_split(by_id[pal], settings),
              "points": options[(pal, pid)][0], "dist": options[(pal, pid)][1], "via": options[(pal, pid)][2]}
             for (pal, pid), n in cases.items() if n > 0]
    unplaced = {}
    for p in move:
        if free[p["id"]] > 0:
            could = sum(1 for (pal, _) in options if pal == p["id"])
            if not can_split(p, settings) and (p["promised"] or p["id"] in held_pallets):
                reason = "Whole-pallet rule prevents a new offer because cases are already committed or held"
            elif not can_split(p, settings):
                reason = "Whole-pallet rule requires one partner with room for every available case"
            elif could:
                reason = (f"{could} partner{'s' if could != 1 else ''} could use it in time, "
                          "and all are at their limit for this food")
            else:
                top = sorted(why_not[p["id"]].items(), key=lambda kv: -kv[1])[:2]
                reason = "No partner can use it in time" + (
                    ": " + ", ".join(f"{n} {why}" for why, n in top) if top else "")
            unplaced[p["id"]] = {"cases": free[p["id"]], "lbs": round(free[p["id"]] * p["lb_case"]), "reason": reason}
    return lines, unplaced


def reserve_adjustments(move, view, today, settings, held, blocked, asked, locks):
    """Reserve whole reviewed offers before solving for all remaining partners."""
    by_id = {p["id"]: p for p in move}
    free = {p["id"]: p["free"] for p in move}
    room = Room(view)
    for h in held:
        pal, pid = h["pallet_id"], h["partner_id"]
        if pal in free:
            free[pal] -= h["cases"]
            if pid in view:
                room.take(pid, by_id[pal], h["cases"] * by_id[pal]["lb_case"])
    fixed, errors = [], {}
    for pid, quantities in locks.items():
        if pid in asked or pid not in view:
            errors[pid] = "Partner no longer available."
            continue
        rows = []
        for pal, count in quantities.items():
            if count == 0:
                continue
            if pal not in free or count > free[pal] or (pal, pid) in blocked:
                errors[pid] = f"{pal} no longer has that many available cases."
                break
            p = by_id[pal]
            if not can_split(p, settings):
                if p["promised"] or any(h["pallet_id"] == pal and h.get("cases", 0) > 0 for h in held):
                    errors[pid] = f"{pal} has committed or held cases and cannot be newly offered as a whole pallet."
                    break
                if count != free[pal]:
                    errors[pid] = f"{pal} must be offered as all {free[pal]} available cases."
                    break
            score, dist, trip = fit(p, view[pid], today, settings)
            if score is None:
                errors[pid] = f"{pal} cannot be assigned. {dist}."
                break
            lbs = count * p["lb_case"]
            if lbs > room.left(pid, p) + 1e-6:
                errors[pid] = f"{p['item']} exceeds the partner limit. Reduce the quantity."
                break
            room.take(pid, p, lbs)
            rows.append(dict(pallet_id=pal, partner_id=pid, cases=count, lbs=round(lbs),
                             can_split=can_split(p, settings), points=score, dist=dist, via=trip))
        if pid not in errors:
            fixed.extend(rows)
            for row in rows:
                free[row["pallet_id"]] -= row["cases"]
    return fixed, errors


def plan(world, settings, extra=(), held=(), blocked=frozenset(), asked=frozenset(), dates=None, locks=None):
    """The proposal staff see: offers grouped by partner, what has no home, and
    how the joint plan compares with placing one pallet at a time."""
    move, past = urgent(world, settings, extra, dates)
    view = partner_view(world, settings)
    today = world["today"]
    fixed, errors = reserve_adjustments(move, view, today, settings, held, blocked, asked, locks or {})
    held = [*held, *fixed]
    pinned = {ln["partner_id"] for ln in fixed}
    asked = set(asked) | pinned
    lines, unplaced = allocate(move, view, today, settings, held, blocked, joint=True, asked=asked)
    single, single_unplaced = allocate(move, view, today, settings, held, blocked, joint=False, asked=asked)
    lines.extend(fixed)
    single.extend(fixed)
    compare = {"joint_lbs": sum(ln["lbs"] for ln in lines), "single_lbs": sum(ln["lbs"] for ln in single),
               "joint_cases": sum(ln["cases"] for ln in lines), "single_cases": sum(ln["cases"] for ln in single)}
    if compare["single_cases"] > compare["joint_cases"]:
        lines, unplaced = single, single_unplaced  # keep whichever places more
    by_id = {p["id"]: p for p in move}
    now = minutes(settings["plan_time"]) or 0

    groups = defaultdict(list)
    for ln in lines:
        groups[ln["partner_id"]].append(ln)
    offers = []
    for pid, lns in groups.items():
        pv = view[pid]
        d = min((ln["dist"] for ln in lns), key=lambda d: (d["date"], d["start"]))
        lns.sort(key=lambda ln: (by_id[ln["pallet_id"]]["days_left"], -ln["lbs"]))
        kinds = [ln["via"]["kind"] for ln in lns]
        trip = max((ln["via"] for ln in lns), key=lambda v: (kinds.count(v["kind"]), v["points"]))
        why = [f"Hands out food {nice_date(d['date'], today)} at {clock(d['start'])} "
               f"to about {d['households']} households", trip["text"],
               f"About {pv['miles']:.0f} miles from the warehouse, {pv['travel']} minutes"]
        # Keep the actual trip limit per line. A partner can decline the earliest line.
        for ln in lns:
            via = ln["via"]
            ln["handoff_by"] = via["leaves"] if via["kind"] in PLANNED else 1440
            if via["kind"] == "extra":
                event = ln["dist"]
                start = (event["date"] - today).days * 1440 + (minutes(event["start"]) or 0)
                ln["handoff_by"] = start - settings["drop_lead_minutes"] - settings["load_minutes"] - 2 * pv["travel"]
        latest_reply = min(1439, min(ln["handoff_by"] for ln in lns))
        answer_by = max(now, min(now + settings["answer_minutes"], latest_reply))
        needs = sorted({by_id[ln["pallet_id"]]["storage"] for ln in lns} & COLD)
        if needs:
            why.append("Has a " + " and a ".join("cooler" if s == "Refrigerated" else "freezer" for s in needs))
        why.append({"yes": "On file as taking same-day offers", "call first": "On file as: call first",
                    "unknown": "Nobody knows yet if it takes same-day offers, so this offer finds out"}[pv["same_day"]])
        offers.append({
            "partner_id": pid, "locked": pid in pinned, "label": pv["label"], "type": pv["type"], "town": pv["town"], "zip": pv["zip"],
            "latest_reply": latest_reply,
            "trip": {"kind": trip["kind"], "text": trip["text"],
                     "order": trip.get("order") if all(ln["via"].get("order") == trip.get("order")
                                                       for ln in lns) else None}, "why": why,
            "answer_by": clock(f"{min(answer_by, 1439) // 60:02d}:{min(answer_by, 1439) % 60:02d}"), "when": f"{nice_date(d['date'], today)} at {clock(d['start'])}",
            "households": d["households"], "score": max(ln["points"] for ln in lns),
            "urgency": min(by_id[ln["pallet_id"]]["days_left"] for ln in lns),
            "lbs": sum(ln["lbs"] for ln in lns),
            "lines": [{"pallet_id": ln["pallet_id"], "cases": ln["cases"], "lbs": ln["lbs"],
                       "can_split": ln["can_split"],
                       "via": ln["via"]["kind"],
                       "handoff_by": ln["handoff_by"],
                       "arrives": clock(f"{by_id[ln['pallet_id']]['at_dock'] // 60:02d}:{by_id[ln['pallet_id']]['at_dock'] % 60:02d}")
                       if (by_id[ln["pallet_id"]].get("at_dock") or 0) > now else ""} for ln in lns],
        })
    offers.sort(key=lambda o: (o["urgency"], -o["score"], -o["lbs"], o["partner_id"]))
    return {
        "move": move, "past": past, "offers": offers, "unplaced": unplaced, "view": view, "compare": compare,
        "lock_errors": errors,
    }
