"""Read-only Morning Move reference planner, reused with the authors' permission.

Source: https://github.com/darkzOGx/morning-move/blob/4d17160a0e169efc8d34edb87b5bebcd99b81c3b/morning_move.py
Only the calculation functions are retained. ClaimFresh supplies the validated exports.
"""
import csv
import datetime as dt
import re
from collections import defaultdict

HORIZON_DAYS = 3            # "short-life" means this many days or fewer
ASK_LBS_PER_HOUSEHOLD = 25  # spreading setting, NOT a food bank cap. 0 turns it off.
MAX_OFFERS_PER_PALLET = 3   # first-choice partners per pallet
MIN_OFFER_CASES = 5         # don't draft an offer smaller than this
EARLY_DISTRIBUTION = "10:00"  # a same-day distribution starting by this time is tight
FLAG_ORDER = {"yes": 0, "call first": 1, "": 2}
ZONE_ORDER = {"DOCK": 0, "C": 1, "D": 2, "F": 3}
STORAGE_NEEDS = {"Dry": "dry storage", "Refrigerated": "a cooler", "Frozen": "a freezer"}
# Words partners type in the comment box, and the pallets that would answer them.
REQUEST_WORDS = {
    "bread": (r"\b(bread|pan)\b", lambda p: "BREAD" in p["item"]),
    "milk": (r"\b(milk|leche)\b", lambda p: "MILK" in p["item"]),
    "produce": (r"\b(produce|fruit|fruta|verduras?|vegetables?)\b", lambda p: p["category"] == "Produce"),
}


# ---------------------------------------------------------------- helpers
def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def to_date(text):
    try:
        return dt.date.fromisoformat((text or "").strip())
    except ValueError:
        return None


def to_num(text, default=0.0):
    try:
        return float(text)
    except (TypeError, ValueError):
        return default


def nice(d):
    return d.strftime("%a %b %d").replace(" 0", " ") if d else ""


def zone_key(location):
    zone = "DOCK" if location.upper().startswith("DOCK") else location[:1].upper()
    return (ZONE_ORDER.get(zone, 9), location)


# ---------------------------------------------------------------- dates
def date_calc(pallet, rule, today):
    """Work out the last good day and how it was reached. Staff make the food safety call."""
    rule = rule or {}
    label = to_date(pallet.get("date_on_label"))
    pickup = to_date(pallet.get("donation_date_on_record")) or to_date(pallet.get("received_date"))
    calc = {"deadline": None, "basis": "No date on record", "source": "none", "rule": "",
            "label": label, "pickup": pickup, "confidence": "No date on record"}
    if rule.get("label_guide_line") == "NON-FOOD":
        calc.update(basis="Non-food: no date needed", source="nonfood", confidence="")
        return calc
    if rule.get("needs_label") == "yes" and not label:
        line = "Staff: frozen food with no label cannot be passed out"
        calc.update(source="needs_label", rule=line, confidence="Staff-confirmed mapping",
                    basis="No label date on record. " + line)
        return calc
    grace = rule.get("label_grace_days", "")
    window = rule.get("pickup_window_days", "")
    if rule.get("pickup_rule_wins") == "yes" and window != "" and pickup:
        # Prepared food: staff count from the prepared date and do not rely on the provider's
        # best-by date. The export has no prepared date, so the pickup date stands in.
        confirmed = rule.get("date_rule_confirmed", "") == "yes"
        calc.update(deadline=pickup + dt.timedelta(days=int(window)), source="prepared",
                    basis=f"Store pickup {pickup}, used as the prepared date. {rule['pickup_guide_line']}",
                    rule=rule["pickup_guide_line"],
                    confidence="Staff-confirmed mapping" if confirmed else "Proposed mapping")
        return calc
    options = []  # otherwise a label date always wins over the pickup date (staff)
    if label:
        if grace not in ("", "0"):
            options.append((label + dt.timedelta(days=int(grace)),
                            f"Label date {label} plus MCFB grace period ({rule['label_guide_line']})",
                            "label", rule["label_guide_line"]))
        else:
            options.append((label, f"Label date {label}, no grace period in the MCFB guide", "label",
                            rule.get("label_guide_line") or "No guide line mapped: label date used as printed"))
    if pallet.get("source") == "Retail rescue" and window != "" and pickup and not label:
        options.append((pickup + dt.timedelta(days=int(window)),
                        f"Store pickup {pickup}. {rule['pickup_guide_line']}",
                        "pickup", rule["pickup_guide_line"]))
    if options:
        deadline, basis, source, line = min(options)
        confirmed = rule.get("date_rule_confirmed", "") == "yes"
        calc.update(deadline=deadline, basis=basis, source=source, rule=line,
                    confidence="Staff-confirmed mapping" if confirmed else "Proposed mapping")
        return calc
    est = (pallet.get("est_days_left") or "").strip()
    if est not in ("", "n/a"):
        calc.update(deadline=today + dt.timedelta(days=int(float(est))), source="estimate",
                    basis="Estimate on the export (not an MCFB rule)", confidence="Export estimate",
                    rule="No guide rule applies: the estimate on the export is used")
    return calc


