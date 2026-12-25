"""Tools for recipe 74 — concept-book generator.

Component-based HTML output:
  write_concept_html  — one standalone page per concept (called inside the loop)
  build_book_index    — TOC index page linking to concept pages (called at end)

Domain wrapper tools: graph_lib and style_profiles functions are wrapped here
as @spl_tool callables so they can be used with CALL in build_concept_book.spl.
The loaded domain graph is cached in _DOMAIN_CACHE for the process lifetime.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from spl.tools import spl_tool

# ── Module-level domain cache ─────────────────────────────────────────────────
# Keyed by domain_yaml filename.  Populated by setup_domain() on first CALL.

_CB_DIR = Path(__file__).parent
_DOMAIN_CACHE: dict[str, dict] = {}
_MODULE_CACHE: dict[str, object] = {}


def _cb_module(name: str):
    """Import a module from the cookbook/74_concept_book/ directory (cached)."""
    if name not in _MODULE_CACHE:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, _CB_DIR / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        _MODULE_CACHE[name] = mod
    return _MODULE_CACHE[name]


def _domain(domain_yaml: str) -> dict:
    """Return cached domain entry; raises KeyError if setup_domain not called yet."""
    return _DOMAIN_CACHE[domain_yaml]


def _domain_id_from_yaml(domain_yaml: str) -> str:
    """Derive a clean domain_id (used in page titles and back-links) from domain_yaml.

    Handles two conventions:
    - A bare filename like 'mechanics_graph.yaml', resolved by
      graph_lib.load_domain() against SPL.py's own cookbook/74_concept_book
      directory -- domain_id is the filename with '_graph.yaml'/'.yaml' stripped.
    - An absolute path like '.../public/domains/{domain_id}/input/graph.yaml',
      used for domains synced from an external pipeline (e.g. concept-book-press)
      that never gets copied into SPL.py's cookbook dir at all -- domain_id is
      the directory two levels up from the file, not derivable from the
      filename alone (every such file is literally just named 'graph.yaml').
    Without this split, a bare regex strip on the full path string produces
    garbage like '/home/user/.../linalg ch05/input/graph' as the "domain_id".
    """
    p = Path(domain_yaml)
    if p.parent.name == "input" and p.stem == "graph":
        return p.parent.parent.name
    return re.sub(r'(_graph)?\.(ya?ml|json|py)$', '', p.name)


# ── Domain lifecycle tool ─────────────────────────────────────────────────────

@spl_tool
def setup_domain(domain_yaml: str, target: str, payoff_weight: str = "1.5") -> str:
    """Load domain, validate graph, compute teaching order.

    Caches the loaded graph, domain data, primitives, and teaching order.
    Raises ValueError if the graph is cyclic or not reducible to primitives.
    Returns the teaching order as a newline-separated list.
    """
    gl = _cb_module("graph_lib")
    data = gl.load_domain(domain_yaml)  # type: ignore[attr-defined]
    graph = gl.build(data)  # type: ignore[attr-defined]
    primitives = list(data.get("primitives", {}).keys())

    if not gl.acyclic(graph):  # type: ignore[attr-defined]
        raise ValueError(f"Domain graph '{domain_yaml}' has cycles — fix the YAML before generating")
    if not gl.reducible(graph, primitives):  # type: ignore[attr-defined]
        raise ValueError(f"Domain graph '{domain_yaml}' has concepts that don't reduce to primitives")

    needed = gl.ancestors(graph, target) | {target}  # type: ignore[attr-defined]
    restricted = gl.restrict(graph, needed)  # type: ignore[attr-defined]
    order = gl.productivity_order(restricted, weight=float(payoff_weight))  # type: ignore[attr-defined]
    apps = gl.applications_of(graph, target)  # type: ignore[attr-defined]

    _DOMAIN_CACHE[domain_yaml] = {
        "gl": gl,
        "data": data,
        "graph": graph,
        "primitives": primitives,
        "order": order,
        "target": target,
        "apps": apps,
    }
    return "\n".join(order)


# ── Order accessors ───────────────────────────────────────────────────────────

@spl_tool
def order_length(domain_yaml: str) -> str:
    """Return the number of concepts in the teaching order as a string integer."""
    return str(len(_domain(domain_yaml)["order"]))


@spl_tool
def order_item(domain_yaml: str, index: str) -> str:
    """Return the concept at position index (0-based) in the teaching order."""
    return _domain(domain_yaml)["order"][int(index)]


@spl_tool
def order_bullets(domain_yaml: str) -> str:
    """Return the teaching order as a markdown bullet list."""
    return "\n".join(f"- {c}" for c in _domain(domain_yaml)["order"])


@spl_tool
def apps_list(domain_yaml: str, language: str = "en") -> str:
    """Return applications of the target concept as comma-separated labels ("none" if empty).

    Labels, not ids: this feeds write_payoff's prompt, and ids there get
    echoed verbatim into the generated prose.
    """
    cache = _domain(domain_yaml)
    return ", ".join(_label_for(cache["data"], a, language) for a in cache["apps"]) or "none"


@spl_tool
def prereq_labels(domain_yaml: str, concept: str, language: str = "en") -> str:
    """Return the concept's direct prerequisites as comma-separated labels ("none" if empty)."""
    cache = _domain(domain_yaml)
    return ", ".join(_label_for(cache["data"], p, language)
                     for p in sorted(cache["graph"].predecessors(concept))) or "none"


