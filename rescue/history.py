"""In-memory planning history. Call under the desk lock."""
import copy


DECISIONS = {"correction": "correction", "transport": "transport checks", "reply": "phone reply", "confirm": "pull approval",
             "cancel": "withdrawal", "expire": "release", "clear": "reply removal",
             "undo": "approval removal", "send": "send record", "extend": "deadline extension"}

# In a live shift these records have consequences outside the desk.  A local
# draft is deliberately absent: it can still be corrected before contact.
LIVE_BOUNDARIES = frozenset((
    "transport checks", "phone reply", "pull approval", "withdrawal", "release",
    "reply removal", "approval removal", "send record", "deadline extension",
    "partner reply", "warehouse record", "reset", "decision import", "export change",
    "truck arrival", "placement", "new order", "arrival", "order removal", "correction",
    "arrival removal", "order review",
))


def action(parts, data, app):
    if not isinstance(data, dict):
        return None
    route = "/".join(parts)
    if route == "api/decisions":
        offer = app.find(offer_id=data.get("offer"))
        if offer and offer["status"] == "draft" and data.get("action") == "cancel":
            return "draft removal"
        return DECISIONS.get(data.get("action"))
    if len(parts) == 4 and parts[0] == "api":
        if parts[1] == "offers":
            return {"message": "message edit", "record-reply": "phone reply", **DECISIONS}.get(parts[3])
        return {("pallets", "whole"): "pallet rule", ("pallets", "date"): "date edit",
                ("pallets", "manual"): "placement", ("trucks", "in"): "truck arrival",
                ("orders", "delete"): "order removal", ("incoming", "delete"): "arrival removal",
                ("offer", "respond"): "partner reply"}.get((parts[1], parts[3]))
    if route == "api/settings" and {"plan_time", "follow_clock", "set_now"}.intersection(data):
        return "clock change"
    return {"api/offers": "draft", "api/allocation": "quantity edit", "api/surplus": "partner limit",
            "api/settings": "planning limits", "api/orders": "new order", "api/incoming": "arrival",
            "api/holds": "order review", "api/fulfillment": "warehouse record", "api/reset": "reset",
            "api/handoff/apply": "decision import", "api/exports/apply": "export change"}.get(route)


def snapshot(app):
    return copy.deepcopy(app.state), app.data_dir, app.today, app.seen


class History:
    def __init__(self):
        self.version = None
        self.undo, self.redo = [], []
        self.boundary = ""

    def sync(self, app):
        version = app.state["version"]
        if self.version != version:
            # Automatic clock ticks do not constitute edits. A changed source file does.
            if (self.version is None or getattr(app, "clock_end", None) != version
                    or self.version < getattr(app, "clock_base", version)):
                self.undo.clear()
                self.redo.clear()
            self.version = version
        return {"version": version, "undo": self.undo[-1][0] if self.undo else "",
                "redo": self.redo[-1][0] if self.redo else "", "boundary": self.boundary}

    def record(self, before, label, app):
        self.version = app.state["version"]
        if app.state.get("live") and label in LIVE_BOUNDARIES:
            self.undo.clear()
            self.redo.clear()
            self.boundary = label
            return
        self.undo.append((label, before))
        del self.undo[:-60]
        self.redo.clear()
        self.boundary = ""

    def move(self, data, app):
        self.sync(app)
        direction = data.get("direction")
        source, dest = (self.undo, self.redo) if direction == "undo" else (self.redo, self.undo)
        if (direction not in ("undo", "redo") or not source or data.get("version") != self.version):
            message = ("A live handoff was recorded. Start a new correction from the current plan."
                       if app.state.get("live") and self.boundary else
                       "The plan changed. Review the latest record before editing.")
            return {"error": message, "boundary": self.boundary}
        label, (previous, folder, day, stamps) = source[-1]
        current = app.state
        trial = copy.copy(app)
        trial.state = copy.deepcopy(previous)
        # Never reuse identifiers or repeat a queued request after undo.
        trial.state["seq"] = max(previous["seq"], current["seq"])
        for key in ("version", "receipts"):
            if key in current:
                trial.state[key] = current[key]
        trial.state["log"] = list(current["log"])
        if label == "reset" and direction == "undo" and current["log"][:len(previous["log"])] != previous["log"]:
            trial.state["log"] = previous["log"] + trial.state["log"]
        if trial.state["settings"]["follow_clock"]:
            trial.state["settings"]["plan_time"] = app.local_time()
        if folder != app.data_dir or day != app.today:
            trial.data_dir, trial.today = folder, day
            if trial.stamps() != stamps:
                return {"error": "The original export files changed. Reload the source before restoring."}
            trial.load_exports()
        else:
            trial.world = dict(app.world)
            trial.compose_trips()
        trial.log(f"{direction.title()} · {label}")
        trial.save()
        dest.append((label, snapshot(app)))
        source.pop()
        app.__dict__.update(trial.__dict__)
        self.version = app.state["version"]
        return self.sync(app)