def deadline_for(pallet, rule, today):
    """Return (last good day, plain-language basis)."""
    calc = date_calc(pallet, rule, today)
    return calc["deadline"], calc["basis"]


def why_lines(pallet, e):
    """Why this partner is suggested, as (mark, text). mark is ok, warn or unknown."""
    lines = [("ok", f"Has {STORAGE_NEEDS[pallet['storage']]} on record")]
    if e["flag"] == "yes":
        lines.append(("ok", "Says yes to same-day offers"))
    elif e["flag"] == "call first":
        lines.append(("warn", "Asks for a call before any same-day offer"))
    else:
        lines.append(("unknown", "Same-day ability is not on record"))
    if e["trip_kind"] == "extra_pickup":
        lines.append(("warn", "Needs an extra trip: no dock pickup on file in time"))
    elif e["trip_kind"] == "extra_delivery":
        lines.append(("warn", "Needs an extra trip: no delivery stop on file in time"))
    else:
        lines.append(("ok", e["trip_why"]))
        if e["early"]:
            lines.append(("warn", "Early driver window: the truck may already be loaded"))
    d = e["dist"]
    if d["date"] == pallet["_today"] and d["start"] and d["start"] <= EARLY_DISTRIBUTION:
        lines.append(("warn", f"Distributes today at {d['start']}: little time to collect"))
    else:
        lines.append(("ok", f"Distributes {nice(d['date'])} at {d['start']}"))
    caution = ("A trip on file does not show there is still time or room to add food. "
               "Confirm both before offering." if e["extra_trip"] == 0 else
               "Confirm they can collect in time, and have room, before offering.")
    return [{"mark": m, "text": t} for m, t in lines], caution


