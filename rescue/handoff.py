"""Portable staff decisions and downloadable ClaimFresh morning records.

The CSV format contains only synthetic IDs, quantities and staff-recorded
choices. It deliberately has no partner contact information and never sends.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import hmac
import html
import io
import json
import secrets
from collections import defaultdict

FORMAT = "claimfresh_decisions_v1"
FIELDS = ("record_type", "plan_id", "plan_day", "transfer_id", "partner_id",
          "status", "pallet_id", "offered_cases", "accepted_cases",
          "transport_confirmed", "receiving_confirmed", "sent_channel", "respond_by",
          "note", "read_by")
_KEY = secrets.token_bytes(32)
VALID_STATUS = frozenset(("draft", "sent", "accepted", "confirmed", "declined", "expired", "cancelled"))


class HandoffError(ValueError):
    """A decision transfer is not safe to apply."""


def _plan_id(app):
    """Stable identity for exports, independent of local decisions."""
    pallets = [{"id": p["id"], "on_hand": p["on_hand"], "promised": p["promised"],
                "label": p.get("label_date", ""), "location": p.get("location", "")}
               for p in app.world["pallets"]]
    trips = {pid: [{"day": str(t["day"]), "order": t.get("order_no", ""),
                    "kind": t.get("kind", ""), "time": t.get("time", ""),
                    "status": t.get("status", "")} for t in ts]
             for pid, ts in app.base_trips.items()}
    raw = json.dumps({"day": str(app.world["today"]), "pallets": pallets, "trips": trips},
                     sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def _int(value, field):
    try:
        answer = int(str(value))
    except (TypeError, ValueError):
        raise HandoffError(f"Decision transfer has an invalid {field}.") from None
    if answer < 0:
        raise HandoffError(f"Decision transfer has a negative {field}.")
    return answer


def _bool(value, field):
    if str(value) in ("0", "1"):
        return str(value) == "1"
    raise HandoffError(f"Decision transfer has an invalid {field}.")


def _offer_key(partner_id, lines):
    return partner_id + "|" + "|".join(
        f"{row['pallet_id']}:{row['offered_cases']}"
        for row in sorted(lines, key=lambda r: r["pallet_id"]))


def decisions_csv(app):
    """Include blank proposal rows for staff working in a spreadsheet."""
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    plan_id, day = _plan_id(app), app.world["today"].isoformat()
    writer.writerow({"record_type": "meta", "plan_id": plan_id, "plan_day": day})
    for group in app.view()["proposed"]:
        partner = group["partner_id"]
        for line in group["lines"]:
            writer.writerow(dict(record_type="proposal", plan_id=plan_id, plan_day=day,
                                 transfer_id="proposal:" + partner, partner_id=partner,
                                 pallet_id=line["pallet_id"], offered_cases=line["cases"],
                                 transport_confirmed=0, receiving_confirmed=0,
                                 respond_by=group.get("answer_by", "")))
    for offer in app.state["offers"]:
        for line in offer["lines"]:
            writer.writerow({
                "record_type": "line", "plan_id": plan_id, "plan_day": day,
                "transfer_id": offer["id"], "partner_id": offer["partner_id"],
                "status": offer["status"], "pallet_id": line["pallet_id"],
                "offered_cases": line["cases"],
                "accepted_cases": "" if line.get("accepted") is None or offer["status"] == "cancelled" else line["accepted"],
                "transport_confirmed": int(bool(offer.get("transport_confirmed"))),
                "receiving_confirmed": int(bool(offer.get("receiving_confirmed"))),
                "sent_channel": offer.get("channel", ""), "respond_by": offer.get("respond_by", ""),
                "note": offer.get("reply_note", ""), "read_by": offer.get("read_by", ""),
            })
    return text.getvalue()


def _read_transfer(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > 2 * 1024 * 1024:
        raise HandoffError("Choose a ClaimFresh decision CSV under 2 MB.")
    try:
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
    except csv.Error:
        raise HandoffError("The decision file is not valid CSV.") from None
    if not rows or set(FIELDS) - set(rows[0]):
        raise HandoffError("This is not a ClaimFresh decision CSV.")
    meta = [r for r in rows if r.get("record_type") == "meta"]
    lines = [r for r in rows if r.get("record_type") == "line" or
             (r.get("record_type") == "proposal" and (r.get("status") or r.get("accepted_cases")))]
    if len(meta) != 1 or not lines or any(r.get("record_type") not in ("meta", "line", "proposal") for r in rows):
        raise HandoffError("The decision CSV needs one header record and at least one decision.")
    plan_id, day = meta[0].get("plan_id", ""), meta[0].get("plan_day", "")
    groups = defaultdict(list)
    for row in lines:
        if row.get("plan_id") != plan_id or row.get("plan_day") != day:
            raise HandoffError("Decision rows belong to different plans.")
        key = row.get("transfer_id", "")
        if not key or not row.get("partner_id") or not row.get("pallet_id"):
            raise HandoffError("A decision row is missing its offer, partner or pallet ID.")
        groups[key].append(row)
    result = []
    for transfer_id, group in groups.items():
        first = group[0]
        shared = ("partner_id", "status", "transport_confirmed", "receiving_confirmed", "sent_channel", "respond_by", "note", "read_by")
        if any(any(row.get(f, "") != first.get(f, "") for row in group) for f in shared):
            raise HandoffError(f"Offer {transfer_id} has inconsistent decision rows.")
        status = first["status"]
        if status not in VALID_STATUS:
            raise HandoffError(f"Offer {transfer_id} has an unsupported status.")
        lines_out, seen = [], set()
        for row in group:
            pid = row["pallet_id"]
            if pid in seen:
                raise HandoffError(f"Offer {transfer_id} repeats pallet {pid}.")
            seen.add(pid)
            offered = _int(row["offered_cases"], "offered cases")
            accepted = None if row.get("accepted_cases", "") == "" else _int(row["accepted_cases"], "accepted cases")
            if accepted is not None and accepted > offered:
                raise HandoffError(f"Offer {transfer_id} accepts more than it offered.")
            lines_out.append({"pallet_id": pid, "offered_cases": offered, "accepted_cases": accepted})
        if status in ("accepted", "confirmed") and not any(x["accepted_cases"] for x in lines_out):
            raise HandoffError(f"Offer {transfer_id} needs a positive acceptance or a decline.")
        if status in ("accepted", "confirmed") and any(x["accepted_cases"] is None for x in lines_out):
            raise HandoffError(f"Offer {transfer_id} is missing its accepted quantities.")
        if status in ("draft", "sent") and any(x["accepted_cases"] is not None for x in lines_out):
            raise HandoffError(f"Offer {transfer_id} has a reply before it was sent.")
        if status in ("declined", "expired", "cancelled") and any(x["accepted_cases"] not in (None, 0) for x in lines_out):
            raise HandoffError(f"Offer {transfer_id} has quantities for a closed offer.")
        if status == "confirmed" and not (_bool(first["transport_confirmed"], "transport check")
                                           and _bool(first["receiving_confirmed"], "receiving check")):
            raise HandoffError(f"Offer {transfer_id} was confirmed without both staff checks.")
        channel, deadline = first.get("sent_channel", ""), first.get("respond_by", "")
        if status != "draft" and (channel not in ("email", "sms", "phone", "other") or not deadline):
            raise HandoffError(f"Offer {transfer_id} needs its recorded send channel and reply deadline.")
        result.append({"transfer_id": transfer_id, "partner_id": first["partner_id"], "status": status,
                       "lines": lines_out, "note": first.get("note", "")[:2000],
                       "read_by": first.get("read_by", "")[:80],
                       "transport": _bool(first["transport_confirmed"], "transport check"),
                       "receiving": _bool(first["receiving_confirmed"], "receiving check"),
                       "channel": channel, "deadline": deadline})
    return plan_id, day, result


def _signature(partner, lines):
    return _offer_key(partner, [{"pallet_id": x["pallet_id"], "offered_cases": x["cases"]} for x in lines])


def _eligible(app, transfer):
    current = app.view()
    proposed = {_signature(x["partner_id"], x["lines"]): x for x in current["proposed"]}
    actual = {_signature(x["partner_id"], x["lines"]): x for x in app.state["offers"]}
    actions, skipped = [], []
    for item in transfer:
        sig = _offer_key(item["partner_id"], item["lines"])
        if sig in actual:
            skipped.append({"offer": item["transfer_id"], "reason": "Already recorded in this ClaimFresh state."})
        elif sig in proposed and proposed[sig].get("order_hold"):
            skipped.append({"offer": item["transfer_id"], "reason": "Resolve the order hold before approving this add-on."})
        elif sig not in proposed or item["partner_id"] in current["lock_errors"]:
            skipped.append({"offer": item["transfer_id"], "reason": "This offer no longer matches the current plan."})
        elif any(o["partner_id"] == item["partner_id"] and o["status"] in ("draft", "sent", "accepted", "confirmed")
                 for o in app.state["offers"]):
            skipped.append({"offer": item["transfer_id"], "reason": "This partner has a current offer here."})
        else:
            actions.append(item)
    return actions, skipped


def _token(plan_id, version, raw, actions):
    payload = json.dumps({"plan": plan_id, "version": version, "raw": raw,
                          "actions": [x["transfer_id"] for x in actions]}, sort_keys=True).encode()
    return hmac.new(_KEY, payload, hashlib.sha256).hexdigest()


def preview_import(app, text, version):
    app.keep_up()
    if version != app.state["version"]:
        raise HandoffError("The plan changed. Export or preview again.")
    plan_id, day, transfer = _read_transfer(text)
    if plan_id != _plan_id(app) or day != app.world["today"].isoformat():
        raise HandoffError("This decision CSV belongs to a different export day or plan.")
    actions, skipped = _eligible(app, transfer)
    if len({item["partner_id"] for item in actions}) != len(actions):
        raise HandoffError("The file contains duplicate decisions for one partner.")
    return {
        "eligible": [{"offer": x["transfer_id"], "partner_id": x["partner_id"],
                      "accepted": sum(r["accepted_cases"] or 0 for r in x["lines"]),
                      "detail": ", ".join(f"{r['pallet_id']} · {r['accepted_cases'] or 0} of {r['offered_cases']}"
                                          for r in x["lines"]),
                      "status": x["status"], "cases": sum(r["offered_cases"] for r in x["lines"])}
                     for x in actions],
        "skipped": skipped, "token": _token(plan_id, version, text, actions),
        "summary": f"{len(actions)} offers ready to import; {len(skipped)} skipped.",
    }


def apply_import(app, text, version, token, base_url):
    preview = preview_import(app, text, version)
    if not isinstance(token, str) or not hmac.compare_digest(token.encode(), preview["token"].encode()):
        raise HandoffError("The preview is stale. Review the CSV again.")
    _plan_id_value, _day, transfer = _read_transfer(text)
    actions, _skipped = _eligible(app, transfer)
    if not actions:
        raise HandoffError("No new decisions match this plan.")
    trial = copy.copy(app)
    trial.state = copy.deepcopy(app.state)
    trial._cache = (None, None)
    trial.save = lambda: trial.state.__setitem__("version", trial.state["version"] + 1)
    # Reserve the entire reviewed batch before partial replies release cases for replanning.
    groups = {g["partner_id"]: g for g in app.view()["proposed"]}
    reserved = [trial._approve_group(copy.deepcopy(groups[item["partner_id"]]), base_url)
                for item in actions]
    for item, offer in zip(actions, reserved):
        if offer is None or _signature(offer["partner_id"], offer["lines"]) != _offer_key(item["partner_id"], item["lines"]):
            raise HandoffError(f"Offer {item['transfer_id']} no longer matches the current plan.")
        # A transfer can record a reviewed draft, or a staff-recorded send followed
        # by a reply.  It can never fabricate a partner reply before the send.
        if item["status"] != "draft":
            if not trial.mark_sent(offer, item["channel"], item["deadline"]):
                raise HandoffError(f"Offer {item['transfer_id']} has a stale or unsafe send deadline. Recreate the decision on the shared desk.")
        if item["status"] in ("accepted", "confirmed", "declined"):
            lines = [{"pallet_id": row["pallet_id"],
                      "cases": 0 if item["status"] in ("declined", "cancelled") else row["accepted_cases"]}
                     for row in item["lines"]]
            if not trial.respond(offer, lines, item["note"], item["read_by"] or "reviewed decision import"):
                raise HandoffError(f"Offer {item['transfer_id']} could not be applied safely.")
        if item["status"] == "expired":
            if not trial.set_status(offer, "expired"):
                raise HandoffError(f"Offer {item['transfer_id']} could not be marked no reply.")
        elif item["status"] == "cancelled":
            if not trial.set_status(offer, "cancelled"):
                raise HandoffError(f"Offer {item['transfer_id']} could not be withdrawn.")
        elif item["status"] == "confirmed":
            if not trial.confirm_transport(offer, item["transport"], item["receiving"]) or not trial.set_status(offer, "confirmed"):
                raise HandoffError(f"Offer {item['transfer_id']} lacks recorded warehouse checks.")
    trial.log(f"Staff imported {len(actions)} reviewed decisions from a ClaimFresh CSV.")
    del trial.save
    trial.save()
    app.state = trial.state
    app._cache = (None, None)
    return {"ok": True, "imported": len(actions), "skipped": len(preview["skipped"])}


def move_list_csv(app):
    plan = app.plan()
    text = io.StringIO(newline="")
    fields = ("group", "pallet_id", "location", "food", "storage", "cutoff", "cases_on_hand",
              "cases_committed", "cases_available", "lbs_available", "unplaced_cases", "reason")
    writer = csv.DictWriter(text, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for group, pallets in (("needs_placement", plan["move"]), ("past_cutoff", plan["past"])):
        for p in pallets:
            no_home = plan["unplaced"].get(p["id"], {})
            writer.writerow({"group": group, "pallet_id": p["id"], "location": p["location"],
                             "food": p["item"], "storage": p["storage"], "cutoff": p["days_left"],
                             "cases_on_hand": p["on_hand"], "cases_committed": p["promised"],
                             "cases_available": p["free"], "lbs_available": round(p["free"] * p["lb_case"]),
                             "unplaced_cases": no_home.get("cases", 0), "reason": no_home.get("reason", "")})
    return text.getvalue()


def offer_drafts_text(app):
    rows = ["ClaimFresh offer drafts", "Review both languages, add the recipient and send manually.", ""]
    for draft in app.view()["drafts"]:
        rows.extend([draft["partner_id"], draft["subject"], "", draft["english"], "",
                     draft["spanish"], "", "—" * 56, ""])
    return "\n".join(rows)


def morning_summary_html(app):
    view, numbers = app.view(), app.view()["numbers"]
    rows = []
    for p in view["pallets"]:
        if p.get("unplaced"):
            rows.append(f"<tr><td>{html.escape(p['id'])}</td><td>{html.escape(p['location'])}</td>"
                        f"<td>{html.escape(p['item'])}</td><td>{p['unplaced']['cases']}</td>"
                        f"<td>{html.escape(p['unplaced']['reason'])}</td></tr>")
    return """<!doctype html><meta charset=utf-8><title>ClaimFresh morning summary</title>
