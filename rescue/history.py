"""Short, tab-owned edit history. Call only under the shared desk lock."""
import copy


def action(parts, data, app):
    if not isinstance(data, dict):
        return None
    route = "/".join(parts)
    if route == "api/decisions":
        offer = app.find(offer_id=data.get("offer"))
        if offer and offer["status"] == "draft" and data.get("action") == "cancel":
            return "draft removal"
        return {"transport": "transport checks", "reply": "phone reply",
                "confirm": "pull approval"}.get(data.get("action"))
    if len(parts) == 4 and parts[0] == "api":
        return {("pallets", "whole"): "pallet rule", ("pallets", "date"): "date edit",
                ("orders", "delete"): "order removal", ("incoming", "delete"): "arrival removal",
                ("offers", "message"): "message edit"}.get((parts[1], parts[3]))
    if route == "api/settings" and ("plan_time" in data or "follow_clock" in data):
        return None
    return {"api/offers": "draft", "api/allocation": "quantity edit", "api/surplus": "partner limit",
            "api/settings": "planning limits", "api/orders": "new order", "api/incoming": "arrival",
            "api/holds": "order review"}.get(route)


class History:
    def __init__(self):
        self.owner = self.version = None
        self.undo, self.redo = [], []

    def record(self, owner, before, label, app):
        if self.owner != owner or self.version != before["version"]:
            self.undo.clear()
        self.owner, self.version = owner, app.state["version"]
        self.undo.append((label, before))
        del self.undo[:-15]
        self.redo.clear()
        return self.describe()

    def describe(self):
        return {"version": self.version, "undo": self.undo[-1][0] if self.undo else "",
                "redo": self.redo[-1][0] if self.redo else ""}

    def move(self, owner, data, app):
        direction = data.get("direction")
        source, dest = (self.undo, self.redo) if direction == "undo" else (self.redo, self.undo)
        if (not owner or owner != self.owner or direction not in ("undo", "redo") or not source
                or self.version != app.state["version"] or data.get("version") != self.version):
            return {"error": "The desk changed. Review the latest record before editing."}
        label, previous = source[-1]
        current = app.state
        restored = copy.deepcopy(previous)
        # Never rewind the audit log, request receipts or identifiers.
        for key in ("version", "seq", "log", "receipts"):
            if key in current:
                restored[key] = copy.deepcopy(current[key])
        app.state = restored
        try:
            app.compose_trips()
            app.log(f"{direction.title()} · {label}")
            app.save()
        except Exception:
            app.state = current
            app.compose_trips()
            raise
        source.pop()
        dest.append((label, current))
        self.version = app.state["version"]
        return self.describe()
