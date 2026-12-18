"""One-time migration toward Karpathy's LLM Wiki layout. Safe to run more than once.

What it does (dry run by default; add --apply to write):
1. Moves the "## Recent Ingests" history out of wiki/00-index.md into log.md,
   oldest first, as `## [YYYY-MM-DD] op | Title` entries.
2. Saves the old "## Source Index" section to reports/source-index-archive.md
   (credibility now lives in sources/ and the findings reports).
3. Adds `type`, `category` and `summary` to every page's frontmatter, taken from
   the current index (or category-map.json, or the page's first sentence).
   Existing frontmatter lines are left byte-for-byte as they are.
4. Rebuilds wiki/00-index.md with build_index.py and logs the migration.

Every file it changes is first copied to ~/.wiki-state/backups/<timestamp>/.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

import build_index
import wiki_log
from wiki_common import STATE_DIR, WIKI_ROOT, parse_frontmatter

MIGRATION_TITLE = "Karpathy alignment: history moved to log.md, index rebuilt from frontmatter"
CATEGORY_MAP = Path(__file__).with_name("category-map.json")
_SECTION_RE = re.compile(r"^## (.+)$", re.MULTILINE)
_HEADING_RE = re.compile(r"^###\s+(\d{4}-\d{2}-\d{2})\s*[:：]\s*(.+)$")
_BULLET_RE = re.compile(r"^-\s+(\d{4}-\d{2}-\d{2})\s*[—–-]\s*(.+)$")
_MD_LINK_RE = re.compile(r"\]\((?!https?:|wiki/|raw/|\.\./)([^)\s]+?\.md)\)")
_FOOTNOTE_PATH_RE = re.compile(r"^\[\^[^\]]+\]:\s*([^|\n]+?)\s*\|", re.MULTILINE)


def split_sections(text: str) -> dict[str, str]:
    """Map each `## Heading` of the index to its body text."""
    out: dict[str, str] = {}
    matches = list(_SECTION_RE.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out[m.group(1).strip()] = text[m.end() : end].strip("\n")
    return out


def guess_op(title: str, text: str) -> str:
    t = f"{title} {text}".lower()
    if "lint" in title.lower():
        return "lint"
    if "fact-check" in title.lower() or "factcheck" in title.lower():
        return "factcheck"
    if any(w in title.lower() for w in ("cause of", "restore", "fix", "repair", "rename")):
        return "maintenance"
    if "ingest" in t or "→" in text or "->" in text:
        return "ingest"
    return "maintenance"


def parse_recent_ingests(section: str) -> list[dict[str, Any]]:
    """Turn the index's history section into log entries, oldest first."""
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw in section.splitlines():
        line = raw.rstrip()
        h = _HEADING_RE.match(line)
        if h:
            current = {"date": h.group(1), "title": h.group(2).strip(), "details": []}
            entries.append(current)
            continue
        b = _BULLET_RE.match(line)
        if b:
            date, text = b.group(1), b.group(2).strip()
            text = _MD_LINK_RE.sub(r"](wiki/\1)", text)
            if current is None or current["date"] != date:
                short = re.sub(r"[`*]", "", text)
                short = re.split(r"(?<=[.;])\s", short)[0][:90].rstrip(" .;")
                current = {"date": date, "title": short or "Update", "details": []}
                entries.append(current)
            current["details"].append(text)
            continue
        if line.strip() and current is not None and current["details"]:
            current["details"][-1] += " " + _MD_LINK_RE.sub(r"](wiki/\1)", line.strip())
    for e in entries:
        e["op"] = guess_op(e["title"], " ".join(e["details"]))
    entries.sort(key=lambda e: e["date"])  # stable: keeps order within a day
    return entries


def load_category_map(path: Path = CATEGORY_MAP) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"raw_path_rules": [], "slug_overrides": {}}


def choose_category(slug: str, body: str, legacy_cat: str, cmap: dict[str, Any]) -> str:
    override = (cmap.get("slug_overrides") or {}).get(slug)
    if override:
        return override
    raw_paths = " ".join(_FOOTNOTE_PATH_RE.findall(body)).lower()
    for rule in cmap.get("raw_path_rules") or []:
        if rule.get("contains", "").lower() in raw_paths and rule.get("contains"):
            # Only re-home pages the old index left uncategorized or filed under the generic learning bucket.
            if not legacy_cat or legacy_cat == "Learning Resources & AI Education":
                return rule["category"]
    return legacy_cat


def add_frontmatter_keys(text: str, new_keys: dict[str, str]) -> str:
    """Insert keys before the closing `---` without re-serializing existing lines."""
    if not new_keys:
        return text
    block = yaml.safe_dump(new_keys, sort_keys=False, allow_unicode=True, width=10_000).rstrip("\n")
    if not text.startswith("---"):
        return f"---\n{block}\n---\n\n{text.lstrip()}"
    end = text.find("\n---", 3)
    if end == -1:
        return text
    return text[:end] + "\n" + block + text[end:]


