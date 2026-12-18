"""Unit & integration test suite for the Karpathy-style research wiki pipeline."""

from __future__ import annotations

import fcntl
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import context_stats
import findings_diff
import style_check
import tally_sources
import visual_guide
import wiki_runner

RULES_PATH = SCRIPTS_DIR.parent / "style" / "rules.json"


def test_style_check_en_jp_and_citations(tmp_path: Path) -> None:
    # English pass & fail
    en_pass = tmp_path / "en_pass.md"
    en_pass.write_text(
        "---\nlang: en\n---\n\n# Short Summary\n\nShort sentences lower cognitive load.[^1]\n\n"
        "Readers scan headings quickly.\n\n[^1]: raw/a.md | \"Short sentences help\" | status: supported\n",
        encoding="utf-8",
    )
    ok, errs, _ = style_check.check_markdown(en_pass, RULES_PATH)
    assert ok, errs

    en_fail = tmp_path / "en_fail.md"
    en_fail.write_text(
        "---\nlang: en\n---\n\nLet us delve into this game-changer tapestry.\n",
        encoding="utf-8",
    )
    ok_f, errs_f, _ = style_check.check_markdown(en_fail, RULES_PATH)
    assert not ok_f and len(errs_f) >= 2

    # Japanese pass & fail (SudachiPy sentence segmentation)
    jp_pass = tmp_path / "jp_pass.md"
    jp_pass.write_text(
        "---\nlang: jp\n---\n\n# 概要\n\n短い文は読みやすいです。[^1]\n\n結論を先に書きます。\n\n"
        "[^1]: raw/jp.md | \"短い文は読みやすい\" | status: supported\n",
        encoding="utf-8",
    )
    ok_jp, errs_jp, stats_jp = style_check.check_markdown(jp_pass, RULES_PATH)
    assert ok_jp, errs_jp
    assert stats_jp["lang"] == "jp"
    assert stats_jp["sentences"] == 2

    jp_fail = tmp_path / "jp_fail.md"
    jp_fail.write_text(
        "---\nlang: jp\n---\n\n多角的な視点から重要な役割を果たしていますと言えるでしょう。\n",
        encoding="utf-8",
    )
    ok_jf, errs_jf, _ = style_check.check_markdown(jp_fail, RULES_PATH)
    assert not ok_jf and any("Banned" in e for e in errs_jf)

    # Citation preservation check
    en_pass_copy = tmp_path / "en_pass_copy.md"
    en_pass_copy.write_text(en_pass.read_text(encoding="utf-8"), encoding="utf-8")
    cit_ok, _ = style_check.compare_citations(en_pass, en_pass_copy)
    assert cit_ok
    cit_bad, _ = style_check.compare_citations(en_pass, en_fail)
    assert not cit_bad