@spl_tool
def target_kind(domain_yaml: str) -> str:
    """Return the target node's kind: 'primitive', 'concept', or 'application'.

    Lets the workflow decide whether a target is an actual capstone
    (application) worth a payoff/applications wrap-up, versus an
    intermediate concept generated standalone (e.g. the user clicked a
    prerequisite node directly in the IDE) where a "why this is the natural
    endpoint" framing doesn't fit.
    """
    cache = _domain(domain_yaml)
    return cache["graph"].nodes[cache["target"]]["kind"]


@spl_tool
def normalize_bool(value: str) -> str:
    """Return "yes" if value is a truthy string ("yes"/"true"/"1", case-insensitive), else "no".

    Used to normalize @skip_cache so a caller passing "true"/"1" (e.g. a
    direct spl3 CLI invocation, not just the IDE's checkbox which always
    sends "yes"/"no") is honored the same way.
    """
    return "yes" if value.strip().lower() in ("yes", "true", "1") else "no"


# ── Content checks ────────────────────────────────────────────────────────────

@spl_tool
def count_new_primitives(section: str, domain_yaml: str) -> str:
    """Return the number of primitive names found in section text."""
    cache = _domain(domain_yaml)
    count = cache["gl"].new_primitives(section, cache["primitives"])  # type: ignore[attr-defined]
    return str(count)


@spl_tool
def verify_section(section: str, domain_yaml: str) -> str:
    """Run domain-specific content verification; returns 'ok' or a failure message."""
    cache = _domain(domain_yaml)
    return cache["gl"].verify_content(section, cache["data"])  # type: ignore[attr-defined]


# ── Style ─────────────────────────────────────────────────────────────────────

@spl_tool
def get_style_guide(style: str, domain_yaml: str = "") -> str:
    """Return the style instruction text for the given style profile name.

    When domain_yaml is given, its domain_id is classified into a subject
    rigor tier (rigorous/moderate/minimal — see style_profiles.infer_subject_rigor)
    so math/CS/physics content stays rigorous while biology/chemistry limits
    unnecessary formalism and humanities/arts/language domains skip it
    entirely.
    """
    sp = _cb_module("style_profiles")
    subject_rigor = "rigorous"
    if domain_yaml:
        domain_id = _domain_id_from_yaml(domain_yaml)
        subject_rigor = sp.infer_subject_rigor(domain_id)  # type: ignore[attr-defined]
    return sp.style_instruction(style, subject_rigor)  # type: ignore[attr-defined]


# ── Language ──────────────────────────────────────────────────────────────────

_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "zh": "Chinese (中文)",
    "fr": "French (Français)",
    "es": "Spanish (Español)",
    "de": "German (Deutsch)",
    "ja": "Japanese (日本語)",
    "ko": "Korean (한국어)",
    "pt": "Portuguese (Português)",
    "ru": "Russian (Русский)",
    "it": "Italian (Italiano)",
    "ar": "Arabic (العربية)",
    "hi": "Hindi (हिन्दी)",
}