def plan_page_updates(wiki_root: Path, legacy: dict[str, dict[str, str]], cmap: dict[str, Any]) -> dict[Path, str]:
    updates: dict[Path, str] = {}
    summaries = {pg["slug"]: pg["summary"] for pg in build_index.collect_pages(wiki_root, legacy)}
    for p in sorted((wiki_root / "wiki").glob("*.md")):
        if p.name in build_index.EXCLUDED:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        meta, body = parse_frontmatter(text)
        old = legacy.get(p.stem, {})
        new: dict[str, str] = {}
        if not str(meta.get("type") or "").strip():
            new["type"] = "source"
        if not str(meta.get("category") or "").strip():
            cat = choose_category(p.stem, body, old.get("category", ""), cmap)
            if cat:
                new["category"] = cat
        if not str(meta.get("summary") or "").strip():
            summary = summaries.get(p.stem, "")
            if summary:
                new["summary"] = summary
        if new:
            updates[p] = add_frontmatter_keys(text, new)
    return updates


def fill_missing_frontmatter(wiki_root: Path) -> list[Path]:
    """Give new pages type/category/summary so the index never shows them bare.

    Used after every run. Pages written since the migration have no old index
    entry, so category comes from category-map.json and summary from the first sentence.
    """
    index_path = wiki_root / "wiki" / build_index.INDEX_NAME
    legacy = build_index.parse_legacy_index(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    updates = plan_page_updates(wiki_root, legacy, load_category_map())
    for path, text in updates.items():
        path.write_text(text, encoding="utf-8")
    return list(updates)


def backup(paths: list[Path], wiki_root: Path, stamp: str) -> Path:
    dest_root = STATE_DIR / "backups" / f"karpathy-align-{stamp}"
    for p in paths:
        if p.exists():
            dest = dest_root / p.relative_to(wiki_root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
    return dest_root


def already_migrated(wiki_root: Path) -> bool:
    log = wiki_log.log_path(wiki_root)
    return log.exists() and MIGRATION_TITLE in log.read_text(encoding="utf-8")


def migrate(wiki_root: Path = WIKI_ROOT, apply: bool = False) -> dict[str, Any]:
    index_path = wiki_root / "wiki" / build_index.INDEX_NAME
    index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    sections = split_sections(index_text)
    legacy = build_index.parse_legacy_index(index_text)
    cmap = load_category_map()
    history = [] if already_migrated(wiki_root) else parse_recent_ingests(sections.get("Recent Ingests", ""))
    source_index = sections.get("Source Index", "")
    archive_path = wiki_root / "reports" / "source-index-archive.md"
    page_updates = plan_page_updates(wiki_root, legacy, cmap)

    report = {
        "log_entries_to_move": len(history),
        "source_index_archived": bool(source_index) and not archive_path.exists(),
        "pages_to_update": len(page_updates),
        "already_migrated": already_migrated(wiki_root),
    }
    if not apply:
        return report
    if not history and not report["source_index_archived"] and not page_updates:
        build_index.build_index(wiki_root)
        report["note"] = "Nothing left to migrate; index rebuilt."
        return report

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    report["backup_dir"] = str(
        backup([index_path, wiki_log.log_path(wiki_root), *page_updates.keys()], wiki_root, stamp)
    )
    for e in history:
        wiki_log.append_entry(wiki_root, e["op"], e["title"], e["details"], e["date"])
    if report["source_index_archived"]:
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        archive_path.write_text(
            "---\nlang: en\ntitle: Source Index (archived)\n---\n\n# Source Index (archived)\n\n"
            "Copied from wiki/00-index.md during the Karpathy alignment. "
            "Current credibility records are in sources/.\n\n" + source_index.strip() + "\n",
            encoding="utf-8",
        )
    for path, text in page_updates.items():
        path.write_text(text, encoding="utf-8")
    build_index.build_index(wiki_root)
    if not report["already_migrated"]:
        wiki_log.append_entry(
            wiki_root,
            "migrate",
            MIGRATION_TITLE,
            [
                f"Moved {len(history)} history entries from the index to log.md.",
                f"Added type/category/summary frontmatter to {len(page_updates)} pages.",
                "Archived the old Source Index section to reports/source-index-archive.md.",
                f"Backups: {report['backup_dir']}",
            ],
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="One-time Karpathy LLM Wiki alignment")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    parser.add_argument("--apply", action="store_true", help="Write changes (default is a dry run)")
    args = parser.parse_args()
    root = Path(args.wiki_root).expanduser().resolve()
    report = migrate(root, apply=args.apply)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not args.apply:
        print("Dry run only. Re-run with --apply to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
