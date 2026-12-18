"""Rebuild wiki/00-index.md from the pages themselves (Karpathy's index.md).

The index is a content catalog: every page, grouped by type and category, with
a link, a one-line summary and small metadata (language, distinct raw sources,
fact-check state). It is generated, never hand-edited, so it cannot drift:
- each page's `category` and `summary` come from its own frontmatter;
- the fact-check state is counted from the page's footnotes, so it is never stale;
- every page in wiki/ appears exactly once.

History does not belong here. It lives in log.md (see wiki_log.py).

Pages that do not have `category`/`summary` yet fall back to what the current
index says about them, so the first run loses nothing. Run
migrate_karpathy_align.py once to copy those values into frontmatter.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

from wiki_common import WIKI_ROOT, parse_frontmatter

INDEX_NAME = "00-index.md"
EXCLUDED = {"00-index.md", "index.md"}
UNCATEGORIZED = "Uncategorized"
TYPE_SECTIONS = (
    ("overview", "Overviews"),
    ("synthesis", "Syntheses and filed answers"),
    ("concept", "Concepts"),
    ("entity", "Entities (people, organizations, models, datasets)"),
)
CATEGORY_SECTIONS = {"Pages", "Source summaries"}
SOURCE_TYPES = {"source", "", "none"}
TYPE_ALIASES = {"answer": "synthesis", "comparison": "synthesis"}

# Same footnote grammar as tally_sources.py.
FOOTNOTE_RE = re.compile(
    r"^\[\^[^\]]+\]:\s*([^|\n]+?)\s*\|\s*\"([^\"]+)\"\s*(?:\|\s*status:\s*(supported|contested|unverified|refuted))?\s*$",
    re.MULTILINE | re.IGNORECASE,
)

# Legacy index bullets: "- [Title](slug.md) — summary" and "- [[wiki/slug.md]] — summary".
_LEGACY_MD_RE = re.compile(r"^-\s*\[(?P<title>[^\]]+)\]\((?P<slug>[^)\s]+?)\.md\)\s*[—–-]\s*(?P<summary>.+)$")
_LEGACY_WIKI_RE = re.compile(r"^-\s*\[\[(?:wiki/)?(?P<slug>[^\]|#]+?)(?:\.md)?(?:\|(?P<title>[^\]]*))?\]\]\s*[—–-]\s*(?P<summary>.+)$")
_LANG_PREFIX_RE = re.compile(r"^\((?P<lang>[a-z]{2})\)\s*")
_STALE_TAIL_RES = (
    re.compile(r"\s*\((?:Stage 1 draft|Stage 1)[^)]*\)\s*\.?$", re.IGNORECASE),
    re.compile(r";[^;]*(?:not yet fact-checked|fact-check(?:ed)?|unverified|Stage 1)[^;]*$", re.IGNORECASE),
)


def clean_legacy_summary(summary: str) -> str:
    """Drop the language prefix and stale fact-check notes from an old index summary."""
    s = re.sub(r"\s*\*\(.*\)\*\s*$", "", summary.strip())  # metadata tail written by this script
    s = _LANG_PREFIX_RE.sub("", s)
    for rx in _STALE_TAIL_RES:
        s = rx.sub("", s).strip()
    s = s.rstrip(" ;,")
    if s and not s.endswith((".", "。", "?", "!", "」", ")", "…")):
        s += "."
    return s


def parse_legacy_index(text: str) -> dict[str, dict[str, str]]:
    """Read category and summary per slug from an existing hand-made index.

    Categorized bullets under `## Pages` win; the `[[wiki/...]]` bullets that the
    pipeline appended elsewhere only fill gaps, with no category.
    """
    out: dict[str, dict[str, str]] = {}
    section = ""
    category = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            section = line[3:].strip()
            category = ""
            continue
        if line.startswith("### "):
            category = line[4:].strip() if section in CATEGORY_SECTIONS else ""
            continue
        m = _LEGACY_MD_RE.match(line) or _LEGACY_WIKI_RE.match(line)
        if not m:
            continue
        slug = m.group("slug").strip()
        if slug.startswith("wiki/"):
            slug = slug[len("wiki/") :]
        if "/" in slug or slug.startswith("raw"):
            continue
        entry = {
            "category": category if section in CATEGORY_SECTIONS and category != UNCATEGORIZED else "",
            "summary": clean_legacy_summary(m.group("summary")),
            "title": (m.group("title") or "").strip(),
        }
        prev = out.get(slug)
        if prev is None or (not prev["category"] and entry["category"]):
            out[slug] = entry
    return out


def factcheck_state(body: str) -> tuple[str, int]:
    """Return (human-readable fact-check state, number of distinct raw sources)."""
    counts = {"supported": 0, "contested": 0, "refuted": 0, "unverified": 0}
    sources: set[str] = set()
    total = 0
    for m in FOOTNOTE_RE.finditer(body):
        total += 1
        sources.add(m.group(1).strip())
        status = (m.group(3) or "unverified").lower()
        counts[status] = counts.get(status, 0) + 1
    if total == 0:
        return "no quote footnotes", 0
    checked = total - counts["unverified"]
    if checked == 0:
        return f"not fact-checked yet, {total} quote{'s' if total != 1 else ''}", len(sources)
    parts = [f"{checked}/{total} quotes checked"]
    if counts["contested"]:
        parts.append(f"{counts['contested']} contested")
    if counts["refuted"]:
        parts.append(f"{counts['refuted']} refuted")
    return ", ".join(parts), len(sources)


def _first_sentence(body: str) -> str:
    for para in re.split(r"\n\s*\n", body):
        p = para.strip()
        if not p or p.startswith(("#", "[^", "|", "-", "*", ">", "!", "<")):
            continue
        p = re.sub(r"\[\^[^\]]+\]", "", p)
        p = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", p)
        p = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
        p = " ".join(p.split())
        m = re.match(r"(.{40,}?[.。!?])(\s|$)", p) or re.match(r"(.+?[。!?])", p)
        return m.group(1) if m else p
    return ""


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", str(text).lower()).strip()


def collect_pages(wiki_root: Path, legacy: dict[str, dict[str, str]] | None = None) -> list[dict[str, Any]]:
    legacy = legacy or {}
    pages = []
    wiki_dir = wiki_root / "wiki"
    for p in sorted(wiki_dir.glob("*.md")):
        if p.name in EXCLUDED:
            continue
        meta, body = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        old = legacy.get(p.stem, {})
        ptype = str(meta.get("type") or "source").strip().lower()
        ptype = TYPE_ALIASES.get(ptype, ptype)
        state, n_sources = factcheck_state(body)
        title = str(meta.get("title") or old.get("title") or p.stem).strip()
        summary = str(meta.get("summary") or "").strip()
        if not summary:
            legacy_summary = old.get("summary", "")
            # Pipeline-appended bullets only repeat the title; use the page's first sentence then.
            if _norm(legacy_summary) and _norm(legacy_summary) not in _norm(title) and _norm(title) not in _norm(legacy_summary):
                summary = legacy_summary
            else:
                summary = _first_sentence(body)
        pages.append(
            {
                "slug": p.stem,
                "title": title,
                "lang": str(meta.get("lang") or "").strip(),
                "type": ptype,
                "category": str(meta.get("category") or old.get("category") or "").strip() or UNCATEGORIZED,
                "summary": summary,
                "updated": str(meta.get("updated") or "").strip(),
                "state": state,
                "n_sources": n_sources,
            }
        )
    return pages


def _bullet(page: dict[str, Any]) -> str:
    title = page["title"].replace("|", "/").replace("]]", "] ]")
    bits = []
    if page["lang"]:
        bits.append(page["lang"])
    if page["n_sources"]:
        bits.append(f"{page['n_sources']} source{'s' if page['n_sources'] != 1 else ''}")
    if page["type"] in SOURCE_TYPES or page["n_sources"]:
        bits.append(page["state"])
    if page["updated"]:
        bits.append(f"updated {page['updated']}")
    meta = f" *({'; '.join(bits)})*" if bits else ""
    text = page["summary"]
    if len(text) > 240:
        text = text[:237].rstrip() + "…"
    summary = f" — {text}" if text else ""
    return f"- [[wiki/{page['slug']}.md|{title}]]{summary}{meta}"


def render_index(pages: list[dict[str, Any]]) -> str:
    n_src = sum(1 for p in pages if p["type"] in SOURCE_TYPES)
    lines = [
        "---",
        "lang: en",
        "title: Wiki Index",
        "generated: true",
        "---",
        "",
        "# Wiki Index",
        "",
        "Read this file first before answering queries or ingesting new sources.",
        "It is rebuilt by `scripts/build_index.py` after every run, so do not edit it by hand:",
        "change a page's `category` or `summary` frontmatter instead.",
        "History is in [[log]]; corrections are in [[errata]]; open questions are in [[questions]].",
        "",
        f"{len(pages)} pages: {len(pages) - n_src} topic pages and {n_src} source summaries.",
    ]
    for type_key, heading in TYPE_SECTIONS:
        group = sorted((p for p in pages if p["type"] == type_key), key=lambda p: p["title"].lower())
        if not group:
            continue
        lines += ["", f"## {heading}", ""]
        lines += [_bullet(p) for p in group]
    other_types = sorted({p["type"] for p in pages} - {t for t, _ in TYPE_SECTIONS} - SOURCE_TYPES)
    for t in other_types:
        group = sorted((p for p in pages if p["type"] == t), key=lambda p: p["title"].lower())
        lines += ["", f"## Other: {t}", ""]
        lines += [_bullet(p) for p in group]
    sources = [p for p in pages if p["type"] in SOURCE_TYPES]
    if sources:
        lines += ["", "## Source summaries"]
        cats = sorted({p["category"] for p in sources}, key=lambda c: (c == UNCATEGORIZED, c.lower()))
        for cat in cats:
            group = sorted((p for p in sources if p["category"] == cat), key=lambda p: p["title"].lower())
            lines += ["", f"### {cat}", ""]
            lines += [_bullet(p) for p in group]
    return "\n".join(lines) + "\n"


def build_index(wiki_root: Path = WIKI_ROOT, dry_run: bool = False) -> tuple[bool, str]:
    """Rebuild the index. Returns (changed, new_text). Writes only when the text changed."""
    index_path = wiki_root / "wiki" / INDEX_NAME
    if not index_path.parent.is_dir():
        return False, ""
    old_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    legacy = parse_legacy_index(old_text) if old_text else {}
    new_text = render_index(collect_pages(wiki_root, legacy))
    changed = new_text != old_text
    if changed and not dry_run:
        index_path.write_text(new_text, encoding="utf-8")
    return changed, new_text


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild wiki/00-index.md from page frontmatter")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    parser.add_argument("--dry-run", action="store_true", help="Print the index instead of writing it")
    args = parser.parse_args()
    root = Path(args.wiki_root).expanduser().resolve()
    changed, text = build_index(root, dry_run=args.dry_run)
    if args.dry_run:
        print(text)
    else:
        print("index rebuilt" if changed else "index unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
