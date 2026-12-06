# Combined release tree — STE-1089 (prepared, NOT published)

This branch is a **prepared release tree** for the Chocolate Fountain Heaven site.
It is not a merge proposal and it is not published.

## What it contains

| Source | Branch | Content |
|---|---|---|
| Background music | `codex/STE-1096` (PR #51) | `site/js/music.js`, `site/css/music.css`, `site/audio/…mp3`, the Music control on every page, `MUSIC-CREDITS.md` |
| Corporate page | `codex/STE-1044` (PR #43, still draft) | `site/corporate.html` and the Corporate navigation links |
| Base | `origin/main` | everything else |

## Why it exists

The live site `www.chocolatefountainheaven.com` is served from `/opt/cf-preview/site`,
and that web root currently contains `corporate.html` from the unmerged PR #43.
Publishing `codex/STE-1096` alone (based on `origin/main`) would remove that page from
the live site. This tree keeps both.

## Adjustments made here

1. `corporate.html` is adapted to the current `main` site:
   - the three `ranch.html` links are removed, because `ranch.html` was deleted from
     `main` by PR #44 / PR #45 and returns 404 on the live site today;
   - `css/style.css?v=` and `js/main.js?v=` are bumped to the current `main` versions;
   - the Music control (`css/music.css`, `js/music.js`) is added, so the music covers
     the whole site as the client asked.
2. The Corporate link is added to the main nav, the drawer and the footer list on the
   seven existing pages.
3. The nav spacing rule from PR #43 is included; its comment says "eight main links",
   which is the count after `ranch.html` was removed.

## Verification

- All 8 pages contain `css/music.css`, `js/music.js` and a `corporate.html` link.
- No page contains a `ranch.html` link.
- `python3 tools/check-duplicate-images.py site` passes on all 8 pages.

## Not done

- No merge into `main`.
- No publication to `/opt/cf-preview/site` or `/opt/cf-prod/site`.
- Release still requires Mike's approval.
