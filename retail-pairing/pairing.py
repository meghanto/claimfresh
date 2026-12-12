#!/usr/bin/env python3
"""Store-to-partner pairing proposals for the Retail Sourcing Coordinator.

Reads two exports the food bank already has (the store pickup log and the
partner list) and proposes which partner agency could collect from each store
that is still on the food bank's own truck route. Every line is a proposal for
staff to accept, change or skip. Nothing is sent and nothing is written back
to any food bank system.

Run from the project root:

    python3 retail-pairing/pairing.py

Standard library only. See retail-pairing/README.md for what each rule means
and who told us.
"""
import argparse
import csv
import html
import json
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Food that has to stay cold on the drive and at the partner's site.
COLD = {"Dairy", "Meat / protein", "Deli / prepared"}
# Food that cannot wait out the 48-hour ordering window in the warehouse.
PERISHABLE = COLD | {"Produce", "Bakery"}
MEAL_PROGRAM_TYPES = {"Shelter or residential program", "Meal site"}

# Ranking points. Higher is better. Closer, sooner to families, right-sized.
DISTANCE_POINTS = {"same ZIP": 40, "neighboring ZIP": 30, "same town": 25, "different town": 0}
REACH = {"zip": {"same ZIP"}, "town": {"same ZIP", "neighboring ZIP", "same town"},
         "any": set(DISTANCE_POINTS)}
WAIT_POINTS = 30   # full points when food goes out the day it is collected
SIZE_POINTS = 30   # full points at or below the typical current pairing
# Feeding America's rule of thumb: 1.2 lb of food is one meal. Used to size
# shelters and meal sites, which cook for a set number of people.
LB_PER_MEAL = 1.2


# ------------------------------------------------------------------ reading

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def parse_days(text):
    """'Mon-Fri', 'Tue,Thu,Sat', 'Daily (meals in house)', 'Sat lunch' -> day numbers.

    Returns None when the text can't be read, so the caller can list it for
    staff. 'Monthly (see calendar)' is readable and means no weekly days.
    """
    t = (text or "").strip()
    low = t.lower()
    if low.startswith("daily"):
        return set(range(7))
    if low.startswith("monthly"):
        return set()
    out = set()
    for part in t.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (x.strip()[:3].title() for x in part.split("-")[:2])
            if a not in DAYS or b not in DAYS:
                return None
            i, j = DAYS.index(a), DAYS.index(b)
            out.update(range(i, j + 1) if i <= j else list(range(i, 7)) + list(range(0, j + 1)))
        elif part[:3].title() in DAYS:
            out.add(DAYS.index(part[:3].title()))
        else:
            return None
    return out


def fmt_days(days):
    """{0,1,2,3,4} -> 'Mon-Fri'; {0,2,4} -> 'Mon, Wed, Fri'."""
    days = sorted(days)
    if not days:
        return "none"
    runs, start, prev = [], days[0], days[0]
    for d in days[1:] + [None]:
        if d is not None and d == prev + 1:
            prev = d
            continue
        if prev - start >= 2:
            runs.append(f"{DAYS[start]}-{DAYS[prev]}")
        else:
            runs.extend(DAYS[x] for x in range(start, prev + 1))
        if d is not None:
            start = prev = d
    return ", ".join(runs)


def load_partners(path, orders_path=None):
    partners, unreadable = {}, []
    for r in read_csv(path):
        days = parse_days(r.get("distribution_days"))
        if days is None:
            unreadable.append(f"{r['partner_id']}: '{r.get('distribution_days')}'")
            days = set()
        partners[r["partner_id"]] = {
            "id": r["partner_id"], "label": r.get("label") or r["partner_id"],
            "type": r.get("type", ""), "zip": r.get("zip", ""), "town": r.get("town", ""),
            "days": days, "days_text": r.get("distribution_days", ""),
            "families": num(r.get("families_per_week")),
            "cooler": (r.get("has_cooler", "").strip().lower() == "yes"),
            "meal_program": r.get("type", "") in MEAL_PROGRAM_TYPES,
            "order_lbs_week": None, "stores": [], "lbs": 0.0,
        }
    if orders_path and Path(orders_path).exists():
        orders = read_csv(orders_path)
        dates = sorted(date.fromisoformat(o["requested_date"]) for o in orders if o.get("requested_date"))
        if dates:
            weeks = max(1.0, ((dates[-1] - dates[0]).days + 1) / 7)
            totals = defaultdict(float)
            for o in orders:
                totals[o["partner_id"]] += num(o.get("approx_lbs_ordered"))
            for pid, lbs in totals.items():
                if pid in partners and lbs > 0:
                    partners[pid]["order_lbs_week"] = lbs / weeks
    return partners, unreadable


