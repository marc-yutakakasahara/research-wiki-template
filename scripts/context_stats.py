"""Auto-detect active LLM model and estimate CJK-aware context window usage."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from wiki_common import STATE_DIR, WIKI_ROOT

MODEL_WINDOWS: dict[str, int] = {
    "sonnet": 1_000_000,
    "claude-sonnet-5": 1_000_000,
    "opus": 1_000_000,
    "claude-opus-5.5": 1_000_000,
    "haiku": 200_000,
    "gemini": 1_000_000,
    "gpt-6-luna": 128_000,
    "gpt-oss-120b": 131_072,
    "qwen3:4b": 32_768,
}


def detect_active_model(wiki_root: Path = WIKI_ROOT) -> tuple[str, int, str]:
    """Inspect project/user Claude settings and return (model_name, context_window, source)."""
    candidates = [
        wiki_root / ".claude" / "settings.json",
        Path.home() / ".claude" / "settings.json",
    ]
    for cfg_path in candidates:
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                model = str(data.get("model") or "").strip()
                if model:
                    return model, _lookup_window(model), str(cfg_path)
            except Exception:
                pass
    return "claude-sonnet-5 (Claude Code default)", 1_000_000, "default"


def _lookup_window(model_name: str) -> int:
    low = model_name.lower()
    for key, win in MODEL_WINDOWS.items():
        if key in low:
            return win
    return 200_000


def estimate_tokens(text: str) -> int:
    """CJK-aware token estimate (~1.5 tokens/CJK char, ~1.3 tokens/ASCII word)."""
    cjk_chars = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", text))
    ascii_text = re.sub(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", " ", text)
    ascii_words = len(ascii_text.split())
    return int(round(cjk_chars * 1.5 + ascii_words * 1.35))


def compute_context_status(
    wiki_root: Path = WIKI_ROOT,
    target_file: Path | None = None,
    out_file: Path | None = None,
) -> dict[str, Any]:
    """Compute token budget across core wiki files (+ optional active note)."""
    model_name, window, source = detect_active_model(wiki_root)
    index_file = wiki_root / "wiki" / "00-index.md"
    if not index_file.exists():
        index_file = wiki_root / "wiki" / "index.md"
    core_files = [
        wiki_root / "CLAUDE.md",
        index_file,
        wiki_root / "errata.md",
    ]
    if target_file and target_file.exists():
        core_files.append(target_file)

    breakdown: dict[str, int] = {}
    total_tokens = 0
    for f in core_files:
        if f.exists():
            toks = estimate_tokens(f.read_text(encoding="utf-8", errors="replace"))
            rel = f.relative_to(wiki_root).as_posix() if f.is_relative_to(wiki_root) else f.name
            breakdown[rel] = toks
            total_tokens += toks

    pct = round((total_tokens / window) * 100, 3) if window else 0.0
    status = {
        "model": model_name,
        "model_source": source,
        "context_window": window,
        "estimated_tokens": total_tokens,
        "percent_used": pct,
        "prompt_caching": "enabled (Claude Code automatic prefix caching)",
        "breakdown": breakdown,
    }
    target_out = out_file or (STATE_DIR / "context_status.json")
    target_out.parent.mkdir(parents=True, exist_ok=True)
    target_out.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-detect model and compute context window stats")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    parser.add_argument("--file", help="Optional active note path")
    args = parser.parse_args()

    res = compute_context_status(
        Path(args.wiki_root).expanduser().resolve(),
        Path(args.file).expanduser().resolve() if args.file else None,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
