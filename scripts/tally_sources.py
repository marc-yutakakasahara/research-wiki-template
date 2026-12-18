"""Deterministically tally source credibility metrics from wiki/ footnotes and errata.md."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wiki_common import WIKI_ROOT, dump_frontmatter, parse_frontmatter, slugify

_FOOTNOTE_RE = re.compile(
    r"^\[\^[^\]]+\]:\s*([^|\n]+?)\s*\|\s*\"([^\"]+)\"\s*(?:\|\s*status:\s*(supported|contested|unverified|refuted))?\s*$",
    re.MULTILINE | re.IGNORECASE,
)
_ERRATA_ROW_RE = re.compile(r"^\|\s*(E-\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", re.MULTILINE)


def _resolve_source_id(raw_rel_path: str, wiki_root: Path) -> str:
    """Resolve source_id from raw file frontmatter or fallback to filename/domain slug."""
    candidate = wiki_root / raw_rel_path.strip()
    if candidate.exists() and candidate.is_file():
        meta, _ = parse_frontmatter(candidate.read_text(encoding="utf-8", errors="replace"))
        if meta.get("source_id"):
            return str(meta["source_id"])
    return slugify(Path(raw_rel_path.strip()).stem)


def parse_errata(wiki_root: Path = WIKI_ROOT) -> list[dict[str, str]]:
    """Parse E-NNN rows from errata.md."""
    errata_file = wiki_root / "errata.md"
    if not errata_file.exists():
        return []
    rows: list[dict[str, str]] = []
    for match in _ERRATA_ROW_RE.finditer(errata_file.read_text(encoding="utf-8")):
        rows.append(
            {
                "id": match.group(1).strip(),
                "claim": match.group(2).strip(),
                "refuted_by": match.group(3).strip(),
                "appeared_in": match.group(4).strip(),
            }
        )
    return rows


def tally_all(wiki_root: Path = WIKI_ROOT) -> dict[str, Any]:
    """Scan wiki/*.md and errata.md, update sources/*.md counts deterministically."""
    wiki_dir = wiki_root / "wiki"
    sources_dir = wiki_root / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    counts_by_source: dict[str, dict[str, int]] = {}
    cited_by_source: dict[str, set[str]] = {}
    errata_by_source: dict[str, set[str]] = {}

    if wiki_dir.exists():
        for md_file in sorted(wiki_dir.glob("*.md")):
            if md_file.name in {"00-index.md", "index.md"}:
                continue
            rel_wiki = md_file.relative_to(wiki_root).as_posix()
            text = md_file.read_text(encoding="utf-8")
            for match in _FOOTNOTE_RE.finditer(text):
                raw_path = match.group(1).strip()
                status = (match.group(3) or "unverified").lower()
                src_id = _resolve_source_id(raw_path, wiki_root)
                counts = counts_by_source.setdefault(
                    src_id, {"supported": 0, "contested": 0, "unverified": 0, "refuted": 0}
                )
                counts[status] = counts.get(status, 0) + 1
                cited_by_source.setdefault(src_id, set()).add(rel_wiki)

    for row in parse_errata(wiki_root):
        appeared = row["appeared_in"]
        src_id = _resolve_source_id(appeared, wiki_root) if "/" in appeared else slugify(appeared)
        errata_by_source.setdefault(src_id, set()).add(row["id"])

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    updated_sources: list[str] = []

    for src_file in sorted(sources_dir.glob("*.md")):
        meta, body = parse_frontmatter(src_file.read_text(encoding="utf-8"))
        src_id = str(meta.get("id") or src_file.stem)
        meta["id"] = src_id
        meta.setdefault("name", src_id)
        meta.setdefault("category", "website")
        meta.setdefault("platform", "web")
        status = str(meta.get("status", "unverified")).lower()
        meta["status"] = status
        meta.setdefault("named_author", False)
        meta.setdefault("corrections_policy", False)
        meta.setdefault("corrections_issued", 0)
        meta["counts"] = counts_by_source.get(
            src_id, {"supported": 0, "contested": 0, "unverified": 0, "refuted": 0}
        )
        cited_list = sorted(cited_by_source.get(src_id, set()))
        meta["cited_in"] = cited_list
        meta["errata_ids"] = sorted(errata_by_source.get(src_id, set()) | set(meta.get("errata_ids") or []))
        if status in {"caution", "blocked"}:
            meta["needs_recheck"] = cited_list
        else:
            meta["needs_recheck"] = []
        meta["last_updated"] = today

        src_file.write_text(dump_frontmatter(meta, body), encoding="utf-8")
        updated_sources.append(src_id)

    return {
        "sources_updated": len(updated_sources),
        "sources": updated_sources,
        "counts": counts_by_source,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic source credibility tally")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()
    result = tally_all(Path(args.wiki_root).expanduser().resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