def test_tally_sources_and_findings_diff(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    (tmp_path / "wiki").mkdir()
    (tmp_path / "sources").mkdir()
    (tmp_path / "reports" / "findings").mkdir(parents=True)

    (tmp_path / "raw" / "news.md").write_text("---\nsource_id: example-news\n---\nClaim text.\n", encoding="utf-8")
    (tmp_path / "sources" / "example-news.md").write_text(
        "---\nid: example-news\nname: example-news.com\ncategory: website\nplatform: web\n"
        "status: trusted\ncounts:\n  supported: 0\n  contested: 0\n  unverified: 0\n  refuted: 0\n"
        "cited_in: []\nneeds_recheck: []\nerrata_ids: []\n---\n\nInitial record.\n",
        encoding="utf-8",
    )
    (tmp_path / "sources" / "sample-user.md").write_text(
        "---\nid: sample-user\nname: '@sample_account'\ncategory: username\nplatform: x\n"
        "status: unverified\ncounts:\n  supported: 0\n  contested: 0\n  unverified: 0\n  refuted: 0\n"
        "cited_in: []\nneeds_recheck: []\nerrata_ids: []\n---\n\nUser note.\n",
        encoding="utf-8",
    )

    snap = tmp_path / "snap.json"
    findings_diff.take_snapshot(tmp_path, snapshot_path=snap)

    (tmp_path / "wiki" / "topic.md").write_text(
        "---\nlang: en\n---\n\nClaim.[^1]\n\n[^1]: raw/news.md | \"Claim text.\" | status: refuted\n",
        encoding="utf-8",
    )
    (tmp_path / "errata.md").write_text(
        "| ID | Claim | Refuted By | Appeared In | Date |\n| --- | --- | --- | --- | --- |\n"
        "| E-001 | Wrong date | Gazette | raw/news.md | 2026-12-05 |\n",
        encoding="utf-8",
    )
    # Downgrade status to caution
    src_text = (tmp_path / "sources" / "example-news.md").read_text(encoding="utf-8").replace("status: trusted", "status: caution")
    (tmp_path / "sources" / "example-news.md").write_text(src_text, encoding="utf-8")

    tally = tally_sources.tally_all(tmp_path)
    assert tally["counts"]["example-news"]["refuted"] == 1

    report_path = findings_diff.write_findings_report(tmp_path, snapshot_path=snap)
    rep_text = report_path.read_text(encoding="utf-8")
    assert "## Websites" in rep_text
    assert "## Usernames" in rep_text
    assert "## Institutions and Researchers" in rep_text
    assert "trusted` -> `caution`" in rep_text
    assert "[[wiki/topic.md]]" in rep_text


def test_visual_guide_svg_multilingual(tmp_path: Path) -> None:
    for lang, title, body in [
        ("en", "Cognitive Load", "Short sentences help.[^1]\n\n[^1]: raw/a.md | \"Short\" | status: supported"),
        ("jp", "認知負荷の研究", "短い文が有効です。[^1]\n\n[^1]: raw/j.md | \"短い文\" | status: supported"),
    ]:
        p = tmp_path / f"page_{lang}.md"
        p.write_text(f"---\ntitle: {title}\nlang: {lang}\n---\n\n{body}\n", encoding="utf-8")
        svg = visual_guide.build_svg_summary(p, wiki_root=tmp_path)
        assert svg.exists()
        root = ET.fromstring(svg.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")


def test_context_stats_and_runner_failover_and_lock(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    (tmp_path / "wiki").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"model": "claude-sonnet-5"}), encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("Rules here.", encoding="utf-8")
    (tmp_path / "wiki" / "00-index.md").write_text("Index English 日本語.", encoding="utf-8")

    stats = context_stats.compute_context_status(tmp_path, out_file=tmp_path / "ctx.json")
    assert stats["context_window"] == 1_000_000
    assert stats["estimated_tokens"] > 0

    assert wiki_runner.is_limit_or_failure(0, "Usage limit reached", "")
    assert wiki_runner.is_limit_or_failure(1, "", "Error")
    assert not wiki_runner.is_limit_or_failure(0, "PASS", "")

    with mock.patch.object(wiki_runner, "invoke_claude") as m_claude, mock.patch.object(
        wiki_runner, "invoke_free_router", return_value=(True, "router-ok")
    ) as m_router:
        m_claude.return_value = mock.MagicMock(returncode=1, stdout="", stderr="rate limit exceeded")
        engine, out = wiki_runner.run_llm_task("hello", wiki_root=tmp_path)
        assert engine == "free-router"
        assert out == "router-ok"
        assert m_router.called

    # Lockfile non-blocking contention test
    lock = tmp_path / "runner.lock"
    with lock.open("w") as f1:
        fcntl.flock(f1.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with lock.open("w") as f2:
            with pytest.raises(BlockingIOError):
                fcntl.flock(f2.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_size_aware_batching(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir(parents=True)
    for idx in range(4):
        (raw / f"small_{idx}.md").write_text("x" * 1000, encoding="utf-8")
    (raw / "huge.md").write_text("y" * 30_000, encoding="utf-8")

    files = [
        "raw/small_0.md",
        "raw/small_1.md",
        "raw/huge.md",
        "raw/small_2.md",
        "raw/small_3.md",
    ]
    batches = wiki_runner._build_batches(files, tmp_path, max_files=3, max_bytes=35_000, solo_threshold=25_000)
    assert batches == [
        ["raw/small_0.md", "raw/small_1.md"],
        ["raw/huge.md"],
        ["raw/small_2.md", "raw/small_3.md"],
    ]


def test_rate_limit_short_circuit() -> None:
    assert wiki_runner.is_quota_exhausted("You've hit your 5-hour limit · resets 12:10pm")
    assert not wiki_runner.is_quota_exhausted("normal error")
    assert not wiki_runner.is_quota_exhausted("Summary of APA quotation rules and direct quotations.")
    assert not wiki_runner.is_limit_or_failure(0, "Summary covering APA quotation rules and direct quotations.", "")


def test_parse_frontmatter_handles_unquoted_colon() -> None:
    import wiki_common

    malformed = "---\ntitle: The Bitter Lesson: Scaling Wins\nlang: en\nupdated: 2026-12-09\n---\n\n# Body\n\nText.[^1]\n\n[^1]: raw/a.md | \"q\" | status: unverified\n"
    meta, body = wiki_common.parse_frontmatter(malformed)
    assert meta["title"] == "The Bitter Lesson: Scaling Wins"
    assert meta["lang"] == "en"
    assert "# Body" in body


def test_invoke_free_router_handles_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wiki_runner, "FREE_ROUTER", "free_llm_router.py")
    with mock.patch.object(
        wiki_runner.subprocess,
        "run",
        side_effect=subprocess.TimeoutExpired(cmd=["free_llm_router.py"], timeout=12),
    ):
        ok, out = wiki_runner.invoke_free_router("hi", timeout=12)
    assert ok is False
    assert out == "free-router timed out after 12s"


def test_post_process_wiki_pages_circuit_breaks_and_restores_on_runtime_error(tmp_path: Path) -> None:
    wiki_dir = tmp_path / "wiki"
    style_dir = tmp_path / "style"
    state_dir = tmp_path / "state"
    wiki_dir.mkdir()
    style_dir.mkdir()
    state_dir.mkdir()
    (style_dir / "rules.json").write_text(RULES_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    # Sentence > 35 words triggers readability rewrite on page 1.
    long_sentence = " ".join(["word"] * 40) + "."
    orig1 = f"---\ntitle: Page One\nlang: en\n---\n\n# Page One\n\n{long_sentence}[^1]\n\n[^1]: raw/a.md | \"quote\" | status: supported\n"
    orig2 = "---\ntitle: Page Two\nlang: en\n---\n\n# Page Two\n\nShort sentence.[^1]\n\n[^1]: raw/b.md | \"quote\" | status: supported\n"
    p1 = wiki_dir / "page-one.md"
    p2 = wiki_dir / "page-two.md"
    p1.write_text(orig1, encoding="utf-8")
    p2.write_text(orig2, encoding="utf-8")

    calls: list[str] = []

    def _fail_llm(prompt: str, **kwargs):
        calls.append(prompt)
        # Mutate page 1 before raising to verify backup restoration.
        p1.write_text("CORRUPTED", encoding="utf-8")
        raise RuntimeError("Both Claude and free-router failed.")

    with (
        mock.patch.object(wiki_runner, "STATE_DIR", state_dir),
        mock.patch.object(wiki_runner, "LOGS_DIR", tmp_path / "logs"),
        mock.patch.object(wiki_runner, "run_llm_task", side_effect=_fail_llm),
    ):
        wiki_runner._post_process_wiki_pages([p1, p2], tmp_path)

    assert len(calls) == 1  # circuit-broke on RuntimeError; did not try p2 or reader pass
    assert p1.read_text(encoding="utf-8") == orig1
    assert p2.read_text(encoding="utf-8") == orig2


def test_blank_raw_text_files_are_ignored(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    state_dir = tmp_path / "state"
    raw_dir.mkdir()
    state_dir.mkdir()

    (raw_dir / "2026-12-13.md").write_text("", encoding="utf-8")
    (raw_dir / "whitespace.txt").write_text("   \n\t\n", encoding="utf-8")
    (raw_dir / "real-note.md").write_text("# Note\n\nReal content.\n", encoding="utf-8")

    import ci_gate

    candidates = wiki_runner._collect_raw_candidates(tmp_path)
    assert list(candidates.keys()) == ["raw/real-note.md"]
    assert ci_gate.changed_raw_text(tmp_path, state_dir) == ["raw/real-note.md"]
