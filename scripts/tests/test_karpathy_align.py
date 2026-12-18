"""Tests for the Karpathy LLM Wiki alignment: log.md, generated index, link graph, migration, connect and query."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_index
import karpathy_ops
import link_graph
import migrate_karpathy_align as mig
import wiki_log

OLD_INDEX = """---
lang: en
title: Wiki Index
updated: "2026-12-10"
---

# Wiki Index

Read this file first before answering queries or ingesting new sources.

## Pages

### Developer Tools

- [Alpha Tool](alpha.md) — (en) What alpha does; the speed claim is contested.

## Recent Ingests

### 2026-12-05: Alpha source

- 2026-12-05 — `raw/alpha.md` → [alpha](alpha.md). Fact-checked against the vendor docs.

### 2026-12-06: Fact-check re-ingest, first batch

- 2026-12-06 — Re-checked [alpha](alpha.md).
- 2026-12-07 — `raw/beta.md` → [beta-paper](beta-paper.md). Stage 1 only.

## Source Index

*(Tracked in `sources/`.)*

- `vendor-docs` — trusted
- [[wiki/beta-paper.md]] — Beta Paper (Stage 1 draft; fact-check queued)
"""

ALPHA = """---
title: Alpha Tool
lang: en
updated: '2026-12-06'
---

# Alpha Tool

Alpha speeds up builds by caching outputs between runs[^1].

See also [Beta Paper](beta-paper.md).

[^1]: raw/alpha.md | "Alpha caches outputs between runs" | status: supported
[^2]: raw/alpha.md | "It is the fastest tool" | status: contested
"""

BETA = """---
title: Beta Paper
lang: en
updated: '2026-12-07'
---

# Beta Paper

Beta proposes a new cache eviction rule that keeps hot entries longer[^1].

