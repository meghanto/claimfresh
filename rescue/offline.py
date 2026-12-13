"""Portable ClaimFresh desk. The generated HTML makes no network requests."""
from __future__ import annotations

import html
import hashlib
import json
from datetime import datetime
from pathlib import Path


def _offer_id(offer, proposed):
    return offer.get("id") or ("proposal:" + offer["partner_id"] if proposed else "")


def snapshot(view, plan_id=""):
    offers = []
    drafts = {d["partner_id"]: d for d in view.get("drafts", [])}
    racks = {p["id"]: p["location"] for p in view["pallets"]}
    for proposed, source in ((True, view.get("proposed", [])), (False, view.get("offers", []))):
        for offer in source:
            if not proposed and offer.get("id") in view.get("fulfillment_started", []):
                continue  # A new snapshot must not issue a second warehouse pull.
            if offer.get("order_hold") or offer.get("past_cutoff") or offer.get("status") in ("cancelled", "expired", "declined"):
                continue
            draft = drafts.get(offer["partner_id"], {})
            offers.append({
                "id": _offer_id(offer, proposed), "partner_id": offer["partner_id"],
                "label": offer.get("label", ""), "town": offer.get("town", ""),
                "status": offer.get("status", "draft" if proposed else "sent"),
                "offline_editable": proposed,
                "respond_by": offer.get("respond_by") or offer.get("proposed_deadline") or offer.get("answer_by", ""),
                "trip": offer.get("trip_text") or offer.get("trip", {}).get("text", ""),
                "why": offer.get("why", []),
                "message": "\n\n".join(draft[k] for k in ("english", "spanish") if k in draft),
                "lines": [dict({k: line.get(k) for k in ("pallet_id", "item", "storage", "cases",
                                                     "accepted", "use_by", "can_split")}, rack=racks.get(line["pallet_id"], ""))
                          for line in offer.get("lines", [])],
            })
    checks = [{k: pallet.get(k) for k in ("id", "item", "location", "storage",
                                           "promised", "free", "date_assessment", "notes")}
              for pallet in view.get("checks", [])]
    fingerprint = hashlib.sha256(json.dumps(offers, sort_keys=True).encode()).hexdigest()[:20]
    return {"format": "claimfresh_offline_v1", "day": view.get("export_day", ""),
            "plan_id": plan_id or view.get("plan_id", ""), "fingerprint": fingerprint,
            "title_day": view.get("today", ""), "created": datetime.now().isoformat(timespec="minutes"),
            "offers": offers, "checks": checks,
            "notice": "Offline snapshot. It cannot send or reserve food. For a suggestion, record a manual send first, then a reply. Current shared offers are read-only here. Import on the same plan before the shown reply deadline."}


CSS = """
:root{--ink:#13384c;--green:#176343;--line:#aebfc8}*{box-sizing:border-box}
body{margin:0;background:#f5f6f2;color:var(--ink);font:16px system-ui,sans-serif}header{background:var(--ink);color:white;padding:14px max(16px,calc((100vw - 1100px)/2));display:flex;gap:12px;flex-wrap:wrap}header h1{font-size:20px;margin:0}nav{padding:9px max(16px,calc((100vw - 1100px)/2));background:white;border-bottom:2px solid var(--line);display:flex;gap:7px;flex-wrap:wrap}main{max-width:1100px;margin:18px auto;padding:0 16px}.grid{display:grid;grid-template-columns:300px 1fr;gap:14px}.card,.list,table{background:white;border:1px solid var(--line);border-radius:9px}.card{padding:15px}.list button{display:block;width:100%;text-align:left;border:0;border-bottom:1px solid var(--line);border-radius:0}button,.button{font:inherit;padding:7px 10px;border:2px solid var(--ink);color:var(--ink);background:white;border-radius:7px;cursor:pointer;text-decoration:none}.primary{background:var(--green);border-color:var(--green);color:white}.on{background:#dcebe4}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.push{margin-left:auto}.small{font-size:13px;color:#46606d}.notice{background:#fff5d8;border-left:5px solid #bd7800;padding:10px;margin:10px 0}.tag{padding:2px 7px;background:#e5eff4;border-radius:6px}table{width:100%;border-collapse:collapse}th,td{padding:8px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}th{background:#e8f0f3}input,textarea{font:inherit;padding:6px;max-width:100%}textarea{width:100%;min-height:90px}.draft{white-space:pre-wrap;background:#f3f6f7;padding:10px}.hidden{display:none}@media(max-width:700px){.grid{grid-template-columns:1fr}}@media print{header,nav,.noprint{display:none}main{max-width:none;margin:0}.card,table{box-shadow:none}}
"""


JS = (Path(__file__).parent / "static" / "offline.js").read_text(encoding="utf-8")


def render(data):
    title = html.escape("ClaimFresh offline desk · " + data["title_day"])
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>" + title + "</title><style>" + CSS + "</style><header><div><h1>ClaimFresh · Offline desk</h1><small>" + html.escape(data["title_day"]) + " · snapshot " + html.escape(data["created"]) + "</small></div><span class=\"push tag\">No network · no automatic sends</span></header><nav id=\"nav\"></nav><main id=\"app\"></main><script id=\"claimfresh-data\" type=\"application/json\">" + blob + "</script><script>" + JS + "</script></html>"


def write(view, path):
    path = Path(path)
    path.write_text(render(snapshot(view)), encoding="utf-8")
    return path
