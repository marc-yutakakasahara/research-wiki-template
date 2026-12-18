"""Append-only chronological wiki log (`log.md`), as in Karpathy's LLM Wiki pattern.

Every entry starts with a fixed, grep-able header:

    ## [YYYY-MM-DD] op | Title

so `grep "^## \\[" log.md | tail -5` shows the last five entries.
The runner writes entries itself (deterministic), so the log never depends on
an LLM remembering to update it.
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

from wiki_common import WIKI_ROOT

LOG_NAME = "log.md"
OPS = ("ingest", "factcheck", "query", "lint", "connect", "migrate", "maintenance")
ENTRY_RE = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] (\w+) \| (.+)$", re.MULTILINE)

HEADER = (
    "---\n"
    "lang: en\n"
    "title: Wiki Log\n"
    "---\n\n"
    "# Wiki Log\n\n"
    "Append-only history of ingests, fact-checks, queries and lint passes. "
    "Newest entries are at the bottom. Never edit or reorder old entries.\n\n"
    "Last five entries: `grep \"^## \\[\" log.md | tail -5`\n"
)


def log_path(wiki_root: Path = WIKI_ROOT) -> Path:
    return wiki_root / LOG_NAME


def _clean(text: str) -> str:
    """Keep one-line titles and details free of newlines and header markers."""
    return " ".join(str(text).replace("\r", " ").split()).lstrip("#").strip()


def format_entry(op: str, title: str, details: list[str] | None = None, date: str | None = None) -> str:
    op = op if op in OPS else "maintenance"
    day = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"## [{day}] {op} | {_clean(title) or op}"]
    clean_details = [_clean(d) for d in (details or []) if _clean(d)]
    if clean_details:
        lines.append("")
        lines.extend(f"- {d}" for d in clean_details)
    return "\n".join(lines) + "\n"


def append_entry(
    wiki_root: Path,
    op: str,
    title: str,
    details: list[str] | None = None,
    date: str | None = None,
) -> Path:
    """Append one entry to log.md, creating the file with its header if needed."""
    path = log_path(wiki_root)
    if not path.exists():
        path.write_text(HEADER, encoding="utf-8")
    existing = path.read_text(encoding="utf-8")
    sep = "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(sep + format_entry(op, title, details, date))
    return path


def recent_entries(wiki_root: Path = WIKI_ROOT, n: int = 5) -> list[tuple[str, str, str]]:
    """Return the last n (date, op, title) headers, oldest first."""
    path = log_path(wiki_root)
    if not path.exists():
        return []
    found = ENTRY_RE.findall(path.read_text(encoding="utf-8"))
    return found[-n:] if n > 0 else found


def main() -> int:
    parser = argparse.ArgumentParser(description="Append to or read the wiki log (log.md)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append", help="Append one entry")
    a.add_argument("op", choices=OPS)
    a.add_argument("title")
    a.add_argument("--detail", action="append", default=[])
    r = sub.add_parser("tail", help="Show the last entries")
    r.add_argument("-n", type=int, default=5)
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()
    root = Path(args.wiki_root).expanduser().resolve()
    if args.cmd == "append":
        print(append_entry(root, args.op, args.title, args.detail))
        return 0
    for day, op, title in recent_entries(root, args.n):
        print(f"[{day}] {op} | {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
