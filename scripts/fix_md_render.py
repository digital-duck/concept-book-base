#!/usr/bin/env python3
"""Repair already-generated concept/book HTML rendered by the old _md_to_html.

The old renderer (spl/tools.py) had no table support, emitted bare <li> with no
<ul>/<ol>, and folded nested list items into the preceding paragraph. New pages
are rendered correctly; this fixes pages generated earlier, in place:

  * <p>| a | b | | --- | ... |</p>   -> <table class="cb-table">
  * runs of bare <li>..</li> lines    -> <ul>..</ul>
  * <p>   - x    - y</p> after a list -> nested <ul> inside the last <li>
  * swaps the old `li{margin-left:24px}` CSS for the list/table CSS

Idempotent. Ordered-vs-bullet is not recoverable from the old HTML, so orphan
lists become <ul>. Regenerating a page (skip cache) gives exact output.

Usage: python scripts/fix_md_render.py [--dry-run] [root_or_file ...]
       (default root: public/domains)
"""
import argparse
import re
import sys
from pathlib import Path

OLD_CSS = "li{margin-bottom:6px;margin-left:24px;font-size:1rem}"
NEW_CSS = """ul,ol{margin:0 0 16px 24px}
li{margin-bottom:6px;font-size:1rem}
li>ul,li>ol{margin:6px 0 0 20px}
table.cb-table{border-collapse:collapse;margin:16px 0;font-size:.95rem}
table.cb-table th,table.cb-table td{border:1px solid #d8d8d0;padding:6px 12px;text-align:left}
table.cb-table th{background:#f0f0ea;color:#1e3a5f}"""

TABLE_P = re.compile(r'^<p>(\|.*\|)</p>$')
SEP_CELL = re.compile(r'^:?-{2,}:?$')
LI = re.compile(r'^<li>(.*)</li>$')
SUB_P = re.compile(r'^<p>(\s+[-*]\s.*)</p>$')


def parse_table(text: str):
    """'| a | b | | --- | --- | | 1 | 2 |' -> rows.

    Rows were joined with " " so a row boundary shows up as one empty token,
    but cells themselves may be empty too (e.g. a blank header corner). The
    separator row gives the column count n, so the layout is exactly
    n header cells, then ('' boundary + n cells) per body row.
    """
    toks = [t.strip() for t in text.strip().strip('|').split('|')]
    i = next((k for k, t in enumerate(toks) if SEP_CELL.match(t)), None)
    if not i:
        return None
    n = 0
    while i + n < len(toks) and SEP_CELL.match(toks[i + n]):
        n += 1
    if i != n + 1 or toks[n] != '':
        return None
    rows = [toks[:n], toks[i:i + n]]
    rest = toks[i + n:]
    while rest:
        if rest[0] != '' or len(rest) < n + 1:
            return None
        rows.append(rest[1:n + 1])
        rest = rest[n + 1:]
    return rows


def table_html(rows) -> str:
    h = ''.join(f'<th>{c}</th>' for c in rows[0])
    b = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows[2:])
    return f'<table class="cb-table"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def _fix_short_header(m) -> str:
    """Earlier versions of this script dropped an empty leading header cell."""
    t = m.group(0)
    head = re.search(r'<thead><tr>(.*?)</tr></thead>', t, re.S)
    rows = re.findall(r'<tr>(.*?)</tr>', t.split('<tbody>')[1], re.S)
    if not head or not rows:
        return t
    nh = head.group(1).count('<th>')
    nb = {r.count('<td>') for r in rows}
    if len(nb) == 1 and nb.pop() == nh + 1:
        t = t.replace('<thead><tr>', '<thead><tr><th></th>', 1)
    return t


def fix(html: str) -> str:
    out: list[str] = []
    items: list[list] = []          # [text, [subitems]] for the open orphan list

    def close_list():
        if items:
            lis = ''.join(
                f'<li>{t}' + (('<ul>' + ''.join(f'<li>{s}</li>' for s in subs) + '</ul>') if subs else '') + '</li>'
                for t, subs in items)
            out.append(f'<ul>{lis}</ul>')
            items.clear()

    in_toc = False
    for line in html.split('\n'):
        # Book-index TOC: its bare <li> lines are already inside <ol> and must
        # stay as-is. Undo the wrapping an earlier version of this script added.
        if '<nav class="toc">' in line:
            in_toc = True
        if in_toc:
            close_list()
            if line.startswith('<ul><li>') and line.endswith('</li></ul>'):
                line = line[4:-5].replace('</li><li>', '</li>\n<li>')
            out.append(line)
            if '</nav>' in line:
                in_toc = False
            continue
        m = LI.match(line)
        if m:
            items.append([m.group(1), []])
            continue
        m = SUB_P.match(line)
        if m and items:
            subs = [s.strip() for s in re.split(r'(?:^|\s{2,})[-*]\s+', m.group(1)) if s.strip()]
            items[-1][1].extend(subs)
            continue
        close_list()
        m = TABLE_P.match(line)
        if m:
            rows = parse_table(m.group(1))
            if rows:
                out.append(table_html(rows))
                continue
        out.append(line)
    close_list()
    res = '\n'.join(out)
    res = re.sub(r'<table class="cb-table">.*?</table>', _fix_short_header, res, flags=re.S)
    return res.replace(OLD_CSS, NEW_CSS)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*', default=['public/domains'])
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    files = []
    for p in map(Path, a.paths):
        files += [p] if p.is_file() else sorted(p.rglob('*.html'))
    changed = 0
    for f in files:
        if not re.match(r'(concept|book)_', f.name):
            continue
        src = f.read_text(encoding='utf-8')
        new = fix(src)
        if new != src:
            changed += 1
            print(('would fix ' if a.dry_run else 'fixed ') + str(f))
            if not a.dry_run:
                f.write_text(new, encoding='utf-8')
    print(f'{changed} of {len(files)} files {"would change" if a.dry_run else "changed"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
