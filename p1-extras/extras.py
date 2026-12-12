"""Problem 1 extras, built beside rescue/ (which does the matching).

Reads the Dec 11 exports and writes, into p1-extras/output/:
  date_flags.csv        pallets whose dates mislead "oldest first", plus dock / unposted / past-date flags
  addon_orders.csv      portal orders not yet released, that near-date food could ride on
  score.md, score.csv   pounds placed before their date: rescue/ plan vs "post to portal and wait"
  pick_sheet.html/.csv  one printable page for the warehouse lead, sorted by rack location

Standard library only. Reads rescue/engine.py but never changes it.
Nothing here writes to Primarius; every list is a proposal staff approve.

Run from the project root:  python3 p1-extras/extras.py
"""
import csv
import html
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = Path(__file__).resolve().parent / "output"

# ---- ASSUMPTIONS (ours, not MCFB rules). Change here; each is printed in score.md.
NEAR_DATE_DAYS = 7          # "near-date" = 0..7 days left by the export's est_days_left
PORTAL_PROCESS_HOURS = 48   # orders are processed 48 h before delivery (from the brief)
DELIVERY_WEEKDAYS = {0, 1, 2, 3, 4}  # delivery sheets in the pack run Mon-Fri only
ADDON_STATUSES = {"Entered", "Reviewed"}  # not yet Released, so a line can still be added (to confirm)
COLD = {"Refrigerated", "Frozen"}