def load_stores(path, towns):
    stores = {}
    for r in read_csv(path):
        s = stores.setdefault(r["store_id"], {
            "id": r["store_id"], "chain": r.get("chain", ""), "type": r.get("store_type", ""),
            "zip": r.get("store_zip", ""), "town": towns.get(r.get("store_zip", ""), ""),
            "by_day": defaultdict(float), "by_cat": defaultdict(float),
            "collectors": set(), "lags": [], "dates": set(),
        })
        day = (r.get("weekday") or "")[:3].title()
        if day in DAYS:
            s["by_day"][DAYS.index(day)] += num(r.get("pounds"))
        s["by_cat"][r.get("category_as_entered", "")] += num(r.get("pounds"))
        s["collectors"].add(r.get("collected_by", ""))
        s["dates"].add(r.get("pickup_date", ""))
        if r.get("collected_by", "").startswith("Partner") and r.get("days_late", "") != "":
            s["lags"].append(num(r["days_late"]))
    for s in stores.values():
        s["days"] = sorted(s["by_day"])
        s["lbs"] = sum(s["by_cat"].values())
        s["perishable"] = sum(v for k, v in s["by_cat"].items() if k in PERISHABLE)
        s["cold"] = sum(v for k, v in s["by_cat"].items() if k in COLD)
        s["partners"] = sorted(c.split()[-1] for c in s["collectors"] if c.startswith("Partner"))
        top = sorted(((v, k) for k, v in s["by_cat"].items() if v > 0), reverse=True)[:3]
        s["top_cats"] = ", ".join(k.lower() for _, k in top)
    return stores


def load_neighbors(path):
    """Optional staff-kept list of ZIP codes that count as next door."""
    pairs = set()
    if path and Path(path).exists():
        for r in read_csv(path):
            a, b = (r.get("zip") or "").strip(), (r.get("neighbor_zip") or "").strip()
            if a and b:
                pairs.update({(a, b), (b, a)})
    return pairs


# ------------------------------------------------------------------ scoring

def distance_tier(store, partner, neighbors):
    if store["zip"] == partner["zip"]:
        return "same ZIP"
    if (store["zip"], partner["zip"]) in neighbors:
        return "neighboring ZIP"
    if store["town"] and store["town"] == partner["town"]:
        return "same town"
    return "different town"


def wait_days(pickup_day, open_days):
    """Days from a morning pickup until the partner next hands food out."""
    return min((d - pickup_day) % 7 for d in open_days)


def evaluate(store, partner, days, load_before, bench, neighbors):
    """Score one partner collecting from one store on the given days."""
    lbs = sum(store["by_day"][d] for d in days)
    waits = [wait_days(d, partner["days"]) for d in days]
    avg_wait = sum(waits) / len(waits)
    off_days = [d for d, w in zip(days, waits) if w > 0]
    tier = distance_tier(store, partner, neighbors)
    per_family = (load_before + lbs) / partner["families"] if partner["families"] else None

    size_pts = SIZE_POINTS / 2  # neutral when there is nothing to compare with
    typical, ceiling = partner.get("typical", 0.0), partner.get("ceiling", 0.0)
    if per_family is not None and ceiling:
        if per_family <= typical:
            size_pts = SIZE_POINTS
        elif ceiling > typical:
            size_pts = SIZE_POINTS * max(0.0, (ceiling - per_family) / (ceiling - typical))
        else:
            size_pts = 0.0
    wait_pts = WAIT_POINTS * max(0.0, 1 - avg_wait / 2)
    return {
        "partner": partner, "days": list(days), "lbs": lbs, "tier": tier,
        "avg_wait": avg_wait, "max_wait": max(waits), "off_days": off_days,
        "per_family": per_family,
        "over_ceiling": bool(ceiling and per_family is not None and per_family > ceiling),
        "order_ratio": (lbs / partner["order_lbs_week"]) if partner["order_lbs_week"] else None,
        "score": DISTANCE_POINTS[tier] + wait_pts + size_pts,
    }


def why(ev, store):
    p = ev["partner"]
    bits = [f"{ev['tier']} ({p['town']} {p['zip']})", f"hands out food {fmt_days(p['days'])}"]
    if ev["avg_wait"] == 0:
        bits.append("food goes out the day it is collected")
    else:
        bits.append(f"food waits {ev['avg_wait']:.1f} days on average before it goes out")
    if store["cold"] > 0 and p["cooler"]:
        bits.append("has a cooler")
    if ev["per_family"] is not None:
        unit = "person" if p["meal_program"] else "family"
        bits.append(f"about {ev['per_family']:.0f} lb per {unit} a week from stores")
    if p["meal_program"]:
        bits.append("meal program: cooks on site")
    return "; ".join(bits)


