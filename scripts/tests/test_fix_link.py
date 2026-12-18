from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fix_link


def test_repoint_changes_links_but_never_footnotes() -> None:
    old, new = "ai-canon-x-transformers", "ai-canon-x-trans"
    text = (
        f"See [[wiki/{old}.md|X]] and [[{old}]] and [X]({old}.md).\n"
        f"Raw path raw/converted/pdfs-{old}.md stays.\n"
        f"[^1]: raw/converted/pdfs-{old}.md | \"quote [[{old}]]\" | status: supported\n"
    )
    out, n = fix_link.repoint(text, old, new)
    assert n == 3
    assert f"[[wiki/{new}.md|X]]" in out and f"[[{new}]]" in out and f"]({new}.md)" in out
    assert f"raw/converted/pdfs-{old}.md stays" in out
    assert out.splitlines()[2] == text.splitlines()[2]


def test_repoint_does_not_touch_longer_slugs() -> None:
    out, n = fix_link.repoint("[[wiki/abc-def.md|A]] [[wiki/abc.md|B]]", "abc", "xyz")
    assert n == 1 and "[[wiki/abc-def.md|A]]" in out and "[[wiki/xyz.md|B]]" in out
