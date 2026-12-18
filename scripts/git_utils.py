"""Separated git utilities and CLAUDE.md/GEMINI.md synchronization."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from wiki_common import GIT_DIR, WIKI_ROOT


def run_git(
    args: list[str],
    wiki_root: Path = WIKI_ROOT,
    git_dir: Path = GIT_DIR,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Execute a git command using --git-dir outside Google Drive."""
    cmd = ["git", f"--git-dir={git_dir}", f"--work-tree={wiki_root}", *args]
    return subprocess.run(cmd, cwd=str(wiki_root), text=True, capture_output=True, check=check)


def sync_rules_files(wiki_root: Path = WIKI_ROOT) -> bool:
    """Ensure GEMINI.md is an identical copy of CLAUDE.md. Returns True if updated."""
    claude_md = wiki_root / "CLAUDE.md"
    gemini_md = wiki_root / "GEMINI.md"
    if not claude_md.exists():
        return False
    if gemini_md.exists() and claude_md.read_bytes() == gemini_md.read_bytes():
        return False
    shutil.copy2(claude_md, gemini_md)
    return True


def commit_all(message: str, wiki_root: Path = WIKI_ROOT, git_dir: Path = GIT_DIR) -> bool:
    """Stage all changes inside wiki_root and commit if working tree is dirty."""
    status = run_git(["status", "--porcelain"], wiki_root=wiki_root, git_dir=git_dir)
    if not status.stdout.strip():
        return False
    run_git(["add", "-A"], wiki_root=wiki_root, git_dir=git_dir)
    run_git(["commit", "-m", message], wiki_root=wiki_root, git_dir=git_dir)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Wiki separated git helper")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c_p = sub.add_parser("commit", help="Stage all and commit if changes exist")
    c_p.add_argument("-m", "--message", required=True)
    sub.add_parser("sync-rules", help="Copy CLAUDE.md to GEMINI.md if different")
    sub.add_parser("status", help="Show git status")
    args = parser.parse_args()

    if args.cmd == "sync-rules":
        changed = sync_rules_files()
        print("GEMINI.md synced" if changed else "GEMINI.md already matches CLAUDE.md")
        return 0
    if args.cmd == "status":
        res = run_git(["status", "--short"])
        print(res.stdout, end="")
        return 0
    if args.cmd == "commit":
        committed = commit_all(args.message)
        print("Committed changes" if committed else "No changes to commit")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
