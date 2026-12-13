"""Distribution timing and backup partners for the active ClaimFresh plan."""
from collections import Counter
from datetime import timedelta

import engine


def markets(app):
    today = app.world["today"]
    end = today + timedelta(days=app.state["settings"]["look_ahead"])
    return sorted([dict(partner=pid, day=str(d["date"]), drop=d["drop"], planned=d["pallets_planned"])
                   for pid, events in app.world["dists"].items()
                   if app.world["partners"].get(pid, {}).get("type") == "Mobile market host"
                   for d in events if not d["cancelled"] and today <= d["date"] <= end],
                  key=lambda row: (row["day"], row["drop"], row["partner"]))


def calendar_review(app, pallets):
    held = Counter()
    for line in app.held_and_blocked()[0]:
        held[line["pallet_id"]] += line["cases"]
    rows = []
    for p in pallets:
        remaining = p["free"] - held[p["id"]]
        if remaining <= 0 or p["days_left"] is None:
            continue
        deadline = (app.world["today"] + timedelta(days=p["days_left"])).isoformat()
        last = p["last_distribution_date"]
        rows.append(dict(id=p["id"], item=p["item"], location=p["location"], cases=remaining,
                         active=deadline, last=last, gap=not last or last < deadline))
    return sorted(rows, key=lambda r: (r["last"], r["active"], r["id"]))


def _display(day, today):
    return engine.nice_date(day, today) if day else "No eligible distribution recorded"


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
    """Annotate live pallets without changing the allocation."""
    sources = {p["id"]: p for p in plan["move"]}
    today, settings = app.world["today"], app.state["settings"]
    _, blocked, asked = app.held_and_blocked()
    for item in pallets:
        pallet = sources.get(item["id"])
        if pallet is None:
            continue
        last = None
        for pid, partner in plan["view"].items():
            if pid in asked or (pallet["id"], pid) in blocked:
                continue
            # The highest-scoring trip may be earlier than the last workable one.
            for event in partner["upcoming"]:
                if last and event["date"] <= last:
                    continue
                score, dist, _trip = engine.fit(pallet, dict(partner, upcoming=[event]), today, settings)
                if score is not None:
                    last = dist["date"]
        item["last_distribution"] = _display(last, today)
        item["last_distribution_date"] = last.isoformat() if last else ""
        item["backups"] = _backups(pallet, plan, today, settings, blocked, asked) if item.get("unplaced") else []
