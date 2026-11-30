#!/usr/bin/env python3
"""Add responsive srcset/sizes and explicit dimensions to every site image.

Usage:
  python3 tools/apply-responsive-images.py            # rewrite site/*.html in place
  python3 tools/apply-responsive-images.py --check    # report tags that would change

Derivative files are produced by tools/make-responsive-images.sh, which uses the
ffmpeg already available on the build host. This script only edits markup: it
never deletes or replaces an original photo and never rewrites a tag that
already has a srcset (so hand-tuned blocks stay as they are).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, 'site')
DIMS = json.load(open(os.path.join(ROOT, 'tools', 'image-dims.json'), encoding='utf-8'))

PAGES = ['index', 'gallery', 'fountains', 'ranch', 'weddings', 'contact', 'faq']
WIDTHS = (400, 800, 1600)

HERO_PORTRAIT = '(min-width: 961px) 33vw, 86vw'
HERO_LANDSCAPE = '(min-width: 961px) 40vw, 86vw'
HERO_SECONDARY = '(min-width: 961px) 15vw, 31vw'
PLATES = '(min-width: 821px) 31vw, (min-width: 521px) 48vw, 92vw'
LIGHTBOX = '(min-width: 961px) 80vw, 100vw'
FEATURE = '(min-width: 821px) 46vw, 92vw'


def candidates(src):
    """Existing derivative widths plus the original, ascending."""
    name, ext = os.path.splitext(src)
    out = []
    for w in WIDTHS:
        path = '%s-%dw.jpg' % (name, w)
        if os.path.exists(os.path.join(SITE, path)):
            out.append((path, w))
    dims = DIMS.get(src)
    if dims:
        out.append((src, dims[0]))
    return out


def sizes_for(page, tag, src):
    dims = DIMS.get(src) or (1, 1)
    if page == 'index':
        if src.startswith('img/cfh-rot-'):
            return HERO_LANDSCAPE if dims[0] >= dims[1] else HERO_PORTRAIT
        if re.match(r'img/g\d+\.jpg$', src):
            return HERO_SECONDARY
        if 'data-full' in tag:
            return PLATES
        return FEATURE if 'feature' in tag else PLATES
    if 'data-full' in tag:
        return PLATES
    if 'Enlarged' in tag:
        return LIGHTBOX
    if page == 'gallery':
        return PLATES
    return FEATURE


def transform(page, check):
    path = os.path.join(SITE, page + '.html')
    html = open(path, encoding='utf-8').read()
    changed = 0

    def repl(m):
        nonlocal changed
        tag = m.group(0)
        sm = re.search(r'src="(img/[^"]+)"', tag)
        if not sm or 'srcset=' in tag:
            return tag
        src = sm.group(1)
        if not src.lower().endswith(('.jpg', '.jpeg')):
            return tag
        cands = candidates(src)
        if len(cands) < 2:
            return tag
        dims = DIMS.get(src)
        extra = ''
        if dims and 'width=' not in tag:
            extra += ' width="%d" height="%d"' % (dims[0], dims[1])
        if extra:
            tag = tag[:-1].rstrip() + extra + '>'
        srcset = ', '.join('%s %dw' % (p, w) for p, w in cands)
        tag = tag[:-1].rstrip() + ' srcset="%s" sizes="%s">' % (srcset, sizes_for(page, tag, src))
        changed += 1
        return tag

    out = re.sub(r'<img[^>]*>', repl, html)
    if not check and out != html:
        open(path, 'w', encoding='utf-8').write(out)
    print('%-10s tags with srcset: %d (base html already had %d)' %
          (page, changed, html.count('srcset=')))


check = '--check' in sys.argv
for page in PAGES:
    transform(page, check)
