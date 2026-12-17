#!/usr/bin/env python3
"""Focused tests for the CFH inquiry endpoint. Synthetic data only."""

import http.client
import json
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import server  # noqa: E402


def payload(**overrides):
    base = {
        "name": "Test Visitor",
        "email": "visitor@example.test",
        "phone": "555-0100",
        "date": "2027-06-12",
        "guests": "80",
        "notes": "Synthetic preview test. No real customer data.",
        "form": "contact",
        "submissionId": str(uuid.uuid4()),
        "website": "",
    }
    base.update(overrides)
    return base


class EndpointCase(unittest.TestCase):
    rate_short = 20
    rate_long = 50
    recipient_short = 3
    recipient_long = 10

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        (root / "site").mkdir()
        (root / "site" / "index.html").write_text("<h1>preview</h1>", encoding="utf-8")
        self.config = server.Config(
            {
                "CFH_TRANSPORT": "mock",
                "CFH_MOCK_DIR": str(root / "outbox"),
                "CFH_SITE_DIR": str(root / "site"),
                "CFH_ALLOWED_ORIGINS": "https://cf.steelcity-ai.com",
                "CFH_RATE_SHORT_MAX": str(self.rate_short),
                "CFH_RATE_LONG_MAX": str(self.rate_long),
                "CFH_RECIPIENT_SHORT_MAX": str(self.recipient_short),
                "CFH_RECIPIENT_LONG_MAX": str(self.recipient_long),
                "CFH_LISTEN_PORT": "0",
            }
        )
        self.server = server.InquiryServer(self.config)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        defaults = {
            "Origin": "https://cf.steelcity-ai.com",
            "X-CFH-Inquiry": "1",
            "Content-Type": "application/json",
        }
        defaults.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        connection.request(method, path, body=data, headers=defaults)
        response = connection.getresponse()
        raw = response.read()
        connection.close()
        parsed = json.loads(raw) if raw and response.getheader("Content-Type", "").startswith("application/json") else raw
        return response.status, parsed, dict(response.getheaders())

    def outbox(self, kind):
        return sorted((Path(self.temp.name) / "outbox" / kind).glob("*.json"))

    def test_accepts_contact_and_writes_two_separate_messages(self):
        status, body, _ = self.request("POST", "/api/inquiry", payload())
        self.assertEqual(status, 200)
        self.assertTrue(body["accepted"])
        self.assertTrue(body["preview"])
        self.assertTrue(body["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

        inquiry = json.loads(self.outbox("inquiry")[0].read_text())
        self.assertEqual(inquiry["kind"], "inquiry")
        self.assertIn(server.MAILBOX, inquiry["to"])
        self.assertIn("gerragem@yahoo.com", inquiry["to"])
        self.assertEqual(inquiry["replyTo"], "visitor@example.test")
        self.assertIn("Name: Test Visitor", inquiry["text"])

        receipt = json.loads(self.outbox("receipt")[0].read_text())
        self.assertEqual(receipt["kind"], "receipt")
        self.assertEqual(receipt["to"], "visitor@example.test")
        self.assertEqual(receipt["replyTo"], server.MAILBOX)
        self.assertEqual(receipt["subject"], server.RECEIPT_SUBJECT)
        self.assertIn(server.MAILBOX, receipt["from"])
        self.assertNotIn("Test Visitor", receipt["text"])
        self.assertNotIn("Synthetic preview test", receipt["text"])
        self.assertNotIn("2027-06-12", receipt["text"])
        self.assertNotIn("555-0100", receipt["text"])

    def test_same_submission_is_not_sent_twice(self):
        body = payload()
        first, _, _ = self.request("POST", "/api/inquiry", body)
        second, reply, _ = self.request("POST", "/api/inquiry", body)
        self.assertEqual(first, 200)
        self.assertEqual(second, 200)
        self.assertTrue(reply["duplicate"])
        self.assertTrue(reply["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_different_submission_with_same_text_is_deduped(self):
        first = payload()
        second = payload()
        self.request("POST", "/api/inquiry", first)
        status, reply, _ = self.request("POST", "/api/inquiry", second)
        self.assertEqual(status, 200)
        self.assertTrue(reply["duplicate"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_bad_email_is_rejected_without_echoing_it(self):
        status, body, _ = self.request("POST", "/api/inquiry", payload(email="not-an-address"))
        self.assertEqual(status, 400)
        self.assertNotIn("not-an-address", json.dumps(body))
        self.assertEqual(len(self.outbox("inquiry")), 0)
        self.assertEqual(len(self.outbox("receipt")), 0)

    def test_header_injection_is_rejected(self):
        status, _, _ = self.request(
            "POST", "/api/inquiry", payload(email="visitor@example.test\r\nBcc: evil@example.test")
        )
        self.assertEqual(status, 400)
        self.assertEqual(len(self.outbox("inquiry")), 0)

    def test_oversized_notes_are_rejected(self):
        status, _, _ = self.request("POST", "/api/inquiry", payload(notes="x" * 4001))
        self.assertEqual(status, 400)
        self.assertEqual(len(self.outbox("inquiry")), 0)

    def test_oversized_body_is_rejected_before_parsing(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST",
            "/api/inquiry",
            body=b"{" + b" " * server.MAX_BODY + b"}",
            headers={
                "Origin": "https://cf.steelcity-ai.com",
                "X-CFH-Inquiry": "1",
                "Content-Type": "application/json",
            },
        )
        response = connection.getresponse()
        response.read()
        connection.close()
        self.assertEqual(response.status, 413)
        self.assertEqual(len(self.outbox("inquiry")), 0)

    def test_wrong_origin_is_rejected(self):
        status, _, _ = self.request(
            "POST", "/api/inquiry", payload(), {"Origin": "https://evil.example"}
        )
        self.assertEqual(status, 403)
        self.assertEqual(len(self.outbox("inquiry")), 0)

    def test_missing_custom_header_is_rejected(self):
        status, _, _ = self.request("POST", "/api/inquiry", payload(), {"X-CFH-Inquiry": ""})
        self.assertEqual(status, 403)
        self.assertEqual(len(self.outbox("inquiry")), 0)

    def test_wrong_content_type_is_rejected(self):
        status, _, _ = self.request(
            "POST", "/api/inquiry", payload(), {"Content-Type": "text/plain"}
        )
        self.assertEqual(status, 415)

    def test_honeypot_is_dropped_quietly(self):
        status, body, _ = self.request("POST", "/api/inquiry", payload(website="spam"))
        self.assertEqual(status, 200)
        self.assertTrue(body["accepted"])
        self.assertEqual(len(self.outbox("inquiry")), 0)
        self.assertEqual(len(self.outbox("receipt")), 0)

    def test_rate_limit_returns_retry_after(self):
        self.server.config.rate_limit_short = 2
        for _ in range(2):
            status, _, _ = self.request("POST", "/api/inquiry", payload())
            self.assertEqual(status, 200)
        status, body, headers = self.request("POST", "/api/inquiry", payload())
        self.assertEqual(status, 429)
        self.assertIn("Retry-After", headers)
        self.assertIn("724-339-9658", body["error"])

    def test_inquiry_failure_keeps_nothing_and_can_be_retried(self):
        def broken(_data):
            raise TimeoutError("synthetic inquiry failure")

        original = self.server.deliver_inquiry
        self.server.deliver_inquiry = broken
        body = payload()
        status, reply, _ = self.request("POST", "/api/inquiry", body)
        self.assertEqual(status, 502)
        self.assertNotIn("TimeoutError", json.dumps(reply))
        self.assertEqual(len(self.outbox("inquiry")), 0)
        self.assertEqual(len(self.outbox("receipt")), 0)

        self.server.deliver_inquiry = original
        status, reply, _ = self.request("POST", "/api/inquiry", body)
        self.assertEqual(status, 200)
        self.assertTrue(reply["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_receipt_failure_keeps_inquiry_and_retry_only_sends_receipt(self):
        def broken(_email, _submission):
            raise TimeoutError("synthetic receipt failure")

        original = self.server.deliver_receipt
        self.server.deliver_receipt = broken
        body = payload()
        status, reply, _ = self.request("POST", "/api/inquiry", body)
        self.assertEqual(status, 200)
        self.assertTrue(reply["accepted"])
        self.assertFalse(reply["receipt"])
        self.assertEqual(reply["receiptReason"], "delivery_failed")
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 0)

        self.server.deliver_receipt = original
        status, reply, _ = self.request(
            "POST", "/api/inquiry", {"submissionId": body["submissionId"], "retryReceipt": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(reply["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

        status, reply, _ = self.request(
            "POST", "/api/inquiry", {"submissionId": body["submissionId"], "retryReceipt": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(reply["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 1)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_retry_unknown_submission_is_refused(self):
        status, _, _ = self.request(
            "POST", "/api/inquiry", {"submissionId": str(uuid.uuid4()), "retryReceipt": True}
        )
        self.assertEqual(status, 404)

    def test_recipient_rate_limit_suppresses_receipt_not_inquiry(self):
        self.server.config.recipient_short_limit = 1
        first = payload(email="same@example.test", notes="First synthetic inquiry.")
        second = payload(email="same@example.test", notes="Second synthetic inquiry.")
        first_status, first_reply, _ = self.request("POST", "/api/inquiry", first)
        second_status, second_reply, _ = self.request("POST", "/api/inquiry", second)
        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        self.assertTrue(first_reply["receipt"])
        self.assertFalse(second_reply["receipt"])
        self.assertEqual(second_reply["receiptReason"], "rate_limited")
        self.assertEqual(len(self.outbox("inquiry")), 2)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_global_receipt_limit_suppresses_receipt(self):
        self.server.config.receipt_global_limit = 1
        first_status, first_reply, _ = self.request("POST", "/api/inquiry", payload(email="a@example.test"))
        second_status, second_reply, _ = self.request("POST", "/api/inquiry", payload(email="b@example.test"))
        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        self.assertTrue(first_reply["receipt"])
        self.assertFalse(second_reply["receipt"])
        self.assertEqual(len(self.outbox("inquiry")), 2)
        self.assertEqual(len(self.outbox("receipt")), 1)

    def test_forwarded_address_uses_nearest_proxy_entry(self):
        status, _, _ = self.request(
            "POST", "/api/inquiry", payload(), {"X-Forwarded-For": "203.0.113.7, 198.51.100.9"}
        )
        self.assertEqual(status, 200)
        self.assertIn("198.51.100.9", self.server.hits)
        self.assertNotIn("203.0.113.7", self.server.hits)

    def test_health_has_no_secret(self):
        status, body, _ = self.request("GET", "/api/inquiry/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True, "transport": "mock"})

    def test_static_preview_and_traversal(self):
        status, body, _ = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"preview", body)
        status, _, _ = self.request("GET", "/..%2fserver.py")
        self.assertEqual(status, 404)

    def test_smtp2go_sends_two_messages_with_fixed_mailboxes(self):
        config = server.Config(
            {
                "CFH_TRANSPORT": "smtp2go",
                "CFH_SMTP2GO_API_KEY": "synthetic-api-key",
                "CFH_ALLOWED_ORIGINS": "https://cf.steelcity-ai.com",
                "CFH_MOCK_DIR": str(Path(self.temp.name) / "unused"),
            }
        )
        captured = []

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"data": {"succeeded": 1, "failed": 0}}).encode()

        def fake_urlopen(request, timeout=None):
            captured.append(
                {
                    "url": request.full_url,
                    "headers": {k.lower(): v for k, v in request.header_items()},
                    "body": json.loads(request.data.decode("utf-8")),
                }
            )
            return FakeResponse()

        original = server.urllib.request.urlopen
        server.urllib.request.urlopen = fake_urlopen
        try:
            with server.InquiryServer(config) as smtp_server:
                data = server.validate(payload())
                smtp_server.deliver_inquiry(data)
                smtp_server.deliver_receipt(data["email"], data["_submission_id"])
        finally:
            server.urllib.request.urlopen = original

        self.assertEqual(len(captured), 2)
        inquiry, receipt = captured[0], captured[1]
        self.assertEqual(inquiry["url"], "https://api.smtp2go.com/v3/email/send")
        self.assertEqual(inquiry["headers"].get("x-smtp2go-api-key"), "synthetic-api-key")
        self.assertEqual(
            inquiry["body"]["to"],
            ["info@chocolatefountainheaven.com", "gerragem@yahoo.com"],
        )
        self.assertIn(server.MAILBOX, inquiry["body"]["sender"])
        self.assertIn("Name: Test Visitor", inquiry["body"]["text_body"])
        self.assertEqual(
            inquiry["body"]["custom_headers"],
            [{"header": "Reply-To", "value": "visitor@example.test"}],
        )

        self.assertEqual(receipt["body"]["to"], ["visitor@example.test"])
        self.assertEqual(receipt["body"]["subject"], server.RECEIPT_SUBJECT)
        self.assertEqual(
            receipt["body"]["custom_headers"],
            [{"header": "Reply-To", "value": server.MAILBOX}],
        )
        self.assertIn("Chocolate Fountain Heaven", receipt["body"]["text_body"])
        self.assertIn(
            "One of the Chocolate Fountain Heaven team will be in touch shortly.",
            receipt["body"]["text_body"],
        )
        self.assertNotIn("Test Visitor", receipt["body"]["text_body"])
        self.assertNotIn("Synthetic preview test", receipt["body"]["text_body"])
        self.assertNotIn("2027-06-12", receipt["body"]["text_body"])
        self.assertNotIn("555-0100", receipt["body"]["text_body"])

    def test_smtp2go_rejection_raises(self):
        config = server.Config(
            {
                "CFH_TRANSPORT": "smtp2go",
                "CFH_SMTP2GO_API_KEY": "synthetic-api-key",
                "CFH_MOCK_DIR": str(Path(self.temp.name) / "unused"),
            }
        )

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"data": {"succeeded": 0, "failed": 1}}).encode()

        original = server.urllib.request.urlopen
        server.urllib.request.urlopen = lambda request, timeout=None: FakeResponse()
        try:
            with server.InquiryServer(config) as smtp_server:
                data = server.validate(payload())
                with self.assertRaises(RuntimeError):
                    smtp_server.deliver_inquiry(data)
        finally:
            server.urllib.request.urlopen = original

    def test_config_refuses_smtp2go_without_key(self):
        with self.assertRaises(SystemExit):
            server.Config({"CFH_TRANSPORT": "smtp2go"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
