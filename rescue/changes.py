"""Current-day order line differences for coordinator review.

The data describes warehouse processing.  It does not prove that a partner was
notified, so that field remains an explicit value from the export.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date
from pathlib import Path


def _rows(path):
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError:
        return []


def _quantity(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def _change(line):
    """Return an explicit change class, preserving blank outcomes as unknown."""
    result = (line.get("line_result") or "").strip().lower()
    ordered = _quantity(line.get("cases_ordered"))
    released = _quantity(line.get("cases_released"))
    picked = _quantity(line.get("cases_picked"))
    final = picked if picked is not None else released
    if result.startswith("added"):
        return "added", final, "Added by warehouse from a comment"
    if result == "removed":
        return "removed", final, "Removed during warehouse processing"
    if result == "reduced":
        return "reduced", final, "Reduced during warehouse processing"
    if result == "short at pick":
        return "short", final, "Short at pick"
    if ordered is not None and final is not None and ordered != final:
        return ("removed" if final == 0 else "reduced"), final, "Quantity changed during warehouse processing"
    return None


def build(data_dir, today):
    """Return changed order lines only for the planning date, indexed by order."""
    day = today.isoformat() if isinstance(today, date) else str(today)
    directory = Path(data_dir)
    orders = {row.get("order_no", ""): row for row in _rows(directory / "p3_orders.csv")
              if row.get("requested_date") == day and row.get("order_no")}
    grouped = defaultdict(list)
    for line in _rows(directory / "p3_order_lines.csv"):
        order_no = line.get("order_no", "")
        parsed = _change(line)
        if order_no not in orders or parsed is None:
            continue
        kind, final, label = parsed
        grouped[order_no].append({
            "item": line.get("description") or line.get("item_code") or "Unnamed line",
            "storage": line.get("storage", ""), "kind": kind, "label": label,
            "ordered": _quantity(line.get("cases_ordered")),
            "released": _quantity(line.get("cases_released")),
            "picked": _quantity(line.get("cases_picked")), "final": final,
            "reason": line.get("removal_reason", "").strip(),
            "partner_told": line.get("partner_told_before_truck", "").strip() or "not known",
        })
    output = {}
    for order_no, lines in grouped.items():
        order = orders[order_no]
        kinds = {line["kind"] for line in lines}
        output[order_no] = {
            "order_no": order_no, "partner_id": order.get("partner_id", ""),
            "status": order.get("status", ""), "lines": lines,
            "summary": f"{len(lines)} changed line{'s' if len(lines) != 1 else ''}",
            "has_addition": "added" in kinds,
            "notification": sorted({line["partner_told"] for line in lines}),
        }
    return output
