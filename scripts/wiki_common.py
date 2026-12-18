"""Shared helpers for paths, environment secrets, YAML frontmatter, and hashing."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

import yaml

_DEFAULT_ROOT = Path(__file__).resolve().parents[1]
WIKI_ROOT = Path(os.environ.get("WIKI_ROOT", str(_DEFAULT_ROOT))).expanduser().resolve()
GIT_DIR = Path(os.environ.get("WIKI_GIT_DIR", str(WIKI_ROOT / ".git"))).expanduser().resolve()
STATE_DIR = Path(os.environ.get("WIKI_STATE_DIR", str(WIKI_ROOT / ".wiki-state"))).expanduser().resolve()
LOGS_DIR = STATE_DIR / "logs"

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from .env in the vault root without mutating logged output."""
    target = env_path or (WIKI_ROOT / ".env")
    values: dict[str, str] = {}
    if not target.exists():
        return values
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def get_secret(name: str, env_path: Path | None = None) -> str:
    """Return a secret from os.environ first, falling back to .env in the vault root."""
    if os.environ.get(name):
        return os.environ[name].strip()
    return load_dotenv(env_path).get(name, "").strip()


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_nonempty_text_file(path: Path) -> bool:
    """Return True if path exists, has size > 0, and contains non-whitespace text."""
    try:
        if path.stat().st_size == 0:
            return False
        return bool(path.read_text(encoding="utf-8", errors="replace").strip())
    except OSError:
        return False


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split markdown YAML frontmatter and body, falling back on line parsing if LLM YAML has unquoted colons."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw_block = match.group(1)
    try:
        loaded = yaml.safe_load(raw_block)
        meta = loaded if isinstance(loaded, dict) else {}
    except yaml.YAMLError:
        meta = {}
        for line in raw_block.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or ":" not in stripped:
                continue
            key, val = stripped.split(":", 1)
            key = key.strip()
            if key:
                meta[key] = val.strip().strip('"').strip("'")
    return meta, match.group(2)


def dump_frontmatter(meta: dict[str, Any], body: str) -> str:
    """Serialize YAML frontmatter and markdown body cleanly."""
    dumped = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    body_clean = body.lstrip("\n")
    return f"---\n{dumped}\n---\n\n{body_clean}" if body_clean else f"---\n{dumped}\n---\n"


def slugify(text: str, max_len: int = 60) -> str:
    """Create a filesystem-safe ASCII/Unicode slug."""
    cleaned = re.sub(r"[^\w\s-]", "", text.lower(), flags=re.UNICODE).strip()
    cleaned = re.sub(r"[-\s_]+", "-", cleaned)
    return (cleaned[:max_len].strip("-") or "untitled")
