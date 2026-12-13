"""Staff attestation for the last Primarius inventory check.

ClaimFresh deliberately cannot query Primarius.  In live operation a draft is
therefore not sendable until staff attest that the exact pallets and quantities
were checked there.  This module stores only the attestation metadata, never
Primarius data or credentials.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from hashlib import sha256
import json
from zoneinfo import ZoneInfo


WINDOW = timedelta(minutes=15)


def _now():
    return datetime.now(ZoneInfo("America/Chicago"))


def _day(app):
    """Use the application's Houston-day contract when it is available."""
    return app.local_day()


def _today(app):
    day = app.world["today"]
    return day.isoformat() if hasattr(day, "isoformat") else str(day)


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _key(value):
    return sha256(_dump(value).encode()).hexdigest()[:16]


def _freshness(app):
    return app.state.setdefault("freshness", {})


def _source_key(app):
    """Identity of the explicitly imported source, never a file timestamp."""
    item = _freshness(app)
    return _key({"today": _today(app), "snapshot": app.state.get("snapshot"), "files": app.seen,
                 "generation": item.get("source_generation", 0)})


def _offer_key(offer):
    return _key({"id": offer["id"], "status": offer["status"],
                 "lines": [{"pallet_id": line["pallet_id"], "cases": line["cases"],
                            "accepted": line.get("accepted"), "can_split": line.get("can_split", True)}
                           for line in offer["lines"]]})


def _reservation_key(app):
    offers = []
    for offer in app.state.get("offers", []):
        if offer.get("status") in ("draft", "sent", "accepted", "confirmed"):
            offers.append({"id": offer["id"], "status": offer["status"],
                           "lines": [(line["pallet_id"], line["cases"], line.get("accepted"))
                                     for line in offer["lines"]]})
    return _key({"offers": offers, "manual": app.state.get("manual", [])})


def _live(app):
    return bool(app.state.get("live"))


def summary(app):
    item = _freshness(app)
    day = _day(app)
    imported = item.get("last_import", "")
    return {"day_ok": day == _today(app), "day": day, "today": _today(app),
            "as_of": item.get("exported_at") or "Not recorded", "last_import": imported,
            "source_key": _source_key(app)}


def record_import(app, exported_at=""):
    """Mark a staff-applied export import.  The caller owns saving the state."""
    item = _freshness(app)
    item["source_generation"] = int(item.get("source_generation", 0)) + 1
    item["exported_at"] = exported_at
    item.pop("verified", None)
    item["last_import"] = _now().strftime("%b %-d, %-I:%M %p")
    return summary(app)


def valid(app, offer):
    """True only for a current, short-lived live-mode Primarius attestation."""
    if not _live(app) or offer.get("status") != "draft":
        return False
    record = _freshness(app).get("verified", {}).get(offer.get("id"), {})
    try:
        checked_at = datetime.fromisoformat(record["checked_at"])
    except (KeyError, TypeError, ValueError):
        return False
    if checked_at.tzinfo is None or not timedelta(0) <= _now() - checked_at < WINDOW:
        return False
    return (record.get("day") == _day(app) == _today(app)
            and record.get("source_key") == _source_key(app)
            and record.get("offer_key") == _offer_key(offer)
            and record.get("reservation_key") == _reservation_key(app))


def verify(app, data):
    """Store a staff attestation for this draft's exact pallet quantities."""
    if not isinstance(data, dict) or data.get("version") != app.state.get("version"):
        return {"error": "The plan changed. Reopen the draft before verifying inventory."}
    if not _live(app):
        return {"error": "Inventory verification is required only in live operation."}
    if data.get("checked") is not True:
        return {"error": "Confirm that Primarius shows every pallet and quantity before continuing."}
    initials = data.get("initials")
    initials = initials.strip().upper() if isinstance(initials, str) else ""
    if not initials or len(initials) > 6 or not initials.replace(" ", "").isalnum():
        return {"error": "Enter up to six letters or numbers for staff initials."}
    offer = app.find(offer_id=data.get("offer_id")) if isinstance(data.get("offer_id"), str) else None
    if not offer or offer.get("status") != "draft":
        return {"error": "Only an unsent draft can be verified."}
    current_source = _source_key(app)
    if data.get("source_key") != current_source:
        return {"error": "The source changed. Reopen the draft and check Primarius again."}
    if _day(app) != _today(app):
        return {"error": "The export day is not today in Houston. Start a planning session or load today's export."}
    deadline = app.proposed_deadline(offer)
    if not deadline:
        return {"error": "The trip is no longer available. Check the order before contacting the partner."}
    item = _freshness(app)
    item.setdefault("verified", {})[offer["id"]] = {
        "checked_at": _now().isoformat(), "initials": initials, "day": _day(app), "deadline": deadline,
        "source_key": current_source, "offer_key": _offer_key(offer),
        "reservation_key": _reservation_key(app),
    }
    app.log(f"{initials} checked Primarius inventory for {offer['partner_id']} before sending.", offer["partner_id"])
    app.save()
    return {"ok": True, "version": app.state["version"]}