@spl_tool
def language_name(code: str) -> str:
    """Map an ISO 639-1 code to an explicit language name (e.g. 'zh' -> 'Chinese (中文)').

    Spelling out the language name, rather than relying on the model to expand
    the bare code, makes the language instruction unambiguous for weaker/local
    models. Falls back to the code itself if unrecognised.
    """
    return _LANGUAGE_NAMES.get(code.strip().lower(), code)


# ── File utilities ───────────────────────────────────────────────────────────

@spl_tool
def dir_of_file(path: str) -> str:
    """Return the parent directory of a file path (creates it if needed)."""
    p = Path(path).parent
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


@spl_tool
def copy_file(src: str, dst: str) -> str:
    """Copy src to dst (creates parent dirs). Returns dst path."""
    import shutil
    dst_path = Path(dst)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst_path)
    return str(dst_path)


# ── Timing ────────────────────────────────────────────────────────────────────

@spl_tool
def now_float() -> str:
    """Return the current monotonic time as a float string (for elapsed timing)."""
    return str(time.monotonic())


@spl_tool
def elapsed_secs(start: str) -> str:
    """Return seconds elapsed since the monotonic time stored in start."""
    return f"{time.monotonic() - float(start):.1f}"


@spl_tool
def sanitize_ts(ts: str) -> str:
    """Convert an ISO timestamp to a filename-safe string (colons and T replaced)."""
    return ts.replace(":", "-").replace("T", "_")


@spl_tool
def make_log_path(log_dir: str, ts_safe: str) -> str:
    """Construct the chain-trace log file path from directory and safe timestamp."""
    return f"{log_dir}/chain_trace-{ts_safe}.md"


@spl_tool
def needs_primitive_refinement(count: str, budget: str) -> str:
    """Return 'yes' if count exceeds budget, else 'no'."""
    return "yes" if int(count) > int(budget) else "no"


# ── HTML builder — component-based ───────────────────────────────────────────

def _render(template: str, **kwargs: str) -> str:
    """Substitute {key} placeholders; safe with CSS/JS that contain literal braces."""
    for k, v in kwargs.items():
        template = template.replace('{' + k + '}', v)
    return template


_OUTPUT_DIR_RE = re.compile(r'output[\\/]([^\\/]+)\.([^\\/]+)(?:[\\/]([^\\/]+))?[\\/]html$')

_CATALOG_CACHE: dict[str, list] = {}


def _load_catalog(catalog_path: Path) -> list:
    key = str(catalog_path)
    if key not in _CATALOG_CACHE:
        try:
            import json
            _CATALOG_CACHE[key] = json.loads(catalog_path.read_text(encoding='utf-8'))
        except Exception:
            _CATALOG_CACHE[key] = []
    return _CATALOG_CACHE[key]


def _catalog_domain_name(output_dir: str, domain_id: str) -> str:
    """This domain's full display name from public/domains/catalog.json (e.g.
    'Data Science Ch5: Time Series and Forecasting') — richer than the
    auto-titlecased domain_id ('Data Science Ch05') computed elsewhere.
    Returns '' if output_dir is unset, the domain isn't in the catalog yet,
    or catalog.json can't be found/parsed — callers fall back to the
    auto-titlecased name in that case."""
    if not output_dir:
        return ''
    p = Path(output_dir)
    for parent in p.parents:
        if parent.name == domain_id:
            for entry in _load_catalog(parent.parent / 'catalog.json'):
                if entry.get('id') == domain_id:
                    return _esc(entry.get('name') or '')
            break
    return ''


def _footer_meta(output_dir: str, language: str, domain_id: str, domain_title_fallback: str) -> str:
    """Page footer text: '{domain title} (Level: … · Language: … · Model: …)'
    — a downloaded/printed PDF loses the page's own domain-picker/breadcrumb
    context, so the footer is the only place that survives to say which
    domain and variant this page came from. Level/model parsed from
    output_dir's own output/{level}.{lang}/{model}/html convention (see
    api/services/executor.py's _get_output_dir) — no separate params needed
    for those, since output_dir already encodes them for every real
    generation call."""
    level = model = ''
    if output_dir:
        m = _OUTPUT_DIR_RE.search(str(output_dir).replace('\\', '/'))
        if m:
            level, model = m.group(1), m.group(3) or ''
    bits = []
    if level:
        bits.append(f'Level: {_esc(level.title())}')
    if language:
        bits.append(f'Language: {_esc(language.upper())}')
    if model:
        bits.append(f'Model: {_esc(model)}')
    detail = ' &middot; '.join(bits)
    title = _catalog_domain_name(output_dir, domain_id) or domain_title_fallback
    if title and detail:
        return f'{title} ({detail})'
    return title or detail


