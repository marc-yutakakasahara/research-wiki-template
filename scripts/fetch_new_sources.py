"""Fetch new Markdown and text source files from the Google Drive raw/ folder into this checkout.

Runs on GitHub Actions. A file is fetched when:
- it is a .md or .txt file under Drive raw/ (outside assets/ and factcheck/)
- and raw/<path> does not exist in the checkout yet.

Needs rclone with a remote set up from the RCLONE_CONFIG secret (read-only Drive scope is enough).

  python scripts/fetch_new_sources.py --remote "gdrive:Wiki/raw" --check     # print the count, download nothing
  python scripts/fetch_new_sources.py --remote "gdrive:Wiki/raw" --download  # copy the new files into raw/
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TEXT_EXTS = {".md", ".txt"}
SKIP_TOP = {"assets", "factcheck"}
MAX_TEXT_BYTES = 50 * 1024 * 1024  # GitHub warns above 50 MiB and blocks 100 MiB


def list_remote(remote: str, rclone: str = "rclone") -> list[dict]:
    """Return rclone lsjson entries (files only, recursive) for the remote raw/ folder."""
    res = subprocess.run(
        [rclone, "lsjson", "-R", "--files-only", "--no-mimetype", remote],
        text=True,
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"rclone lsjson failed: {res.stderr.strip()[:400]}")
    return json.loads(res.stdout or "[]")


def pick_new(entries: list[dict], wiki_root: Path, state_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (paths relative to raw/ to fetch, warnings)."""
    del state_dir
    wanted: list[str] = []
    warnings: list[str] = []
    for entry in entries:
        rel = str(entry.get("Path", "")).strip("/")
        if not rel or rel.startswith(".") or "/." in rel:
            continue
        if rel.split("/", 1)[0] in SKIP_TOP:
            continue
        ext = Path(rel).suffix.lower()
        if ext not in TEXT_EXTS:
            continue
        repo_rel = f"raw/{rel}"
        if (wiki_root / repo_rel).exists():
            continue
        if int(entry.get("Size", 0) or 0) > MAX_TEXT_BYTES:
            warnings.append(f"skipped {repo_rel}: over 50 MiB, too big for git")
            continue
        wanted.append(rel)
    return sorted(wanted), warnings


def download(remote: str, files: list[str], wiki_root: Path, rclone: str = "rclone") -> None:
    """Copy the chosen files into wiki_root/raw/, keeping their folders."""
    if not files:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write("\n".join(files) + "\n")
        list_path = fh.name
    try:
        subprocess.run(
            [rclone, "copy", remote, str(wiki_root / "raw"), "--files-from-raw", list_path, "--no-traverse"],
            check=True,
        )
    finally:
        os.unlink(list_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remote", default=os.environ.get("WIKI_DRIVE_RAW", ""), help='rclone path, e.g. "gdrive:Wiki/raw"')
    parser.add_argument("--wiki-root", default=os.environ.get("WIKI_ROOT", "."))
    parser.add_argument("--state-dir", default=os.environ.get("WIKI_STATE_DIR", ""))
    parser.add_argument("--max-files", type=int, default=10, help="Most files to fetch in one run")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--download", action="store_true")
    args = parser.parse_args(argv)

    if not args.remote:
        print("new_sources=0")
        print("note: WIKI_DRIVE_RAW is not set, so no Drive folder was checked", file=sys.stderr)
        return 0

    root = Path(args.wiki_root).expanduser().resolve()
    state_dir = Path(args.state_dir).expanduser().resolve() if args.state_dir else root / ".wiki-state"
    wanted, warnings = pick_new(list_remote(args.remote), root, state_dir)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    batch = wanted[: max(0, args.max_files)]
    if args.download:
        download(args.remote, batch, root)
        for rel in batch:
            print(f"fetched raw/{rel}", file=sys.stderr)
    print(f"new_sources={len(batch)}")
    if len(wanted) > len(batch):
        print(f"note: {len(wanted) - len(batch)} more wait for the next run", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
