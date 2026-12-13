"""Read-only coordinator scenarios for ClaimFresh.

The model-facing layer may choose an action, but this module performs every
calculation locally.  It deliberately never calls App.save(), App.view(), or
any action that changes Primarius-facing state.
"""
from copy import deepcopy
from collections import Counter
from datetime import datetime

import engine


ACTIONS = {"briefing", "bottlenecks", "explain", "no_extra_trips", "decline", "incoming", "partner_limits"}


def _cases(plan):
    return sum(line["cases"] for offer in plan["offers"] for line in offer["lines"])


def _lbs(plan):
    return round(sum(line["lbs"] for offer in plan["offers"] for line in offer["lines"]))


def _plan(app, *, settings=None, extra=None, held=None, asked=None, world=None):
    current, blocked, contacted = app.held_and_blocked()
    return engine.plan(
        world or app.world, settings or app.state["settings"],
        app.state["incoming"] if extra is None else extra,
        current if held is None else held, blocked,
        contacted if asked is None else asked, app.state["dates"], app.state.get("locks"),
    )


def _require_partner(work, query):
    partner_id = str(query.get("partner_id") or "").strip().upper()
    if not partner_id:
        raise ValueError("Please name the partner ID, for example P-040.")
    if partner_id not in work.world["partners"]:
        raise ValueError(f"I cannot find partner {partner_id} in this export.")
    return partner_id


def _require_pallet(plan, query):
    pallet_id = str(query.get("pallet_id") or "").strip().upper()
    if not pallet_id:
        raise ValueError("Please name the pallet ID, for example PID487623.")
    pallet = next((p for p in plan["move"] if p["id"] == pallet_id), None)
    if pallet is None:
        raise ValueError(f"{pallet_id} is not an active urgent pallet in this plan.")
    return pallet


def _result(title, summary, facts, next_step):
    return {"title": title, "summary": summary, "facts": facts, "next_step": next_step}


def _briefing(app):
    plan = _plan(app)
    blocked = [o for o in app.state["offers"] if app.past_cutoff(o)]
    waiting = [o for o in app.state["offers"] if o["status"] == "sent" and o not in blocked]
    drafts = [o for o in app.state["offers"] if o["status"] == "draft" and o not in blocked]
    overdue = [o for o in waiting if app.overdue(o)]
    accepted = sum(line["accepted"] for o in app.state["offers"] if o["status"] == "accepted" and o not in blocked
                   for line in o["lines"])
    unplaced = sum(v["cases"] for v in plan["unplaced"].values())
    # The engine sorts by urgency and score. Here we want the earliest decision.
    def due(o):
        return datetime.strptime(o.get("respond_by") or o["answer_by"], "%I:%M %p")
    first = min(waiting + plan["offers"], key=due, default=None)
    facts = [
        f"{len(plan['move'])} pallets are on the board. {len(plan['offers'])} proposed offers cover "
        f"{_cases(plan)} cases ({_lbs(plan):,} lb).",
        f"{unplaced} cases have no proposed home yet.",
        f"{len(drafts)} unsent drafts. Waiting for {len(waiting)-len(overdue)} replies. "
        f"{len(overdue)} overdue. Staff still need to verify {accepted} accepted cases.",
    ]
    if blocked:
        summary = f"Review the offer to {blocked[0]['partner_id']} first. A pallet is past cutoff."
        step = "Withdraw the blocked offer to release the remaining cases for replanning."
    elif overdue:
        summary = f"{overdue[0]['partner_id']} missed the deadline. Those cases are still reserved."
        step = "Release the cases or extend the window if the trip allows it."
    elif drafts:
        summary = f"Review the unsent draft for {drafts[0]['partner_id']}."
        step = "Contact the partner and record the channel, or withdraw the draft to release the cases."
    elif first and "respond_by" in first:
        summary = f"Check {first['partner_id']}'s outstanding offer first. Reply deadline {first['respond_by']}."
        step = "If the deadline passed without a reply, mark the offer as unanswered to release the cases."
    elif first:
        summary = f"Review {first['partner_id']} first. The earliest proposed reply deadline is {first['answer_by']}."
        facts.append(first["trip"]["text"])
        step = "Check the trip and available cases before approving the offer."
    else:
        summary = "There are no proposed offers or pending replies."
        step = "Check accepted cases in Primarius and review any unplaced pallets."
    return _result("What needs attention first", summary, facts, step)