# ---------------------------------------------------------------- planning
def build_plan(data, today, horizon=HORIZON_DAYS, ask=ASK_LBS_PER_HOUSEHOLD):
    partners, rules = data["partners"], data["rules"]

    # Uncancelled distributions from today on, per partner.
    dists = defaultdict(list)
    for c in data["calendar"]:
        d = to_date(c["date"])
        if d and d >= today and c.get("cancelled", "").strip().lower() != "yes":
            dists[c["partner_id"]].append({
                "date": d, "start": c.get("start_time", ""), "type": c.get("distribution_type", ""),
                "households": int(to_num(c.get("expected_households"))),
                "drop": c.get("food_drop_time", ""), "pallets_planned": c.get("pallets_planned", ""),
            })
    for p in dists:
        dists[p].sort(key=lambda x: (x["date"], x["start"]))
    network_days = sorted({x["date"] for p, lst in dists.items() for x in lst
                           if partners.get(p, {}).get("type") != "Mobile market host"})

    # Trips that already exist: today's dock pickups and delivery stops, later open orders.
    trips = defaultdict(list)
    for o in data["orders"]:
        r = to_date(o["requested_date"])
        if not r:
            continue
        kind = o["delivery_or_pickup"]
        if r == today and kind == "Pickup":
            trips[o["partner_id"]].append({"date": r, "order": o["order_no"], "rank": 0,
                "kind": "pickup_today", "early": False,
                "short": f"Dock pickup {o['order_no']}, {o['time_partner_chose']}",
                "why": f"Dock pickup requested today at {o['time_partner_chose']} (order {o['order_no']})",
                "text": f"Add to today's dock pickup, order {o['order_no']} ({o['time_partner_chose']})"})
        elif r > today and o["status"] in ("Entered", "Reviewed"):
            trips[o["partner_id"]].append({"date": r, "order": o["order_no"], "rank": 1,
                "kind": "open_order", "early": False,
                "short": f"{kind} order {o['order_no']}, {nice(r)}",
                "why": f"Open {kind.lower()} order {o['order_no']} for {nice(r)}, not yet processed",
                "text": f"Add to {kind.lower()} order {o['order_no']} for {nice(r)}"})
    for s in data["delivery"]:
        if to_date(s["date"]) == today and s["stop_type"] == "Delivery":
            early = s["window_given"][:5] < "09:00"
            trips[s["who"]].append({"date": today, "order": s["order_no"], "rank": 0,
                "kind": "delivery_today", "early": early,
                "short": f"Delivery {s['order_no']}, {s['window_given']}",
                "why": f"Delivery stop listed today, driver window {s['window_given']} "
                       f"(order {s['order_no']})",
                "text": f"Add to today's delivery, order {s['order_no']}, driver window {s['window_given']}"
                        + (" (early window: check dispatch)" if early else "")})

    # Notes partners left about freezer space.
    no_freezer = {o["partner_id"] for o in data["orders"]
                  if re.search(r"freezer", o.get("comment_box", ""), re.I)
                  and re.search(r"\b(no|full|dont|don't)\b", o.get("comment_box", ""), re.I)}

    pallets = []
    for row in data["inventory"]:
        rule = rules.get(row["item_code"])
        calc = date_calc(row, rule, today)
        deadline, basis = calc["deadline"], calc["basis"]
        on_hand = int(to_num(row["cases_on_hand"]))
        promised = min(on_hand, int(to_num(row["cases_on_open_orders"])))
        p = {
            "pallet_id": row["pallet_id"], "item_code": row["item_code"],
            "item": row["item_description"], "category": row["category"], "storage": row["storage"],
            "source": row["source"], "location": row["location"], "posted": row["posted_to_portal"],
            "on_hand": on_hand, "promised": promised, "balance": on_hand - promised,
            "lbs": to_num(row["lbs"]), "lbs_per_case": (to_num(row["lbs"]) / on_hand) if on_hand else 0,
            "deadline": deadline, "basis": basis,
            "days_left": (deadline - today).days if deadline else None,
            "can_split": (rule or {}).get("can_split", "yes") != "no",
            "rule_missing": rule is None, "flags": [], "offers": [], "backups": [], "unplaced": 0,
            "last_distribution": None, "_today": today,  # _today is internal: used by why_lines
            "confidence": calc["confidence"],
            "needs_label": calc["source"] == "needs_label",
            "freeze_option": (rule or {}).get("freeze_option") == "yes",
            "calc": {"printed": nice(calc["label"]) or "None on the pallet record",
                     "pickup": nice(calc["pickup"]) or "Not on record",
                     "rule": calc["rule"] or "None", "result": nice(deadline) or "Not calculated",
                     "mapping": calc["confidence"] or "Not needed"},
        }
        pickup, sorted_on = to_date(row["donation_date_on_record"]), to_date(row["sorted_on"])
        if sorted_on and pickup and pickup < sorted_on:
            p["flags"].append(f"Sorted box: picked up {nice(pickup)}, sorted {nice(sorted_on)}. "
                              "Age counts from the pickup.")
        if row["posted_to_portal"].strip().lower() != "yes":
            p["flags"].append("Not on the portal")
        if rule is None:
            p["flags"].append("No rule for this item code")
        if (rule or {}).get("mixed_pallet") == "yes":
            p["flags"].append("Mixed pallet: the date on each box decides. Check the boxes when pulling.")
        label = to_date(row["date_on_label"])
        p["in_grace"] = bool(label and deadline and label < today <= deadline)
        if calc["source"] == "prepared":
            p["flags"].append("Counted from the store pickup date: the prepared date is not on the export. "
                              "A prepared date on the box decides.")
            if p["in_grace"]:
                p["flags"].append(f"Past the provider's best-by date ({nice(label)}). "
                                  "Staff count from the prepared date instead.")
        elif p["in_grace"]:
            p["flags"].append(f"Past its label date ({nice(label)}) but inside the MCFB grace period")
        if p["needs_label"]:
            p["group"] = "label_needed"
            if promised:
                p["flags"].append(f"Confirm the label before loading: {promised} cases are on open orders")
        elif p["days_left"] is None:
            p["group"] = "nonfood" if basis.startswith("Non-food") else "no_date"
        elif p["days_left"] < 0:
            p["group"] = "check_first"
            if promised:
                p["flags"].append(f"Staff check before loading: {promised} cases are on open orders")
        elif p["days_left"] <= horizon:
            p["group"] = "to_place" if p["balance"] > 0 else "promised"
            if p["freeze_option"]:
                p["flags"].append("Option: staff can freeze this to give it more time.")
            usable = [d for d in network_days if d <= deadline]
            p["last_distribution"] = usable[-1] if usable else None
        else:
            p["group"] = "later"
        pallets.append(p)

    def eligible_partners(p):
        out = []
        for pid, info in partners.items():
            if info["type"] == "Mobile market host":
                continue
            flag = info.get("can_take_same_day_offer", "").strip().lower()
            if flag == "no":
                continue
            if p["storage"] == "Dry" and to_num(info["dry_storage_pallets"]) <= 0:
                continue
            if p["storage"] == "Refrigerated" and info["has_cooler"] != "yes":
                continue
            if p["storage"] == "Frozen" and (info["has_freezer"] != "yes" or pid in no_freezer):
                continue
            in_time = [d for d in dists.get(pid, []) if d["date"] <= p["deadline"]]
            if not in_time:
                continue
            tight = lambda d: d["date"] == today and d["start"] and d["start"] <= EARLY_DISTRIBUTION
            pick = lambda lst: next((d for d in lst if not tight(d)), lst[0])
            trip, dist = None, None
            for t in sorted(trips.get(pid, []), key=lambda t: (t["date"], t["rank"])):
                after = [d for d in in_time if d["date"] >= t["date"]]
                if after:
                    trip, dist = t, pick(after)
                    break
            if trip:
                handoff, extra, trip_kind, short = trip["text"], 0, trip["kind"], trip["short"]
            elif info["gets_food_by"].startswith("Pickup"):
                dist, extra, handoff, trip_kind = pick(in_time), 1, "Needs an extra dock pickup", "extra_pickup"
                short = "Extra dock pickup"
            else:
                dist, extra, handoff, trip_kind = pick(in_time), 2, "Needs a delivery added", "extra_delivery"
                short = "Delivery to add"
            since = trip["date"] if trip else today
            households = sum(d["households"] for d in in_time if d["date"] >= since)
            notes = []
            if tight(dist):
                notes.append(f"distributes at {dist['start']} today: tight")
            if flag == "call first":
                notes.append("call first")
            if flag == "":
                notes.append("same-day ability unknown")
            out.append({"partner_id": pid, "flag": flag, "extra_trip": extra, "handoff": handoff,
                        "order": trip["order"] if trip else "", "dist": dist,
                        "households": households, "notes": notes, "trip_kind": trip_kind, "short": short,
                        "trip_why": trip["why"] if trip else "", "early": bool(trip and trip["early"]),
                        "rank": FLAG_ORDER.get(flag, 2) * 3 + extra})
        return out

    # Allocate across the whole morning: earliest last chance first, fewest options first.
    reserved_lbs = defaultdict(float)
    to_place = [p for p in pallets if p["group"] == "to_place"]
    for p in to_place:
        p["_eligible"] = eligible_partners(p)
    to_place.sort(key=lambda p: (p["last_distribution"] or p["deadline"], p["deadline"],
                                 len(p["_eligible"]), p["pallet_id"]))
    for p in to_place:
        ranked = sorted(p.pop("_eligible"),
                        key=lambda e: (e["rank"], e["dist"]["date"], reserved_lbs[e["partner_id"]],
                                       e["partner_id"]))
        remaining, used = p["balance"], set()

        def room(e):
            if not ask or not p["lbs_per_case"]:
                return remaining
            return int((e["households"] * ask - reserved_lbs[e["partner_id"]]) // p["lbs_per_case"])

        def offer(e, cases, note=""):
            nonlocal remaining
            why, caution = why_lines(p, e)
            p["offers"].append({
                "why": why, "caution": caution, "trip_kind": e["trip_kind"],
                "handoff_short": e["short"],
                "offer_id": f"{p['pallet_id']}-{e['partner_id']}", "pallet_id": p["pallet_id"],
                "partner_id": e["partner_id"], "cases": cases,
                "lbs": round(cases * p["lbs_per_case"]), "handoff": e["handoff"], "order": e["order"],
                "distribution": e["dist"], "same_day": e["flag"] or "unknown",
                "notes": e["notes"] + ([note] if note else []),
            })
            reserved_lbs[e["partner_id"]] += cases * p["lbs_per_case"]
            used.add(e["partner_id"])
            remaining -= cases

        if p["can_split"]:
            for e in ranked:
                if remaining <= 0 or len(p["offers"]) >= MAX_OFFERS_PER_PALLET:
                    break
                cases = min(remaining, room(e))
                if cases >= min(MIN_OFFER_CASES, remaining):
                    offer(e, cases)
        elif ranked:
            fits = [e for e in ranked if room(e) >= remaining]
            if fits:
                offer(fits[0], remaining, "whole pallet: cannot be split")
            else:
                offer(ranked[0], remaining, "whole pallet: cannot be split, larger than the usual ask")
        spare = [e for e in ranked if e["partner_id"] not in used]
        spare.sort(key=lambda e: room(e) < MIN_OFFER_CASES)  # partners with room left come first
        p["backups"] = [{"partner_id": e["partner_id"], "handoff": e["handoff"],
                         "distribution": e["dist"], "same_day": e["flag"] or "unknown",
                         "trip_kind": e["trip_kind"], "why": why_lines(p, e)[0]}
                        for e in spare[:2]]
        p["unplaced"] = remaining

    # Comments to review. An order without an added line may still have been handled.
    handled = {l["order_no"] for l in data["order_lines"]
               if l["line_result"].startswith(("added by warehouse", "placeholder"))}
    requests = []
    for o in data["orders"]:
        r, comment = to_date(o["requested_date"]), o.get("comment_box", "").strip()
        if not comment or not r or r < today or (r - today).days > horizon:
            continue
        if o["order_no"] in handled or o["status"] == "Confirmed":
            continue
        asked, matches = [], []
        for word, (pattern, fits) in REQUEST_WORDS.items():
            if re.search(pattern, comment, re.I):
                found = [p for p in to_place if fits(p) and p["deadline"] >= r]
                if found:
                    asked.append(word)
                    matches += found[:2]
        if matches:
            flag = partners.get(o["partner_id"], {}).get("can_take_same_day_offer", "")
            requests.append({
                "order_no": o["order_no"], "partner_id": o["partner_id"], "date": r,
                "kind": o["delivery_or_pickup"], "status": o["status"], "comment": comment,
                "asked": ", ".join(asked), "same_day": flag or "unknown",
                "pallets": [(p["pallet_id"], p["item"], p["balance"], p["location"]) for p in matches],
            })
    requests.sort(key=lambda x: (x["date"], x["order_no"]))

    last_day = today + dt.timedelta(days=horizon)
    markets = [dict(d, partner_id=pid) for pid, lst in dists.items()
               if partners.get(pid, {}).get("type") == "Mobile market host"
               for d in lst if d["date"] <= last_day]
    markets.sort(key=lambda d: d["date"])

    plan = {"today": today, "horizon": horizon, "ask": ask, "pallets": pallets,
            "requests": requests, "markets": markets, "network_days": network_days}
    verify_plan(plan, data)
    return plan


def verify_plan(plan, data):
    """Checks that must hold on every run. A failure stops the run."""
    partners = data["partners"]
    cancelled = {(c["partner_id"], c["date"]) for c in data["calendar"]
                 if c.get("cancelled", "").strip().lower() == "yes"}
    for p in plan["pallets"]:
        offered = sum(o["cases"] for o in p["offers"])
        if p["group"] == "to_place":
            assert p["promised"] + offered + p["unplaced"] == p["on_hand"], p["pallet_id"]
        else:
            assert not p["offers"], f"{p['pallet_id']} is not in the offer pool"
        for o in p["offers"]:
            info = partners[o["partner_id"]]
            assert info.get("can_take_same_day_offer", "").strip().lower() != "no", o["offer_id"]
            assert (o["partner_id"], o["distribution"]["date"].isoformat()) not in cancelled
            assert o["distribution"]["date"] <= p["deadline"], o["offer_id"]
            assert o["cases"] > 0
