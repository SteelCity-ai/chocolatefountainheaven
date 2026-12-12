# Preview deployment record — 2026-12-11

Task: STE-1580. Preview only. No production publication, DNS change, mailbox
password reset, client contact, or real email.

## Preview links

- Home: <https://cf.steelcity-ai.com/>
- Contact: <https://cf.steelcity-ai.com/contact.html>
- Endpoint health: <https://cf.steelcity-ai.com/api/inquiry/health>

The preview tree also contains content from other in-flight preview work. Its
published pages are not identical to the `origin/main` base of this branch. The
form areas below are this task's change; everything else was preserved.

## Deployed files

| File | SHA-256 |
|---|---|
| `site/index.html` | `070daeaee28c70de7da6df21d68292358efdcd7e9e4a8672581e723b9b06cefb` |
| `site/contact.html` | `1bd4a8b9a493eac4a8df300cdccc0f5e989a570af02c8e3a01c4e68dc3442541` |
| `site/css/inquiry.css` | `9b6ec5522e843719985a768ec14e2508c6a145e6e923ac45681856158167cce4` |
| `site/js/inquiry.js` | `39997415e6aa08bc7a564523d1eb4ba99811491b0af499269c084656ec04a17c` |
| `site/js/main.js` | `51a2159e393fa6a757497250f32f7ec67fe6e9ccbb30ceb14a4e93db3b85f1dd` |
| `/opt/cfh-inquiry/server.py` | `278e69c453fb36e4b5a02419704da9878f87bb92cb4eb6600ce6c0505c578612` |

Feature commit: the commit that adds this record on `codex/STE-1580`. The earlier
functional checkpoint is `364b312`.

## Host configuration

- Service: `cfh-inquiry-preview.service`, Python 3 standard library only,
  `127.0.0.1:8113`, `CFH_TRANSPORT=mock`.
- Mock outbox: `/var/lib/cfh-inquiry/outbox`, `0700`, files `0600`.
- Traefik router `cf-inquiry`: `Host(cf.steelcity-ai.com) && PathPrefix(/api/inquiry)`
  to `cf-inquiry-svc` at `http://127.0.0.1:8113`.
- Traefik backup: `/docker/traefik/dynamic.yml.bak-STE-1580-20261212T021016Z`.
- Page backup: `/opt/cf-preview/backups/STE-1580-20261212T021041Z`.

## Verified

- 18 endpoint tests and 4 page tests pass (`python3 inquiry/test_server.py`,
  `python3 inquiry/test_pages.py`).
- Home and Contact browser submissions each showed the inline success message
  and reset the form; mock outbox recorded one message per submission. Preview
  success text says no email was sent, so a reviewer is not misled.
- A stopped endpoint produced the retry message, kept the typed fields, showed
  no success, and wrote no message.
- Two immediate submits produced one message.
- Mobile 390x844: no horizontal overflow; status region fits inside the form.
- No browser console errors on either page after a clean reload.
- Service journal shows accepted ids and transport only; no visitor fields.

## Rollback

```bash
systemctl disable --now cfh-inquiry-preview.service
cp -a /opt/cf-preview/backups/STE-1580-20261212T021041Z/index.html /opt/cf-preview/site/index.html
cp -a /opt/cf-preview/backups/STE-1580-20261212T021041Z/contact.html /opt/cf-preview/site/contact.html
cp -a /opt/cf-preview/backups/STE-1580-20261212T021041Z/main.js /opt/cf-preview/site/js/main.js
rm -f /opt/cf-preview/site/css/inquiry.css /opt/cf-preview/site/js/inquiry.js
cp -a /docker/traefik/dynamic.yml.bak-STE-1580-20261212T021016Z /docker/traefik/dynamic.yml
```

Traefik watches its file. If a reload is needed, restart the Traefik container
only after checking that the unrelated routes still parse.

## Before real delivery

Mike or the mailbox owner creates a Hostinger app password, then installs it as
root at `/etc/cfh-inquiry/smtp-password` (`0600`). The production unit adds
`LoadCredential=smtp-password:/etc/cfh-inquiry/smtp-password`, sets
`CFH_TRANSPORT=smtp`, and allows outbound SMTP. The current preview unit denies
all non-loopback network access. Real delivery also needs the production host
allow-list and a separate release approval.