<style>body{font-family:system-ui;margin:28px;color:#18384a}table{border-collapse:collapse;width:100%}td,th{border:1px solid #9bb1bc;padding:7px;text-align:left}th{background:#e5eff2}@media print{button{display:none}}</style>
<button onclick="print()">Print</button>""" + (
        f"<h1>ClaimFresh morning summary</h1><p>{html.escape(view['today'])} · plan time {html.escape(view['plan_time'])}</p>"
        f"<p><b>{numbers['pallets']}</b> pallets in the planning window · <b>{numbers['cases']}</b> available cases · "
        f"<b>{numbers['cases_by']['proposed']}</b> proposed · <b>{numbers['cases_by']['offered']}</b> awaiting reply · "
        f"<b>{numbers['cases_by']['accepted']}</b> accepted</p>"
        "<h2>Cases still needing a home</h2><table><tr><th>Pallet</th><th>Rack</th><th>Food</th><th>Cases</th><th>Why</th></tr>"
        + "".join(rows or ["<tr><td colspan=5>No cases currently need a home.</td></tr>"]) + "</table>"
        "<p>Staff verify food condition, capacity and final placement. This report does not update Primarius.</p>")


def artifact(app, name):
    options = {
        "decisions.csv": (decisions_csv, "text/csv; charset=utf-8"),
        "move-list.csv": (move_list_csv, "text/csv; charset=utf-8"),
        "offer-drafts.txt": (offer_drafts_text, "text/plain; charset=utf-8"),
        "morning-summary.html": (morning_summary_html, "text/html; charset=utf-8"),
    }
    try:
        make, mime = options[name]
    except KeyError:
        raise HandoffError("That ClaimFresh export does not exist.") from None
    return make(app), mime
