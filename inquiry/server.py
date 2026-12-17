#!/usr/bin/env python3
"""Chocolate Fountain Heaven inquiry endpoint.

One small, dependency-free HTTP service that accepts the Home and Contact
forms, validates the input, and hands two separate messages to a transport:

1. the inquiry to the fixed business mailbox;
2. a short fixed receipt to the visitor's validated address, only after the
   inquiry was accepted.

Two transports are built in:

* ``mock`` (default) writes each accepted message to a private local directory.
  It never contacts a mail server. Previews use this transport.
* ``smtp2go`` sends through the SMTP2GO API with a fixed sender mailbox. The
  inquiry goes to the two fixed business recipients. The visitor's address is
  used only as Reply-To on the inquiry, and as the receipt recipient. The
  receipt contains no submitted text.

The service also serves the static site when ``CFH_SITE_DIR`` is set, which
makes an isolated local preview possible. In the VPS preview only
``/api/inquiry`` is routed here; nginx continues to serve the pages.

No secret is read from source, arguments, or logs. In SMTP2GO mode the API key
comes from a systemd credential (``$CREDENTIALS_DIRECTORY/smtp2go-api-key``) or,
for tests only, ``CFH_SMTP2GO_API_KEY``.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict, deque
from datetime import date as date_cls, datetime, timezone
from email.message import EmailMessage
from email.utils import getaddresses
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAILBOX = "info@chocolatefountainheaven.com"
INQUIRY_RECIPIENTS = ("info@chocolatefountainheaven.com", "gerragem@yahoo.com")
SMTP2GO_URL = "https://api.smtp2go.com/v3/email/send"

# Copy approved by Mike on 2026-12-17 (STE-2099).
RECEIPT_SUBJECT = "Sweet news: your inquiry made it to our inbox!"
RECEIPT_BODY = (
    "Hi there,\n\n"
    "Thank you for reaching out to Chocolate Fountain Heaven! Your inquiry has "
    "melted its way into our inbox! One of the Chocolate Fountain Heaven team "
    "will be in touch shortly.\n\n"
    "We are dipping into the details now and will get back to you soon, usually "
    "the same day.\n\n"
    "This is an automatic thank-you note, not a booking confirmation. A date is "
    "reserved only after a signed contract and deposit.\n\n"
    "Warmly,\n"
    "The Chocolate Fountain Heaven team\n"
    "724-339-9658\n"
    "info@chocolatefountainheaven.com\n"
    "117 Middleground Pl, Cranberry Twp, PA 16066\n"
)

MAX_BODY = 32_768
MAX_NOTES = 4_000
MAX_NAME = 100
MAX_EMAIL = 254
MAX_PHONE = 40
MAX_ADDRESS = 200
MAX_SHORT = 80  # venue, fountain, guests
MAX_DATE = 10
MAX_TIME = 5

SINGLE_LINE_FIELDS = {
    "name": MAX_NAME,
    "email": MAX_EMAIL,
    "phone": MAX_PHONE,
    "date": MAX_DATE,
    "address": MAX_ADDRESS,
    "venue": MAX_SHORT,
    "venue-address": MAX_ADDRESS,
    "start-time": MAX_TIME,
    "guests": MAX_SHORT,
    "fountain": MAX_SHORT,
}

FIELD_LABELS = {
    "name": "Name",
    "email": "Email",
    "phone": "Phone",
    "date": "Event date",
    "address": "Your address",
    "venue": "Venue",
    "venue-address": "Venue address",
    "start-time": "Start time",
    "guests": "Guests",
    "fountain": "Interested in",
    "notes": "Anything we should know",
    "form": "Form",
}

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I)


class InputError(ValueError):
    """A user-correctable input problem. The message never repeats input."""


def _single_line(value: object, maximum: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise InputError("One of the fields could not be read.")
    value = value.replace("\x00", "").strip()
    if len(value) > maximum:
        raise InputError("One of the fields is too long.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise InputError("One of the fields contains an unsupported character.")
    return value


def _notes(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise InputError("The message could not be read.")
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()
    if len(value) > MAX_NOTES:
        raise InputError("The message is too long.")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise InputError("The message contains an unsupported character.")
    return value


def _email(value: str) -> str:
    if not value:
        raise InputError("Add an email address.")
    if len(value) > MAX_EMAIL or value.count("@") != 1:
        raise InputError("Add a valid email address.")
    local, _, domain = value.partition("@")
    if len(local) > 64 or not EMAIL_RE.fullmatch(value):
        raise InputError("Add a valid email address.")
    if ".." in value or value.startswith(".") or value.endswith("."):
        raise InputError("Add a valid email address.")
    return value


def validate(payload: object) -> dict:
    """Return a clean inquiry or raise InputError."""
    if not isinstance(payload, dict):
        raise InputError("The inquiry could not be read.")

    # Bots fill hidden fields. A filled field is dropped without an error so the
    # bot cannot learn which control stopped it.
    if _single_line(payload.get("website"), 200):
        return {"_drop": True}

    data = {}
    for field, maximum in SINGLE_LINE_FIELDS.items():
        data[field] = _single_line(payload.get(field), maximum)
    data["notes"] = _notes(payload.get("notes"))
    data["form"] = _single_line(payload.get("form"), 20) or "website"

    data["name"] = data["name"] or ""
    data["email"] = _email(data["email"]).lower()
    if not data["name"]:
        raise InputError("Add your name.")

    if data["date"]:
        try:
            date_cls.fromisoformat(data["date"])
        except ValueError as error:
            raise InputError("Add a valid event date.") from error
    if data["start-time"]:
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", data["start-time"]):
            raise InputError("Add a valid start time.")
    if data["form"] not in {"home", "contact", "website"}:
        data["form"] = "website"

    submission_id = _single_line(payload.get("submissionId"), 36)
    if submission_id and not UUID_RE.fullmatch(submission_id):
        raise InputError("The submission could not be identified. Reload the page and try again.")
    data["_submission_id"] = submission_id.lower() if submission_id else uuid.uuid4().hex

    return data


def message_for(data: dict) -> EmailMessage:
    subject = "Event inquiry from chocolatefountainheaven.com"
    if data.get("date"):
        subject += f" for {data['date']}"

    body_lines = ["Website inquiry", ""]
    for field, label in FIELD_LABELS.items():
        value = data.get(field)
        if value:
            body_lines.append(f"{label}: {value}")
    body_lines.append("")
    body_lines.append(f"Submitted: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"Chocolate Fountain Heaven Website <{MAILBOX}>"
    message["To"] = ", ".join(INQUIRY_RECIPIENTS)
    message["Reply-To"] = data["email"]
    message.set_content("\n".join(body_lines))
    return message


def receipt_for(email: str) -> EmailMessage:
    """Fixed receipt. It contains no submitted fields, name, date or notes."""
    message = EmailMessage()
    message["Subject"] = RECEIPT_SUBJECT
    message["From"] = f"Chocolate Fountain Heaven <{MAILBOX}>"
    message["To"] = email
    message["Reply-To"] = MAILBOX
    message.set_content(RECEIPT_BODY)
    return message


class Config:
    def __init__(self, env: dict | None = None):
        env = os.environ if env is None else env
        self.host = env.get("CFH_LISTEN_HOST", "127.0.0.1")
        self.port = int(env.get("CFH_LISTEN_PORT", "8113"))
        self.transport = env.get("CFH_TRANSPORT", "mock").strip().lower()
        if self.transport not in {"mock", "smtp2go"}:
            raise SystemExit("CFH_TRANSPORT must be mock or smtp2go")
        self.mock_dir = Path(env.get("CFH_MOCK_DIR", "outbox"))
        self.site_dir = Path(env["CFH_SITE_DIR"]) if env.get("CFH_SITE_DIR") else None
        origins = env.get(
            "CFH_ALLOWED_ORIGINS",
            "https://cf.steelcity-ai.com,https://www.chocolatefountainheaven.com,"
            "https://chocolatefountainheaven.com",
        )
        self.allowed_origins = {part.strip().rstrip("/") for part in origins.split(",") if part.strip()}
        self.rate_window_short = int(env.get("CFH_RATE_SHORT_SECONDS", "600"))
        self.rate_limit_short = int(env.get("CFH_RATE_SHORT_MAX", "5"))
        self.rate_window_long = int(env.get("CFH_RATE_LONG_SECONDS", "3600"))
        self.rate_limit_long = int(env.get("CFH_RATE_LONG_MAX", "20"))
        self.dedupe_seconds = int(env.get("CFH_DEDUPE_SECONDS", "1800"))
        self.submission_ttl = int(env.get("CFH_SUBMISSION_TTL_SECONDS", "86400"))
        self.recipient_short_window = int(env.get("CFH_RECIPIENT_SHORT_SECONDS", "600"))
        self.recipient_short_limit = int(env.get("CFH_RECIPIENT_SHORT_MAX", "3"))
        self.recipient_long_window = int(env.get("CFH_RECIPIENT_LONG_SECONDS", "86400"))
        self.recipient_long_limit = int(env.get("CFH_RECIPIENT_LONG_MAX", "10"))
        self.receipt_global_window = int(env.get("CFH_RECEIPT_GLOBAL_SECONDS", "3600"))
        self.receipt_global_limit = int(env.get("CFH_RECEIPT_GLOBAL_MAX", "50"))
        self.smtp2go_url = env.get("CFH_SMTP2GO_URL", SMTP2GO_URL).strip()
        self.smtp2go_api_key = self._api_key(env)

        if self.transport == "smtp2go" and not self.smtp2go_api_key:
            raise SystemExit(
                "SMTP2GO transport needs an API key in the systemd credential "
                "smtp2go-api-key or CFH_SMTP2GO_API_KEY (tests only)."
            )
        if self.site_dir and not self.site_dir.is_dir():
            raise SystemExit("CFH_SITE_DIR is not a directory")

    @staticmethod
    def _api_key(env: dict) -> str:
        credentials = env.get("CREDENTIALS_DIRECTORY")
        if credentials:
            path = Path(credentials) / "smtp2go-api-key"
            try:
                return path.read_text(encoding="utf-8").strip()
            except OSError:
                pass
        return env.get("CFH_SMTP2GO_API_KEY", "").strip()


class InquiryServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config: Config):
        self.config = config
        self.lock = threading.Lock()
        self.delivery_lock = threading.Lock()
        self.hits: dict[str, deque] = {}
        self.recipient_hits: dict[str, deque] = {}
        self.receipt_hits: deque = deque()
        self.records: OrderedDict[str, dict] = OrderedDict()
        self.content_index: dict[str, str] = {}
        self.outbox_dir = config.mock_dir
        self.inquiry_dir = self.outbox_dir / "inquiry"
        self.receipt_dir = self.outbox_dir / "receipt"
        if config.transport == "mock":
            for directory in (self.outbox_dir, self.inquiry_dir, self.receipt_dir):
                directory.mkdir(parents=True, exist_ok=True, mode=0o700)
                try:
                    os.chmod(directory, 0o700)
                except OSError:
                    pass
        super().__init__((config.host, config.port), InquiryHandler)

    # -- rate limiting -------------------------------------------------
    def allow(self, client: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self.lock:
            queue = self.hits.setdefault(client, deque())
            while queue and now - queue[0] > self.config.rate_window_long:
                queue.popleft()
            short = sum(1 for stamp in queue if now - stamp <= self.config.rate_window_short)
            if short >= self.config.rate_limit_short:
                oldest = min(stamp for stamp in queue if now - stamp <= self.config.rate_window_short)
                return False, max(1, int(self.config.rate_window_short - (now - oldest)))
            if len(queue) >= self.config.rate_limit_long:
                return False, max(1, int(self.config.rate_window_long - (now - queue[0])))
            queue.append(now)
            return True, 0

    def allow_receipt(self, email: str) -> bool:
        """Limit receipts per recipient and in total, so the service is not a relay."""
        now = time.monotonic()
        key = email.strip().lower()
        with self.lock:
            queue = self.recipient_hits.setdefault(key, deque())
            while queue and now - queue[0] > self.config.recipient_long_window:
                queue.popleft()
            short = sum(1 for stamp in queue if now - stamp <= self.config.recipient_short_window)
            if short >= self.config.recipient_short_limit:
                return False
            if len(queue) >= self.config.recipient_long_limit:
                return False
            while self.receipt_hits and now - self.receipt_hits[0] > self.config.receipt_global_window:
                self.receipt_hits.popleft()
            if len(self.receipt_hits) >= self.config.receipt_global_limit:
                return False
            queue.append(now)
            self.receipt_hits.append(now)
            return True

    # -- submission records -------------------------------------------
    def prune_locked(self, now: float) -> None:
        while self.records:
            submission, record = next(iter(self.records.items()))
            if now - record["created"] <= self.config.submission_ttl:
                break
            self.records.popitem(last=False)
            for digest, value in list(self.content_index.items()):
                if value == submission:
                    self.content_index.pop(digest, None)

    def record(self, submission: str) -> dict | None:
        now = time.monotonic()
        with self.lock:
            self.prune_locked(now)
            record = self.records.get(submission)
            if record:
                self.records.move_to_end(submission)
            return record

    def record_for_content(self, digest: str) -> dict | None:
        now = time.monotonic()
        with self.lock:
            self.prune_locked(now)
            submission = self.content_index.get(digest)
            return self.records.get(submission) if submission else None

    def remember(self, submission: str, digest: str, email: str) -> dict:
        record = {
            "submissionId": submission,
            "email": email,
            "created": time.monotonic(),
            "inquiry": True,
            "receipt": False,
            "receiptReason": None,
        }
        with self.lock:
            self.records[submission] = record
            self.records.move_to_end(submission)
            self.content_index[digest] = submission
            while len(self.records) > 2_000:
                old, _ = self.records.popitem(last=False)
                for key, value in list(self.content_index.items()):
                    if value == old:
                        self.content_index.pop(key, None)
        return record

    # -- transports ----------------------------------------------------
    def _write_mock(self, kind: str, message: EmailMessage, submission: str) -> str:
        delivery = uuid.uuid4().hex[:12]
        record = {
            "acceptedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "transport": "mock",
            "kind": kind,
            "submissionId": submission,
            "deliveryId": delivery,
            "from": message["From"],
            "to": message["To"],
            "replyTo": message["Reply-To"],
            "subject": message["Subject"],
            "text": message.get_content(),
        }
        directory = self.inquiry_dir if kind == "inquiry" else self.receipt_dir
        path = directory / f"{kind}-{int(time.time())}-{delivery}.json"
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return delivery

    def _send_smtp2go(self, message: EmailMessage) -> None:
        recipients = [address for _name, address in getaddresses(message.get_all("To", [])) if address]
        if not recipients:
            raise RuntimeError("Missing recipient for the SMTP2GO message")

        payload = {
            "sender": message.get("From", ""),
            "to": recipients,
            "subject": message.get("Subject", ""),
            "text_body": message.get_content(),
        }
        reply_to = message.get("Reply-To")
        if reply_to:
            payload["custom_headers"] = [{"header": "Reply-To", "value": str(reply_to)}]

        request = urllib.request.Request(
            self.config.smtp2go_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-Smtp2go-Api-Key": self.config.smtp2go_api_key,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
        try:
            result = json.loads(raw)
        except (TypeError, ValueError) as error:
            raise RuntimeError("SMTP2GO returned an unreadable response") from error
        data = result.get("data") if isinstance(result, dict) else None
        succeeded = data.get("succeeded") if isinstance(data, dict) else None
        failed = data.get("failed") if isinstance(data, dict) else None
        if not isinstance(succeeded, int) or succeeded < 1 or failed not in (0, None):
            raise RuntimeError("SMTP2GO did not accept the message")

    def deliver_inquiry(self, data: dict) -> str:
        message = message_for(data)
        if self.config.transport == "mock":
            return self._write_mock("inquiry", message, data["_submission_id"])
        self._send_smtp2go(message)
        return "smtp2go"

    def deliver_receipt(self, email: str, submission: str) -> str:
        message = receipt_for(email)
        if self.config.transport == "mock":
            return self._write_mock("receipt", message, submission)
        self._send_smtp2go(message)
        return "smtp2go"


class InquiryHandler(BaseHTTPRequestHandler):
    server: InquiryServer

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, fmt, *args):
        # Keep request bodies, addresses and query strings out of logs.
        return

    # -- helpers -------------------------------------------------------
    def _headers(self, status: int, length: int, content_type: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def send_json(self, status: int, payload: dict, extra: dict | None = None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(status, len(body), "application/json; charset=utf-8", extra)
        self.wfile.write(body)

    def client_ip(self) -> str:
        remote = self.client_address[0]
        if remote in {"127.0.0.1", "::1"}:
            forwarded = self.headers.get("X-Forwarded-For", "")
            # Traefik appends the address it observed, so the last entry is the
            # one we can trust. Earlier entries may have been sent by a client.
            nearest = forwarded.split(",")[-1].strip()
            if nearest:
                try:
                    return str(ipaddress.ip_address(nearest))
                except ValueError:
                    pass
        return remote

    def same_origin(self) -> bool:
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if not origin:
            return False
        return origin in self.server.config.allowed_origins

    def result(self, record: dict, duplicate: bool = False) -> dict:
        return {
            "ok": True,
            "accepted": True,
            "preview": self.server.config.transport == "mock",
            "receipt": bool(record.get("receipt")),
            "receiptReason": record.get("receiptReason"),
            "submissionId": record["submissionId"],
            "duplicate": duplicate,
        }

    def send_receipt(self, record: dict) -> None:
        """Attempt one receipt. The inquiry record is never lost on failure."""
        if record.get("receipt"):
            return
        if not self.server.allow_receipt(record["email"]):
            record["receiptReason"] = "rate_limited"
            return
        try:
            self.server.deliver_receipt(record["email"], record["submissionId"])
            record["receipt"] = True
            record["receiptReason"] = None
        except Exception as error:  # transport failures must not leak details
            record["receiptReason"] = "delivery_failed"
            print(f"Receipt transport failed ({type(error).__name__})", file=sys.stderr, flush=True)

    # -- routing -------------------------------------------------------
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/inquiry/health":
            self.send_json(200, {"ok": True, "transport": self.server.config.transport})
            return
        if path.startswith("/api/"):
            self.send_json(405, {"error": "Use POST for this address."}, {"Allow": "POST"})
            return
        self.serve_static(path)

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self._headers(405, 0, "application/json", {"Allow": "POST"})
            return
        self.serve_static(path, head=True)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path != "/api/inquiry":
            self.send_json(404, {"error": "This address was not found."})
            return
        if not self.same_origin() or self.headers.get("X-CFH-Inquiry") != "1":
            self.send_json(403, {"error": "This form can only be sent from the website."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "The inquiry format could not be read."})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_BODY:
            self.send_json(413, {"error": "The inquiry is empty or too long."})
            return

        allowed, retry_after = self.server.allow(self.client_ip())
        if not allowed:
            self.send_json(
                429,
                {"error": "Too many attempts. Please wait and try again, or call 724-339-9658."},
                {"Retry-After": str(retry_after)},
            )
            return

        try:
            payload = json.loads(self.rfile.read(length))
            retry_receipt = bool(payload.get("retryReceipt")) if isinstance(payload, dict) else False
            if retry_receipt:
                submission = _single_line(payload.get("submissionId"), 36).lower()
                if not UUID_RE.fullmatch(submission):
                    raise InputError("The receipt could not be identified.")
            else:
                data = validate(payload)
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "Check the form fields and try again."})
            return

        if retry_receipt:
            with self.server.delivery_lock:
                record = self.server.record(submission)
                if not record:
                    self.send_json(404, {
                        "error": "This receipt can no longer be retried. Please send a new inquiry.",
                    })
                    return
                self.send_receipt(record)
                self.send_json(200, self.result(record, duplicate=True))
            return

        if data.get("_drop"):
            self.send_json(200, {"ok": True, "accepted": True, "preview": True, "receipt": True})
            return

        submission = data["_submission_id"]
        digest = hashlib.sha256(
            json.dumps({k: v for k, v in data.items() if not k.startswith("_")}, sort_keys=True).encode()
        ).hexdigest()

        with self.server.delivery_lock:
            record = self.server.record(submission) or self.server.record_for_content(digest)
            if record:
                self.send_receipt(record)
                self.send_json(200, self.result(record, duplicate=True))
                return

            try:
                self.server.deliver_inquiry(data)
            except Exception as error:  # transport failures must not leak details
                print(f"Inquiry transport failed ({type(error).__name__})", file=sys.stderr, flush=True)
                self.send_json(502, {"error": "The inquiry could not be sent. Please try again."})
                return

            record = self.server.remember(submission, digest, data["email"])
            self.send_receipt(record)
            print(
                f"Inquiry accepted id={submission[:8]} transport={self.server.config.transport} "
                f"receipt={record['receipt']}",
                flush=True,
            )
            self.send_json(200, self.result(record))

    # -- static preview ------------------------------------------------
    def serve_static(self, path: str, head: bool = False):
        site = self.server.config.site_dir
        if not site:
            self.send_json(404, {"error": "This address was not found."})
            return
        path = unquote(path)
        if path in {"", "/"}:
            path = "/index.html"
        if "\x00" in path or ".." in Path(path).parts:
            self.send_json(404, {"error": "This address was not found."})
            return
        target = (site / path.lstrip("/")).resolve()
        try:
            target.relative_to(site.resolve())
        except ValueError:
            self.send_json(404, {"error": "This address was not found."})
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file() or target.name.startswith("."):
            self.send_json(404, {"error": "This address was not found."})
            return

        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".json": "application/json",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".ico": "image/x-icon",
            ".mp3": "audio/mpeg",
            ".mp4": "video/mp4",
        }.get(target.suffix.lower(), "application/octet-stream")
        body = target.read_bytes()
        self._headers(200, len(body), content_type, {"Cache-Control": "no-cache"})
        if not head:
            self.wfile.write(body)


def main() -> int:
    config = Config()
    server = InquiryServer(config)
    print(
        f"Inquiry service listening on {config.host}:{config.port} "
        f"transport={config.transport}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