@spl_tool
def concept_label(concept: str) -> str:
    """Return the human-readable label for a concept ID (underscores → spaces, title-case)."""
    return concept.replace('_', ' ').title()


def _label_for(data: dict, concept: str, language: str) -> str:
    """A node's display label in `language`: its `labels: {lang: ...}` entry if the
    graph has one, else the English label, else the title-cased id."""
    for section in ("primitives", "concepts", "applications"):
        node = (data.get(section) or {}).get(concept)
        if node:
            labels = node.get("labels") or {}
            return labels.get(language) or labels.get("en") or concept_label(concept)
    return concept_label(concept)


@spl_tool
def section_params(params_json: str, context: str) -> str:
    """Return params_json extended with a short hash of the section's context.

    The content-cache key is (concept, params). Without the context in it, a
    concept declared in two chapters with different `defines` text shares one
    cache slot: a later chapter silently reuses the earlier chapter's
    section, and with skip_cache the last chapter to run overwrites it for
    everyone. Hashing the context gives each distinct definition its own
    entry, and editing a node's `defines` invalidates its cached section
    automatically.
    """
    import hashlib
    import json
    params = json.loads(params_json) if params_json else {}
    params["ctx"] = hashlib.sha256((context or "").encode("utf-8")).hexdigest()[:16]
    return json.dumps(params, sort_keys=True, ensure_ascii=False)


def _has_label(data: dict, concept: str, language: str) -> bool:
    """True if the graph gives this concept an explicit label in `language`."""
    for section in ("primitives", "concepts", "applications"):
        node = (data.get(section) or {}).get(concept)
        if node:
            return bool((node.get("labels") or {}).get(language))
    return False


@spl_tool
def localized_label(domain_yaml: str, concept: str, language: str = "en") -> str:
    """Return the concept's display label in `language` (see _label_for).

    Used for section headings, page titles and the book TOC, so a zh page
    gets a Chinese heading rather than the English title-cased id.
    """
    return _label_for(_domain(domain_yaml)["data"], concept, language)


@spl_tool
def concept_context(domain_yaml: str, concept: str) -> str:
    """Return the concept's own `defines` text from the domain graph, for use
    as write_section's "surrounding context" argument.

    Looked up from the already-cached domain data (setup_domain() must have
    run first), across primitives/concepts/applications. Falls back to the
    bare concept id if the node or its `defines` field is missing, so a
    domain without rich definitions degrades gracefully rather than erroring.

    This is also the hook an external pipeline (e.g. concept-book-press's
    publish pipeline) uses for cross-chapter concept reuse: it can annotate
    a chapter's own `defines` text with "already introduced in Chapter N as:
    ..." before syncing/generating, and that annotation flows straight into
    the generation prompt through this same lookup — no separate mechanism
    needed.
    """
    data = _domain(domain_yaml)["data"]
    for section in ("primitives", "concepts", "applications"):
        node = (data.get(section) or {}).get(concept)
        if node:
            context = node.get("defines") or concept
            diagram = node.get("diagram")
            if diagram:
                dtype = diagram.get("type", "auto")
                hint = diagram.get("hint", "")
                context += f" [Diagram: {dtype} — {hint}]"
            return context
    return concept


