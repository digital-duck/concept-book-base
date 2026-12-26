#!/usr/bin/env python3
"""Compare the generated concept pages of two models, page by page.

For every concept page present under both models (same domain, level.lang,
file name) it prints size and structure side by side, then totals per language.

    python scripts/compare_models.py claude-sonnet-5-5 claude-opus-5-6
    python scripts/compare_models.py sonnet opus-5-6 --lang zh --level college
    python scripts/compare_models.py claude-sonnet-5-5 claude-opus-5-6 --domain jinqishen_jing_food_ch02 -v
    python scripts/compare_models.py claude-sonnet-5-5 claude-opus-5-6 --csv cmp.csv

Model names are output folder names. Old short names (sonnet, opus-5-6, ...)
are accepted for either side and mapped to the exact-id folder that exists.

Metrics (per page):
  size     words (en) or CJK characters (zh) of visible text
  tables / list items / h3 sections / equations ($..$ and $$..$$) / mermaid
  cites    distinct 《...》 titles (zh) or "..." quoted works are not guessed at;
           only 《》 is counted, and `--cites` lists the ones only one model has
"""
import argparse
import csv
import re
import sys
from pathlib import Path

DOMAINS = Path(__file__).resolve().parent.parent / "public" / "domains"

# legacy short folder name <-> exact model id (see scripts/rename_model_dirs.py)
LEGACY = {
    "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5", "opus": "claude-opus-5-5",
    "sonnet-5-6": "claude-sonnet-5-6", "opus-5-6": "claude-opus-5-6",
}
LEGACY_REV = {v: k for k, v in LEGACY.items()}

CJK = re.compile(r"[\u3400-\u9fff]")
WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


def candidates(name: str) -> list[str]:
    return [n for n in (name, LEGACY.get(name), LEGACY_REV.get(name)) if n]


def find_dir(variant_dir: Path, name: str) -> Path | None:
    for n in candidates(name):
        d = variant_dir / n / "html"
        if d.is_dir():
            return d
    return None


def stats(html: str) -> dict:
    body = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S)
    body = re.sub(r"<footer\b.*?</footer>", "", body, flags=re.S)
    math = re.findall(r"\$\$.+?\$\$|\$[^$\n]+\$", body, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", body)
    text = re.sub(r"\$\$.+?\$\$|\$[^$\n]+\$", " ", text, flags=re.S)
    return {
        "cjk": len(CJK.findall(text)),
        "words": len(WORD.findall(text)),
        "tables": body.count("<table"),
        "items": body.count("<li>") + body.count("<li "),
        "h3": body.count("<h3"),
        "math": len(math),
        "mermaid": body.count('class="mermaid"'),
        "cites": set(re.findall(r"《[^》]+》", text)),
    }


def size(s: dict, lang: str) -> int:
    return s["cjk"] if lang == "zh" else s["words"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model_a")
    ap.add_argument("model_b")
    ap.add_argument("--domain", help="comma-separated domain ids (default: all)")
    ap.add_argument("--level", help="e.g. college (default: all)")
    ap.add_argument("--lang", help="e.g. zh (default: all)")
    ap.add_argument("-v", "--verbose", action="store_true", help="one line per page (default: per domain)")
    ap.add_argument("--cites", action="store_true", help="list 《》 titles only one model uses")
    ap.add_argument("--csv", help="write per-page rows to this file")
    a = ap.parse_args()

    want = set(a.domain.split(",")) if a.domain else None
    rows = []
    for ddir in sorted(DOMAINS.glob("*/output/*.*")):
        did, variant = ddir.parts[-3], ddir.name
        level, lang = variant.split(".", 1)
        if (want and did not in want) or (a.level and level != a.level) or (a.lang and lang != a.lang):
            continue
        da, db = find_dir(ddir, a.model_a), find_dir(ddir, a.model_b)
        if not da or not db:
            continue
        for fa in sorted(da.glob("concept_*.html")):
            fb = db / fa.name
            if fb.is_file():
                rows.append((did, variant, lang, fa.name, stats(fa.read_text("utf-8")), stats(fb.read_text("utf-8"))))

    if not rows:
        print(f"No pages found under both '{a.model_a}' and '{a.model_b}'. "
              f"Has the second model finished generating those chapters?", file=sys.stderr)
        return 1

    A, B = a.model_a, a.model_b
    hdr = f"{'':34s} {'size':>13s} {'tables':>9s} {'items':>9s} {'h3':>7s} {'math':>9s} {'mmd':>7s}"
    def line(label, sa, sb, lang):
        f = lambda k: f"{sa[k]}/{sb[k]}"
        return (f"{label[:34]:34s} {size(sa, lang):>6d}/{size(sb, lang):<6d} {f('tables'):>9s} "
                f"{f('items'):>9s} {f('h3'):>7s} {f('math'):>9s} {f('mermaid'):>7s}")

    print(f"Each cell: {A} / {B}   (size = words for en, CJK characters for zh)\n")
    by_dom: dict[tuple, list] = {}
    for r in rows:
        by_dom.setdefault((r[0], r[1]), []).append(r)

    def total(rs):
        t = {k: 0 for k in ("cjk", "words", "tables", "items", "h3", "math", "mermaid")}
        return {k: sum(r_[k] for r_ in rs) for k in t}

    print(hdr)
    for (did, variant), rs in by_dom.items():
        lang = rs[0][2]
        if a.verbose:
            print(f"\n{did} [{variant}]")
            for r in rs:
                print(line("  " + r[3].replace("concept_", "").replace(".html", ""), r[4], r[5], lang))
        ta, tb = total([r[4] for r in rs]), total([r[5] for r in rs])
        print(line(f"{did.replace('jinqishen_', '')} [{variant}] n={len(rs)}", ta, tb, lang))

    print("\nTotals by language")
    for lang in sorted({r[2] for r in rows}):
        rs = [r for r in rows if r[2] == lang]
        ta, tb = total([r[4] for r in rs]), total([r[5] for r in rs])
        sa, sb = size(ta, lang), size(tb, lang)
        print(line(f"{lang}: {len(rs)} pages", ta, tb, lang) + f"   {B} is {sb / sa:.2f}x the length of {A}")

    if a.cites:
        for lang in sorted({r[2] for r in rows if r[2] == "zh"}):
            ca = set().union(*(r[4]["cites"] for r in rows if r[2] == lang))
            cb = set().union(*(r[5]["cites"] for r in rows if r[2] == lang))
            print(f"\n《》 titles only in {A}: {sorted(ca - cb) or 'none'}")
            print(f"《》 titles only in {B}: {sorted(cb - ca) or 'none'}")

    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["domain", "variant", "page"] + [f"{m}_{k}" for m in (A, B)
                       for k in ("size", "tables", "items", "h3", "math", "mermaid")])
            for did, variant, lang, name, sa, sb in rows:
                w.writerow([did, variant, name] + [v for s in (sa, sb) for v in
                           (size(s, lang), s["tables"], s["items"], s["h3"], s["math"], s["mermaid"])])
        print(f"\nwrote {a.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
