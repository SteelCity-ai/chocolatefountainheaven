#!/usr/bin/env bash
# Publish site files to exactly ONE target.
#
# Preview and production are separate folders on the host and separate Traefik
# routes. Publishing to the preview never changes the public site, and
# publishing to production never changes the preview.
#
#   preview    -> /opt/cf-preview/site   -> https://cf.steelcity-ai.com
#   production -> /opt/cf-prod/site      -> https://www.chocolatefountainheaven.com
#
# Production is a live customer change. It is refused unless the operator sets
# CF_PRODUCTION_APPROVED=yes after Mike's approval.
#
# Usage:
#   tools/publish.sh preview    site/gallery.html
#   CF_PRODUCTION_APPROVED=yes tools/publish.sh production site/gallery.html
set -euo pipefail

usage() {
  echo "usage: $0 preview|production <file-under-site/>..." >&2
  exit 2
}

[ "$#" -ge 2 ] || usage

TARGET="$1"
shift

case "$TARGET" in
  preview)
    ROOT=/opt/cf-preview/site
    BASE_URL=https://cf.steelcity-ai.com
    ;;
  production)
    ROOT=/opt/cf-prod/site
    BASE_URL=https://www.chocolatefountainheaven.com
    if [ "${CF_PRODUCTION_APPROVED:-}" != "yes" ]; then
      echo "refused: a production publish needs Mike's approval." >&2
      echo "         set CF_PRODUCTION_APPROVED=yes only after that approval." >&2
      exit 3
    fi
    ;;
  *)
    usage
    ;;
esac

SSH_KEY=${CF_SSH_KEY:-/data/.openclaw/ssh/id_ed25519}
SSH_HOST=${CF_SSH_HOST:-root@172.18.0.1}
STAMP=$(date +%Y%m%d-%H%M%S)

remote() { ssh -i "$SSH_KEY" -o BatchMode=yes "$SSH_HOST" "$@"; }

for file in "$@"; do
  [ -f "$file" ] || { echo "missing file: $file" >&2; exit 4; }
  case "$file" in
    *site/*) rel=${file##*site/} ;;
    *) echo "refused: $file is not under site/" >&2; exit 5 ;;
  esac
  case "$rel" in
    *..*|/*|"") echo "refused path: $file" >&2; exit 5 ;;
  esac

  echo "== $TARGET <- $file"
  remote "test -f '$ROOT/$rel' && cp -p '$ROOT/$rel' '$ROOT/$rel.bak-$STAMP' || true"
  remote "cat > '$ROOT/$rel' && chown ubuntu:ubuntu '$ROOT/$rel'" < "$file"

  local_sha=$(sha256sum "$file" | cut -d' ' -f1)
  remote_sha=$(remote "sha256sum '$ROOT/$rel' | cut -d' ' -f1")
  live_sha=$(curl -fsS "$BASE_URL/$rel" | sha256sum | cut -d' ' -f1)

  echo "   local  $local_sha"
  echo "   host   $remote_sha"
  echo "   live   $live_sha"
  if [ "$local_sha" != "$remote_sha" ] || [ "$local_sha" != "$live_sha" ]; then
    echo "   MISMATCH - do not report this publish as done" >&2
    exit 6
  fi
  echo "   ok"
done

echo "published to $TARGET only ($BASE_URL)"