@spl_tool
def write_concept_html(concept: str, section: str, domain_yaml: str, output_dir: str, language: str = "en") -> str:
    """Write a standalone HTML page for one concept to output_dir/concept_{concept}[_{language}].html.

    The filename is suffixed with the language code for every language except English
    (`en` stays unsuffixed for backward compatibility with existing links/bookmarks),
    so re-running the same domain in a different language does not overwrite the
    other language's pages.
    """
    if not output_dir:
        return ""
    domain_id = _domain_id_from_yaml(domain_yaml)
    domain_title = _esc(domain_id.replace('_', ' ').title())
    label = localized_label(domain_yaml, concept, language)
    if _has_label(_domain(domain_yaml)["data"], concept, language):
        # The graph names this concept in `language`: make the section's leading
        # H2 match it, whatever the LLM wrote there (the id, the English
        # title-case label, its own translation). Also fixes sections served
        # from the content cache without an LLM call.
        section = re.sub(r'\A\s*##[ \t]+[^\n]*', f'## {label}', section, count=1)
    else:
        # No label for this language: only replace a bare concept-id heading,
        # keeping e.g. the LLM's own translated heading on a non-English page.
        section = re.sub(
            r'^##\s+' + re.escape(concept) + r'[ \t]*$',
            f'## {label}',
            section, count=1, flags=re.MULTILINE,
        )
    lang_attr = f' lang="{language}"' if language and language != 'en' else ' lang="en"'
    html = _render(
        _CONCEPT_PAGE_TEMPLATE,
        lang_attr=lang_attr,
        concept_title=_esc(label),
        domain_title=domain_title,
        body=_md_to_html(section),
        footer_meta=_footer_meta(output_dir, language, domain_id, domain_title),
    )
    suffix = f"_{language}" if language and language != "en" else ""
    out = Path(output_dir) / f"concept_{concept}{suffix}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return str(out)


# Fixed strings on the book index page, per language (English fallback).
# Source of truth is the `book:` block of locales/ui.yaml (shared with the
# frontend); these built-in English strings are used when that file is absent,
# e.g. when spl/ is copied into a repo without locales/.
_BOOK_UI_DEFAULT: dict[str, str] = {"book": "Concept Book", "contents": "Contents", "payoff": "Payoff"}
_LOCALES_DIR = Path(os.environ.get("CB_LOCALES_DIR") or _CB_DIR.parent / "locales")
_BOOK_UI_CACHE: dict[str, dict] | None = None


def _book_ui(language: str) -> dict[str, str]:
    """Book-page strings for `language`, falling back key by key to English."""
    global _BOOK_UI_CACHE
    if _BOOK_UI_CACHE is None:
        try:
            import yaml
            _BOOK_UI_CACHE = (yaml.safe_load((_LOCALES_DIR / "ui.yaml").read_text(encoding="utf-8")) or {}).get("book", {})
        except (OSError, ImportError):
            _BOOK_UI_CACHE = {}
    ui = dict(_BOOK_UI_DEFAULT)
    for key, texts in _BOOK_UI_CACHE.items():
        ui[key] = texts.get(language) or texts.get("en") or ui.get(key, key)
    return ui


@spl_tool
def build_book_index(domain_yaml: str, target: str, language: str, output_dir: str, payoff: str) -> str:
    """Build book_{target}[_{language}].html — a TOC index linking to individual concept pages.

    Filename and links carry the same language-suffix convention as
    write_concept_html: unsuffixed for English, `_{language}` otherwise.
    """
    if not output_dir:
        return ""
    cache = _domain(domain_yaml)
    order: list[str] = cache["order"]
    domain = _domain_id_from_yaml(domain_yaml)
    domain_title = _esc(domain.replace('_', ' ').title())
    lang_attr = f' lang="{language}"' if language and language != 'en' else ' lang="en"'
    suffix = f"_{language}" if language and language != "en" else ""

    toc_items = []
    for concept in order:
        label = _esc(localized_label(domain_yaml, concept, language))
        cls = ' class="toc-target"' if concept == target else ''
        toc_items.append(f'<li{cls}><a href="concept_{concept}{suffix}.html">{label}</a></li>')
    toc_html = '<ol>\n' + '\n'.join(toc_items) + '\n</ol>'

    ui = _book_ui(language)
    # write_payoff is told to begin with "## Payoff"; show it in the book's language.
    payoff = re.sub(r'\A\s*##[ \t]+Payoff\b[^\n]*', f"## {ui['payoff']}", payoff)
    # Non-application targets never get a payoff (see build_concept_book.spl's
    # target_kind gating) — render no empty <section></section> for them.
    payoff_html = f'<section>\n      {_md_to_html(payoff)}\n    </section>' if payoff.strip() else ''
    html = _render(
        _BOOK_INDEX_TEMPLATE,
        lang_attr=lang_attr,
        domain_title=domain_title,
        target_title=_esc(localized_label(domain_yaml, target, language)),
        book_label=_esc(ui["book"]),
        contents_label=_esc(ui["contents"]),
        toc=toc_html,
        payoff=payoff_html,
        footer_meta=_footer_meta(output_dir, language, domain, domain_title),
    )
    out = Path(output_dir) / f"book_{target}{suffix}.html"
    out.write_text(html, encoding="utf-8")
    return str(out)


