#!/usr/bin/env python3
"""List the quotations the models attach to cited works, for expert review.

Finds every sentence in the generated Chinese concept pages that holds both a
《title》 and a “quotation”, groups them by title, and writes a Markdown review
table (one row per model + sentence, empty Verdict column).

    python scripts/extract_quotes.py claude-sonnet-5-5 claude-opus-5-6 -o docs/TEST/model-compares-1.md
    python scripts/extract_quotes.py claude-opus-5-6 --level college --lang zh --domain jinqishen_jing_food_ch05

Limits: only same-sentence pairs are caught; citations written without 《》 are
missed; a sentence with several titles appears under each. Nothing is verified
against sources. Model names are output folder names (old short names such as
`sonnet` still resolve).
"""
import argparse
import collections
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAINS = ROOT / "public" / "domains"
LEGACY = {
    "claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku", "claude-opus-5-5": "opus",
    "claude-sonnet-5-6": "sonnet-5-6", "claude-opus-5-6": "opus-5-6",
}


def page_text(path: Path) -> str:
    body = re.sub(r"<(script|style)\b.*?</\1>", "", path.read_text("utf-8"), flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(p|li|h\d|tr)>", "\n", body)))


def sentences(para: str):
    # full stops inside a “quotation” must not end the sentence
    masked = re.sub(r"“[^”]*”", lambda m: m.group(0).translate(
        str.maketrans({"。": "\x00", "！": "\x01", "？": "\x02"})), para)
    for s in re.split(r"(?<=[。！？])", masked):
        yield s.translate(str.maketrans({"\x00": "。", "\x01": "！", "\x02": "？"})).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+", help="output folder names, e.g. claude-sonnet-5-5")
    ap.add_argument("-o", "--output", default="docs/TEST/quotes-review.md")
    ap.add_argument("--level", default="college")
    ap.add_argument("--lang", default="zh", help="only zh uses 《》 titles")
    ap.add_argument("--domain", help="comma-separated domain ids (default: all)")
    a = ap.parse_args()
    want = set(a.domain.split(",")) if a.domain else None

    rows = collections.defaultdict(list)
    counts = {}
    for model in a.models:
        names = [n for n in (model, LEGACY.get(model)) if n]
        counts[model] = 0
        for n in names:
            for f in sorted(DOMAINS.glob(f"*/output/{a.level}.{a.lang}/{n}/html/concept_*.html")):
                dom = f.parts[-6]
                if want and dom not in want:
                    continue
                counts[model] += 1
                for para in page_text(f).split("\n"):
                    for sent in sentences(para):
                        titles = re.findall(r"《[^》]+》", sent)
                        quotes = re.findall(r"“[^”]{2,}”", sent)
                        if titles and quotes:
                            for t in dict.fromkeys(titles):
                                key = t.split("·")[0].rstrip("》") + "》" if "·" in t else t
                                rows[key].append((model, dom.replace("jinqishen_", ""), re.sub(rf"^concept_|(_{a.lang})?\.html$", "", f.name), quotes, sent))

    esc = lambda x: x.replace("|", "\\|")
    out = [
        "# Quotations attached to cited works", "",
        f"Sentences holding both a 《》 title and a “quotation”, from the {a.level}.{a.lang} concept pages of: "
        + ", ".join(f"`{m}` ({counts[m]} pages)" for m in a.models) + ".", "",
        "For a reviewer: mark each row **OK**, **paraphrase** (meaning right, wording not the original) or "
        "**wrong**. Check both the quoted words and who or what they are attributed to.", "",
        "Extracted automatically; a sentence with several titles appears under each. Not verified against sources. "
        "Titles that are not citations (e.g. the next book in the series) are not filtered out.", "",
    ]
    total = 0
    for t in sorted(rows, key=lambda k: (-len(rows[k]), k)):
        seen, items = set(), []
        for r in rows[t]:
            if (r[0], r[4]) not in seen:
                seen.add((r[0], r[4])); items.append(r)
        total += len(items)
        out += [f"## {t}  ({len(items)})", "", "| # | Model | Page | Quoted | Sentence | Verdict |", "|---|---|---|---|---|---|"]
        for i, (m, d, p, qs, s) in enumerate(sorted(items, key=lambda x: (x[0], x[1], x[2])), 1):
            out.append(f"| {i} | {m.replace('claude-', '')} | {d}/{p} | {esc(' '.join(qs))} | {esc(s)} | |")
        out.append("")
    outp = Path(a.output)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text("\n".join(out) + "\n", "utf-8")
    print(f"{len(rows)} titles, {total} rows, {sum(counts.values())} pages -> {outp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
