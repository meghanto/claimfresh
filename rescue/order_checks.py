"""Evidence-based current-day checks for existing partner orders.

The checks deliberately avoid inferring completed warehouse work from blanks.
They point staff to the source order and delivery sheet and never change either.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from datetime import date
from pathlib import Path


FREEZER_RESTRICTION = re.compile(
    r"\b(?:no|without|full|don't|dont|cannot|can't)\b[^.]{0,48}\bfreezer\b|"
    r"\bfreezer\b[^.]{0,48}\b(?:no|full|don't|dont|cannot|can't)\b", re.I)
CLOSED = frozenset(("cancelled", "closed"))


def _rows(path):
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError:
        return []


def _number(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def _minutes(value):
    try:
        hour, minute = (value or "").strip().split(":", 1)
        return int(hour) * 60 + int(minute)
    except (ValueError, AttributeError):
        return None


def _window(value):
    try:
        start, end = (value or "").split("-", 1)
        return _minutes(start), _minutes(end)
    except ValueError:
        return None, None


def _frozen_evidence(lines):
    """Return explicit frozen-line evidence and whether it blocks a new placement."""
    reasons, evidence, cases, blocking = [], [], 0, False
    for line in lines:
        if (line.get("storage") or "").strip().lower() != "frozen":
            continue
        label = line.get("description") or line.get("item_code") or "Frozen line"
        picked, released, ordered = (_number(line.get(key)) for key in
                                    ("cases_picked", "cases_released", "cases_ordered"))
        if picked is not None and picked > 0:
            evidence.append(f"{label}: {picked} frozen cases picked")
            reasons.append("Frozen cases were picked despite the freezer restriction.")
            cases += picked
            blocking = True
        elif released is not None and released > 0:
            evidence.append(f"{label}: {released} frozen cases released")
            reasons.append("Frozen cases were released despite the freezer restriction.")
            cases += released
            blocking = True
        elif released is None and ordered is not None and ordered > 0:
            evidence.append(f"{label}: {ordered} frozen cases ordered; release outcome blank")
            reasons.append("A frozen line is still processing. Verify its release or pick status before the truck.")
        elif released == 0:
            evidence.append(f"{label}: 0 frozen cases released")
    return reasons, evidence, cases, blocking


def build(data_dir, today):
    """Return checks for orders scheduled today, derived only from export fields."""
    directory = Path(data_dir)
    day = today.isoformat() if isinstance(today, date) else str(today)
    lines_by_order, sheets_by_order = defaultdict(list), defaultdict(list)
    for line in _rows(directory / "p3_order_lines.csv"):
        if line.get("order_no"):
            lines_by_order[line["order_no"]].append(line)
    for sheet in _rows(directory / "p3_delivery_sheets.csv"):
        if sheet.get("date") == day and sheet.get("order_no"):
            sheets_by_order[sheet["order_no"]].append(sheet)

    checks = []
    for order in _rows(directory / "p3_orders.csv"):
        if order.get("requested_date") != day or (order.get("status") or "").strip().lower() in CLOSED:
            continue
        order_no = order.get("order_no", "")
        if not order_no:
            continue
        comment = (order.get("comment_box") or "").strip()
        if not FREEZER_RESTRICTION.search(comment):
            continue
        reasons, evidence, cases, blocking = _frozen_evidence(lines_by_order[order_no])
        if not reasons:
            continue
        # Checkout time is a partner preference. The data documentation says drivers do
        # not use it, so it adds context to an existing freezer review and never creates one.
        chosen = _minutes(order.get("time_partner_chose"))
        for sheet in sheets_by_order[order_no]:
            start, end = _window(sheet.get("window_given"))
            if chosen is not None and start is not None and end is not None and not start <= chosen <= end:
                evidence.append(f"Partner chose {order['time_partner_chose']}; driver window is {sheet['window_given']}")
        checks.append({
            "id": "order:" + order_no, "kind": "order", "order_no": order_no,
            "partner_id": order.get("partner_id", ""), "title": f"Review existing order {order_no}",
            "detail": " ".join(dict.fromkeys(reasons)),
            "action": "Ask the warehouse whether the food has left. Confirm freezer space with the partner or arrange a substitution in Primarius.",
            "comment": comment, "lines": list(dict.fromkeys(evidence)),
            "reasons": list(dict.fromkeys(reasons)), "cases": cases,
            "storage": "Frozen", "location": "", "blocking": blocking,
        })
    return sorted(checks, key=lambda row: (row["order_no"], row["partner_id"]))
