"""Government & institutional API retriever dispatcher."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from retrievers import edinet_jp, egov_jp, fedreg_us
from wiki_common import WIKI_ROOT, dump_frontmatter, slugify

PROVIDERS = {
    "egov_jp": egov_jp.fetch,
    "fedreg_us": fedreg_us.fetch,
    "edinet_jp": edinet_jp.fetch,
}


def save_api_records(records: list[dict[str, Any]], wiki_root: Path = WIKI_ROOT) -> list[str]:
    """Save retrieved primary records into raw/ with provenance frontmatter."""
    raw_dir = wiki_root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for rec in records:
        slug = slugify(f"{rec['provider']}-{rec['id']}", max_len=60)
        out = raw_dir / f"api-{slug}.md"
        meta = {
            "source_type": "government_api",
            "provider": rec["provider"],
            "source_id": rec["source_id"],
            "institution": rec["institution"],
            "title": rec["title"],
            "date": rec.get("date"),
            "url": rec.get("url"),
        }
        body = (
            f"# {rec['title']}\n\n"
            f"**Institution:** {rec['institution']}\n"
            f"**Date:** {rec.get('date') or 'N/A'}\n"
            f"**Official URL:** {rec.get('url') or 'N/A'}\n\n"
            f"## Retrieved Primary Content\n\n{rec.get('content', '')}\n"
        )
        out.write_text(dump_frontmatter(meta, body), encoding="utf-8")
        saved.append(out.relative_to(wiki_root).as_posix())
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Retrieve official data from government/institutional APIs")
    parser.add_argument("--provider", required=True, choices=sorted(PROVIDERS))
    parser.add_argument("--query", required=True)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()

    records = PROVIDERS[args.provider](args.query, limit=args.limit)
    saved = save_api_records(records, Path(args.wiki_root).expanduser().resolve()) if args.save else []
    print(json.dumps({"records": records, "saved": saved}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
