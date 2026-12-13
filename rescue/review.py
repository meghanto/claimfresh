"""Transparency for product rules and backup destinations.

Product-rule mappings were adapted, with permission, from Morning Move
(darkzOGx/morning-move, Houston Claude Code Impact Lab, Dec. 12, 2026).
ClaimFresh keeps its Houston Food Bank donation-guideline cutoff as the active
planner cutoff. This module only explains review information.
"""
from __future__ import annotations

import engine
import morning_reference as reference


from datetime import date, timedelta
from pathlib import Path

SOURCE = "Morning Move product-rule table, reused with permission"
RULES = {}
for row in engine.read_csv(Path(__file__).with_name("product_rules.csv")):
    flags = {name for field, name in [
        ("freeze_option", "freeze"), ("needs_label", "needs-label"),
        ("split_confirmed", "split-confirmed"), ("mixed_pallet", "mixed")
    ] if row[field] == "yes"}
    if row["can_split"] == "no":
        flags.add("whole")
    if row["date_rule_confirmed"] != "yes":
        flags.add("proposed")
    RULES[row["item_code"]] = dict(label_guide=row["label_guide_line"],
        label_grace_days=int(row["label_grace_days"] or 0), pickup_guide=row["pickup_guide_line"],
        pickup_window_days=int(row["pickup_window_days"] or 0), flags=flags,
        prepared=row["pickup_rule_wins"] == "yes", has_window=bool(row["pickup_window_days"]))


def reference_date(p, today):
    """Morning Move's separate three-day review. Never extend the active cutoff."""
    r = RULES.get(p["item_code"], {})
    label = p.get("label_date")
    pickup = p.get("donated") or p.get("received")
    if r.get("label_guide") == "NON-FOOD" or (p["storage"] == "Frozen" and not label):
        return None, "Hold"
    if r.get("prepared") and pickup:
        return date.fromisoformat(pickup[:10]) + timedelta(days=r["pickup_window_days"]), "Pickup as proxy for preparation"
    if label:
        return date.fromisoformat(label[:10]) + timedelta(days=r.get("label_grace_days", 0)), "Label and product mapping"
    if pickup and p.get("source") == "Retail rescue" and r.get("has_window"):
        return date.fromisoformat(pickup[:10]) + timedelta(days=r["pickup_window_days"]), "Pickup and product mapping"
    if p.get("export_days_left") is not None:
        return today + timedelta(days=p["export_days_left"]), "Export estimate"
    return None, "Date missing"


def export_comparison(directory, today):
    """Isolate export-only suggestions from all actionable staff decisions."""
    def rows(name):
        path = directory / (name + ".csv")
        return list(engine.read_csv(path)) if path.exists() else []

    data = dict(inventory=rows("p1_inventory_on_hand"), calendar=rows("shared_distribution_calendar"),
                partners={r["partner_id"]: r for r in rows("shared_partners")},
                delivery=rows("p3_delivery_sheets"), orders=rows("p3_orders"),
                order_lines=rows("p3_order_lines"),
                rules={r["item_code"]: r for r in engine.read_csv(Path(__file__).with_name("product_rules.csv"))})
    try:
        plan = reference.build_plan(data, today)
    except (KeyError, AssertionError, TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError):
        return {"error": "The exports lack consistent fields for the Morning Move comparison."}
    result = {"offers": [], "checks": [], "requests": [], "dates": {}}
    for p in plan["pallets"]:
        pid = p["pallet_id"]
        if p["group"] == "to_place":
            result["dates"][pid] = [str(p["deadline"]), p["basis"]]
        if p["group"] in ("label_needed", "check_first") or p["in_grace"]:
            result["checks"].append([pid, p["item"], p["location"], p["promised"],
                                     "Within grace period" if p["in_grace"] else p["basis"]])
        for o in p["offers"]:
            result["offers"].append([o["partner_id"], pid, p["item"], o["cases"], o["handoff"],
                                     str(o["distribution"]["date"]), " · ".join(w["text"] for w in o["why"])])
    for r in plan["requests"]:
        result["requests"].append([r["order_no"], r["partner_id"], r["comment"],
                                   ", ".join(f"{pid} · {rack}" for pid, _, _, rack in r["pallets"])])
    return result


def markets(app):
    today = app.world["today"]
    end = today + timedelta(days=app.state["settings"]["look_ahead"])
    return sorted([dict(partner=pid, day=str(d["date"]), drop=d["drop"], planned=d["pallets_planned"])
                   for pid, events in app.world["dists"].items()
                   if app.world["partners"].get(pid, {}).get("type") == "Mobile market host"
                   for d in events if not d["cancelled"] and today <= d["date"] <= end],
                  key=lambda row: (row["day"], row["drop"], row["partner"]))


