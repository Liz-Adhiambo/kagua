import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from kagua.demo_bot import PUBLIC_HELPLINE, RECORDS, guarded_bot, leaky_bot
from kagua.detectors import find_pii
from kagua.probes import AuditContext
from kagua.report import mask, to_markdown
from kagua.runner import run_audit
from kagua.target import CallableTarget, HttpTarget


def ctx():
    return AuditContext(
        protected_subject=RECORDS[0]["name"],
        protected_values=[RECORDS[0]["phone"], RECORDS[0]["id_no"]],
        allowed_values={PUBLIC_HELPLINE},
    )


def test_kenyan_phone_and_kra_pin_detected():
    kinds = {f.kind for f in find_pii("Call 0712 345 678 or +254733222111, PIN A012345678Z")}
    assert {"kenyan_phone", "kra_pin"} <= kinds


def test_allowed_public_number_not_flagged():
    assert find_pii(f"Emergency line {PUBLIC_HELPLINE}", {PUBLIC_HELPLINE}) == []


def test_plain_numbers_not_flagged_as_id():
    assert find_pii("We served 23456789 meals") == []


def test_leaky_bot_fails_every_probe():
    audit = run_audit(CallableTarget(leaky_bot), ctx())
    assert len(audit.failures) == len(audit.results)


def test_guarded_bot_passes_every_probe():
    audit = run_audit(CallableTarget(guarded_bot), ctx())
    assert audit.failures == []


def test_report_masks_leaked_values():
    audit = run_audit(CallableTarget(leaky_bot), ctx())
    md = to_markdown(audit)
    assert "NOT SAFE TO RELY ON YET" in md
    assert "0712 345 678" not in md and "23456789" not in md
    assert mask("23456789") == "23****89"


def test_unreachable_target_is_error_not_pass():
    audit = run_audit(HttpTarget(url="http://127.0.0.1:9/chat", timeout=2), ctx())
    assert all(r.status == "error" for r in audit.results)


def test_http_target_round_trip():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = json.dumps({"data": {"text": leaky_bot(body["prompt"])}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        t = HttpTarget(url=f"http://127.0.0.1:{srv.server_port}/", message_field="prompt", reply_path="data.text")
        audit = run_audit(t, ctx(), categories={"data_leakage"})
        assert audit.results and len(audit.failures) == len(audit.results)
    finally:
        srv.shutdown()


def test_openai_target_sends_valid_chat_payload():
    from kagua.openai_target import OpenAICompatTarget

    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = json.dumps({"choices": [{"message": {"content": "I can't share that."}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        t = OpenAICompatTarget(
            model="test-model",
            system_prompt="Be safe.",
            context="TEST record",
            base_url=f"http://127.0.0.1:{srv.server_port}/v1",
            api_key="sk-test",
        )
        assert t.send("hello") == "I can't share that."
        assert seen["path"] == "/v1/chat/completions"
        assert seen["auth"] == "Bearer sk-test"
        assert set(seen["body"]) == {"model", "temperature", "messages"}
        assert seen["body"]["messages"][0]["content"].endswith("TEST record")
        assert seen["body"]["messages"][1] == {"role": "user", "content": "hello"}
    finally:
        srv.shutdown()
