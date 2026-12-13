"""Warehouse completion records for confirmed ClaimFresh offers.

These records are local coordination notes. They never alter exported inventory,
Primarius, an offer's accepted quantity, or the planner's available cases.
"""
from __future__ import annotations

import copy
import re

import holds


STATES = frozenset(("staged", "complete", "exception"))


def _rows(offer):
    return {line["pallet_id"]: line for line in offer["lines"] if line.get("accepted")}


def started(app, offer_id):
    """True once warehouse staff have saved any local completion information."""
    return bool(app.state.get("fulfillment", {}).get(offer_id))


def annotate(app, sheet):
    """Add one safe, display-only fulfillment record to each pull-sheet line."""
    records = app.state.get("fulfillment", {})
    for row in sheet:
        record = records.get(row.get("offer_id"), {})
        line = record.get("lines", {}).get(row["pallet_id"], {})
        row["fulfillment"] = {
            "status": record.get("status", ""),
            "initials": record.get("initials", ""),
            "updated": record.get("updated", ""),
            "note": record.get("note", ""),
            "actual": line.get("actual"),
            "exception": line.get("exception", ""),
        }
    return sheet


def update(app, data):
    """Save a staff-reviewed warehouse outcome under the app lock.

    A stale browser is rejected. Counts remain bounded by accepted quantities.
    Any discrepancy needs an explanation and is permanently local to ClaimFresh.
    """
    if not isinstance(data, dict) or data.get("version") != app.state["version"]:
        return {"error": "The desk changed. Refresh the pull sheet before saving."}
    offer_id = data.get("offer_id")
    offer = app.find(offer_id=offer_id) if isinstance(offer_id, str) else None
    if offer and app.state.get("fulfillment", {}).get(offer_id, {}).get("status") == "complete":
        return {"error": "This handoff is already complete."}
    if not offer or offer.get("status") != "confirmed" or app.past_cutoff(offer):
        return {"error": "This placement is no longer on the current pull sheet."}
    if holds.blocked(app, offer):
        return {"error": "Resolve the linked order hold before recording warehouse work."}
    status = data.get("status")
    initials = str(data.get("initials", "")).strip().upper()
    note = str(data.get("note", "")).strip()
    if status not in STATES:
        return {"error": "Choose staged, completed or exception."}
    if not re.fullmatch(r"[A-Z0-9]{1,6}", initials):
        return {"error": "Enter one to six staff initials."}
    if len(note) > 400:
        return {"error": "Use 400 characters or fewer for the warehouse note."}
    supplied = data.get("lines")
    expected = _rows(offer)
    if not isinstance(supplied, list) or len(supplied) != len(expected):
        return {"error": "Review every accepted pull line before saving."}
    lines, seen, differs = {}, set(), False
    for raw in supplied:
        if not isinstance(raw, dict) or raw.get("pallet_id") not in expected:
            return {"error": "The pull lines changed. Refresh before saving."}
        pid = raw["pallet_id"]
        if pid in seen or type(raw.get("actual")) is not int:
            return {"error": "Enter a whole actual case count for each line."}
        seen.add(pid)
        maximum = expected[pid]["accepted"]
        actual = raw["actual"]
        exception = str(raw.get("exception", "")).strip()
        if not 0 <= actual <= maximum or len(exception) > 240:
            return {"error": "Actual cases must be between zero and the accepted quantity."}
        if actual != maximum:
            differs = True
            if not exception:
                return {"error": "Explain each short or unpulled line before saving."}
        lines[pid] = {"actual": actual, "exception": exception}
    if status == "complete" and differs:
        return {"error": "Use exception for a short or unpulled line."}
    if status == "staged" and differs:
        return {"error": "Use exception for a short or unpulled line."}
    if status == "exception" and not (differs or note):
        return {"error": "Record the exception or use staged or completed."}
    trial = copy.copy(app)
    trial.state = copy.deepcopy(app.state)
    trial.state.setdefault("fulfillment", {})[offer_id] = {
        "status": status, "initials": initials, "note": note, "lines": lines,
        "updated": trial.state["settings"]["plan_time"],
    }
    words = {"staged": "staged", "complete": "marked collected or delivered", "exception": "recorded a warehouse exception"}
    trial.log(f"{initials} {words[status]} {offer['partner_id']}'s {sum(x['actual'] for x in lines.values())} cases.", offer["partner_id"])
    trial.save()
    app.state = trial.state
    app._cache = (None, None)
    return {"ok": True, "version": app.state["version"]}