def checks(ev, store, bench):
    """What a staff member should confirm before agreeing this pairing."""
    p, out = ev["partner"], []
    out.append(f"Can collect 8-10 a.m. on {fmt_days(ev['days'])}")
    if ev["off_days"]:
        out.append(f"Will collect on {fmt_days(ev['off_days'])}, when it does not hand out food "
                   f"(food waits up to {ev['max_wait']} day{'s' if ev['max_wait'] != 1 else ''})")
    if store["cold"] > 0:
        out.append("Has cold transport for dairy, meat and deli")
    if ev["tier"] == "different town":
        out.append("The drive is workable: store and partner are in different towns")
    if p["stores"]:
        out.append(f"Has room for another store: already collects from {', '.join(p['stores'])}")
    if p["meal_program"]:
        out.append(f"Feeds about {p['families']:.0f} people: the partner list says 'families', and we sized it "
                   f"as people at {LB_PER_MEAL} lb a meal (room for about {p['ceiling'] * p['families']:,.0f} lb a week)")
    elif ev["over_ceiling"]:
        out.append("Can use this much: more per family than any current pairing")
    elif ev["per_family"] is not None and p.get("typical") and ev["per_family"] > p["typical"]:
        out.append(f"Can use this much: above the typical current pairing ({p['typical']:.0f} lb per family a week)")
    if ev["order_ratio"] and bench["order_ratio"] and ev["order_ratio"] > bench["order_ratio"]:
        out.append(f"Volume is about {ev['order_ratio']:.1f}x its weekly order from the food bank "
                   f"(current pairings run about {bench['order_ratio']:.1f}x)")
    return out


# ------------------------------------------------------------------ planning

def split_days(store, a, b):
    """Two partners alternate: each day goes to whoever hands food out sooner,
    and ties go to whoever has fewer pounds so far."""
    got = {a["id"]: [], b["id"]: []}
    lbs = {a["id"]: 0.0, b["id"]: 0.0}
    for d in store["days"]:
        wa, wb = wait_days(d, a["days"]), wait_days(d, b["days"])
        pick = a if wa < wb else b if wb < wa else (a if lbs[a["id"]] <= lbs[b["id"]] else b)
        got[pick["id"]].append(d)
        lbs[pick["id"]] += store["by_day"][d]
    return got[a["id"]], got[b["id"]]


def build(stores, partners, bench, neighbors, min_days, max_stores, reach):
    eligible = [p for p in partners.values() if len(p["days"]) >= min_days]
    unpaired = sorted((s for s in stores.values() if not s["partners"]),
                      key=lambda s: (-s["perishable"], s["id"]))
    load = {p["id"]: p["lbs"] for p in eligible}
    given = defaultdict(list)  # stores this plan has already proposed for each partner
    slots = {p["id"]: max_stores - len(p["stores"]) for p in eligible}
    plan, shortlist = [], []

    for s in unpaired:
        can_take = [p for p in eligible if p["cooler"] or s["cold"] == 0]
        # Shortlist: every partner that passes the two hard rules, scored on its
        # own, wherever it is. Staff see the options the plan did not pick.
        alone = sorted((evaluate(s, p, s["days"], p["lbs"], bench, neighbors) for p in can_take),
                       key=lambda e: (-e["score"], e["partner"]["id"]))

        near = [p for p in can_take if distance_tier(s, p, neighbors) in REACH[reach]]
        free = [p for p in near if slots[p["id"]] > 0]
        options = [evaluate(s, p, s["days"], load[p["id"]], bench, neighbors) for p in free]
        fits = sorted((e for e in options if not e["over_ceiling"]),
                      key=lambda e: (-e["score"], e["partner"]["id"]))
        chosen = []
        if fits:
            chosen = [fits[0]]
        else:
            # Too much for any one nearby partner: try two alternating days.
            best = None
            for i, a in enumerate(free):
                for b in free[i + 1:]:
                    da, db = split_days(s, a, b)
                    if not da or not db:
                        continue
                    ea = evaluate(s, a, da, load[a["id"]], bench, neighbors)
                    eb = evaluate(s, b, db, load[b["id"]], bench, neighbors)
                    if ea["over_ceiling"] or eb["over_ceiling"]:
                        continue
                    score = (ea["score"] * ea["lbs"] + eb["score"] * eb["lbs"]) / max(1.0, s["lbs"])
                    key = (-score, a["id"], b["id"])
                    if best is None or key < best[0]:
                        best = (key, [ea, eb])
            if best:
                chosen = best[1]

        if chosen:
            for e in chosen:
                load[e["partner"]["id"]] += e["lbs"]
                slots[e["partner"]["id"]] -= 1
                given[e["partner"]["id"]].append(s["id"])
            reason = ""
        elif not can_take:
            reason = f"No partner that hands out food {min_days}+ days a week has a cooler for this store's cold food"
        elif not near:
            reason = f"No qualifying partner in reach ({reach}): nearest options are in the shortlist file"
        elif not free:
            reason = (f"{len(near)} qualifying partner{'s' if len(near) != 1 else ''} in reach, "
                      f"all already at {max_stores} stores")
        elif len(free) == 1:
            reason = "The one qualifying partner in reach with room for a store can't take this much more"
        else:
            reason = (f"The {len(free)} qualifying partners in reach with room for a store can't take this much "
                      "more, even alternating days")
        plan.append({"store": s, "chosen": chosen, "reason": reason, "qualifying_in_reach": len(near)})
        picked = {e["partner"]["id"] for e in chosen}
        for rank, e in enumerate(alone[:3], 1):
            note = []
            if e["over_ceiling"]:
                note.append("too much for this partner alone")
            others = [x for x in e["partner"]["stores"] + given[e["partner"]["id"]] if x != s["id"]]
            if others and e["partner"]["id"] not in picked:
                note.append("already has " + ", ".join(others))
            shortlist.append({"store": s, "rank": rank, "ev": e,
                              "in_plan": e["partner"]["id"] in picked, "note": "; ".join(note)})
    return plan, shortlist, eligible