def _bottlenecks(app):
    plan = _plan(app)
    reasons = Counter()
    for row in plan["unplaced"].values():
        reasons[row["reason"]] += row["cases"]
    facts = [f"{count} cases — {reason}." for reason, count in reasons.most_common(3)]
    extra = sum(row["cases"] for o in plan["offers"] for row in o["lines"] if row["via"] == "extra")
    facts.append(f"{extra} proposed cases use an extra partner pickup today. Check dock availability.")
    return _result("What could block today's placements",
                   f"{sum(reasons.values())} cases are still unplaced. {_cases(plan)} have proposed recipients.",
                   facts, "Review the unplaced pallets and confirm the proposed trips with staff.")


def _no_extra_trips(app):
    baseline = _plan(app)
    changed = _plan(app, settings=dict(app.state["settings"], same_day_extra_trips=False))
    delta = _cases(changed) - _cases(baseline)
    return _result(
        "Without extra partner pickups today",
        f"Proposed cases change from {_cases(baseline)} to {_cases(changed)}.",
        [f"Net change after reallocating food across partners is {delta:+d} cases.",
         f"{len(changed['offers'])} offers remain. Other trip settings and existing holds stay in place.",
         f"{sum(v['cases'] for v in changed['unplaced'].values())} cases would be unplaced."],
        "Confirm whether the dock can handle extra pickups before relying on them.",
    )


def _decline(app, query):
    pid = _require_partner(app, query)
    before = _plan(app)
    waiting = [o for o in app.state["offers"] if o["partner_id"] == pid and o["status"] == "sent"]
    proposed = [o for o in before["offers"] if o["partner_id"] == pid]
    if not (waiting or proposed):
        raise ValueError(f"{pid} has no pending or proposed offer to decline.")
    work = deepcopy(app)
    for offer in work.state["offers"]:
        if offer["partner_id"] == pid and offer["status"] == "sent":
            offer["status"] = "declined"
    after = _plan(work, asked=work.held_and_blocked()[2] | {pid})
    affected = sum(line["cases"] for o in waiting + proposed for line in o["lines"])
    pending = sum(line["cases"] for o in waiting for line in o["lines"])
    baseline = _cases(before) + pending
    return _result(
        f"If {pid} declines today",
        f"{affected} cases are in this offer. The revised plan proposes {_cases(after)} cases.",
        [f"The comparison starts with {_cases(before)} proposed cases and {pending} pending with {pid}.",
         f"Net change after rerouting is {_cases(after) - baseline:+d} cases.",
         "All other pending offers and accepted quantities remain held."],
        "If the partner declines, record the reply and review the replacement proposals.",
    )


def _incoming(app, query):
    item = str(query.get("item") or "").strip()
    category = query.get("category")
    storage = query.get("storage")
    if not item or not category or not storage:
        raise ValueError("Please provide an item, category and storage type.")
    if (category, storage) not in app.world["categories"]:
        raise ValueError("Choose a food category and storage type that appear together in the export.")
    if not query.get("cases") or not query.get("lbs_per_case") or engine.minutes(query.get("arrives")) is None:
        raise ValueError("Include cases, pounds per case and an arrival time.")
    # Reuse the intake cutoff and item mapping without saving a real intake.
    work = deepcopy(app)
    incoming = work.add_incoming(query, quiet=True)
    cases, days, arrives = incoming["free"], incoming["days_left"], query["arrives"]
    before = _plan(app)
    after = _plan(work)
    placed = sum(line["cases"] for offer in after["offers"] for line in offer["lines"] if line["pallet_id"] == incoming["id"])
    return _result(
        f"If {cases} cases of {item} arrive at {arrives}",
        f"The scenario finds a proposed home for {placed} of {cases} new cases.",
        [f"The overall plan changes from {_cases(before)} to {_cases(after)} proposed cases.",
         f"Assumed {storage.lower()} storage, {incoming['lb_case']:g} lb per case, dock arrival at {arrives} "
         f"and a planning cutoff in {days} days.",
         "This is a planning scenario. Receiving staff must verify quantity, condition, date and availability."],
        "If the truck arrives, record the actual food and time, then review the new offers before contacting partners.",
    )


