"""Summarize the organizers' synthetic exports for problems 1 and 3."""

import csv
from collections import Counter
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "data"


def read_rows(filename):
    with (DATA / filename).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def summarize_pallets():
    pallets = read_rows("p1_inventory_on_hand.csv")
    partners = read_rows("shared_partners.csv")
    calendar = read_rows("shared_distribution_calendar.csv")
    date_sources = Counter()
    available_cases = 0
    for pallet in pallets:
        days = pallet["est_days_left"]
        cases = int(pallet["cases_on_hand"]) - int(pallet["cases_on_open_orders"])
        if days and 0 <= int(days) <= 2 and cases > 0:
            date_sources[pallet["est_basis"]] += 1
            available_cases += cases

    print("1. Near-date food | December 11 synthetic inventory")
    print(f"  {len(pallets)} pallets, {len(partners)} partners, {len(calendar)} calendar entries")
    print(
        f"  {sum(date_sources.values())} pallets with 0–2 estimated days left "
        f"and {available_cases} uncommitted cases in total"
    )
    for basis, count in sorted(date_sources.items()):
        print(f"  {count} pallets with date basis {basis!r}")


def summarize_orders():
    orders = read_rows("p3_orders.csv")
    lines = read_rows("p3_order_lines.csv")
    processed_statuses = {"Released", "Picked", "Confirmed"}
    availability_changes = {"reduced", "removed", "short at pick"}
    processed = {
        order["order_no"] for order in orders if order["status"] in processed_statuses
    }
    changed = {
        line["order_no"]
        for line in lines
        if line["order_no"] in processed and line["line_result"] in availability_changes
    }

    print("3. Partner ordering | December 11 synthetic order export")
    print(f"  {len(orders)} orders, {len(lines)} lines, {len(processed)} orders processed")
    print(f"  {len(changed)} processed orders have a reduction, removal or pick shortage")


def summarize_transport():
    stops = read_rows("p3_delivery_sheets.csv")
    pickups = read_rows("p1_store_pickups_week.csv")
    deliveries = [s for s in stops if s["stop_type"] == "Delivery"]
    collections = [s for s in stops if s["stop_type"] == "Store pickup"]
    delivery_shifts = {(s["date"], s["driver"]) for s in deliveries if s["driver"]}
    pickup_shifts = {(s["date"], s["driver"]) for s in collections if s["driver"]}
    logged_pickups = {(p["pickup_date"], p["store_id"]) for p in pickups}
    scheduled_pickups = {(s["date"], s["who"]) for s in collections}

    print("Transport | Synthetic delivery sheets and store pickup log")
    print(f"  {len(deliveries)} delivery entries, {len(collections)} store pickup entries")
    print(f"  {len(delivery_shifts & pickup_shifts)} driver/date pairs list both types of stop")
    print(f"  {len(scheduled_pickups & logged_pickups)} store/date pairs appear in both files")


if __name__ == "__main__":
    summarize_pallets()
    print()
    summarize_orders()
    print()
    summarize_transport()
