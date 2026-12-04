#!/usr/bin/env bash
# Regenerate responsive JPEG derivatives for every photograph the site references.
#
# Requires only ffmpeg/ffprobe (already used by the build host). For each <img
# src="img/..."> in site/*.html it writes <name>-400w.jpg, -800w.jpg and
# -1600w.jpg when the source is wider than the target. It never overwrites an
# existing derivative and never upscales.
#
# Usage:  ./tools/make-responsive-images.sh [site-dir]
set -euo pipefail
cd "${1:-site}/.."

for page in site/*.html; do
  grep -o '<img[^>]*src="img/[^"]*"' "$page" | sed 's/.*src="//; s/"$//'
done | sort -u | while read -r ref; do
  f=${ref#img/}
  case "$f" in *.jpg|*.jpeg|*.JPG) ;; *) continue ;; esac
  [ -f "site/img/$f" ] || { echo "missing: $f" >&2; continue; }
  w=$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "site/img/$f")
  h=$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "site/img/$f")
  base=${f%.*}
  for t in 400 800 1600; do
    out="site/img/${base}-${t}w.jpg"
    [ "$t" -lt "$w" ] || continue
    [ -f "$out" ] && continue
    nh=$(( (h * t + w / 2) / w ))
    q=6; [ "$t" = 1600 ] && q=5
    ffmpeg -nostdin -v error -y -i "site/img/$f" \
      -vf "scale=${t}:${nh}:flags=lanczos" -q:v "$q" -pix_fmt yuvj420p \
      -map_metadata -1 "$out"
  done
done
echo "derivatives up to date"
