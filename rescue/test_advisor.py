"""Offline tests. No API credential, running server or saved demo state needed."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import advisor
import claude_help
from app import App, Handler

DATA = Path(__file__).resolve().parent.parent / "data"


def parsed(action, **kwargs):
    defaults = {"string": "", "boolean": False, "number": 0, "integer": 0}
    query = {k: defaults[field["type"]] for k, field in advisor.FIELDS.items()}
    return dict(query, action=action, max_cases=-1, days_left=-1) | kwargs


class AdvisorTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, claude_help, "_last_error", claude_help._last_error)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = App(DATA, Path(temp.name) / "state.json")

    def test_no_api_key_keeps_personal_credentials_out_of_planner(self):
        for key in ("", "   "):
            with patch.dict("os.environ", {"ANTHROPIC_AUTH_TOKEN": "personal",
                                           "ANTHROPIC_API_KEY": key}, clear=True):
                self.assertFalse(claude_help.status()["on"])
                answer = advisor.answer(self.app, "Briefing")
                self.assertEqual(answer["source"], "Local planner")
                self.assertNotIn("personal", str(answer))

    def test_api_diagnostics_do_not_echo_raw_error_text(self):
        for problem, hint in [("missing anthropic-workspace-id", "RESCUE_WORKSPACE_ID"),
                              ("credit balance too low", "billing"), ("invalid schema", "schema"),
                              ("model not found", "model"), ("unknown reason", "HTTP 400")]:
            message = claude_help._diagnosis({"error": {"message": problem + " PRIVATE"}}, "HTTP 400")
            self.assertIn(hint, message)
            self.assertNotIn("PRIVATE", message)

    def test_local_questions_never_change_the_plan(self):
        before = copy.deepcopy(self.app.state)
        with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
            for question, expected in [
                ("What needs my attention first?", "431"),
                ("What could prevent placement?", "0 cases"),
                ("What if partners cannot make extra trips today?", "397"),
                ("Why P-040?", "8:30 AM"),
                ("What if P-040 declines?", "431"),
                ("Explain PID487623", "PID487623"),
            ]:
                answer = advisor.answer(self.app, question)
                self.assertEqual("Local planner", answer["source"])
                self.assertIn(expected, json.dumps(answer))
            with self.assertRaises(ValueError):
                advisor.answer(self.app, "Send everything")
        self.assertEqual(before, self.app.state)
        self.assertFalse(self.app.state_path.exists())

    def test_local_surplus_change_returns_preview_without_mutation(self):
        before = copy.deepcopy(self.app.state)
        with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
            result = advisor.answer(self.app, "Set P-040 to 100 lb")
        self.assertEqual(result["change"], {"partner_id": "P-040", "pounds": 100})
        self.assertIn("11 → 4", result["facts"][0])
        self.assertEqual(before, self.app.state)
        self.assertFalse(self.app.state_path.exists())

    def test_limit_changes_preserve_sent_accepted_and_confirmed_cases(self):
        app = self.app
        offer = app.approve("P-040", "http://x")
        self.assertTrue(app.mark_sent(offer, "email"))
        for status, limit in [("sent", 90), ("accepted", 80), ("confirmed", 60)]:
            if status == "accepted":
                self.assertTrue(app.respond(offer, offer["lines"]))
            if status == "confirmed":
                self.assertTrue(app.confirm_transport(offer, True, True))
                self.assertTrue(app.set_status(offer, "confirmed"))
            original = copy.deepcopy(app.state)
            sheet = app.view()["sheet"]
            with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
                result = advisor.answer(app, f"Set P-040 to {limit} lb")
            self.assertEqual(original, app.state)
            self.assertIn("already reserved", str(result["facts"]))
            self.assertIsNone(app.set_surplus("P-040", limit, result["version"]))
            self.assertEqual(original["offers"], app.state["offers"])
            self.assertEqual(sheet, app.view()["sheet"])
            self.assertFalse(any(o["partner_id"] == "P-040" for o in app.view()["proposed"]))
        self.assertIsNone(app.set_surplus("P-040", 350, app.state["version"]))
        self.assertEqual(app.view()["capacity"]["P-040"], 350)

    def test_local_surplus_restore_returns_null_change_without_mutation(self):
        before = copy.deepcopy(self.app.state)
        with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
            result = advisor.answer(self.app, "Restore P-040 to its estimated limit")
        self.assertEqual(result["change"], {"partner_id": "P-040", "pounds": None})
        self.assertEqual(before, self.app.state)

    def test_surplus_change_requires_exact_partner_and_explicit_pounds(self):
        with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
            with self.assertRaises(ValueError):
                advisor.answer(self.app, "Set P-040 to 100 cases")
            with self.assertRaises(ValueError):
                advisor.answer(self.app, "Set P-040 and P-041 to 100 lb")

    def test_model_selects_a_tool_and_cannot_supply_totals(self):
        question = "Suppose P-040 can take only three cases total."
        with patch("claude_help._ask", return_value=parsed(
                "partner_limits", partner_id="P-040", max_cases=3, summary="fabricated")) as ask:
            result = advisor.answer(self.app, question)
        self.assertEqual("Claude", result["source"])
        self.assertNotIn("fabricated", json.dumps(result))
        self.assertIn("3 new cases", str(result["facts"]))
        ask.assert_called_once_with(advisor.SYSTEM, question, advisor.SCHEMA, compact=True)

    def test_no_contact_or_key_sent(self):
        with patch("claude_help._ask") as ask:
            for q in ["", "x"*601, "a@example.test", "sk-ant-test", "555 555 5555", "https://example.test"]:
                with self.assertRaises(ValueError):
                    advisor.answer(self.app, q)
            ask.assert_not_called()

    def test_reject_unsupported_or_incomplete_model_results(self):
        for query in [parsed("approve"), parsed("decline", partner_id="P-099"),
                      parsed("incoming", item="bread"), {}, ["bad"]]:
            with patch("claude_help._ask", return_value=query), self.assertRaises(ValueError):
                advisor.answer(self.app, "What should I do?")

    def test_slow_answer_marks_changed_snapshot(self):
        handler = object.__new__(Handler)
        handler.app = self.app
        handler.send = lambda data, *args: data
        def change_plan(*args, **kwargs):
            self.app.state["version"] += 1
            return parsed("briefing")
        with patch("claude_help._ask", side_effect=change_plan):
            data = handler.ask({"question": "Give me a briefing"})
        self.assertTrue(data["stale"])
        self.assertEqual(0, data["version"])

    def test_staff_reply_requires_review_and_rechecks_status(self):
        first = self.app.plan()["offers"][0]
        offer = self.app.approve(first["partner_id"], "http://example.test")
        self.assertTrue(self.app.mark_sent(offer, "email"))
        handler = object.__new__(Handler)
        handler.app = self.app
        handler.server = type("Server", (), {})()
        handler.send = lambda data, status=200: (status, data)
        handler.path = f"/api/offers/{offer['id']}/preview-reply"
        handler.body = lambda: {"text": "half please"}
        with patch("claude_help._ask", side_effect=RuntimeError("Offline")):
            code, preview = handler.post()
        self.assertEqual((200, "sent"), (code, offer["status"]))
        handler.path = f"/api/offers/{offer['id']}/record-reply"
        handler.body = lambda: preview
        self.assertEqual(200, handler.post()[0])
        self.assertEqual("accepted", offer["status"])
        self.assertEqual(409, handler.post()[0])

    def test_sdk_request_using_fake_transport(self):
        try:
            import anthropic
            try:
                import httpx2 as httpx
            except ImportError:
                import httpx
        except ImportError:
            self.skipTest("Optional Anthropic SDK is not installed")

        def respond(request):
            body = json.loads(request.content)
            self.assertEqual("/v1/messages", request.url.path)
            # SDK versions send the API key in either of these headers.
            auth = (request.headers.get("x-api-key"), request.headers.get("authorization"))
            self.assertIn(auth, [("dummy", None), (None, "Bearer dummy")])
            self.assertEqual("wrkspc_example", request.headers.get("anthropic-workspace-id"))
            self.assertEqual("json_schema", body["output_config"]["format"]["type"])
            self.assertEqual([{"role": "user", "content": "Morning briefing"}], body["messages"])
            self.assertNotIn("PID487623", str(body))
            return httpx.Response(200, json={
                "id": "msg_test", "type": "message", "role": "assistant", "model": body["model"],
                "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1},
                "content": [{"type": "text", "text": json.dumps(parsed("briefing"))}],
            })
        with httpx.Client(transport=httpx.MockTransport(respond)) as http:
            constructor = anthropic.Anthropic
            with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "dummy", "ANTHROPIC_AUTH_TOKEN": "personal",
                                           "RESCUE_WORKSPACE_ID": "wrkspc_example"}, clear=True), \
                 patch.object(anthropic, "Anthropic", side_effect=lambda **kw: constructor(
                     base_url="https://example.test", http_client=http, **kw)):
                answer = advisor.answer(self.app, "Morning briefing")
        self.assertEqual("Claude", answer["source"])
        self.assertIn("431", str(answer["facts"]))


if __name__ == "__main__":
    unittest.main()
