"""Validate and stage a replacement set of ClaimFresh CSV exports.

This module intentionally has no dependency on the web server.  A caller can
show the returned summary, build a preview from ``StagedExports.directory``,
and swap to it only after staff explicitly confirm.  The active data directory
is never changed by this module.
"""
from __future__ import annotations

import csv
import copy
import hashlib
import hmac
import io
import json
import secrets
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path


MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ROWS = 100_000
_PREVIEW_KEY = secrets.token_bytes(32)


@dataclass(frozen=True)
class ExportSpec:
    filename: str
    required: frozenset[str]
    key: str


SPECS = (
    ExportSpec("p1_inventory_on_hand.csv", frozenset(("pallet_id", "item_description", "storage",
               "cases_on_hand", "lbs", "location", "cases_on_open_orders")), "inventory"),
    ExportSpec("shared_partners.csv", frozenset(("partner_id", "gets_food_by",
               "has_cooler", "has_freezer")), "partners"),
    ExportSpec("shared_distribution_calendar.csv", frozenset(("date", "partner_id",
               "distribution_type", "expected_households", "cancelled")), "calendar"),
    ExportSpec("p3_orders.csv", frozenset(("order_no", "partner_id", "requested_date",
               "delivery_or_pickup", "status")), "orders"),
    ExportSpec("p3_delivery_sheets.csv", frozenset(("date", "stop_type", "who", "order_no",
               "window_given")), "delivery sheets"),
    ExportSpec("p1_store_pickups_week.csv", frozenset(("pickup_date", "store_id", "collected_by",
               "category_as_entered", "pounds")), "store pickups"),
)
ORDER_LINES = ExportSpec("p3_order_lines.csv", frozenset(("order_no", "line_result")), "order lines")


class RefreshError(ValueError):
    """A set of uploads cannot safely become a ClaimFresh planning export."""


@dataclass(frozen=True)
class ExportSummary:
    filename: str
    kind: str
    rows: int


@dataclass(frozen=True)
class StagedExports:
    """A complete, isolated set of exports awaiting a staff confirmation."""

    directory: Path
    exports: tuple[ExportSummary, ...]
    planning_date: date

    def discard(self) -> None:
        """Remove this isolated staging directory after a preview is rejected."""
        shutil.rmtree(self.directory, ignore_errors=True)


def _read_upload(name: str, content: bytes) -> tuple[set[str], list[dict[str, str]], bytes]:
    if not isinstance(content, bytes) or not content:
        raise RefreshError(f"{name}: file is empty")
    if len(content) > MAX_FILE_BYTES:
        raise RefreshError(f"{name}: file exceeds the 20 MB limit")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise RefreshError(f"{name}: use a UTF-8 CSV export") from None
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        names = reader.fieldnames or []
        headers = set(names)
        if len(names) != len(headers) or any(not h or h.strip() != h for h in names):
            raise RefreshError(f"{name}: check for duplicate, blank or padded column names")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise RefreshError(f"{name}: a row does not match the column count")
            if len(rows) >= MAX_ROWS:
                raise RefreshError(f"{name}: more than {MAX_ROWS:,} rows")
            rows.append(row)
    except csv.Error:
        raise RefreshError(f"{name}: invalid CSV") from None
    if not headers:
        raise RefreshError(f"{name}: header row is missing")
    return headers, rows, text.encode("utf-8")


def _which_spec(headers: set[str]) -> ExportSpec:
    matches = [spec for spec in (*SPECS, ORDER_LINES) if spec.required <= headers]
    if len(matches) != 1:
        kinds = ", ".join(spec.key for spec in matches) or "no ClaimFresh export"
        raise RefreshError(f"Could not identify this CSV from its columns ({kinds})")
    return matches[0]


def _date(value: str, filename: str) -> date:
    try:
        return date.fromisoformat(value[:10])
    except (TypeError, ValueError):
        raise RefreshError(f"{filename}: expected YYYY-MM-DD dates") from None


