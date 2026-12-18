"""Cheap check, before any install, of whether a scheduled ingest run has work to do.

Uses only the Python standard library so it runs on a bare GitHub runner in a second or two.
Prints `has_work=true` or `has_work=false` (and a reason line) for $GITHUB_OUTPUT.

Work exists when any of these is true:
- new_sources > 0 (from fetch_new_sources.py --check, passed with --new-sources)
- a raw/**/*.md or *.txt file (outside raw/assets) is missing from
  .wiki-state/ingested.json or its SHA-256 changed (for example a source added locally)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def changed_raw_text(wiki_root: Path, state_dir: Path) -> list[str]:
    """Same rule as wiki_runner._collect_raw_candidates, compared with ingested.json."""
    raw = wiki_root / "raw"
    if not raw.exists():
        return []
    ingested = _load_json(state_dir / "ingested.json", {})
    skip = (raw / "assets",)
    out: list[str] = []
    for pattern in ("*.md", "*.txt"):
        for p in sorted(raw.rglob(pattern)):
            if any(p.is_relative_to(s) for s in skip):
                continue
            try:
                if p.stat().st_size == 0 or not p.read_text(encoding="utf-8", errors="replace").strip():
                    continue
            except OSError:
                continue
            rel = p.relative_to(wiki_root).as_posix()
            if ingested.get(rel) != _sha256(p):
                out.append(rel)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decide whether an ingest run has work")
    parser.add_argument("--wiki-root", default=os.environ.get("WIKI_ROOT", "."))
    parser.add_argument("--state-dir", default=os.environ.get("WIKI_STATE_DIR", ""))
    parser.add_argument("--new-sources", type=int, default=0)
    args = parser.parse_args(argv)

    root = Path(args.wiki_root).expanduser().resolve()
    state_dir = Path(args.state_dir).expanduser().resolve() if args.state_dir else root / ".wiki-state"
    reasons: list[str] = []
    if args.new_sources > 0:
        reasons.append(f"{args.new_sources} new file(s) on Drive")
    changed = changed_raw_text(root, state_dir)
    if changed:
        reasons.append(f"{len(changed)} raw text source(s) new or changed")
    print(f"has_work={'true' if reasons else 'false'}")
    print(f"reason={'; '.join(reasons) if reasons else 'nothing new'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
