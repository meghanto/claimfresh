"""Reading free text from a driver, a partner or the coordinator.

Use the Anthropic SDK or an explicitly selected Claude Code Console profile.
The allocation itself never uses a model.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MODEL = os.environ.get("RESCUE_CLAUDE_MODEL") or "claude-opus-5-5"
STORAGE = ["Dry", "Refrigerated", "Frozen"]
USE_CONSOLE = False
_last_error = None


def _client():
    try:
        import anthropic
    except ImportError:
        return None, "The Anthropic SDK is not installed. Run: pip install anthropic"
    profile = Path.home() / ".config" / "anthropic"  # where `ant auth login` keeps a sign-in
    signed_in = (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                 or (profile.is_dir() and any(p.is_file() for p in profile.rglob("*"))))
    if not signed_in:
        return None, "No Claude sign-in found. Run `ant auth login`, or set ANTHROPIC_API_KEY"
    workspace = os.environ.get("RESCUE_WORKSPACE_ID", "").strip()
    headers = {"anthropic-workspace-id": workspace} if workspace else {}
    return anthropic.Anthropic(default_headers=headers), ""


def status():
    if USE_CONSOLE:
        why = "" if shutil.which("claude-use") and shutil.which("claude") else "Install claude-use and Claude Code"
    else:
        _, why = _client()
    return {"on": not why, "why": why or _last_error or "", "model": MODEL,
            "via": "Console" if USE_CONSOLE else "API",
            "last": "untried" if _last_error is None else ("failed" if _last_error else "ok")}


def _diagnosis(message, fallback):
    """Never return raw provider errors, which can contain submitted text."""
    text = str(message).lower()
    if "anthropic-workspace-id" in text or "not scoped to a workspace" in text:
        return "Check RESCUE_WORKSPACE_ID for an organization-wide key, or use a key scoped to one workspace"
    if any(word in text for word in ("credit balance", "billing", "insufficient credit", "out of credits")):
        return "Claude billing issue. Check the credit balance for this key's organization in Console"
    if "spend limit" in text or "spending limit" in text or "usage limit" in text:
        return "Claude usage limit reached. Check the organization and workspace limits in Console"
    if "model" in text and any(w in text for w in ("access", "not found", "unavailable", "not allowed", "not supported")):
        return "This Claude model is unavailable for this account. Check model access or set RESCUE_CLAUDE_MODEL"
    if "schema" in text or "output_config" in text:
        return "Claude rejected the structured output settings. Check model compatibility and the request schema"
    if "authentication" in text or "invalid api key" in text or "not logged in" in text:
        return "Claude rejected the sign-in. Check the selected profile or key"
    return fallback


def _console(system, user, schema):
    # Use the selected profile through its supported CLI, without reading any key.
    # The question goes via stdin, never through a shell or command-line argument.
    command = ["claude-use", "run", "console", "-p", "--tools", "", "--strict-mcp-config",
               "--disable-slash-commands", "--no-chrome", "--no-session-persistence",
               "--model", MODEL, "--effort", "low", "--output-format", "json",
               "--system-prompt", system, "--json-schema", json.dumps(schema)]
    env = {k: v for k, v in os.environ.items() if k not in
           ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL")}
    try:
        with tempfile.TemporaryDirectory() as work:
            process = subprocess.run(command, cwd=work, env=env, input=user, text=True,
                                     capture_output=True, timeout=40)
        payload = json.loads(process.stdout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("The Claude Console request timed out") from None
    except (OSError, ValueError):
        raise RuntimeError("Could not run the Claude Console profile. Check claude-use run console auth status") from None
    if process.returncode or not isinstance(payload, dict) or payload.get("is_error"):
        raise RuntimeError(_diagnosis(payload, "The Claude Console request failed. Check the console profile"))
    result = payload.get("structured_output")
    if not isinstance(result, dict):
        raise RuntimeError("Claude returned no structured answer")
    return result


def _ask(system, user, schema, *, compact=False):
    """One request, JSON back. Raises RuntimeError with a plain reason on any failure."""
    global _last_error
    try:
        answer = (_console(system, user, schema) if USE_CONSOLE
                  else _sdk(system, user, schema, compact=compact))
    except RuntimeError as error:
        _last_error = str(error)
        raise
    _last_error = ""
    return answer


def _sdk(system, user, schema, *, compact):
    client, why = _client()
    if client is None:
        raise RuntimeError(why)
    import anthropic
    request = dict(
        model=MODEL, max_tokens=2048 if compact else 16000, system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"format": {"type": "json_schema", "schema": schema}},
    )
    try:
        resp = client.with_options(timeout=30.0, max_retries=0).messages.create(**request)
    except anthropic.AuthenticationError:
        raise RuntimeError("Claude sign-in was rejected. Check the key or run `ant auth login` again")
    except anthropic.RateLimitError:
        raise RuntimeError("Claude is rate limited right now")
    except anthropic.APIStatusError as e:
        raise RuntimeError(_diagnosis(e.body, f"Claude rejected the request (HTTP {e.status_code}). Check Console request logs")) from None
    except anthropic.APIConnectionError:
        raise RuntimeError("Could not reach Claude. Check the internet connection")
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined to read this text")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise RuntimeError("Claude's answer could not be read")


# ------------------------------------------------------------------ a driver's note

KEYWORDS = [
    (("bread", "bakery", "bagel", "pastr", "donut", "roll", "bun", "tortilla", "cake"), ("Bakery", "Dry")),
    (("milk", "dairy", "yogurt", "cheese", "egg"), ("Dairy", "Refrigerated")),
    (("deli", "sandwich", "salad", "prepared", "meal", "rotisserie", "sushi"), ("Deli / prepared", "Refrigerated")),
    (("banana", "onion", "potato", "apple", "orange"), ("Produce", "Dry")),
    (("produce", "fruit", "veg", "berr", "lettuce", "greens", "tomato", "grape"), ("Produce", "Refrigerated")),
    (("frozen",), ("Frozen prepared", "Frozen")),
    (("meat", "chicken", "beef", "pork", "protein", "turkey"), ("Meat / protein", "Frozen")),
]


def _note_by_rules(text, world):
    low = text.lower()
    category, storage, word = "Bakery", "Dry", ""
    for words, pair in KEYWORDS:
        word = next((w for w in words if w in low), "")
        if word:
            category, storage = pair
            break
    count = re.search(r"(\d+)\s*(?:cases?|cs|trays?|boxes|box|crates?|flats?|racks?)", low)
    store = re.search(r"\bs-\d+\b", low)
    when = re.search(r"\b(\d{1,2})(?::(\d\d))?\s*(am|pm)\b", low)
    arrives = ""
    if when:
        h = int(when.group(1)) % 12 + (12 if when.group(3) == "pm" else 0)
        arrives = f"{h:02d}:{when.group(2) or '00'}"
    return {
        "item": f"{category.split(' /')[0].upper()} ({word})" if word else "FOOD, NOT SAID", "category": category, "storage": storage,
        "cases": int(count.group(1)) if count else 0,
        "lbs_per_case": world["case_lb"].get((category, storage), 20),
        "days_left": min(2, world["shelf_life"].get((category, storage), 2)),
        "arrives": arrives, "from_store": store.group(0).upper() if store else "",
        "unclear": "Read by keyword rules, not Claude. Check every field."
                   + ("" if count else " No case count found."),
    }


def read_note(text, world):
    """A free-text note about incoming food -> one record for staff to check."""
    cats = sorted({c for c, _ in world["categories"]})
    schema = {
        "type": "object", "additionalProperties": False,
        "required": ["item", "category", "storage", "cases", "lbs_per_case", "days_left",
                     "arrives", "from_store", "unclear"],
        "properties": {
            "item": {"type": "string", "description": "Short item name as the warehouse would write it"},
            "category": {"type": "string", "enum": cats},
            "storage": {"type": "string", "enum": STORAGE},
            "cases": {"type": "integer"},
            "lbs_per_case": {"type": "number"},
            "days_left": {"type": "integer", "description": "Whole days the food is still good for, counting today as 0"},
            "arrives": {"type": "string", "description": "24-hour HH:MM the food reaches the warehouse, or empty"},
            "from_store": {"type": "string", "description": "Store ID such as S-11 if the note gives one, or empty"},
            "unclear": {"type": "string", "description": "What the note left out or what you had to estimate, or empty"},
        },
    }
    typical = "; ".join(f"{c} ({s}): about {world['case_lb'].get((c, s), 20):.0f} lb a case, "
                        f"{world['shelf_life'].get((c, s), 3)} days at receipt" for c, s in world["categories"])
    system = (
        "You read short notes that food bank drivers and receiving staff write about donated food on its way "
        "to the warehouse. Turn the note into one record that a sourcing coordinator will check before using it. "
        "Use what the note says. Where the note gives no figure, estimate from the typical values below and say "
        "what you estimated in `unclear`, so the coordinator knows what to confirm. Grocery-store food is near "
        "its date when donated, so lean toward fewer days left. Store and partner IDs are the only identifiers "
        "you need; do not add names of people.\n\nTypical values from this warehouse's export: " + typical)
    try:
        out = _ask(system, text, schema)
        out["read_by"] = "Claude"
        return out
    except RuntimeError as e:
        out = _note_by_rules(text, world)
        out["read_by"] = "rules"
        out["claude_error"] = str(e)
        return out


# ------------------------------------------------------------------ a partner's reply

def _reply_by_rules(text, lines):
    low = text.lower()
    if re.search(r"\b(no thanks|decline|can'?t|cannot|not today|pass|unable)\b", low):
        return {"lines": [{"pallet_id": ln["pallet_id"], "cases": 0} for ln in lines], "note": text.strip()}
    n = re.search(r"\b(\d+)\b", low)
    if "half" in low:
        take = [{"pallet_id": ln["pallet_id"], "cases": ln["cases"] // 2} for ln in lines]
    elif n and not re.search(r"\b(all|everything)\b", low):
        left, take = int(n.group(1)), []
        for ln in lines:
            c = min(left, ln["cases"])
            take.append({"pallet_id": ln["pallet_id"], "cases": c})
            left -= c
    else:
        take = [{"pallet_id": ln["pallet_id"], "cases": ln["cases"]} for ln in lines]
    return {"lines": take, "note": text.strip()}


def read_reply(text, lines):
    """A partner's text or email reply -> cases accepted on each line."""
    schema = {
        "type": "object", "additionalProperties": False, "required": ["lines", "note"],
        "properties": {
            "lines": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["pallet_id", "cases"],
                "properties": {"pallet_id": {"type": "string"}, "cases": {"type": "integer"}}}},
            "note": {"type": "string", "description": "Anything staff need to know: a pickup time, a condition, a question"},
        },
    }
    offered = "\n".join(f"- {ln['pallet_id']}: {ln['cases']} cases of {ln['item']} ({ln['storage'].lower()})" for ln in lines)
    system = (
        "A food bank offered a partner agency some short-life food, and the partner replied by text or email. "
        "Work out how many cases of each offered line the partner is accepting. Return every offered line, with "
        "0 cases for anything declined, and never more cases than were offered. If the reply is a plain yes, "
        "they accept everything; a plain no means 0 on every line. Put pickup times, conditions and questions "
        "in `note` in the partner's own terms, because staff act on it.\n\nThe offer was:\n" + offered)
    try:
        out = _ask(system, text, schema)
        out["read_by"] = "Claude"
    except RuntimeError as e:
        out = _reply_by_rules(text, lines)
        out["read_by"] = "rules"
        out["claude_error"] = str(e)
    asked = {ln["pallet_id"]: ln["cases"] for ln in lines}
    got = {ln["pallet_id"]: ln["cases"] for ln in out.get("lines", []) if ln.get("pallet_id") in asked}
    out["lines"] = [{"pallet_id": k, "cases": max(0, min(v, int(got.get(k, 0))))} for k, v in asked.items()]
    return out