def _validate_rows(spec: ExportSpec, rows: list[dict[str, str]]) -> date | None:
    if not rows:
        raise RefreshError(f"{spec.filename}: export has no data rows")
    if spec.key == "inventory":
        ids = [row.get("pallet_id", "").strip() for row in rows]
        if not all(ids) or len(ids) != len(set(ids)):
            raise RefreshError("inventory: pallet IDs must be present and unique")
        for row in rows:
            try:
                on_hand = float(row.get("cases_on_hand", ""))
                promised = float(row.get("cases_on_open_orders", "") or 0)
            except ValueError:
                raise RefreshError("inventory: cases must be numbers") from None
            if on_hand < 0 or promised < 0:
                raise RefreshError("inventory: cases cannot be negative")
            if not on_hand.is_integer() or not promised.is_integer() or promised > on_hand:
                raise RefreshError("inventory: use whole, nonnegative counts with commitments no higher than stock")
        received = [row.get("received_date", "") for row in rows if row.get("received_date", "")]
        return max((_date(value, "inventory") for value in received), default=None)
    if spec.key == "calendar":
        dates = [_date(row.get("date", ""), "distribution calendar") for row in rows]
        if not all(row.get("partner_id", "").strip() for row in rows):
            raise RefreshError("distribution calendar: partner IDs must be present")
        return max(dates)
    if spec.key == "partners":
        ids = [row["partner_id"].strip() for row in rows]
        if not all(ids) or len(ids) != len(set(ids)):
            raise RefreshError("partners: partner IDs must be present and unique")
    return None


def stage_uploads(uploads: list[tuple[str, bytes]], parent: str | Path | None = None) -> StagedExports:
    """Accept either six-file set, or all seven exports together.

    ``uploads`` may arrive in any filename order.  Files are classified solely
    by columns.  The returned directory is a new temporary directory and the
    current planning data remains untouched.
    """
    found: dict[str, tuple[ExportSpec, bytes, list[dict[str, str]]]] = {}
    for name, content in uploads:
        headers, rows, normalized = _read_upload(name, content)
        spec = _which_spec(headers)
        if spec.filename in found:
            raise RefreshError(f"Two files look like the {spec.key} export")
        found[spec.filename] = spec, normalized, rows
    specs = [s for s in (*SPECS, ORDER_LINES) if s.filename in found]
    missing = [spec.key for spec in SPECS[:5] if spec.filename not in found]
    if not any(s.filename in found for s in (SPECS[-1], ORDER_LINES)):
        missing.append("store pickups or order lines")
    if missing:
        raise RefreshError("Missing required exports: " + ", ".join(missing))

    dates: dict[str, date | None] = {}
    for filename, (spec, _content, rows) in found.items():
        dates[filename] = _validate_rows(spec, rows)
    for spec in specs:
        rows = found[spec.filename][2]
        if spec.key == "inventory":
            required = {"date_on_label", "item_code", "category", "received_date", "donation_date_on_record"}
            if not required.issubset(rows[0]):
                raise RefreshError("Missing inventory columns: " + ", ".join(sorted(required - rows[0].keys())))
            for row in rows:
                if row["storage"] not in ("Dry", "Refrigerated", "Frozen"):
                    raise RefreshError("inventory: check the storage type on each row")
                if row["date_on_label"]:
                    _date(row["date_on_label"], "inventory label")
    inventory_day = dates["p1_inventory_on_hand.csv"]
    calendar_day = dates["shared_distribution_calendar.csv"]
    if inventory_day is None:
        raise RefreshError("inventory: received_date is required to identify the planning day")
    if calendar_day is None or calendar_day < inventory_day:
        raise RefreshError("distribution calendar does not cover the inventory export date")

    root = Path(tempfile.mkdtemp(prefix="claimfresh-exports-", dir=parent))
    try:
        summaries = []
        for spec in specs:
            _spec, content, rows = found[spec.filename]
            (root / spec.filename).write_bytes(content)
            summaries.append(ExportSummary(spec.filename, spec.key, len(rows)))
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return StagedExports(root, tuple(summaries), inventory_day)