# ── internal helpers ──────────────────────────────────────────────────────────

def _esc(text: str) -> str:
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _inline_md(text: str) -> str:
    """Bold, italic, backtick-code.  Leaves $ LaTeX delimiters untouched."""
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\*(.+?)\*', r'<em>\1</em>', text)
    text = re.sub(r'`([^`]+)`', lambda m: f'<code>{_esc(m.group(1))}</code>', text)
    return text


_TABLE_SEP_RE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')
_LIST_RE = re.compile(r'^(\s*)([-*+]|\d+[.)])\s+(.+)$')


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|'):
        line = line[:-1]
    # keep "\|" and "|" inside $...$ out of scope: LLM tables rarely use them
    return [c.strip() for c in line.split('|')]


def _render_table(rows: list[str]) -> str:
    head = _split_row(rows[0])
    body = [_split_row(r) for r in rows[2:]]
    h = ''.join(f'<th>{_inline_md(c)}</th>' for c in head)
    b = ''.join(
        '<tr>' + ''.join(f'<td>{_inline_md(c)}</td>' for c in r) + '</tr>' for r in body
    )
    return (f'<table class="cb-table"><thead><tr>{h}</tr></thead>'
            f'<tbody>{b}</tbody></table>')


def _render_list(items: list[tuple[int, str, str]]) -> str:
    """items: (indent, 'ul'|'ol', text) → nested <ul>/<ol> HTML."""
    out: list[str] = []
    stack: list[tuple[int, str]] = []   # (indent, tag)
    for indent, tag, text in items:
        while stack and indent < stack[-1][0]:
            out.append(f'</li></{stack.pop()[1]}>')
        if stack and indent == stack[-1][0]:
            if stack[-1][1] == tag:
                out.append('</li>')
            else:
                out.append(f'</li></{stack.pop()[1]}>')
                stack.append((indent, tag)); out.append(f'<{tag}>')
        elif not stack or indent > stack[-1][0]:
            stack.append((indent, tag)); out.append(f'<{tag}>')
        out.append(f'<li>{_inline_md(text)}')
    while stack:
        out.append(f'</li></{stack.pop()[1]}>')
    return ''.join(out)


