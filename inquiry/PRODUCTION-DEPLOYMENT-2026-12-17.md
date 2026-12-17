# Production deployment record — 2026-12-17 (STE-2099)

Task: STE-2099. Mike approved the thank-you copy and installed the SMTP2GO API key
on the VPS. This record covers the production wiring and live checks.

## Source

- Branch: `codex/STE-2099`
- Code commit: `9ce6c59485796c7638503c6f749e3f133d44b55a`
- PR: https://github.com/SteelCity-ai/chocolatefountainheaven/pull/82

## Host configuration

| Item | Value |
|---|---|
| Site web root | `/opt/cf-prod/site` |
| Inquiry server | `/opt/cfh-inquiry/server.py` |
| Production service | `cfh-inquiry-prod.service` |
| Listen address | `127.0.0.1:8114` |
| Transport | `smtp2go` |
| Allowed origins | `https://www.chocolatefountainheaven.com`, `https://chocolatefountainheaven.com` |
| API key credential | `/etc/cfh-inquiry/smtp2go-api-key` (root, mode 0600) loaded with `LoadCredential` |
| Traefik routers | `cf-inquiry-prod`, `cf-inquiry-prod-apex` → `http://127.0.0.1:8114` |

Traefik backup: `/docker/traefik/dynamic.yml.bak-STE-2099-20261217T202300Z`.

Service files:

- `/etc/cfh-inquiry-prod.env`
- `/etc/systemd/system/cfh-inquiry-prod.service`
- `/opt/cfh-inquiry/server.py` (backup at `/opt/cfh-inquiry/server.py.bak-STE-2099-20261217T202200Z`)

## Production site files

| File | SHA-256 |
|---|---|
| `contact.html` | `7d715f17b251cc5ec1e0837730e2dc0c4f8339dafcf4d1b3294bd8d0a33f5112` |
| `index.html` | `b2f73f0fe8de8f165606ed4961886fe8a6e1ce46a8680e685f7b5476870ccdf7` |
| `js/main.js` | `51a2159e393fa6a757497250f32f7ec67fe6e9ccbb30ceb14a4e93db3b85f1dd` |
| `js/inquiry.js` | `905df843e5b35f43fac3fbbafc4674b46024c65983683a8b10387cea0c31958d` |
| `css/inquiry.css` | `f9e7ef53b8fe1bc86b67e088da26e21c319e459828c1bd892e929e7d2067a0c3` |

Backups of the previous `contact.html`, `index.html` and `js/main.js` are in
`/opt/cf-prod/backups/STE-2099-20261217T202200Z/`.

The production pages kept their current copy and navigation (including Corporate,
About Us, How To and music). Only the two form blocks, the form stylesheet, the
form script and the `main.js` mailto handler changed.

## Checks

- `python3 inquiry/test_server.py` — 23 tests, 23 pass.
- `python3 inquiry/test_pages.py` — 4 tests, 4 pass.
- Served page and asset hashes match the deployed files on both production hosts.
- `GET https://www.chocolatefountainheaven.com/api/inquiry/health` and the apex
  host both return `{"ok": true, "transport": "smtp2go"}`.
- Invalid payload on the live endpoint returns `400`; wrong Origin returns `403`.
- SMTP2GO accepted a test message from the verified sender
  `info@chocolatefountainheaven.com` (`HTTP 200`, `succeeded: 1`).
- A separate end-to-end server test used the real SMTP2GO key and the same code
  path with an internal test recipient. The endpoint returned `200` with
  `accepted: true` and `receipt: true`. No test email was sent to the business
  or client mailboxes.
- gstack browser checks at 1440x900 and 390x844 on the live Home and Contact
  pages: form present, `Send inquiry` button present, no `data-mailto`, inquiry
  script loaded, no horizontal overflow, no console errors.
- Preview service restarted on the updated server code and remains on
  `CFH_TRANSPORT=mock`.

## Rollback

1. Restore files from `/opt/cf-prod/backups/STE-2099-20261217T202200Z/`.
2. Remove `/opt/cf-prod/site/css/inquiry.css` and `/opt/cf-prod/site/js/inquiry.js`.
3. Restore `/opt/cfh-inquiry/server.py` from the timestamped backup.
4. `systemctl disable --now cfh-inquiry-prod.service`.
5. Restore `/docker/traefik/dynamic.yml` from the timestamped backup.
6. Restart `cfh-inquiry-preview.service`.
