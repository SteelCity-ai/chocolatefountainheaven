#!/usr/bin/env python3
"""Chocolate Fountain Heaven inquiry endpoint.

One small, dependency-free HTTP service that accepts the Home and Contact
forms, validates the input, and hands the message to an email transport.

Two transports are built in:

* ``mock`` (default) writes the accepted message to a private local directory.
  It never contacts a mail server. Previews use this transport.
* ``smtp`` sends through Hostinger Email with a fixed From and To mailbox.
  The visitor's address is used only as Reply-To.

The service also serves the static site when ``CFH_SITE_DIR`` is set, which
makes an isolated local preview possible. In the VPS preview only
``/api/inquiry`` is routed here; nginx continues to serve the pages.

No secret is read from source, arguments, or logs. In SMTP mode the password
comes from a systemd credential (``$CREDENTIALS_DIRECTORY/smtp-password``) or,
for tests only, ``CFH_SMTP_PASSWORD``.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import smtplib
import ssl
import sys
import threading
import time
import uuid
from collections import OrderedDict, deque
from datetime import date as date_cls, datetime, timezone
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAILBOX = "info@chocolatefountainheaven.com"
SMTP_HOST = "smtp.hostinger.com"
SMTP_PORT = 465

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
    data["email"] = _email(data["email"])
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
    message["To"] = MAILBOX
    message["Reply-To"] = data["email"]
    message.set_content("\n".join(body_lines))
    return message


class Config:
    def __init__(self, env: dict | None = None):
        env = os.environ if env is None else env
        self.host = env.get("CFH_LISTEN_HOST", "127.0.0.1")
        self.port = int(env.get("CFH_LISTEN_PORT", "8113"))
        self.transport = env.get("CFH_TRANSPORT", "mock").strip().lower()
        if self.transport not in {"mock", "smtp"}:
            raise SystemExit("CFH_TRANSPORT must be mock or smtp")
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
        self.smtp_password = self._password(env)

        if self.transport == "smtp" and not self.smtp_password:
            raise SystemExit(
                "SMTP transport needs a Hostinger app password in the systemd credential "
                "or CFH_SMTP_PASSWORD (tests only)."
            )
        if self.site_dir and not self.site_dir.is_dir():
            raise SystemExit("CFH_SITE_DIR is not a directory")

    @staticmethod
    def _password(env: dict) -> str:
        credentials = env.get("CREDENTIALS_DIRECTORY")
        if credentials:
            path = Path(credentials) / "smtp-password"
            try:
                return path.read_text(encoding="utf-8").strip()
            except OSError:
                pass
        return env.get("CFH_SMTP_PASSWORD", "").strip()


class InquiryServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config: Config):
        self.config = config
        self.lock = threading.Lock()
        self.hits: dict[str, deque] = {}
        self.seen: OrderedDict[str, tuple[float, int, dict]] = OrderedDict()
        self.outbox_dir = config.mock_dir
        if config.transport == "mock":
            self.outbox_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(self.outbox_dir, 0o700)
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

    # -- idempotency ---------------------------------------------------
    def previous(self, key: str) -> tuple[int, dict] | None:
        now = time.monotonic()
        with self.lock:
            while self.seen:
                oldest_key, (stamp, _, _) = next(iter(self.seen.items()))
                if now - stamp <= self.config.dedupe_seconds:
                    break
                self.seen.popitem(last=False)
            entry = self.seen.get(key)
            if entry:
                self.seen.move_to_end(key)
                return entry[1], entry[2]
        return None

    def remember(self, key: str, status: int, response: dict) -> None:
        with self.lock:
            self.seen[key] = (time.monotonic(), status, response)
            self.seen.move_to_end(key)
            while len(self.seen) > 2_000:
                self.seen.popitem(last=False)

    # -- transports ----------------------------------------------------
    def deliver(self, data: dict) -> None:
        message = message_for(data)
        if self.config.transport == "mock":
            record = {
                "acceptedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "transport": "mock",
                "from": message["From"],
                "to": message["To"],
                "replyTo": message["Reply-To"],
                "subject": message["Subject"],
                "text": message.get_content(),
            }
            name = f"inquiry-{int(time.time())}-{uuid.uuid4().hex[:12]}.json"
            path = self.outbox_dir / name
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            return

        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            SMTP_HOST, SMTP_PORT, timeout=15, context=context
        ) as client:
            client.login(MAILBOX, self.config.smtp_password)
            client.send_message(message)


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
            data = validate(payload)
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "Check the form fields and try again."})
            return

        if data.get("_drop"):
            self.send_json(200, {"ok": True, "accepted": True})
            return

        submission = data["_submission_id"]
        digest = hashlib.sha256(
            json.dumps({k: v for k, v in data.items() if not k.startswith("_")}, sort_keys=True).encode()
        ).hexdigest()
        keys = (f"id:{submission}", f"body:{digest}")
        for key in keys:
            previous = self.server.previous(key)
            if previous:
                status, response = previous
                self.send_json(status, {**response, "duplicate": True})
                return

        try:
            self.server.deliver(data)
        except Exception as error:  # transport failures must not leak details
            print(f"Inquiry transport failed ({type(error).__name__})", file=sys.stderr, flush=True)
            self.send_json(502, {"error": "The inquiry could not be sent. Please try again."})
            return

        response = {
            "ok": True,
            "accepted": True,
            "preview": self.server.config.transport == "mock",
        }
        for key in keys:
            self.server.remember(key, 200, response)
        print(f"Inquiry accepted id={submission[:8]} transport={self.server.config.transport}", flush=True)
        self.send_json(200, response)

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