def current_pairings(stores, partners, bench, neighbors, min_days):
    out = []
    for s in sorted(stores.values(), key=lambda s: s["id"]):
        for pid in s["partners"]:
            p = partners.get(pid)
            if not p:
                out.append({"store": s, "partner_id": pid, "flags": ["Partner is not in the partner list"]})
                continue
            flags = []
            tier = distance_tier(s, p, neighbors)
            if len(p["days"]) < min_days:
                flags.append(f"Hands out food {len(p['days'])} day{'s' if len(p['days']) != 1 else ''} a week "
                             f"(rule of thumb: {min_days}+)")
            if s["cold"] > 0 and not p["cooler"]:
                flags.append(f"No cooler on record, and the store gives {s['cold']:,.0f} lb of cold food a week")
            if tier == "different town":
                flags.append("Store and partner are in different towns")
            waits = [wait_days(d, p["days"]) for d in s["days"]] if p["days"] else []
            if waits and max(waits) >= 3:
                flags.append(f"Food can wait up to {max(waits)} days before it goes out")
            lag = statistics.median(s["lags"]) if s["lags"] else None
            if lag is not None and lag >= 2:
                flags.append(f"Pounds reach the food bank about {lag:.0f} days after pickup")
            out.append({"store": s, "partner_id": pid, "partner": p, "tier": tier, "lag": lag,
                        "avg_wait": (sum(waits) / len(waits)) if waits else None,
                        "per_family": (p["lbs"] / p["families"]) if p["families"] else None,
                        "flags": flags})
    return out


# ------------------------------------------------------------------ writing

def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def plan_rows(plan, bench):
    rows = []
    for item in plan:
        s, ch = item["store"], item["chosen"]
        status = ("No partner available" if not ch else
                  "Proposed" if len(ch) == 1 else "Proposed: two partners alternate days")
        cells = []
        for i in range(2):
            if i < len(ch):
                e = ch[i]
                cells += [e["partner"]["id"], e["partner"]["type"], fmt_days(e["days"]), round(e["lbs"])]
            else:
                cells += ["", "", "", ""]
        rows.append([
            s["id"], s["chain"], s["type"], s["zip"], s["town"], fmt_days(s["days"]),
            round(s["lbs"]), round(s["perishable"]), status, *cells,
            " | ".join(f"{e['partner']['id']}: {why(e, s)}" for e in ch) or item["reason"],
            " | ".join(f"{e['partner']['id']}: " + "; ".join(checks(e, s, bench)) for e in ch),
            "", "",
        ])
    return rows


PLAN_HEADER = ["store_id", "chain", "store_type", "store_zip", "store_town", "pickup_days",
               "lbs_per_week", "perishable_lbs_per_week", "status",
               "partner_1", "partner_1_type", "partner_1_pickup_days", "partner_1_lbs_per_week",
               "partner_2", "partner_2_type", "partner_2_pickup_days", "partner_2_lbs_per_week",
               "why_or_reason", "confirm_before_agreeing", "staff_decision", "staff_notes"]


def message(e, s, chosen, week):
    """The draft a staff member edits and sends. Returns (subject, body)."""
    p = e["partner"]
    other = [x for x in chosen if x is not e]
    subject = f"A regular morning pickup at store {s['id']}: would it work for you?"
    lines = [
        "Hello,", "",
        f"We are looking for a partner to collect donated food straight from a grocery store "
        f"near you, and {p['label']} looks like a good fit.", "",
        f"- Store: {s['id']} ({s['type'].lower()}, {s['chain']}, {s['town']} {s['zip']})",
        f"- Pickup: between 8 and 10 a.m. on {fmt_days(e['days'])}",
        f"- A typical week: about {round(e['lbs'], -1):,.0f} lb on those days, mostly {s['top_cats']} "
        f"(from pickups {week})",
        "- How it works: you collect everything the store sets out on your mornings and hand "
        "it out at your own distributions. It does not come through our warehouse.",
    ]
    if other:
        lines.append(f"- Shared store: another partner would collect on {fmt_days(other[0]['days'])}.")
    lines += ["", "Before we set this up, could you tell us:", ""]
    asks = [f"Can you collect between 8 and 10 a.m. on {fmt_days(e['days'])}"
            + (f", including {fmt_days(e['off_days'])}, when you don't hand out food?" if e["off_days"] else "?")]
    if s["cold"] > 0:
        asks.append("Can you keep dairy, meat and deli items cold on the drive back?")
    asks.append("Is that amount of food about right for the people you serve?")
    asks.append("Can you send us the pounds you collect the same day? A text or email is fine.")
    lines += [f"{n}. {q}" for n, q in enumerate(asks, 1)]
    lines += ["", "Thank you,", "[Your name], Retail Sourcing Coordinator, Montgomery County Food Bank"]
    return subject, "\n".join(lines)


