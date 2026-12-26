#!/usr/bin/env python3
"""Rename output model folders to the exact model id (one-off migration).

    output/{level}.{lang}/sonnet/html  ->  output/{level}.{lang}/claude-sonnet-5-5/html

and update catalog.json (`model` fields and `file` paths) and the "Model: …"
footer of each generated page to match. Idempotent; run with --dry-run first.
Do not run while a batch_generate.py / Generate job is writing.

Assumes the short names mean what scripts/batch_generate.py used to map them to
(sonnet=5.5, haiku=5.5, opus=5.5, sonnet-5-6, opus-5-6). Pass --map OLD=NEW to
override, e.g. --map sonnet=claude-sonnet-5 if some pages came from that model.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAINS = ROOT / "public" / "domains"
MAP = {
    "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5", "opus": "claude-opus-5-5",
    "sonnet-5-6": "claude-sonnet-5-6", "opus-5-6": "claude-opus-5-6",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--map", action="append", default=[], metavar="OLD=NEW")
    a = ap.parse_args()
    for m in a.map:
        old, new = m.split("=", 1)
        MAP[old] = new

    moves = []
    for d in sorted(DOMAINS.glob("*/output/*.*")):
        for old, new in MAP.items():
            src, dst = d / old, d / new
            if src.is_dir():
                if dst.exists():
                    print(f"[skip] {dst} already exists; merge {src} by hand", file=sys.stderr)
                    continue
                moves.append((src, dst, old, new))

    pages = 0
    for src, dst, old, new in moves:
        for f in src.glob("html/*.html"):
            s = f.read_text("utf-8")
            n = re.sub(rf"(Model: ){re.escape(old)}(?=[)<\s])", rf"\g<1>{new}", s)
            if n != s:
                pages += 1
                if not a.dry_run:
                    f.write_text(n, "utf-8")
        print(f"{'would move' if a.dry_run else 'move'} {src.relative_to(ROOT)} -> {new}")
        if not a.dry_run:
            src.rename(dst)

    cat = DOMAINS / "catalog.json"
    data = json.loads(cat.read_text("utf-8"))
    changed = 0

    def fix(entry: dict) -> None:
        nonlocal changed
        old = entry.get("model")
        if old in MAP:
            entry["model"] = MAP[old]; changed += 1
        f = entry.get("file")
        if f:
            m = re.match(r"(output/[^/]+/)([^/]+)(/html/.*)$", f)
            if m and m.group(2) in MAP:
                entry["file"] = m.group(1) + MAP[m.group(2)] + m.group(3); changed += 1

    for dom in data:
        for key in ("books", "generated_concepts"):
            for e in dom.get(key, []):
                fix(e)
    if not a.dry_run and changed:
        cat.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"{len(moves)} folders, {pages} page footers, {changed} catalog fields "
          f"{'would change' if a.dry_run else 'changed'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
