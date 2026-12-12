"""Check two staff claims against the sample exports (standard library only).

1. Partners have combined capacity, but it rarely fills up.
2. Retail rescue is the bigger unknown.

Run from the project root:  python3 scripts/check_capacity_vs_retail.py
"""
import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def rows(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def describe(vals):
    vals = sorted(vals)
    q = st.quantiles(vals, n=4) if len(vals) > 1 else [vals[0]] * 3
    return f"n={len(vals)} median={q[1]:.2f} p25={q[0]:.2f} p75={q[2]:.2f} max={vals[-1]:.2f}"


partners = {p["partner_id"]: p for p in rows("shared_partners.csv")}

# ---------------------------------------------------------------- 1. Partner fill
print("=" * 70)
print("1. PARTNER FILL: pallets delivered per stop vs. partner storage")
print("=" * 70)
sheets = rows("p3_delivery_sheets.csv")
dates = sorted({s["date"] for s in sheets})
print(f"Delivery sheets: {len(sheets)} stops, {dates[0]} to {dates[-1]}")

cold_ratio, dry_ratio = [], []
cold_full = dry_full = cold_n = dry_n = cold_nocap = 0
for s in sheets:
    p = partners.get(s["who"])
    if not p:
        continue  # donor pickups etc.
    cold = num(s["pallets_refrigerated"]) + num(s["pallets_frozen"])
    dry = num(s["pallets_dry"])
    ccap, dcap = num(p["cold_storage_pallets"]), num(p["dry_storage_pallets"])
    if cold:
        if ccap:
            cold_n += 1
            r = cold / ccap
            cold_ratio.append(r)
            cold_full += r >= 1
        else:
            cold_nocap += 1
    if dry and dcap:
        dry_n += 1
        r = dry / dcap
        dry_ratio.append(r)
        dry_full += r >= 1

print(f"Cold (refrig+frozen) delivered / cold capacity: {describe(cold_ratio)}")
print(f"  stops at or over cold capacity: {cold_full}/{cold_n} ({pct(cold_full, cold_n)})")
print(f"  stops given cold pallets but listed with 0 cold capacity: {cold_nocap}")
print(f"Dry delivered / dry capacity:                   {describe(dry_ratio)}")
print(f"  stops at or over dry capacity: {dry_full}/{dry_n} ({pct(dry_full, dry_n)})")

# Per-partner weekly fill from orders (cases) is not convertible to pallets
# without a cases-per-pallet assumption, so we use delivery sheets only.

# ------------------------------------------- 1b. System-level headroom, next 2 days
print()
print("1b. SYSTEM HEADROOM: near-date cold food vs. cold space of partners")
print("    distributing Fri Dec 11 - Sat Dec 12 (not cancelled)")
inv = rows("p1_inventory_on_hand.csv")
near_cold_pallets = 0.0
for r in inv:
    if r["storage"] in ("Refrigerated", "Frozen") and num(r["est_days_left"]) <= 3:
        on_hand = num(r["cases_on_hand"])
        free = max(on_hand - num(r["cases_on_open_orders"]), 0)
        near_cold_pallets += free / on_hand if on_hand else 0
cal = rows("shared_distribution_calendar.csv")
window = {"2026-12-11", "2026-12-12"}
dist_ids = {c["partner_id"] for c in cal if c["date"] in window and c["cancelled"] != "yes"}
cold_space = sum(num(partners[i]["cold_storage_pallets"]) for i in dist_ids if i in partners)
cold_ids = [i for i in dist_ids if num(partners.get(i, {}).get("cold_storage_pallets")) > 0]
print(f"  Uncommitted cold food with <=3 est. days left: {near_cold_pallets:.1f} pallet-equivalents")
print(f"  Partners distributing in window: {len(dist_ids)} ({len(cold_ids)} with cold storage)")
print(f"  Their combined cold storage: {cold_space:.0f} pallets")
print(f"  Near-date cold food would use {pct(near_cold_pallets, cold_space)} of that space")

# ------------------------------------------------------------- 2. Retail variability
print()
print("=" * 70)
print("2. RETAIL: how predictable are store pickups?")
print("=" * 70)
pk = rows("p1_store_pickups_week.csv")
store_day = defaultdict(float)
by_store = defaultdict(list)
for r in pk:
    store_day[(r["store_id"], r["pickup_date"])] += num(r["pounds"])
for (store, _), lbs in store_day.items():
    by_store[store].append(lbs)

daily = defaultdict(float)
for (_, d), lbs in store_day.items():
    daily[d] += lbs
dvals = [daily[d] for d in sorted(daily)]
print("Total pounds by day: " + ", ".join(f"{d[5:]}={daily[d]:,.0f}" for d in sorted(daily)))
print(f"  day-to-day CV: {st.pstdev(dvals) / st.mean(dvals):.2f}")

skipped = sum(1 for v in store_day.values() if v == 0)
print(f"Store-days skipped (0 lbs): {skipped}/{len(store_day)} ({pct(skipped, len(store_day))})")

cvs = [st.pstdev(v) / st.mean(v) for v in by_store.values() if len(v) > 1 and st.mean(v) > 0]
print(f"Per-store CV of pounds across visits: {describe(cvs)}")

late = [num(r["days_late"]) for r in pk]
partner_rows = [r for r in pk if "partner" in r["collected_by"].lower()]
plate = [num(r["days_late"]) for r in partner_rows]
print(f"Pickup rows collected by partners: {len(partner_rows)}/{len(pk)} ({pct(len(partner_rows), len(pk))})")
if plate:
    print(f"  partner-collected days late: {describe(plate)}")
print(f"  all rows days late: {describe(late)}")
notin = sum(1 for r in pk if r["in_meal_connect"].lower() != "yes")
print(f"Rows not yet in Meal Connect: {notin}/{len(pk)} ({pct(notin, len(pk))})")

unk = sum(1 for p in partners.values() if not p["can_take_same_day_offer"].strip())
print()
print(f"(Context) partners with unknown same-day availability: {unk}/{len(partners)}")