def reconcile(app, candidate, added, protected, choices, blockers):
    """Only retire a local record after staff identify its new export counterpart."""
    rows, used, retired = [], set(), set()
    old_orders = {t["order_no"] for trips in app.base_trips.values() for t in trips}
    for kind in ("incoming", "orders"):
        for local in app.state[kind]:
            key = local["id"]
            matches = {}
            if kind == "incoming":
                label = f'{key} · {local["item"]} · {local["on_hand"]} cases · {local["storage"]}'
                if key not in protected:
                    for p in added:
                        if (p["storage"], p["category"], p["on_hand"]) == (
                                local["storage"], local["category"], local["on_hand"]):
                            matches[p["id"]] = f'{p["id"]} · {p["item"]} · {p["location"]} · {p["received"]}'
                else:
                    label += " · Local decisions attached. Keep only if absent from the export."
            else:
                pid = local["partner_id"]
                label = f'{key} · {pid} · {local["kind"]} · {local["day"]} {local["time"]}'
                if pid not in candidate.world["partners"]:
                    blockers.append(f"{pid} has a local order but is missing from the partner export.")
                for trip in candidate.base_trips.get(pid, []):
                    number = trip["order_no"]
                    if (number and number not in old_orders and trip["kind"] == local["kind"]
                            and trip["day"].isoformat() == local["day"]):
                        matches[number] = f'{number} · {pid} · {trip["time"]} · {trip["status"]}'
            rows.append({"id": key, "label": label, "matches": matches})
            target = choices.get(key)
            if target == "keep":
                continue
            if not target:
                continue
            if target not in matches or target in used:
                raise RefreshError("Choose a different eligible export record for each local entry.")
            used.add(target)
            retired.add(key)
            candidate.log(f"Staff matched {label} to {target}. The export now supplies this record.")
        candidate.state[kind] = [r for r in candidate.state[kind] if r["id"] not in retired]
    if set(choices) - {r["id"] for r in rows}:
        raise RefreshError("Local entries changed. Check the exports again.")
    if any(not choices.get(r["id"]) for r in rows):
        blockers.append("Review every local entry below, then check the exports again.")
    candidate.compose_trips()
    return rows