def draft(item, bench, week):
    s, ch = item["store"], item["chosen"]
    out = []
    for e in ch:
        p = e["partner"]
        subject, body = message(e, s, ch, week)
        out.append("\n".join([
            f"### {p['id']} and store {s['id']}", "",
            f"**To:** {p['label']} ({p['id']}), {p['type'].lower()}, {p['town']}  ",
            f"**Subject:** {subject}", "", body, "",
            "_Staff notes, not part of the message:_ " + "; ".join(checks(e, s, bench)) + ".", "", "---", ""]))
    return "\n".join(out)


def as_json(plan, shortlist, current, bench, numbers, settings, needs, week, unreadable, args):
    """Everything the web page shows, in one file."""
    options = defaultdict(list)
    for r in shortlist:
        e, p = r["ev"], r["ev"]["partner"]
        options[r["store"]["id"]].append({
            "rank": r["rank"], "id": p["id"], "type": p["type"], "town": p["town"], "zip": p["zip"],
            "distance": e["tier"], "hands_out": fmt_days(p["days"]), "cooler": p["cooler"],
            "families": round(p["families"]), "meal_program": p["meal_program"],
            "per_family": None if e["per_family"] is None else round(e["per_family"]),
            "wait": round(e["avg_wait"], 1), "score": round(e["score"]),
            "in_plan": r["in_plan"], "note": r["note"]})
    items = []
    for i in plan:
        s = i["store"]
        chosen = []
        for e in i["chosen"]:
            p = e["partner"]
            subject, body = message(e, s, i["chosen"], week)
            chosen.append({
                "id": p["id"], "label": p["label"], "type": p["type"], "town": p["town"], "zip": p["zip"],
                "hands_out": fmt_days(p["days"]), "days": fmt_days(e["days"]), "lbs": round(e["lbs"]),
                "distance": e["tier"], "meal_program": p["meal_program"],
                "why": why(e, s).split("; "), "checks": checks(e, s, bench),
                "subject": subject, "body": body})
        items.append({
            "store": {"id": s["id"], "chain": s["chain"], "type": s["type"], "zip": s["zip"], "town": s["town"],
                      "days": fmt_days(s["days"]), "lbs": round(s["lbs"]), "perishable": round(s["perishable"]),
                      "cold": round(s["cold"]), "top_cats": s["top_cats"]},
            "partners": chosen, "reason": i["reason"], "options": options[s["id"]]})
    return {
        "numbers": numbers, "week": week, "rules": settings, "plan": items,
        "needs": [dict(zip(NEEDS_HEADER, r)) for r in needs],
        "current": [{
            "store_id": c["store"]["id"], "store_town": c["store"]["town"], "store_zip": c["store"]["zip"],
            "partner_id": c["partner_id"],
            "partner_town": c["partner"]["town"] if c.get("partner") else "",
            "partner_zip": c["partner"]["zip"] if c.get("partner") else "",
            "hands_out": fmt_days(c["partner"]["days"]) if c.get("partner") else "",
            "lbs": round(c["store"]["lbs"]), "flags": c["flags"]} for c in current],
        "unreadable": unreadable,
        "settings": {"min_days": args.min_days, "reach": args.reach, "max_stores": args.max_stores,
                     "ceiling": round(bench["ceiling"]), "typical": round(bench["typical"]),
                     "lb_per_meal": args.lb_per_meal},
    }


def esc(x):
    return html.escape(str(x))


def needs_by_town(plan, partners, eligible, min_days):
    """Where the plan ran out of partners, and who in town is one day short."""
    towns = {}
    for i in plan:
        if i["chosen"]:
            continue
        t = towns.setdefault(i["store"]["town"] or "(town not on file)", {"stores": [], "lbs": 0.0})
        t["stores"].append(i["store"]["id"])
        t["lbs"] += i["store"]["perishable"]
    rows = []
    for town, t in sorted(towns.items(), key=lambda kv: -kv[1]["lbs"]):
        qualifying = sorted(p["id"] for p in eligible if p["town"] == town)
        short = sorted(p["id"] for p in partners.values()
                       if p["town"] == town and len(p["days"]) == min_days - 1)
        rows.append([town, len(t["stores"]), round(t["lbs"]), len(qualifying),
                     ", ".join(short), ", ".join(sorted(t["stores"]))])
    return rows


NEEDS_HEADER = ["town", "stores_without_a_partner", "perishable_lbs_per_week", "qualifying_partners_in_town",
                "partners_one_day_a_week_short", "store_ids"]


