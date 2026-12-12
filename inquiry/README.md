# Direct inquiry endpoint (preview)

The Home and Contact forms post to `/api/inquiry`. A small Python service
validates the inquiry and sends two separate messages:

1. the inquiry to the fixed business mailbox;
2. a short fixed receipt to the visitor's validated address, only after the
   inquiry was accepted.

The receipt has a fixed site-branded subject and body. It contains no submitted
message, name, date, phone or notes. It is not a booking confirmation.

| Transport | Used by | Behaviour |
|---|---|---|
| `mock` (default) | Preview | Writes each accepted message to a private local outbox. Never contacts a mail server. |
| `smtp` | Production, after approval | Sends through Hostinger Email (`smtp.hostinger.com`, port 465, TLS). |

The mailbox is fixed in code: `info@chocolatefountainheaven.com` is both From
and To on the inquiry. The visitor's address is the inquiry `Reply-To` and the
receipt recipient. The receipt `Reply-To` is the business mailbox.

## What is enforced

- Required name and email; valid email syntax, no header characters.
- Field limits: name 100, email 254, phone 40, address/venue 200, notes 4,000,
  whole JSON body 32 KB.
- Event date must be ISO `YYYY-MM-DD`; start time must be `HH:MM`.
- Same-origin check plus the `X-CFH-Inquiry: 1` header. A plain cross-site form
  post cannot set that header.
- Per-IP rate limit: 5 submissions per 10 minutes, 20 per hour. `429` includes
  `Retry-After`.
- Per-recipient receipt limit: 3 per 10 minutes, 10 per day. A global cap of 50
  receipts per hour also applies. A suppressed receipt never blocks the inquiry.
- Duplicate protection: a submission id and identical content are remembered.
  Repeating a submission never sends the inquiry again; it can retry a failed
  receipt only.
- Two delivery states per submission: inquiry accepted, then receipt sent,
  suppressed or failed. A receipt failure does not lose the inquiry.
- A hidden honeypot field is dropped without an error.
- The response never repeats visitor input, and request bodies are not logged.

## Run locally

```bash
python3 inquiry/server.py
# http://127.0.0.1:8113/ serves site/ when CFH_SITE_DIR=site
```

Environment:

| Variable | Default | Purpose |
|---|---|---|
| `CFH_LISTEN_HOST` | `127.0.0.1` | Bind address. |
| `CFH_LISTEN_PORT` | `8113` | Bind port. |
| `CFH_TRANSPORT` | `mock` | `mock` or `smtp`. |
| `CFH_MOCK_DIR` | `outbox` | Mock outbox. Created `0700`; files `0600`. |
| `CFH_SITE_DIR` | unset | Optional static site directory. |
| `CFH_ALLOWED_ORIGINS` | preview + production hosts | Comma-separated exact origins. |
| `CFH_RATE_SHORT_MAX` | `5` | Submissions per short window. |
| `CFH_RATE_SHORT_SECONDS` | `600` | Short window. |
| `CFH_RATE_LONG_MAX` | `20` | Submissions per long window. |
| `CFH_RATE_LONG_SECONDS` | `3600` | Long window. |
| `CFH_DEDUPE_SECONDS` | `1800` | Idempotency memory. |
| `CFH_SUBMISSION_TTL_SECONDS` | `86400` | How long a receipt retry can find its inquiry. |
| `CFH_RECIPIENT_SHORT_MAX` | `3` | Receipts per recipient in the short window. |
| `CFH_RECIPIENT_SHORT_SECONDS` | `600` | Recipient short window. |
| `CFH_RECIPIENT_LONG_MAX` | `10` | Receipts per recipient per day. |
| `CFH_RECIPIENT_LONG_SECONDS` | `86400` | Recipient long window. |
| `CFH_RECEIPT_GLOBAL_MAX` | `50` | Receipts per hour across all recipients. |
| `CFH_RECEIPT_GLOBAL_SECONDS` | `3600` | Global receipt window. |

## Tests

```bash
python3 inquiry/test_server.py
python3 inquiry/test_pages.py
```

Both use synthetic values only.

## Preview deployment on the VPS

Files:

- `/opt/cfh-inquiry/server.py`
- `/etc/cfh-inquiry.env` (no secret; preview is `CFH_TRANSPORT=mock`)
- `/etc/systemd/system/cfh-inquiry-preview.service`
- Traefik router `cf-inquiry` for `Host(cf.steelcity-ai.com) && PathPrefix(/api/inquiry)`
  to `http://127.0.0.1:8113`.
- Mock outbox: `/var/lib/cfh-inquiry/outbox/inquiry` and
  `/var/lib/cfh-inquiry/outbox/receipt`.

The static pages stay on `cf-web` at `/opt/cf-preview/site`. Only the form
markup, `css/inquiry.css`, `js/inquiry.js` and `js/main.js` change there.

If the receipt directory cannot be written, the inquiry is still accepted and
the form offers a receipt retry. The retry sends only the receipt and never
repeats the inquiry.

Rollback:

1. Stop and disable `cfh-inquiry-preview.service`.
2. Restore the timestamped `index.html` and `contact.html` backups in
   `/opt/cf-preview/site`.
3. Remove the `cf-inquiry` router and service from
   `/docker/traefik/dynamic.yml` (restore its timestamped backup).
4. Reload Traefik if the file-provider does not pick it up.

## Real delivery (separate approval)

Real email needs a Hostinger **app password** for the existing mailbox. Create
it in Hostinger's mail control panel. Do not reset the mailbox password.

Install the secret on the VPS as root, never through Paperclip, chat, source or
logs:

```bash
install -d -m 700 /etc/cfh-inquiry
install -m 600 /dev/stdin /etc/cfh-inquiry/smtp-password <<'EOF'
PASTE_APP_PASSWORD_HERE
EOF
```

Production unit additions:

```ini
LoadCredential=smtp-password:/etc/cfh-inquiry/smtp-password
# SMTP needs outbound network; remove these preview-only restrictions:
# IPAddressDeny=any
# IPAddressAllow=localhost
```

Production environment:

```ini
CFH_TRANSPORT=smtp
CFH_ALLOWED_ORIGINS=https://www.chocolatefountainheaven.com,https://chocolatefountainheaven.com
```

The service reads the password from `$CREDENTIALS_DIRECTORY/smtp-password`.
`CFH_SMTP_PASSWORD` exists for tests only. Never put the app password in this
repository, a Paperclip comment, chat, or a service log.

Production DNS, the mailbox password, client contact, and publication remain
out of scope for this preview task.
