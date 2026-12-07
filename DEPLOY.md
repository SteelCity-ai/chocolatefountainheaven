# Deployment — Chocolate Fountain Heaven

**Hosting: the Steel City AI VPS (srv1349497 / 187.77.6.198). That is the only hosting target for this site.**
Two static nginx containers on that host serve the same repository content: one is the private review preview, one is the production target.

| | Review preview | Production |
|---|---|---|
| URL | https://cf.steelcity-ai.com | https://www.chocolatefountainheaven.com and the apex (live) |
| Web root on host | `/opt/cf-preview/site` | `/opt/cf-prod/site` |
| Container | `cf-web` (`nginx:alpine`, `127.0.0.1:8110`) | `cf-prod` (`nginx:alpine`, `127.0.0.1:8111`) |
| Traefik router | `cf-preview` → `cf-preview-svc` | `cf-prod` + `cf-prod-apex` → `cf-prod-svc` |
| DNS | A → 187.77.6.198 | Apex + www → 187.77.6.198 (live) |
| TLS | Let's Encrypt via Traefik | Same, issued on first request after DNS moves |

Both containers mount the site directory read-only and bind to loopback only; Traefik is the only public listener.

## The two targets are separate — never publish to both by accident

Preview and production are two folders, two containers and two Traefik routes
(`/docker/traefik/dynamic.yml`):

- `cf.steelcity-ai.com` → `cf-preview-svc` → `127.0.0.1:8110` → `/opt/cf-preview/site`
- `www.chocolatefountainheaven.com` and the apex → `cf-prod-svc` → `127.0.0.1:8111` → `/opt/cf-prod/site`

There is no sync job between the folders. A preview publish changes the preview
only; the public site keeps its own copy until someone publishes to production.
The folders can therefore differ, and a page can be newer on the preview than on
the public site. Compare hashes before telling anyone what is live.

## Publish with the guarded script

```bash
# preview only - no customer impact
tools/publish.sh preview site/gallery.html

# production - refused unless Mike has approved and the flag is set
CF_PRODUCTION_APPROVED=yes tools/publish.sh production site/gallery.html
```

The script writes to one target only, backs up the file it replaces
(`<file>.bak-<stamp>`), and fails if the local file, the host file and the live
response do not hash the same. A production publish without
`CF_PRODUCTION_APPROVED=yes` exits with code 3 and changes nothing.

Full-folder release, when that is what was approved:

```bash
git archive <sha> site | tar -x -C /tmp/cf-release
tar -C /tmp/cf-release/site -czf - . | ssh root@172.18.0.1 \
  "tar -xzf - -C /opt/cf-prod/site"
```

Use `/opt/cf-preview/site` for a preview-only folder release. Never run one
command against both folders unless Mike approved a release to both.

No container restart is needed; nginx serves the mounted directory. Then compare hashes:

```bash
curl -s https://cf.steelcity-ai.com/index.html | sha256sum
git show <sha>:site/index.html | sha256sum
```

Name the commit, never the URL: a preview can be rebuilt by another task while you are looking at it.

## How the site is built

There is **no build step**. `site/` contains plain HTML, one stylesheet, one script and images. The repository root has no `index.html` on purpose. No environment variables, no secrets, no server-side code.

## Adding a deploy target is not a decision for an agent

The production host, domain and TLS are fixed. Do not add a platform, and do not re-point the domain outside `CUTOVER-RUNBOOK.md`.

## Cutover

See `CUTOVER-RUNBOOK.md` (DNS pre-flight, mail records first, five-minute rollback) and `DNS-HANDOVER.md` (exact records). Production cutover and the DNS move require Mike's approval; the live Duda site is untouched until then.