def write_html(path, plan, current, summary, bench, settings, sources, needs):
    proposed = [i for i in plan if i["chosen"]]
    none = [i for i in plan if not i["chosen"]]

    def partner_cell(e):
        p = e["partner"]
        tag = " <span class='tag'>meal program</span>" if p["meal_program"] else ""
        return (f"<b>{esc(p['id'])}</b>{tag}<br><span class='dim'>{esc(p['type'])}, {esc(p['town'])} {esc(p['zip'])}"
                f"<br>collects {esc(fmt_days(e['days']))} · {e['lbs']:,.0f} lb/wk</span>")

    def check_cell(e, s, label):
        head = f"<b>{esc(e['partner']['id'])}</b>" if label else ""
        return head + "<ul>" + "".join("<li>" + esc(c) + "</li>" for c in checks(e, s, bench)) + "</ul>"

    rows = []
    for i in proposed:
        s = i["store"]
        rows.append(
            f"<tr><td><b>{esc(s['id'])}</b><br><span class='dim'>{esc(s['type'])}, {esc(s['chain'])}<br>"
            f"{esc(s['town'])} {esc(s['zip'])}<br>pickups {esc(fmt_days(s['days']))}</span></td>"
            f"<td class='n'>{s['perishable']:,.0f}<br><span class='dim'>of {s['lbs']:,.0f}</span></td>"
            f"<td>{'<hr>'.join(partner_cell(e) for e in i['chosen'])}</td>"
            f"<td>{'<hr>'.join(esc(why(e, s)) for e in i['chosen'])}</td>"
            f"<td>{'<hr>'.join(check_cell(e, s, len(i['chosen']) > 1) for e in i['chosen'])}</td>"
            "<td class='box'>&#9744; Agree<br>&#9744; Change<br>&#9744; Skip</td></tr>")
    none_rows = "".join(
        f"<tr><td><b>{esc(i['store']['id'])}</b> <span class='dim'>{esc(i['store']['type'])}, "
        f"{esc(i['store']['town'])} {esc(i['store']['zip'])}</span></td>"
        f"<td class='n'>{i['store']['perishable']:,.0f}</td><td>{esc(i['reason'])}</td></tr>" for i in none)
    cur_rows = "".join(
        f"<tr><td><b>{esc(c['store']['id'])}</b> <span class='dim'>{esc(c['store']['town'])} {esc(c['store']['zip'])}</span></td>"
        f"<td><b>{esc(c['partner_id'])}</b> <span class='dim'>"
        f"{esc(c['partner']['town'] + ' ' + c['partner']['zip']) if c.get('partner') else ''}</span></td>"
        f"<td class='n'>{c['store']['lbs']:,.0f}</td>"
        f"<td>{'<br>'.join(esc(f) for f in c['flags']) or 'Nothing to check'}</td></tr>" for c in current)
    need_rows = "".join(
        f"<tr><td><b>{esc(r[0])}</b></td><td class='n'>{r[1]}</td><td class='n'>{r[2]:,}</td>"
        f"<td class='n'>{r[3]}</td><td>{esc(r[4]) or 'none'}</td></tr>" for r in needs)
    tiles = "".join(f"<div class='tile'><div class='big'>{esc(v)}</div><div>{esc(k)}</div></div>"
                    for k, v in summary)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Store and partner pairing review</title>
