"""Repoint wiki links from one slug to another, touching links only.

Footnote lines and raw/ paths are left alone, so verbatim citations never change.

    python fix_link.py OLD_SLUG NEW_SLUG [--apply]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from wiki_common import WIKI_ROOT

EXCLUDED = {"00-index.md", "index.md"}
_FOOTNOTE_RE = re.compile(r"^\[\^[^\]]+\]:")


def repoint(text: str, old: str, new: str) -> tuple[str, int]:
    o = re.escape(old)
    patterns = [
        (re.compile(rf"(\[\[(?:wiki/)?){o}((?:\.md)?(?:#[^\]|]*)?(?:\|[^\]]*)?\]\])"), rf"\g<1>{new}\g<2>"),
        (re.compile(rf"(\]\(\s*<?(?:\./|\.\./wiki/|wiki/)?){o}(\.md)"), rf"\g<1>{new}\g<2>"),
    ]
    out, total = [], 0
    for line in text.splitlines(keepends=True):
        if not _FOOTNOTE_RE.match(line):
            for rx, repl in patterns:
                line, n = rx.subn(repl, line)
                total += n
        out.append(line)
    return "".join(out), total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--wiki-root", default=str(WIKI_ROOT))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    wiki = Path(args.wiki_root).expanduser().resolve() / "wiki"
    if not (wiki / f"{args.new}.md").exists():
        print(f"wiki/{args.new}.md does not exist; nothing changed.")
        return 1
    changed = 0
    for p in sorted(wiki.glob("*.md")):
        if p.name in EXCLUDED:
            continue
        text = p.read_text(encoding="utf-8")
        new_text, n = repoint(text, args.old, args.new)
        if n:
            changed += n
            print(f"{p.name}: {n} link(s)")
            if args.apply:
                p.write_text(new_text, encoding="utf-8")
    print(f"{changed} link(s) {'repointed' if args.apply else 'would be repointed (dry run; add --apply)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