def _explain(app, query):
    plan = _plan(app)
    if query.get("pallet_id"):
        pallet = _require_pallet(plan, query)
        assigned = [(offer, line) for offer in plan["offers"] for line in offer["lines"] if line["pallet_id"] == pallet["id"]]
        eligible = []
        for pid, view in plan["view"].items():
            points, _, via = engine.fit(pallet, view, app.world["today"], app.state["settings"])
            if points is not None:
                eligible.append((points, pid, via["kind"]))
        facts = [f"{pallet['free']} case(s), {pallet['storage'].lower()} storage, cutoff in {pallet['days_left']} day(s).",
                 f"{len(eligible)} partner(s) pass the timing and storage checks."]
        if assigned:
            facts.append("Proposed to " + ", ".join(f"{o['partner_id']} ({line['cases']} cases via {line['via']})" for o, line in assigned) + ".")
        else:
            facts.append(plan["unplaced"].get(pallet["id"], {}).get("reason", "No placement is proposed after the joint allocation."))
        return _result(f"Why {pallet['id']} is handled this way", "The score prefers a feasible trip and earlier distribution, but it is still a staff-reviewed proposal.", facts, "Verify the date and cases in Primarius, then check whether the proposed trip has room.")
    partner_id = _require_partner(app, query)
    offer = next((o for o in plan["offers"] if o["partner_id"] == partner_id), None)
    partner = app.world["partners"][partner_id]
    if offer:
        summary = f"The plan proposes {sum(line['cases'] for line in offer['lines'])} cases for {partner_id}."
        facts = list(offer["why"])
        facts.append(f"The proposed reply deadline is {offer['answer_by']}.")
    else:
        summary = f"{partner_id} has no new proposal."
        status = [o["status"] for o in app.state["offers"] if o["partner_id"] == partner_id]
        facts = [f"Latest offer status — {status[-1]}." if status else "No previous offer today."]
        if partner_id not in plan["view"]:
            facts.append("No upcoming distribution in the current planning window.")
        else:
            reasons = Counter()
            for pallet in plan["move"]:
                points, reason, _ = engine.fit(pallet, plan["view"][partner_id], app.world["today"], app.state["settings"])
                if points is None:
                    reasons[reason] += 1
            facts.extend(f"{n} pallets — {reason}." for reason, n in reasons.most_common(3))
        facts.append(f"Same-day availability on file is {partner['same_day']}.")
    return _result(f"Partner {partner_id}", summary, facts,
                   "Verify current capacity, food safety and the trip before making an offer.")


def _partner_limits(app, query):
    pid = _require_partner(app, query)
    before = _plan(app)
    world = deepcopy(app.world)
    partner = world["partners"][pid]
    facts = []
    if query.get("no_cooler"):
        partner["cooler"] = False
        facts.append("No new refrigerated food can go to this partner. Freezer access is unchanged.")
    if query.get("leave_by"):
        if not partner["gets_food_by"].startswith("Pickup"):
            raise ValueError(f"{pid} normally receives deliveries. Choose a dock pickup partner.")
        partner["dock_leave_by"] = engine.minutes(query["leave_by"])
        facts.append(f"The partner must leave the dock by {query['leave_by']} today, including loading.")
    scenario = _plan(app, world=world)
    lines = [ln for o in scenario["offers"] if o["partner_id"] == pid for ln in o["lines"]]
    allowed = sum(ln["cases"] for ln in lines)
    total = _cases(scenario)
    cap = query.get("max_cases")
    if cap is not None:
        if type(cap) is not int or cap < 0:
            raise ValueError("Specify a nonnegative whole number of cases.")
        facts.append(f"At most {cap} new cases across all products, keeping the most urgent lines first.")
        if allowed > cap:
            # Simulate a partial acceptance. Preserve exactly these cases and
            # rerun the same allocator for the rest, without changing app state.
            held, _, asked = app.held_and_blocked()
            left = cap
            for line in lines:
                n = min(left, line["cases"])
                if n:
                    held.append(dict(pallet_id=line["pallet_id"], partner_id=pid, cases=n))
                    left -= n
            allowed = cap
            total = cap + _cases(_plan(app, world=world, held=held, asked=asked | {pid}))
    if not facts:
        raise ValueError("Specify a cooler outage, case limit or departure time.")
    facts.append(f"{allowed} new cases would go to {pid}. Existing holds stay in place.")
    return _result(f"If {pid}'s capacity changes",
                   f"Proposed cases across all partners change from {_cases(before)} to {total}.",
                   facts, "Confirm the change with the partner. This scenario leaves the live plan untouched.")


def run(app, query):
    """Run one read-only scenario.  Invalid details require a clarification."""
    if not isinstance(query, dict):
        raise ValueError("Please provide one structured coordinator question.")
    action = str(query.get("action") or "").strip().lower()
    if action not in ACTIONS:
        raise ValueError("Choose briefing, bottlenecks, explain, no_extra_trips, decline, incoming, or partner_limits.")
    dispatch = {"briefing": _briefing, "bottlenecks": _bottlenecks, "explain": _explain,
                "no_extra_trips": _no_extra_trips, "decline": _decline, "incoming": _incoming,
                "partner_limits": _partner_limits}
    return dispatch[action](app) if action in {"briefing", "bottlenecks", "no_extra_trips"} else dispatch[action](app, query)