<style>
body{{font:14px/1.4 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1a1a1a;margin:24px;max-width:1200px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:17px;margin:28px 0 8px}}
.dim{{color:#555;font-size:12.5px}} .note{{background:#f4f1e8;border-left:4px solid #b58900;padding:8px 12px;margin:12px 0}}
.tiles{{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}} .tile{{border:1px solid #ccc;border-radius:6px;padding:10px 14px;min-width:150px}}
.big{{font-size:24px;font-weight:700}}
table{{border-collapse:collapse;width:100%}} th,td{{border:1px solid #bbb;padding:6px 8px;vertical-align:top;text-align:left}}
th{{background:#eee;font-size:12.5px}} td.n{{text-align:right;white-space:nowrap}} td.box{{white-space:nowrap}}
ul{{margin:0;padding-left:16px}} hr{{border:0;border-top:1px dashed #999;margin:6px 0}}
.tag{{background:#dde8f5;border-radius:3px;padding:0 4px;font-size:11.5px}}
@media print{{body{{margin:8mm;font-size:11px}} tr{{page-break-inside:avoid}} h2{{page-break-after:avoid}}}}
</style></head><body>
<h1>Store and partner pairing review</h1>
<div class="dim">For the Retail Sourcing Coordinator · built from {esc(sources)}</div>
<div class="note"><b>These are proposals.</b> Nothing has been sent to any partner or store, and nothing was written
to Primarius. Staff decide each pairing, make the food safety call, and send any message themselves.</div>
<div class="tiles">{tiles}</div>

<h2>1. Proposed pairings ({len(proposed)} stores), largest perishable volume first</h2>
<table><tr><th>Store</th><th>Perishable lb/wk</th><th>Proposed partner</th><th>Why this partner</th>
<th>Confirm before agreeing</th><th>Staff decision</th></tr>{''.join(rows)}</table>

<h2>2. Stores with no partner available ({len(none)}): where a new partner is needed</h2>
<table><tr><th>Town</th><th>Stores without a partner</th><th>Perishable lb/wk</th>
<th>Qualifying partners in town today</th><th>Partners one day a week short of qualifying</th></tr>{need_rows}</table>
<p class="dim">Store by store:</p>
<table><tr><th>Store</th><th>Perishable lb/wk</th><th>Why not</th></tr>{none_rows}</table>

<h2>3. Current pairings worth a check ({len(current)})</h2>
<div class="dim">Read from who collected each store's pickups. The same rules, applied to pairings that already exist.</div>
<table><tr><th>Store</th><th>Partner</th><th>Lb/wk</th><th>Worth a check</th></tr>{cur_rows}</table>

<h2>Rules used</h2>
<ul>{''.join('<li>' + esc(x) + '</li>' for x in settings)}</ul>
</body></html>"""
    Path(path).write_text(page, encoding="utf-8")


# ------------------------------------------------------------------ main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pickups", default=ROOT / "data/p1_store_pickups_week.csv")
    ap.add_argument("--partners", default=ROOT / "data/shared_partners.csv")
    ap.add_argument("--zips", default=ROOT / "data/shared_zip_codes.csv")
    ap.add_argument("--orders", default=ROOT / "data/p3_orders.csv",
                    help="optional: portal orders, used only to compare volume with order size")
    ap.add_argument("--neighbors", default=HERE / "zip_neighbors.csv",
                    help="optional: staff-kept list of ZIP codes that count as next door")
    ap.add_argument("--out", default=HERE / "output")
    ap.add_argument("--min-days", type=int, default=3,
                    help="a retail partner hands out food at least this many days a week (staff rule)")
    ap.add_argument("--max-stores", type=int, default=2,
                    help="most stores one partner collects from (2 is the most in the sample)")
    ap.add_argument("--reach", choices=sorted(REACH), default="town",
                    help="how far the plan looks: same ZIP, same town, or anywhere")
    ap.add_argument("--max-lb-per-family", type=float, default=None,
                    help="most retail pounds per family a week; default is the largest current pairing")
    ap.add_argument("--lb-per-meal", type=float, default=LB_PER_MEAL,
                    help="pounds of food in one meal, for sizing shelters and meal sites")
    a = ap.parse_args(argv)

    towns = {r["zip"]: r.get("town", "") for r in read_csv(a.zips)} if Path(a.zips).exists() else {}
    partners, unreadable = load_partners(a.partners, a.orders)
    stores = load_stores(a.pickups, towns)
    neighbors = load_neighbors(a.neighbors)

    # What partners already collect, read from the pickup log.
    for s in stores.values():
        for pid in s["partners"]:
            if pid in partners:
                partners[pid]["stores"].append(s["id"])
                partners[pid]["lbs"] += s["lbs"] / len(s["partners"])
    paired = [p for p in partners.values() if p["stores"]]
    per_family = sorted(p["lbs"] / p["families"] for p in paired if p["families"])
    ratios = sorted(p["lbs"] / p["order_lbs_week"] for p in paired if p["order_lbs_week"])
    bench = {
        "typical": statistics.median(per_family) if per_family else 0.0,
        "ceiling": a.max_lb_per_family or (per_family[-1] if per_family else 0.0),
        "order_ratio": statistics.median(ratios) if ratios else 0.0,
    }

    for p in partners.values():
        if p["meal_program"]:
            meals = 21 if p["days_text"].lower().startswith("daily") else len(p["days"])
            p["ceiling"] = meals * a.lb_per_meal
            p["typical"] = p["ceiling"] / 2
        else:
            p["ceiling"], p["typical"] = bench["ceiling"], bench["typical"]

    plan, shortlist, eligible = build(stores, partners, bench, neighbors, a.min_days, a.max_stores, a.reach)
    current = current_pairings(stores, partners, bench, neighbors, a.min_days)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "proposed_pairings.csv", PLAN_HEADER, plan_rows(plan, bench))
    write_csv(out / "candidate_shortlist.csv",
              ["store_id", "rank", "partner_id", "partner_type", "partner_town", "partner_zip", "distance",
               "hands_out_food", "has_cooler", "families_per_week", "lb_per_family_per_week_if_paired",
               "avg_days_before_food_goes_out", "x_weekly_order", "score", "in_plan", "note"],
              [[r["store"]["id"], r["rank"], r["ev"]["partner"]["id"], r["ev"]["partner"]["type"],
                r["ev"]["partner"]["town"], r["ev"]["partner"]["zip"], r["ev"]["tier"],
                fmt_days(r["ev"]["partner"]["days"]), "yes" if r["ev"]["partner"]["cooler"] else "no",
                round(r["ev"]["partner"]["families"]),
                "" if r["ev"]["per_family"] is None else round(r["ev"]["per_family"]),
                round(r["ev"]["avg_wait"], 1),
                "" if r["ev"]["order_ratio"] is None else round(r["ev"]["order_ratio"], 1),
                round(r["ev"]["score"]), "yes" if r["in_plan"] else "no", r["note"]] for r in shortlist])
    write_csv(out / "current_pairings_check.csv",
              ["store_id", "store_zip", "store_town", "partner_id", "partner_zip", "partner_town", "distance",
               "partner_hands_out_food", "store_lbs_per_week", "partner_lb_per_family_per_week",
               "avg_days_before_food_goes_out", "median_days_until_logged", "worth_a_check"],
              [[c["store"]["id"], c["store"]["zip"], c["store"]["town"], c["partner_id"],
                c["partner"]["zip"] if c.get("partner") else "", c["partner"]["town"] if c.get("partner") else "",
                c.get("tier", ""), fmt_days(c["partner"]["days"]) if c.get("partner") else "",
                round(c["store"]["lbs"]),
                "" if c.get("per_family") is None else round(c["per_family"]),
                "" if c.get("avg_wait") is None else round(c["avg_wait"], 1),
                "" if c.get("lag") is None else round(c["lag"]), "; ".join(c["flags"])] for c in current])

    dates = sorted(d for s in stores.values() for d in s["dates"] if d)
    week = "the export"
    if dates:
        d0, d1 = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
        week = f"{d0:%b} {d0.day} to {d1:%b} {d1.day}, {d1.year}"
    proposed = [i for i in plan if i["chosen"]]
    drafts = [f"# Draft messages to partners: {len(proposed)} proposed pairings", "",
              "Drafts only. Nothing has been sent. Edit, then send from your own email once the pairing "
              "is agreed inside the food bank.", "", "---", ""]
    drafts += [draft(i, bench, week) for i in proposed]
    (out / "outreach_drafts.md").write_text("\n".join(drafts), encoding="utf-8")

    unpaired = [i["store"] for i in plan]
    moved = sum(i["store"]["perishable"] for i in proposed)
    at_stake = sum(s["perishable"] for s in unpaired)
    summary = [
        ("stores in the export", len(stores)),
        ("already paired with a partner", len(stores) - len(unpaired)),
        ("on the food bank's truck route", len(unpaired)),
        ("proposed pairings", len(proposed)),
        ("need a new partner", len(unpaired) - len(proposed)),
        ("perishable lb/wk that would skip the warehouse",
         f"{moved:,.0f} of {at_stake:,.0f}"),
    ]
    settings = [
        f"A retail partner hands out food at least {a.min_days} days a week (staff rule). "
        f"{len(eligible)} of {len(partners)} partners qualify.",
        "A store that gives dairy, meat or deli needs a partner with a cooler.",
        f"The plan looks within reach = {a.reach} (same ZIP first, then the same town). "
        "Partners farther away appear only in the shortlist file.",
        f"One partner collects from at most {a.max_stores} stores (the most in this export).",
        f"A pantry takes at most {bench['ceiling']:.0f} lb per family a week from stores, the largest current "
        f"pairing; {bench['typical']:.0f} is typical. Above that, two partners alternate days.",
        f"A shelter or meal site takes at most the food it can serve: {a.lb_per_meal} lb a meal, three meals a day "
        "for shelters and one for lunch sites, counting its 'families' figure as people (our assumption).",
        "Stores with the most perishable pounds are placed first. Each takes the best-scoring partner still free: "
        "up to 40 points for distance, 30 for how soon food goes out, 30 for size.",
        "A paired store gives everything to its partner, one partner per morning, between 8 and 10 a.m. (staff).",
    ]
    needs = needs_by_town(plan, partners, eligible, a.min_days)
    write_csv(out / "where_partners_are_needed.csv", NEEDS_HEADER, needs)
    write_html(out / "pairing_review.html", plan, current, summary, bench, settings,
               f"{Path(a.pickups).name} ({week}) and {Path(a.partners).name}", needs)

    two = sum(1 for i in proposed if len(i["chosen"]) == 2)
    numbers = {"stores": len(stores), "paired": len(stores) - len(unpaired), "truck": len(unpaired),
               "proposed": len(proposed), "need": len(unpaired) - len(proposed), "two": two,
               "moved": round(moved), "at_stake": round(at_stake), "qualifying": len(eligible),
               "partners": len(partners), "current_flagged": sum(1 for c in current if c["flags"])}
    (out / "result.json").write_text(json.dumps(
        as_json(plan, shortlist, current, bench, numbers, settings, needs, week, unreadable, a)), encoding="utf-8")

    print("Store and partner pairing proposals")
    for k, v in summary:
        print(f"  {k:<48} {v}")
    print(f"  {'of which two partners alternate days':<48} {two}")
    print(f"  {'current pairings with something to check':<48} {sum(1 for c in current if c['flags'])} of {len(current)}")
    if unreadable:
        print("  Could not read distribution days for: " + "; ".join(unreadable))
    print(f"Wrote 7 files to {out}")
    return plan, shortlist, current, bench


if __name__ == "__main__":
    main()