def _md_to_html(md: str) -> str:
    """Minimal Markdown → HTML.  Preserves $...$ and $$...$$ for MathJax."""
    lines = md.split('\n')
    list_buf: list[tuple[int, str, str]] = []
    table_buf: list[str] = []

    def flush_blocks() -> None:
        if list_buf:
            out.append(_render_list(list_buf)); list_buf.clear()
        if table_buf:
            if len(table_buf) >= 2 and _TABLE_SEP_RE.match(table_buf[1]):
                out.append(_render_table(table_buf))
            else:
                para_buf.extend(_inline_md(r) for r in table_buf)
                flush_para_raw()
            table_buf.clear()
    out: list[str] = []
    in_code = False
    in_dmath = False   # inside a multi-line $$ ... $$ block
    code_buf: list[str] = []
    math_buf: list[str] = []
    para_buf: list[str] = []

    def flush_para_raw() -> None:
        if para_buf:
            out.append(f'<p>{" ".join(para_buf)}</p>')
            para_buf.clear()

    def flush_para() -> None:
        flush_para_raw()
        flush_blocks()

    # diagram feature state (raw HTML passthrough + mermaid fence lang tag)
    in_raw_html = False
    raw_html_buf: list[str] = []
    code_lang = ''

    for line in lines:
        # ── raw HTML passthrough (cb-figure blocks from diagram Option B) ─────
        # Only <figure class="cb-figure"> is passed through unescaped; all other
        # HTML is still escaped by _inline_md for XSS safety.
        if not in_raw_html and line.startswith('<figure'):
            flush_para()
            in_raw_html = True
            raw_html_buf = [line]
            continue
        if in_raw_html:
            raw_html_buf.append(line)
            if '</figure>' in line:
                out.append('\n'.join(raw_html_buf))
                raw_html_buf.clear()
                in_raw_html = False
            continue

        # ── fenced code blocks ────────────────────────────────────────────────
        if line.startswith('```'):
            if in_code:
                if code_lang == 'mermaid':
                    # Preserve unescaped so mermaid.js can parse the diagram.
                    out.append(f'<pre class="mermaid">{chr(10).join(code_buf)}</pre>')
                else:
                    out.append(f'<pre><code>{_esc(chr(10).join(code_buf))}</code></pre>')
                code_buf.clear()
                code_lang = ''
                in_code = False
            else:
                flush_para()
                code_lang = line[3:].strip().lower()
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue

        # ── display math ($$ ... $$) ──────────────────────────────────────────
        # A line that is *only* $$ (possibly with whitespace) is a block delimiter.
        # A line like $$...$$ (content on same line) is a self-closing block.
        if re.match(r'^\s*\$\$', line):
            stripped = line.strip()
            # Self-contained: $$ ... $$ on one line (content between the delimiters)
            if stripped != '$$' and stripped.endswith('$$') and len(stripped) > 4:
                flush_para()
                out.append(line)
                continue
            # Toggle multi-line block
            if in_dmath:
                out.append('$$\n' + '\n'.join(math_buf) + '\n$$')
                math_buf.clear()
                in_dmath = False
            else:
                flush_para()
                in_dmath = True
            continue
        if in_dmath:
            math_buf.append(line)
            continue

        # ── headings ──────────────────────────────────────────────────────────
        m = re.match(r'^(#{1,6})\s+(.+)$', line)
        if m:
            flush_para()
            lvl = len(m.group(1))
            text = _inline_md(m.group(2))
            slug = re.sub(r'\W+', '-', m.group(2).lower()).strip('-')
            out.append(f'<h{lvl} id="{slug}">{text}</h{lvl}>')
            continue

        # ── table rows (consecutive lines starting with "|") ──────────────────
        if line.lstrip().startswith('|'):
            flush_para_raw()
            if list_buf:
                out.append(_render_list(list_buf)); list_buf.clear()
            table_buf.append(line)
            continue
        if table_buf:
            flush_blocks()

        # ── list items (bullet or numbered, indentation = nesting) ────────────
        m = _LIST_RE.match(line)
        if m and not re.match(r'^---+$', line.strip()):
            flush_para_raw()
            tag = 'ol' if m.group(2)[0].isdigit() else 'ul'
            list_buf.append((len(m.group(1).expandtabs(4)), tag, m.group(3)))
            continue
        if list_buf and line.strip() and line.startswith((' ', '\t')):
            # lazy continuation of the previous list item
            i, t, txt = list_buf[-1]
            list_buf[-1] = (i, t, txt + ' ' + line.strip())
            continue
        if list_buf:
            flush_blocks()

        # Horizontal rule
        if re.match(r'^---+$', line.strip()):
            flush_para()
            out.append('<hr>')
            continue

        # Blank line → paragraph break
        if not line.strip():
            flush_para()
            continue

        para_buf.append(_inline_md(line))

    flush_para()
    flush_blocks()
    return '\n'.join(out)


_SHARED_CSS = """\
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Georgia,serif;background:#fafaf8;color:#1a1a1a;line-height:1.7}
h2{font-size:1.45rem;color:#1e3a5f;margin-bottom:12px}
h3{font-size:1.1rem;color:#2e4a7f;margin:20px 0 8px}
h4{font-size:1rem;color:#3a5a8f;margin:16px 0 6px}
p{margin-bottom:16px;font-size:1rem}
ul,ol{margin:0 0 16px 24px}
li{margin-bottom:6px;font-size:1rem}
li>ul,li>ol{margin:6px 0 0 20px}
table.cb-table{border-collapse:collapse;margin:16px 0;font-size:.95rem}
table.cb-table th,table.cb-table td{border:1px solid #d8d8d0;padding:6px 12px;text-align:left}
table.cb-table th{background:#f0f0ea;color:#1e3a5f}
pre{background:#f4f4f0;border:1px solid #d8d8d0;border-radius:6px;
    padding:16px 20px;overflow-x:auto;margin:16px 0}
code{font-family:Menlo,Consolas,monospace;font-size:.87em}
p code{background:#f0f0ea;padding:1px 4px;border-radius:3px}
footer.spl-credit{margin-top:32px;padding-top:16px;border-top:1px solid #e0e0d8;
      font-family:system-ui,sans-serif;font-size:.78rem;color:#999;text-align:center}
footer.spl-credit a{color:#2563eb;text-decoration:none}
footer.spl-credit span{display:block}
footer.spl-credit .spl-credit__meta{margin-bottom:4px}
.cb-figure{margin:24px 0;text-align:center}
.cb-figure img{max-width:100%;height:auto;border:1px solid #e0e0d8;border-radius:6px}
figcaption{font-size:.82rem;color:#666;margin-top:8px;font-style:italic;text-align:center}
pre.mermaid{background:none;border:none;padding:0;overflow:visible;margin:16px 0}"""

