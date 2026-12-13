"""Conditional, retryable staff decisions for a single shared ClaimFresh server."""
import copy
import hashlib
import json
import re
import fulfillment


def revision(offer):
    # Includes the random offer token. Reusing an offer ID after a reset cannot replay an old action.
    return hashlib.sha256(json.dumps(offer, sort_keys=True).encode()).hexdigest()[:32]


def decide(app, data):
    """Called under the server lock. Publish only after state and receipt are saved together."""
    app.keep_up()
    nonce, initials = data.get("nonce"), data.get("initials", "")
    if not isinstance(nonce, str) or not re.fullmatch(r"[a-zA-Z0-9-]{16,64}", nonce):
        return {"error": "Reopen the offer before saving."}
    if not isinstance(initials, str) or not re.fullmatch(r"[A-Za-z0-9]{0,6}", initials):
        return {"error": "Use up to six letters or numbers for staff initials."}
    if nonce in app.state.get("receipts", []):
        return {"ok": True, "duplicate": True}
    trial = copy.copy(app)
    trial.state = copy.deepcopy(app.state)
    trial._cache = (None, None)
    o = trial.find(offer_id=data.get("offer"))
    if not o or data.get("revision") != revision(o):
        actor = (o or {}).get("updated_by", "another session")
        return {"error": f"Offer changed by {actor}. Review the latest record before saving again."}
    action = data.get("action")
    if action in ("transport", "confirm") and trial.trip_issue(o):
        return {"error": trial.trip_issue(o), "trip_blocked": True}
    if app.state.get("live"):
        if action in ("undo", "clear"):
            return {"error": "Live history is preserved. Record a correction after checking with the partner and warehouse."}
        if action == "send":
            import freshness
            if not freshness.valid(app, o):
                return {"error": "Check the reserved pallets in Primarius again before recording contact."}
    who = initials.upper() or "staff"
    o["updated_by"] = who
    trial.state["receipts"] = trial.state.get("receipts", [])[-255:] + [nonce]
    if action == "correction" and app.state.get("live") and o.get("sent_at"):
        note = data.get("note")
        if not initials or not isinstance(note, str) or not 1 <= len(note.strip()) <= 400:
            return {"error": "Enter initials and a short correction."}
        o.setdefault("corrections", []).append({"at": trial.local_time(), "by": who, "note": note.strip()})
        trial.log(f"{who} · {o['id']} · Correction · {note.strip()}", o["partner_id"])
        trial.save()
        ok = True
    elif action in ("send", "extend"):
        deadline = data.get("deadline")
        if not deadline or trial.proposed_deadline(o) != deadline:
            return {"error": "The reply window changed. Check the trip and updated deadline."}
        ok = (trial.mark_sent(o, data.get("channel"), deadline) if action == "send"
              else trial.extend(o, deadline))
    elif action == "reply":
        if trial.overdue(o):
            return {"error": "Reply window closed. Extend it if time allows or release the cases."}
        rows = data.get("lines")
        if (o["status"] != "sent" or not isinstance(rows, list) or len(rows) != len(o["lines"])
                or any(not isinstance(r, dict) or r.get("pallet_id") != l["pallet_id"]
                       or type(r.get("cases")) is not int or not 0 <= r["cases"] <= l["cases"]
                       for r, l in zip(rows, o["lines"]))):
            return {"error": "Check the reply against the offered quantities."}
        ok = trial.respond(o, rows, str(data.get("note", ""))[:2000], "staff-reviewed reply")
    elif action == "transport":
        ok = trial.confirm_transport(o, data.get("transport") is True, data.get("receiving") is True)
    elif action in ("confirm", "cancel", "expire"):
        target = {"confirm": "confirmed", "cancel": "cancelled", "expire": "expired"}[action]
        ok = trial.set_status(o, target)
    elif action == "undo" and o["status"] == "confirmed":
        if fulfillment.started(app, o["id"]):
            return {"error": "Warehouse work has started. Review the handoff with staff."}
        o.update(status="accepted", transport_confirmed=False, receiving_confirmed=False)
        trial.log(f"{who} removed {o['partner_id']} from the pull sheet for review.", o["partner_id"])
        trial.save()
        ok = True
    elif action == "clear" and o["status"] in ("accepted", "declined"):
        # Clearing restores the full hold. Never reclaim another offer's cases.
        held = trial.held_and_blocked()[0]
        available = {p["id"]: p["free"] for p in trial.plan()["move"]}
        for line in o["lines"]:
            pid = line["pallet_id"]
            other = sum(h["cases"] for h in held if h["pallet_id"] == pid) - (line["accepted"] or 0)
            if available.get(pid, 0) - other < line["cases"]:
                return {"error": "Released cases are no longer available. Review the newer placements first."}
        o.update(status="sent", transport_confirmed=False, receiving_confirmed=False, reply_note="", read_by="")
        for line in o["lines"]:
            line["accepted"] = None
        trial._cache = (None, None)
        if trial.plan()["lock_errors"]:
            return {"error": "Restoring this hold would displace locked cases."}
        trial.log(f"{who} cleared the reply from {o['partner_id']} and restored its hold.", o["partner_id"])
        trial.save()
        ok = True
    else:
        ok = False
    if not ok:
        return {"error": "Decision not saved. Check the current status, whole-pallet rules and required checks."}
    app.state = trial.state
    app._cache = (None, None)
    return {"ok": True, "version": app.state["version"]}