def update_plan(app, payload, *, apply=False):
    """Rebuild from the exact previewed bytes under the app lock. Keep source exports intact."""
    app.keep_up()
    if not isinstance(payload, dict) or payload.get("version") != app.state["version"]:
        raise RefreshError("The plan changed. Preview the exports again.")
    restoring = payload.get("restore_sample") is True
    if restoring:
        if app.data_dir == app.original_data_dir:
            raise RefreshError("The sample exports are already active.")
        original_names = [spec.filename for spec in (*SPECS, ORDER_LINES)
                          if (app.original_data_dir / spec.filename).is_file()]
        try:
            uploads = [(name, (app.original_data_dir / name).read_bytes()) for name in original_names]
        except OSError:
            raise RefreshError("The original sample exports are unavailable.") from None
    else:
        files = payload.get("files")
        if not isinstance(files, list) or len(files) not in (6, 7):
            raise RefreshError("Choose the five core exports plus order lines, store pickups or both.")
        try:
            uploads = [(f["name"], f["text"].encode("utf-8")) for f in files]
        except (KeyError, TypeError, AttributeError, UnicodeError):
            raise RefreshError("Choose UTF-8 CSV files.") from None
    staged = stage_uploads(uploads, parent=app.state_path.parent)
    keep = False
    try:
        day = date.fromisoformat(payload.get("day") or staged.planning_date.isoformat())
        exported_at = ""
        if app.state.get("live"):
            from datetime import datetime
            exported_at = payload.get("exported_at")
            try:
                generated = datetime.strptime(exported_at, "%Y-%m-%dT%H:%M")
            except (TypeError, ValueError):
                raise RefreshError("Enter when Primarius produced the inventory export in Houston time.") from None
            day = generated.date()
            if restoring or day.isoformat() != app.local_day() or generated.strftime("%H:%M") > app.local_time():
                raise RefreshError("Live needs a current Houston export. Check the date and time against Primarius.")
        if day < staged.planning_date:
            raise RefreshError("The planning date precedes the latest inventory receipt.")
        with (staged.directory / "shared_distribution_calendar.csv").open(newline="") as calendar:
            dates = [_date(row["date"], "distribution calendar") for row in csv.DictReader(calendar)]
        if not min(dates) <= day <= max(dates):
            raise RefreshError("Choose a planning date within the distribution calendar.")
        choices = payload.get("choices", {})
        if not isinstance(choices, dict) or not all(isinstance(v, str) for v in choices.values()):
            raise RefreshError("Review the local entries again.")
        digest = hmac.new(_PREVIEW_KEY, digestmod=hashlib.sha256)
        digest.update(b"restore-sample" if restoring else b"uploaded-exports")
        digest.update(json.dumps(choices, sort_keys=True).encode())
        digest.update(exported_at.encode())
        digest.update(f"{app.state['version']}:{day}".encode())
        for spec in staged.exports:
            digest.update(spec.filename.encode())
            digest.update(hashlib.sha256((staged.directory / spec.filename).read_bytes()).digest())
        token = digest.hexdigest()
        if apply and not secrets.compare_digest(str(payload.get("token", "")), token):
            raise RefreshError("These files or dates changed. Preview them again.")
        candidate = copy.copy(app)
        candidate.state = copy.deepcopy(app.state)
        candidate.data_dir, candidate.today = staged.directory, day.isoformat()
        candidate.load_exports()
        old = {p["id"]: p for p in app.world["pallets"]}
        new = {p["id"]: p for p in candidate.world["pallets"]}
        changed = {pid for pid in old.keys() | new.keys() if old.get(pid) != new.get(pid)}
        blockers = []
        state = app.state
        if day != app.world["today"] and any(state[k] for k in
                ("offers", "orders", "incoming", "manual", "dates", "locks", "rolled")):
            blockers.append("A different planning day needs a separate state file. Keep today’s records intact.")
        if new.keys() & {p["id"] for p in state["incoming"]}:
            blockers.append("An export ID conflicts with a local arrival ID. Verify the pallet identifiers.")
        protected = app.protected_pallets()
        reviews = reconcile(app, candidate, [p for k, p in new.items() if k not in old],
                            protected, choices, blockers)
        if changed & protected:
            blockers.append("Review changed pallets with local decisions: " + ", ".join(sorted(changed & protected)[:12]))
        for offer in state["offers"]:
            pid = offer["partner_id"]
            if pid not in candidate.world["partners"]:
                blockers.append(f"{pid} has a recorded offer but is missing from the new export.")
            elif offer["status"] in ("draft", "sent", "accepted", "confirmed") and any(
                    app.world[key].get(pid) != candidate.world[key].get(pid)
                    for key in ("partners", "dists", "trips")):
                blockers.append(f"Reconcile the changed schedule or capacity for {pid} before refreshing.")
        if not blockers:
            view = candidate.view()
            if view["lock_errors"]:
                blockers.append("Review locked quantities before refreshing the plan.")
        if not apply:
            return {"day": day.isoformat(), "exports": [vars(s) for s in staged.exports],
                    "pallets": len(new), "cases": sum(p["free"] for p in new.values()),
                    "changes": [f"{len(new.keys()-old.keys())} new, {len(old.keys()-new.keys())} removed, "
                                f"{len(changed & old.keys() & new.keys())} updated pallets.",
                    ("The bundled sample exports will replace the uploaded copy. " if restoring else "")
                    + "Existing offers and staff decisions stay in place. Unsent proposals are recalculated."],
                    "reviews": reviews, "blockers": blockers, "token": token if not blockers else ""}
        if blockers:
            raise RefreshError(blockers[0])
        if restoring:
            candidate.data_dir, candidate.today = app.original_data_dir, day.isoformat()
            candidate.load_exports()
            candidate.state.pop("snapshot", None)
        else:
            candidate.state["snapshot"] = {"folder": staged.directory.name, "day": day.isoformat()}
        candidate.log(f"Staff {'restored the sample' if restoring else 'applied'} {len(staged.exports)} CSV exports for {day}. {len(changed)} pallets changed.")
        import freshness
        freshness.record_import(candidate, exported_at)
        candidate.save()
        keep = not restoring
        app.__dict__.update(candidate.__dict__)
        return {"ok": True}
    except RefreshError:
        raise
    except (KeyError, ValueError, TypeError, IndexError, OverflowError, AttributeError):
        raise RefreshError("Check the export columns, dates, IDs and quantities. No changes were applied.") from None
    finally:
        if not keep:
            staged.discard()