_MATHJAX_HEAD = """\
<script>
MathJax = {
  loader: { load: ['[tex]/mathtools'] },
  tex: { inlineMath: [['$','$'],['\\\\(','\\\\)']], displayMath: [['$$','$$'],['\\\\[','\\\\]']],
         packages: { '[+]': ['mathtools'] } },
  options: { skipHtmlTags: ['script','noscript','style','textarea','pre','code'] }
};
</script>
<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js" async></script>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>mermaid.initialize({ startOnLoad: true, theme: 'neutral' });</script>"""

_CONCEPT_PAGE_TEMPLATE = """\
<!DOCTYPE html>
<html{lang_attr}>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{concept_title} | {domain_title}</title>
""" + _MATHJAX_HEAD + """
<style>
""" + _SHARED_CSS + """
.page{max-width:780px;margin:0 auto;padding:40px 32px}
section{margin-bottom:48px;border-top:1px solid #e0e0d8;padding-top:36px}
section:first-of-type{border-top:none;padding-top:0}
</style>
</head>
<body>
<div class="page">
  <main>
    {body}
  </main>
  <footer class="spl-credit"><span class="spl-credit__meta">{footer_meta}</span><span class="spl-credit__powered">Generated and Powered by <a href="https://github.com/digital-duck/SPL.py" target="_blank" rel="noopener">SPL</a></span></footer>
</div>
</body>
</html>"""

_BOOK_INDEX_TEMPLATE = """\
<!DOCTYPE html>
<html{lang_attr}>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{book_label}: {target_title} — {domain_title}</title>
""" + _MATHJAX_HEAD + """
<style>
""" + _SHARED_CSS + """
.page{display:grid;grid-template-columns:260px 1fr;min-height:100vh}
nav.toc{position:sticky;top:0;height:100vh;overflow-y:auto;
        background:#1e3a5f;color:#e8f0fe;padding:24px 16px}
nav.toc h2{font-size:.75rem;letter-spacing:.1em;text-transform:uppercase;
           color:#90b4e8;margin-bottom:14px;font-family:system-ui,sans-serif}
nav.toc ol{list-style:decimal inside;padding:0}
nav.toc li{margin-bottom:7px;font-size:.85rem;line-height:1.4;font-family:system-ui,sans-serif}
nav.toc a{color:#a8c8f0;text-decoration:none}
nav.toc a:hover{color:#fff}
nav.toc li.toc-target{font-weight:700}
nav.toc li.toc-target a{color:#fff}
main{padding:48px 64px;max-width:860px}
h1.book-title{font-size:2rem;color:#1e3a5f;margin-bottom:4px}
.subtitle{color:#666;margin-bottom:48px;font-size:1rem;font-style:italic;font-family:system-ui,sans-serif}
section{margin-bottom:56px;border-top:1px solid #e0e0d8;padding-top:40px}
section:first-of-type{border-top:none;padding-top:0}
@media(max-width:768px){.page{grid-template-columns:1fr}
nav.toc{position:relative;height:auto}}
</style>
</head>
<body>
<div class="page">
  <nav class="toc">
    <h2>{contents_label}</h2>
    {toc}
  </nav>
  <main>
    <h1 class="book-title">{book_label}: {target_title}</h1>
    <p class="subtitle">{domain_title} &middot; Generated by SPL</p>
    <section>
      {payoff}
    </section>
    <footer class="spl-credit"><span class="spl-credit__meta">{footer_meta}</span><span class="spl-credit__powered">Generated and Powered by <a href="https://github.com/digital-duck/SPL.py" target="_blank" rel="noopener">SPL</a></span></footer>
  </main>
</div>
</body>
</html>"""
