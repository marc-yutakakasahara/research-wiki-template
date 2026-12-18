"""Deterministic link-graph checks for wiki/ (the mechanical half of Karpathy's lint).

Finds, without any LLM call:
- orphan pages (no inbound links from other wiki pages; the index does not count)
- isolated pages (no inbound and no outbound links)
- broken links (target page does not exist)
- pages missing the frontmatter the index needs (type, category, summary)
- pages with the same title (likely duplicates)

Both link styles are understood: Obsidian `[[wiki/slug.md|Title]]` / `[[slug]]`
and markdown `[Title](slug.md)`. Footnote lines (citations to raw/) are ignored.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wiki_common import WIKI_ROOT, parse_frontmatter

EXCLUDED = {"00-index.md", "index.md"}
PAGE_TYPES = ("overview", "concept", "entity", "synthesis", "source")
REQUIRED_KEYS = ("type", "category", "summary")

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+?)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
_MDLINK_RE = re.compile(r"\]\(\s*<?([^)\s>]+?\.md)>?(?:#[^)]*)?\s*\)")
_FOOTNOTE_LINE_RE = re.compile(r"^\[\^[^\]]+\]:", re.MULTILINE)


def normalize_target(target: str) -> str | None:
    """Map a link target to a wiki page slug, or None when it is not a wiki page."""
    t = target.strip().replace("\\", "/")
    if not t or "://" in t or t.startswith("mailto:"):
        return None
    if t.startswith(("raw/", "../raw/", "sources/", "../sources/", "reports/", "../reports/", "style/", "../style/")):
        return None
    if t.startswith("./"):
        t = t[2:]
    if t.startswith("../wiki/"):
        t = t[len("../") :]
    if t.startswith("wiki/"):
        t = t[len("wiki/") :]
    if "/" in t:  # some other folder
        return None
    if t.lower().endswith(".md"):
        t = t[:-3]
    return t or None


def extract_links(body: str) -> set[str]:
    """Return slugs linked from a page body, ignoring footnote definition lines."""
    lines = [ln for ln in body.splitlines() if not _FOOTNOTE_LINE_RE.match(ln)]
    text = "\n".join(lines)
    out: set[str] = set()
    for m in _WIKILINK_RE.finditer(text):
        slug = normalize_target(m.group(1))
        if slug:
            out.add(slug)
    for m in _MDLINK_RE.finditer(text):
        slug = normalize_target(m.group(1))
        if slug:
            out.add(slug)
    return out


@dataclass
class Page:
    slug: str
    title: str
    meta: dict[str, Any]
    out_links: set[str] = field(default_factory=set)
    in_links: set[str] = field(default_factory=set)


def load_pages(wiki_root: Path = WIKI_ROOT) -> dict[str, Page]:
    pages: dict[str, Page] = {}
    wiki_dir = wiki_root / "wiki"
    if not wiki_dir.is_dir():
        return pages
    for p in sorted(wiki_dir.glob("*.md")):
        if p.name in EXCLUDED:
            continue
        meta, body = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        title = str(meta.get("title") or p.stem).strip()
        pages[p.stem] = Page(slug=p.stem, title=title, meta=meta, out_links=extract_links(body) - {p.stem})
    for page in pages.values():
        for target in page.out_links:
            if target in pages:
                pages[target].in_links.add(page.slug)
    return pages


def analyze(wiki_root: Path = WIKI_ROOT) -> dict[str, Any]:
    pages = load_pages(wiki_root)
    broken: list[dict[str, str]] = []
    for page in pages.values():
        for target in sorted(page.out_links):
            if target not in pages:
                broken.append({"page": page.slug, "target": target})
    orphans = sorted(s for s, p in pages.items() if not p.in_links)
    isolated = sorted(s for s, p in pages.items() if not p.in_links and not p.out_links)
    missing_meta = {
        s: [k for k in REQUIRED_KEYS if not str(p.meta.get(k) or "").strip()]
        for s, p in pages.items()
    }
    missing_meta = {s: ks for s, ks in missing_meta.items() if ks}
    bad_type = sorted(
        s for s, p in pages.items() if p.meta.get("type") and str(p.meta.get("type")).strip() not in PAGE_TYPES
    )
    by_title: dict[str, list[str]] = {}
    for s, p in pages.items():
        key = re.sub(r"\W+", " ", p.title.lower()).strip()
        by_title.setdefault(key, []).append(s)
    duplicates = [sorted(v) for v in by_title.values() if len(v) > 1]
    type_counts: dict[str, int] = {}
    for p in pages.values():
        t = str(p.meta.get("type") or "unset").strip()
        type_counts[t] = type_counts.get(t, 0) + 1
    linked_pages = sum(1 for p in pages.values() if p.out_links)
    return {
        "pages": len(pages),
        "pages_with_outbound_links": linked_pages,
        "type_counts": dict(sorted(type_counts.items())),
        "orphans": orphans,
        "isolated": isolated,
        "broken_links": broken,
        "missing_frontmatter": missing_meta,
        "unknown_type": bad_type,
        "possible_duplicates": duplicates,
        "inbound_counts": {s: len(p.in_links) for s, p in pages.items()},
    }


def most_isolated(wiki_root: Path = WIKI_ROOT, limit: int = 5, skip: set[str] | None = None) -> list[str]:
    """Source pages with the fewest links in and out, for the connect pass."""
    pages = load_pages(wiki_root)
    skip = skip or set()
    cands = [
        p for p in pages.values()
        if p.slug not in skip and str(p.meta.get("type") or "source").strip() == "source"
    ]
    cands.sort(key=lambda p: (len(p.in_links) + len(p.out_links), p.slug))
    return [p.slug for p in cands[:limit]]


def render_markdown(result: dict[str, Any], max_items: int = 40) -> str:
    def _lst(items: list[str]) -> str:
        shown = items[:max_items]
        more = f"\n- … and {len(items) - len(shown)} more" if len(items) > len(shown) else ""
        return ("\n".join(f"- {i}" for i in shown) or "- none") + more

    lines = [
        f"Pages: {result['pages']}; pages that link to at least one other page: {result['pages_with_outbound_links']}.",
        f"Page types: {', '.join(f'{k} {v}' for k, v in result['type_counts'].items())}.",
        "",
        f"### Orphans (no inbound links): {len(result['orphans'])}",
        _lst(result["orphans"]),
        "",
        f"### Broken links: {len(result['broken_links'])}",
        _lst([f"{b['page']} -> {b['target']}" for b in result["broken_links"]]),
        "",
        f"### Missing frontmatter (type/category/summary): {len(result['missing_frontmatter'])}",
        _lst([f"{s}: {', '.join(ks)}" for s, ks in sorted(result["missing_frontmatter"].items())]),
        "",
        f"### Possible duplicates (same title): {len(result['possible_duplicates'])}",
        _lst([", ".join(d) for d in result["possible_duplicates"]]),
    ]
    if result["unknown_type"]:
        lines += ["", f"### Unknown `type` values: {len(result['unknown_type'])}", _lst(result["unknown_type"])]
    return "\n".join(lines) + "\n"


def write_report(wiki_root: Path = WIKI_ROOT, result: dict[str, Any] | None = None) -> Path:
    result = result or analyze(wiki_root)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M")
    out = wiki_root / "reports" / "lint" / f"{stamp}-link-graph.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# Link graph check ({stamp} UTC)\n\n" + render_markdown(result, max_items=500), encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic wiki link-graph lint")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    parser.add_argument("--json", action="store_true", help="Print full JSON instead of markdown")
    parser.add_argument("--write-report", action="store_true", help="Also save reports/lint/<stamp>-link-graph.md")
    args = parser.parse_args()
    root = Path(args.wiki_root).expanduser().resolve()
    result = analyze(root)
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else render_markdown(result))
    if args.write_report:
        print(write_report(root, result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
