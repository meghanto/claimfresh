"""Today's staff follow-ups. A resolution never edits inventory or Primarius."""
import copy
import hashlib
import json
import re

import engine
import order_checks


def load(app):
    day = app.world["today"]
    fields = ("order_no", "partner_id", "status", "delivery_or_pickup", "time_partner_chose", "comment_box")
    path = app.data_dir / "p3_orders.csv"
    app.today_orders = [{k: r.get(k, "") for k in fields} for r in engine.read_csv(path)
                        if r.get("requested_date") == day.isoformat()] if path.exists() else []
    app.order_checks = order_checks.build(app.data_dir, day)
    lines = app.data_dir / "p3_order_lines.csv"
    fields = {"storage", "cases_picked", "cases_released", "cases_ordered"}
    app.has_lines = lines.is_file() and fields.issubset(next(iter(engine.read_csv(lines)), {}))


def orders(app):
    return app.today_orders + [
        dict(order_no=o["id"], partner_id=o["partner_id"], status="Local entry",
             time_partner_chose=o["time"], delivery_or_pickup=o["kind"].title(), comment_box="")
        for o in app.state["orders"] if o["day"] == app.world["today"].isoformat()]


def record(app, issue):
    raw = json.dumps([str(app.world["today"]), issue], sort_keys=True, default=str)
    signature = hashlib.sha256(raw.encode()).hexdigest()
    prior = app.state.get("hold_reviews", {}).get(issue["id"], {})
    current = prior.get("signature") == signature
    return {**issue, "signature": signature, "status": prior["status"] if current else "open",
            "owner": prior.get("owner", ""), "note": prior.get("note", "") if current else "",
            "changed": bool(prior and not current), "updated": prior.get("updated", "") if current else ""}


def blocked(app, offer):
    order = offer.get("order") or (offer.get("trip") or {}).get("order") or {}
    return any(row["order_no"] == order.get("order_no") and row.get("blocking", True)
               and record(app, row)["status"] != "resolved" for row in app.order_checks)


def build(app, checks):
    result = [record(app, r) for r in app.order_checks]
    for p in checks:
        if not p["promised"]:
            continue
        overdue = p["days_left"] is not None and p["days_left"] < 0
        action = ("Keep off the load. Verify the label and ask the order desk to substitute or remove the cases in Primarius."
                  if overdue else "Inspect the label and condition. Verify the committed quantity and placement in Primarius before loading.")
        result.append(record(app, dict(id="pallet:" + p["id"], kind="pallet", pallet_id=p["id"],
                      title=p["item"], location=p["location"], cases=p["promised"], storage=p["storage"],
                      detail=p["date_assessment"]["text"], action=action, overdue=overdue,
                      days_left=p["days_left"], basis=p["basis"])))
    return sorted(result, key=lambda r: (r["status"] == "resolved", r["kind"] != "order",
                                         not r.get("overdue"), r["location"], r["id"]))


def update(app, data):
    current = app.view()
    if not isinstance(data, dict) or data.get("version") != current["version"]:
        return {"error": "The desk changed. Reopen this check before saving."}
    row = next((r for r in current["holds"] if r["id"] == data.get("id")), None)
    if not row or row["signature"] != data.get("signature"):
        return {"error": "The underlying records changed. Review the latest export."}
    status, owner, note = (str(data.get(k, "")).strip() for k in ("status", "owner", "note"))
    if status not in ("open", "assigned", "resolved") or len(note) > 400:
        return {"error": "Choose a valid action and use 400 characters or fewer."}
    if not re.fullmatch(r"[A-Za-z0-9]{1,6}", owner):
        return {"error": "Enter staff initials to record who checked this."}
    if status == "resolved" and (not note or data.get("verified") is not True):
        return {"error": "Verify the source and record what was done."}
    trial = copy.copy(app)
    trial.state = copy.deepcopy(app.state)
    trial.state.setdefault("hold_reviews", {})[row["id"]] = dict(
        signature=row["signature"], status=status, owner=owner.upper(), note=note,
        updated=trial.state["settings"]["plan_time"])
    trial.log(f"{owner.upper()} · {row['id']} · {status} · {note}", row.get("partner_id", ""))
    trial.save()
    app.state = trial.state
    return {"ok": True}
