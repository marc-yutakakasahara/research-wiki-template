"""Snapshot sources/*.md, generate dated findings reports, and build weekly rollups."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from wiki_common import STATE_DIR, WIKI_ROOT, parse_frontmatter

CATEGORY_MAP = {
    "website": "Websites",
    "username": "Usernames",
    "institution": "Institutions and Researchers",
    "researcher": "Institutions and Researchers",
}


def read_sources(wiki_root: Path = WIKI_ROOT) -> dict[str, dict[str, Any]]:
    """Load all sources/*.md YAML frontmatter indexed by id."""
    sources_dir = wiki_root / "sources"
    data: dict[str, dict[str, Any]] = {}
    if not sources_dir.exists():
        return data
    for path in sorted(sources_dir.glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        src_id = str(meta.get("id") or path.stem)
        data[src_id] = {
            "id": src_id,
            "name": str(meta.get("name") or src_id),
            "category": str(meta.get("category") or "website").lower(),
            "platform": str(meta.get("platform") or "web"),
            "status": str(meta.get("status") or "unverified").lower(),
            "counts": meta.get("counts") or {},
            "cited_in": meta.get("cited_in") or [],
            "needs_recheck": meta.get("needs_recheck") or [],
            "errata_ids": meta.get("errata_ids") or [],
            "summary": body.strip().splitlines()[0] if body.strip() else "",
        }
    return data


def take_snapshot(wiki_root: Path = WIKI_ROOT, snapshot_path: Path | None = None) -> Path:
    """Save current sources/*.md metadata snapshot before an ingest run."""
    target = snapshot_path or (STATE_DIR / "sources_snapshot.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(read_sources(wiki_root), indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def write_findings_report(wiki_root: Path = WIKI_ROOT, snapshot_path: Path | None = None) -> Path:
    """Compare current sources against snapshot and write reports/findings/YYYY-MM-DD-HHMM.md."""
    snap_file = snapshot_path or (STATE_DIR / "sources_snapshot.json")
    before: dict[str, dict[str, Any]] = {}
    if snap_file.exists():
        before = json.loads(snap_file.read_text(encoding="utf-8"))
    after = read_sources(wiki_root)

    grouped: dict[str, list[str]] = {
        "Websites": [],
        "Usernames": [],
        "Institutions and Researchers": [],
    }
    flagged_pages: set[str] = set()

    for src_id, cur in sorted(after.items()):
        section = CATEGORY_MAP.get(cur["category"], "Websites")
        prev = before.get(src_id)
        counts = cur.get("counts", {})
        count_str = (
            f"supported={counts.get('supported', 0)}, contested={counts.get('contested', 0)}, "
            f"unverified={counts.get('unverified', 0)}, refuted={counts.get('refuted', 0)}"
        )
        if prev is None:
            grouped[section].append(
                f"- **{cur['name']}** (`{cur['platform']}`): NEW — status `{cur['status']}` ({count_str})"
            )
        elif prev.get("status") != cur.get("status"):
            grouped[section].append(
                f"- **{cur['name']}** (`{cur['platform']}`): `{prev.get('status')}` -> `{cur['status']}` ({count_str})"
            )
        elif prev.get("counts") != cur.get("counts"):
            grouped[section].append(
                f"- **{cur['name']}** (`{cur['platform']}`): status `{cur['status']}` updated counts ({count_str})"
            )
        for page in cur.get("needs_recheck") or []:
            flagged_pages.add(page)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%d-%H%M")
    out_dir = wiki_root / "reports" / "findings"
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / f"{stamp}.md"

    lines = [
        f"# Findings Report — {now.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        f"- Sources tracked: **{len(after)}**",
        f"- Pages flagged for recheck: **{len(flagged_pages)}**",
        "",
    ]
    for section in ("Websites", "Usernames", "Institutions and Researchers"):
        lines.append(f"## {section}")
        lines.append("")
        entries = grouped[section]
        if entries:
            lines.extend(entries)
        else:
            lines.append("- *(No changes this run.)*")
        lines.append("")

    lines.append("## Pages Flagged for Recheck")
    lines.append("")
    if flagged_pages:
        for p in sorted(flagged_pages):
            lines.append(f"- [[{p}]]")
    else:
        lines.append("- *(None.)*")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def weekly_rollup(wiki_root: Path = WIKI_ROOT, days: int = 7) -> str:
    """Aggregate findings reports from the last N days for the weekly newsletter."""
    findings_dir = wiki_root / "reports" / "findings"
    if not findings_dir.exists():
        return "No findings reports found in the past 7 days."
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    recent: list[Path] = []
    for f in sorted(findings_dir.glob("*.md")):
        mtime = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
        if mtime >= cutoff:
            recent.append(f)
    if not recent:
        return "No findings reports recorded in the past 7 days."

    parts = [f"### Findings Rollup ({len(recent)} runs in past {days} days)", ""]
    for f in recent[-10:]:
        parts.append(f"- **{f.stem}**: `{f.relative_to(wiki_root).as_posix()}`")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Source findings snapshot & diff reporter")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("snapshot", "diff", "weekly-rollup"):
        sp = sub.add_parser(name)
        sp.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()
    root = Path(args.wiki_root).expanduser().resolve()

    if args.cmd == "snapshot":
        p = take_snapshot(root)
        print(f"Snapshot saved: {p}")
    elif args.cmd == "diff":
        p = write_findings_report(root)
        print(f"Findings report written: {p}")
    elif args.cmd == "weekly-rollup":
        print(weekly_rollup(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