def read(name):
    with open(DATA / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def num(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def write_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_inventory():
    out = []
    for r in read("p1_inventory_on_hand.csv"):
        on_hand, promised = int(num(r["cases_on_hand"])), int(num(r["cases_on_open_orders"]))
        d = r["est_days_left"]
        out.append({**r, "days": int(d) if d not in ("", None) else None,
                    "free": max(0, on_hand - promised),
                    "lb_case": num(r["lbs"]) / on_hand if on_hand else 0.0})
    return out


# ------------------------------------------------------------ 1. the date problem

def date_flags(inv, today):
    """Why each pallet needs a look. The FIFO check is the core of the date problem:
    within one item code, a warehouse picking oldest received_date first ships a
    fresher pallet ahead of one that will go bad sooner."""
    flags = defaultdict(list)
    by_item = defaultdict(list)
    for p in inv:
        if p["days"] is not None:
            by_item[p["item_code"]].append(p)
    fifo_wrong = {}
    for code, ps in by_item.items():
        if len(ps) < 2:
            continue
        fifo = sorted(ps, key=lambda p: (p["received_date"], p["pallet_id"]))
        fresh = sorted(ps, key=lambda p: (p["days"], p["pallet_id"]))
        fifo_pos = {p["pallet_id"]: i + 1 for i, p in enumerate(fifo)}
        fresh_pos = {p["pallet_id"]: i + 1 for i, p in enumerate(fresh)}
        for p in ps:
            if not (0 <= p["days"] <= NEAR_DATE_DAYS) or p["free"] <= 0:
                continue  # long-life, past-date or fully committed pallets: no wrong pick to fix
            # Count only pallets received on an EARLIER day (same-day order is undefined),
            # with cases still free (cases already on orders are spoken for).
            ahead = [q for q in ps if q["received_date"] < p["received_date"]
                     and q["days"] > p["days"] and q["free"] > 0]
            if ahead:
                fifo_wrong[p["pallet_id"]] = (fifo_pos[p["pallet_id"]], fresh_pos[p["pallet_id"]], len(ps), len(ahead))
                flags[p["pallet_id"]].append(
                    f"Oldest-first is wrong: picked {fifo_pos[p['pallet_id']]} of {len(ps)} by received date, "
                    f"but {fresh_pos[p['pallet_id']]} of {len(ps)} by days left; {len(ahead)} fresher pallet(s) received earlier with free cases ship first")
    for p in inv:
        pid = p["pallet_id"]
        if p["sorted_on"] and p["received_date"] != p["donation_date_on_record"]:
            age = (today - date.fromisoformat(p["donation_date_on_record"])).days
            shown = (today - date.fromisoformat(p["received_date"])).days
            flags[pid].append(f"Sorting reset the received date: looks {shown} days old, really {age} days since donation")
        if p["location"] == "DOCK":
            flags[pid].append("Still on the dock, not put away")
        if p["days"] is not None and p["days"] < 0:
            flags[pid].append(f"Past its estimated date by {-p['days']} days: staff food-safety call")
        elif p["days"] is not None and p["days"] <= NEAR_DATE_DAYS and p["posted_to_portal"] != "yes":
            flags[pid].append("Near-date and not posted to the portal: no partner can see it")
        if p["days"] is not None and 0 <= p["days"] <= NEAR_DATE_DAYS and not p["date_on_label"]:
            flags[pid].append("No label date: days left is a category estimate, staff to check")
    rows = []
    for p in inv:
        if flags[p["pallet_id"]]:
            rows.append({
                "pallet_id": p["pallet_id"], "item_code": p["item_code"], "item": p["item_description"],
                "storage": p["storage"], "location": p["location"], "received_date": p["received_date"],
                "donation_date_on_record": p["donation_date_on_record"], "sorted_on": p["sorted_on"],
                "date_on_label": p["date_on_label"], "est_days_left": p["est_days_left"],
                "est_basis": p["est_basis"], "free_cases": p["free"], "free_lbs": round(p["free"] * p["lb_case"]),
                "posted_to_portal": p["posted_to_portal"], "n_flags": len(flags[p["pallet_id"]]),
                "flags": " | ".join(flags[p["pallet_id"]]),
            })
    rows.sort(key=lambda r: (int(r["est_days_left"]) if r["est_days_left"] else 9999, r["pallet_id"]))
    return rows, fifo_wrong


# ------------------------------------------------------------ 2. orders still open to add-ons

def addon_orders(inv, today, partners):
    """Portal orders not yet released, with near-date pallets that would still be
    good on the order's date and that the partner can store."""
    near = [p for p in inv if p["days"] is not None and 0 <= p["days"] <= NEAR_DATE_DAYS and p["free"] > 0]
    rows = []
    for o in read("p3_orders.csv"):
        if o["status"] not in ADDON_STATUSES or o["requested_date"] < today.isoformat():
            continue
        when = date.fromisoformat(o["requested_date"])
        gap = (when - today).days
        pt = partners.get(o["partner_id"], {})
        fits = []
        for p in near:
            if p["days"] < gap:
                continue
            if p["storage"] == "Refrigerated" and pt.get("has_cooler") != "yes":
                continue
            if p["storage"] == "Frozen" and pt.get("has_freezer") != "yes":
                continue
            fits.append(p)
        if not fits:
            continue
        fits.sort(key=lambda p: (p["days"], -p["free"] * p["lb_case"]))
        rows.append({
            "order_no": o["order_no"], "partner_id": o["partner_id"], "requested_date": o["requested_date"],
            "days_from_today": gap, "delivery_or_pickup": o["delivery_or_pickup"], "status": o["status"],
            "cases_already_ordered": o["total_cases_ordered"],
            "same_day_offers": pt.get("can_take_same_day_offer") or "unknown",
            "n_near_date_pallets_that_fit": len(fits),
            "tightest_fits": "; ".join(f"{p['pallet_id']} {p['item_description']} ({p['days']}d, {p['free']} cs free)"
                                      for p in fits[:4]),
        })
    rows.sort(key=lambda r: (r["requested_date"], r["order_no"]))
    return rows


# ------------------------------------------------------------ 3. score

def earliest_portal_delivery(today):
    """Post today, a partner orders today, the order is processed 48 h ahead:
    the first delivery weekday at least PORTAL_PROCESS_HOURS away."""
    d = today + timedelta(hours=PORTAL_PROCESS_HOURS)
    while d.weekday() not in DELIVERY_WEEKDAYS:
        d += timedelta(days=1)
    return d


def score(inv, today, engine):
    """Pounds of near-date free stock placed before its date.

    Baseline, generously: a posted pallet counts as placed in full if it is still
    good on the earliest portal delivery day. Unposted pallets, and anything that
    expires first, are lost. rescue/: the pounds its joint plan offers, run with
    horizon = NEAR_DATE_DAYS so both cover the same pallets."""
    first = earliest_portal_delivery(today)
    lead = (first - today).days
    pool = [p for p in inv if p["days"] is not None and 0 <= p["days"] <= NEAR_DATE_DAYS and p["free"] > 0]
    placed_plan = defaultdict(float)
    plan_info = "rescue/ engine not found"
    if engine is not None:
        world = engine.load(DATA)
        s = dict(engine.DEFAULTS)
        s["horizon"] = NEAR_DATE_DAYS
        plan = engine.plan(world, s)
        for o in plan["offers"]:
            for ln in o["lines"]:
                placed_plan[ln["pallet_id"]] += ln["lbs"]
        plan_info = (f"rescue/engine.py plan(), horizon={NEAR_DATE_DAYS}; its joint plan places "
                     f"{plan['compare']['joint_lbs']:,} lb, one-pallet-at-a-time {plan['compare']['single_lbs']:,} lb")
    bands = [("0-1 days left", 0, 1), ("2-3 days left", 2, 3), (f"4-{NEAR_DATE_DAYS} days left", 4, NEAR_DATE_DAYS)]
    rows = []
    for name, lo, hi in bands + [("All near-date", 0, NEAR_DATE_DAYS)]:
        ps = [p for p in pool if lo <= p["days"] <= hi]
        at_risk = sum(p["free"] * p["lb_case"] for p in ps)
        base = sum(p["free"] * p["lb_case"] for p in ps if p["posted_to_portal"] == "yes" and p["days"] >= lead)
        plan_lb = sum(min(placed_plan[p["pallet_id"]], p["free"] * p["lb_case"]) for p in ps)
        both = sum(min(placed_plan[p["pallet_id"]], p["free"] * p["lb_case"]) for p in ps
                   if not (p["posted_to_portal"] == "yes" and p["days"] >= lead))
        rows.append({"band": name, "pallets": len(ps), "free_lbs_at_risk": round(at_risk),
                     "baseline_portal_lbs": round(base), "rescue_plan_lbs": round(plan_lb),
                     "plan_lbs_baseline_would_lose": round(both)})
    return rows, first, plan_info


# ------------------------------------------------------------ 4. pick sheet

def loc_key(loc):
    return (0, "") if loc == "DOCK" else (1, loc)


def pick_sheet(inv, today, engine):
    """The lines rescue/ proposes with its own default settings (what staff approve
    this morning), one row per pallet and partner, in walking order."""
    if engine is None:
        return []
    world = engine.load(DATA)
    plan = engine.plan(world, dict(engine.DEFAULTS))
    by_id = {p["pallet_id"]: p for p in inv}
    rows = []
    for o in plan["offers"]:
        for ln in o["lines"]:
            p = by_id[ln["pallet_id"]]
            rows.append({"location": p["location"], "pallet_id": p["pallet_id"], "item": p["item_description"],
                         "storage": p["storage"], "days_left": p["est_days_left"], "cases": ln["cases"],
                         "lbs": ln["lbs"], "partner_id": o["partner_id"], "goes": o["trip"]["kind"],
                         "when": o["when"]})
    for p in inv:  # past-date pallets: pull for a staff food-safety look, never shipped by this sheet
        if p["days"] is not None and p["days"] < 0 and p["free"] > 0:
            rows.append({"location": p["location"], "pallet_id": p["pallet_id"], "item": p["item_description"],
                         "storage": p["storage"], "days_left": p["est_days_left"], "cases": p["free"],
                         "lbs": round(p["free"] * p["lb_case"]), "partner_id": "HOLD",
                         "goes": "staff food-safety check", "when": ""})
    rows.sort(key=lambda r: (loc_key(r["location"]), r["pallet_id"], r["partner_id"]))
    return rows


def pick_html(rows, today):
    head = ["Location", "Pallet", "Item", "Storage", "Days left", "Cases", "Lbs", "To partner", "How", "When", "Pulled", "Staff OK"]
    body = []
    for r in rows:
        cls = ' class="hold"' if r["partner_id"] == "HOLD" else ""
        cells = [r["location"], r["pallet_id"], r["item"], r["storage"], r["days_left"], r["cases"], r["lbs"],
                 r["partner_id"], r["goes"], r["when"], "&#9744;", "&#9744;"]
        body.append(f"<tr{cls}>" + "".join(f"<td>{c if str(c).startswith('&#') else html.escape(str(c))}</td>"
                                         for c in cells) + "</tr>")
    total = sum(r["lbs"] for r in rows if r["partner_id"] != "HOLD")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Near-date pick sheet {today}</title>
<style>body{{font:12px/1.35 system-ui,sans-serif;margin:18px}}h1{{font-size:17px;margin:0 0 4px}}
p{{margin:2px 0 10px;color:#444}}table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #999;padding:3px 5px;text-align:left}}th{{background:#eee}}
tr.hold td{{background:#fbecec}}@media print{{body{{margin:6mm}}}}</style></head><body>
<h1>Near-date pick sheet &middot; {today:%a %b %d, %Y}</h1>
<p>Walk order: DOCK first, then rack locations. {len([r for r in rows if r['partner_id']!='HOLD'])} lines, about {total:,} lb.
Pull only lines a staff member has approved. Red rows are past their estimated date: set aside for a staff food-safety call, do not ship.</p>
<table><tr>{''.join(f'<th>{h}</th>' for h in head)}</tr>{''.join(body)}</table>
<p style="margin-top:10px">Proposal from rescue/ + p1-extras/. Nothing was changed in Primarius.</p></body></html>"""


# ------------------------------------------------------------ main

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        sys.path.insert(0, str(ROOT / "rescue"))
        import engine
    except Exception as e:  # rescue/ is built separately; the date flags still run without it
        print(f"rescue/engine.py could not be loaded ({e}); score and pick sheet skipped")
        engine = None
    inv = load_inventory()
    cal_dates = sorted({r["date"] for r in read("shared_distribution_calendar.csv")})
    today = engine.load(DATA)["today"] if engine else date.fromisoformat(cal_dates[0])
    partners = {r["partner_id"]: r for r in read("shared_partners.csv")}

    flags, fifo_wrong = date_flags(inv, today)
    write_csv(OUT / "date_flags.csv", flags, list(flags[0].keys()) if flags else ["pallet_id"])
    addons = addon_orders(inv, today, partners)
    write_csv(OUT / "addon_orders.csv", addons, list(addons[0].keys()) if addons else ["order_no"])
    sc, first, plan_info = score(inv, today, engine)
    write_csv(OUT / "score.csv", sc, list(sc[0].keys()))
    picks = pick_sheet(inv, today, engine)
    if picks:
        write_csv(OUT / "pick_sheet.csv", picks, list(picks[0].keys()))
        (OUT / "pick_sheet.html").write_text(pick_html(picks, today), encoding="utf-8")

    fifo_lbs = sum(p["free"] * p["lb_case"] for p in inv if p["pallet_id"] in fifo_wrong)
    allrow = sc[-1]
    lines = [
        f"# Near-date score, {today:%a %b %d, %Y} snapshot", "",
        "Pounds of near-date food (free cases, not already on an order) placed before their estimated date.", "",
        "| Days left | Pallets | Free lb at risk | Post to portal and wait | rescue/ plan | Plan lb the portal would lose |",
        "|---|---|---|---|---|---|",
    ] + [f"| {r['band']} | {r['pallets']} | {r['free_lbs_at_risk']:,} | {r['baseline_portal_lbs']:,} | "
         f"{r['rescue_plan_lbs']:,} | {r['plan_lbs_baseline_would_lose']:,} |" for r in sc] + [
        "",
        f"- Earliest portal delivery if posted this morning: {first:%a %b %d} ({(first - today).days} days out).",
        f"- {plan_info}.",
        f"- Date problem: {len(fifo_wrong)} pallets ({fifo_lbs:,.0f} free lb) near their date sit behind a fresher pallet of the "
        "same item when picked oldest-received-first. See date_flags.csv.",
        f"- {len(addons)} portal orders are not yet released and could carry near-date food. See addon_orders.csv.",
        "", "## How the baseline is counted (generous to the portal)",
        "- A posted pallet counts as fully placed if it is still good on the earliest portal delivery day, as if someone orders all of it.",
        "- Unposted pallets, and pallets that expire before that day, count as lost.",
        "- The plan side counts only pounds rescue/ actually offers; offers still need a partner's yes, so it is an upper bound too.",
        "", "## Assumptions (ours, not MCFB rules)",
        f"- Near-date means 0 to {NEAR_DATE_DAYS} days left, using the export's est_days_left.",
        f"- Orders are processed {PORTAL_PROCESS_HOURS} h before delivery, and deliveries run Mon-Fri (as in the delivery sheets).",
        f"- Orders with status {', '.join(sorted(ADDON_STATUSES))} can still take an added line.",
    ]
    (OUT / "score.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nWrote {len(flags)} flagged pallets, {len(addons)} add-on orders, {len(picks)} pick lines to {OUT}")


if __name__ == "__main__":
    main()