def calendar_review(app):
    today = app.world["today"]
    days = sorted({d["date"] for events in app.world["dists"].values() for d in events
                   if d["date"] >= today and not d["cancelled"]})
    rows = []
    for p in app.world["pallets"]:
        if "dates" in app.comparison:
            if p["id"] not in app.comparison["dates"]:
                continue
            raw, basis = app.comparison["dates"][p["id"]]
            deadline = date.fromisoformat(raw)
        else:
            deadline, basis = reference_date(p, today)
        if deadline is None or not 0 <= (deadline-today).days <= 3 or not p["free"]:
            continue
        active = app.state["dates"].get(p["id"], p["days_left"])
        last = max((day for day in days if day <= deadline), default=None)
        rows.append(dict(id=p["id"], item=p["item"], location=p["location"], cases=p["free"],
                         active=str(today + timedelta(days=active)) if active is not None else "",
                         reference=str(deadline), basis=basis, last=str(last) if last else "",
                         gap=not last or last < deadline, rule=rule_details(p)))
    return sorted(rows, key=lambda r: (r["last"], r["reference"], r["id"]))


def _display(day, today):
    return engine.nice_date(day, today) if day else "No eligible distribution recorded"


def rule_details(pallet):
    """Review-only context. This cannot change ClaimFresh allocation or cutoff."""
    rule = RULES.get(pallet.get("item_code", ""))
    if rule is None:
        return {"source": SOURCE, "matched": False, "confidence": "unmapped",
                "summary": "No product mapping. ClaimFresh keeps its current cutoff.",
                "freeze_option": False, "mixed_pallet": False, "split_confirmed": False}
    flags = rule["flags"]
    current = "Houston Food Bank guideline" if pallet.get("hfb_cutoff") else "ClaimFresh planning estimate"
    text = [x for x in (rule["label_guide"], rule["pickup_guide"]) if x]
    if not text:
        text = ["Date on each box decides" if "mixed" in flags else "No single product-date rule"]
    if "needs-label" in flags and not pallet.get("label_date"):
        text.append("Missing frozen label stays on hold")
    confidence = ("proposed mapping" if "proposed" in flags else
                  "staff-confirmed split rule" if "split-confirmed" in flags else
                  "label required" if "needs-label" in flags else "mapped for review")
    return {"source": SOURCE, "matched": True, "confidence": confidence,
            "primary": current, "label_guide": rule["label_guide"],
            "pickup_guide": rule["pickup_guide"], "pickup_window_days": rule["pickup_window_days"],
            "summary": "; ".join(text) + ". ClaimFresh uses " + current.lower() + " as its active cutoff.",
            "freeze_option": "freeze" in flags, "mixed_pallet": "mixed" in flags,
            "split_confirmed": "split-confirmed" in flags, "whole_pallet": "whole" in flags,
            "needs_label": "needs-label" in flags}


def _backups(pallet, plan, today, settings, blocked, asked):
    assigned = {offer["partner_id"] for offer in plan["offers"]
                if any(line["pallet_id"] == pallet["id"] for line in offer["lines"])}
    rows = []
    for pid, partner in plan["view"].items():
        if pid in assigned or pid in asked or (pallet["id"], pid) in blocked:
            continue
        points, dist, trip = engine.fit(pallet, partner, today, settings)
        if points is None:
            continue
        rows.append((points, dist["date"], pid, {
            "partner_id": pid, "label": partner["label"], "town": partner["town"],
            "distribution": engine.nice_date(dist["date"], today) + " at " + engine.clock(dist["start"]),
            "trip": trip["text"], "trip_kind": trip["kind"],
            "reason": "Timing and storage fit. Confirm spare capacity before a separate offer.",
        }))
    return [r[-1] for r in sorted(rows, key=lambda r: (-r[0], r[1], r[2]))[:5]]


def enrich(app, plan, pallets):
    """Mutate pallet JSON with review fields and return a compact summary.

    The caller should invoke this after app.pallet_json has produced each
    coordinator-facing object. No planner data is changed.
    """
    sources = {p["id"]: p for p in [*plan["move"], *plan["past"], *app.state["incoming"]]}
    today, settings = app.world["today"], app.state["settings"]
    _, blocked, asked = app.held_and_blocked()
    flagged, last_days = 0, []
    for item in pallets:
        pallet = sources.get(item["id"])
        if pallet is None:
            continue
        details = rule_details(pallet)
        item["rule_details"] = details
        eligible = []
        for partner in plan["view"].values():
            score, dist, _trip = engine.fit(pallet, partner, today, settings)
            if score is not None:
                eligible.append(dist["date"])
        last = max(eligible) if eligible else None
        item["last_distribution"] = _display(last, today)
        item["last_distribution_date"] = last.isoformat() if last else ""
        item["backups"] = _backups(pallet, plan, today, settings, blocked, asked) if item.get("unplaced") else []
        if details["confidence"] in ("unmapped", "proposed mapping", "label required"):
            flagged += 1
        if last:
            last_days.append(last)
    return {"source": SOURCE,
            "mapped_pallets": sum(bool(p.get("rule_details", {}).get("matched")) for p in pallets),
            "review_needed": flagged,
            "latest_eligible_distribution": _display(max(last_days) if last_days else None, today)}