[^1]: raw/converted/pdfs-ai-canon-beta.md | "We keep hot entries longer" | status: unverified
"""


def _vault(tmp_path: Path) -> Path:
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "00-index.md").write_text(OLD_INDEX, encoding="utf-8")
    (tmp_path / "wiki" / "alpha.md").write_text(ALPHA, encoding="utf-8")
    (tmp_path / "wiki" / "beta-paper.md").write_text(BETA, encoding="utf-8")
    (tmp_path / "questions.md").write_text(
        "# Research Questions\n\n## Open Questions\n\n- [ ] Does Beta's rule help Alpha?\n- [ ] Who funds Alpha?\n\n"
        "## Answered Questions\n\n- [x] Old one — Yes.\n",
        encoding="utf-8",
    )
    return tmp_path


# ------------------------------------------------------------------ log


def test_log_entries_are_greppable_and_appended(tmp_path: Path) -> None:
    wiki_log.append_entry(tmp_path, "ingest", "First\nsource", ["detail one"], date="2026-12-01")
    wiki_log.append_entry(tmp_path, "bogus-op", "Second", date="2026-12-02")
    text = (tmp_path / "log.md").read_text(encoding="utf-8")
    assert "## [2026-12-01] ingest | First source" in text
    assert "## [2026-12-02] maintenance | Second" in text  # unknown op is normalized
    assert wiki_log.recent_entries(tmp_path, 1) == [("2026-12-02", "maintenance", "Second")]
    assert text.count("# Wiki Log") == 1


# ------------------------------------------------------------------ index


def test_index_lists_every_page_once_with_live_factcheck_state(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    (root / "wiki" / "gamma.md").write_text("---\ntitle: Gamma\nlang: jp\n---\n\n# Gamma\n\nガンマは新しい手法である。\n", encoding="utf-8")
    changed, text = build_index.build_index(root)
    assert changed
    for slug in ("alpha", "beta-paper", "gamma"):
        assert text.count(f"[[wiki/{slug}.md|") == 1
    # Old category is kept, the stale "fact-check queued" label is gone, and state is counted from footnotes.
    assert "### Developer Tools" in text
    assert "fact-check queued" not in text
    assert "2/2 quotes checked, 1 contested" in text
    assert "not fact-checked yet, 1 quote" in text
    # Summary for a pipeline-appended bullet falls back to the page's first sentence, not the title.
    assert "Beta proposes a new cache eviction rule" in text
    assert "## Recent Ingests" not in text and "## Source Index" not in text
    # Second run is a no-op.
    assert build_index.build_index(root)[0] is False


def test_index_lists_slug_path_for_dedupe(tmp_path: Path) -> None:
    """`wiki/<slug>.md` appears in the generated index so dedupe checks match."""
    root = _vault(tmp_path)
    _, text = build_index.build_index(root)
    assert "wiki/beta-paper.md" in text


def test_frontmatter_wins_over_legacy_index(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    page = root / "wiki" / "alpha.md"
    page.write_text(ALPHA.replace("lang: en\n", "lang: en\ntype: source\ncategory: Build Systems\nsummary: Custom line.\n"), encoding="utf-8")
    _, text = build_index.build_index(root)
    assert "### Build Systems" in text and "Custom line." in text


def test_topic_pages_get_their_own_sections(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    (root / "wiki" / "caching.md").write_text(
        "---\ntitle: Caching\nlang: en\ntype: concept\ncategory: Developer Tools\nsummary: How the sources cache.\n---\n\n# Caching\n",
        encoding="utf-8",
    )
    _, text = build_index.build_index(root)
    assert text.index("## Concepts") < text.index("## Source summaries")
    assert "[[wiki/caching.md|Caching]] — How the sources cache." in text


# ------------------------------------------------------------------ link graph


def test_link_graph_finds_orphans_broken_links_and_ignores_footnotes(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    (root / "wiki" / "beta-paper.md").write_text(
        BETA + "\n## Related\n\n- [[wiki/alpha.md|Alpha Tool]]\n- [[missing-page]]\n", encoding="utf-8"
    )
    res = link_graph.analyze(root)
    assert res["orphans"] == []  # alpha <-> beta link both ways, the index does not count
    assert {"page": "beta-paper", "target": "missing-page"} in res["broken_links"]
    assert all(b["target"] != "alpha" for b in res["broken_links"])
    assert "raw" not in json.dumps(res["broken_links"])  # footnote paths are not links
    assert set(res["missing_frontmatter"]) == {"alpha", "beta-paper"}
    assert link_graph.most_isolated(root, limit=1)  # returns something to connect


# ------------------------------------------------------------------ migration


def test_migration_dry_run_writes_nothing(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    before = (root / "wiki" / "alpha.md").read_text(encoding="utf-8")
    report = mig.migrate(root, apply=False)
    assert report["log_entries_to_move"] == 3
    assert not (root / "log.md").exists()
    assert (root / "wiki" / "alpha.md").read_text(encoding="utf-8") == before


def test_migration_apply_is_idempotent_and_keeps_existing_frontmatter(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    with mock.patch.object(mig, "STATE_DIR", tmp_path / "state"):
        first = mig.migrate(root, apply=True)
        log_after_first = (root / "log.md").read_text(encoding="utf-8")
        second = mig.migrate(root, apply=True)
    assert first["pages_to_update"] == 2 and second["pages_to_update"] == 0
    assert (root / "log.md").read_text(encoding="utf-8") == log_after_first
    headers = [h for h in log_after_first.splitlines() if h.startswith("## [")]
    assert headers[0] == "## [2026-12-05] ingest | Alpha source"
    assert headers[1].startswith("## [2026-12-06] factcheck |")
    assert headers[2].startswith("## [2026-12-07] ingest |")
    assert headers[-1].startswith("## [") and "migrate |" in headers[-1]
    assert "](wiki/alpha.md)" in log_after_first  # links rewritten for the vault root
    alpha = (root / "wiki" / "alpha.md").read_text(encoding="utf-8")
    assert alpha.startswith("---\ntitle: Alpha Tool\nlang: en\nupdated: '2026-12-06'\ntype: source\ncategory: Developer Tools\n")
    beta = (root / "wiki" / "beta-paper.md").read_text(encoding="utf-8")
    assert "category: AI Research Papers" in beta  # ai-canon raw path rule
    assert (root / "reports" / "source-index-archive.md").exists()
    assert (tmp_path / "state" / "backups").exists()
    index = (root / "wiki" / "00-index.md").read_text(encoding="utf-8")
    assert "## Recent Ingests" not in index and "### AI Research Papers" in index


# ------------------------------------------------------------------ query and connect


def test_ask_saves_answer_and_answer_pass_updates_questions(tmp_path: Path) -> None:
    root = _vault(tmp_path)

    def fake_llm(prompt: str, **kwargs):
        out = next(line for line in prompt.splitlines() if line.startswith("Write the answer to"))
        rel = out.split("`")[1]
        if "Who funds Alpha?" in prompt:
            body = "---\ntitle: Funding\nshort_answer: NOT ANSWERABLE\nmissing: a company filing\n---\n"
        else:
            body = "---\ntitle: Beta and Alpha\nshort_answer: Probably, because both cache outputs\n---\n\nAnswer.\n"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(body, encoding="utf-8")
        assert kwargs.get("disallowed_tools") == ["WebSearch", "WebFetch"]
        return "claude", "done"

    res = karpathy_ops.answer_open_questions(root, fake_llm, limit=5, state_dir=tmp_path / "state")
    assert res == {"answered": 1, "not_answerable": 1}
    q = (root / "questions.md").read_text(encoding="utf-8")
    assert "- [ ] Does Beta's rule help Alpha?" not in q
    assert "- [x] Does Beta's rule help Alpha? — Probably, because both cache outputs. (see [answer](reports/answers/" in q
    assert q.index("## Answered Questions") < q.index("- [x] Does Beta")
    assert "- [ ] Who funds Alpha?" in q  # stays open, remembered as skipped
    skipped = json.loads((tmp_path / "state" / "answer_skipped.json").read_text(encoding="utf-8"))
    assert "Who funds Alpha?" in skipped
    # Next run does not retry the skipped question.
    calls: list[str] = []
    karpathy_ops.answer_open_questions(root, lambda p, **k: (calls.append(p), ("claude", ""))[1], limit=5, state_dir=tmp_path / "state")
    assert calls == []


def test_ask_falls_back_to_reply_text_when_router_cannot_write(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    out = karpathy_ops.ask(root, "What is Alpha?", lambda p, **k: ("free-router", "Alpha caches builds."))
    assert out.exists() and "Alpha caches builds." in out.read_text(encoding="utf-8")


def test_connect_targets_isolated_pages_once(tmp_path: Path) -> None:
    root = _vault(tmp_path)
    (root / "wiki" / "alpha.md").write_text(ALPHA.replace("See also [Beta Paper](beta-paper.md).", ""), encoding="utf-8")
    prompts: list[str] = []

    def fake_llm(prompt: str, **kwargs):
        prompts.append(prompt)
        (root / "wiki" / "alpha.md").write_text(
            (root / "wiki" / "alpha.md").read_text(encoding="utf-8") + "\n## Related\n\n- [[wiki/beta-paper.md|Beta Paper]]\n",
            encoding="utf-8",
        )
        return "claude", "ok"

    processed: list[list[Path]] = []
    touched = karpathy_ops.connect(
        root, fake_llm, post_process=lambda pages, r: processed.append(pages), limit=5, state_dir=tmp_path / "state"
    )
    assert len(prompts) == 1 and "wiki/alpha.md" in prompts[0]
    assert touched == [root / "wiki" / "alpha.md"] and processed == [touched]
    assert "Never edit wiki/00-index.md" in prompts[0]
    # Already-connected pages are not sent again.
    karpathy_ops.connect(root, fake_llm, limit=5, state_dir=tmp_path / "state")
    assert len(prompts) == 1


def test_refresh_never_raises(tmp_path: Path) -> None:
    messages: list[str] = []
    karpathy_ops.refresh(tmp_path / "does-not-exist", "ingest", "x", log=messages.append)
    assert messages and "warning" in messages[-1].lower()
    assert not (tmp_path / "does-not-exist").exists()  # no stray vault is created
