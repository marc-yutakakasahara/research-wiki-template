"""Karpathy LLM Wiki operations for wiki_runner.py: index/log upkeep, connect, and query.

- refresh(): fill missing page frontmatter, rebuild the index, append to log.md.
  Never raises, so it can't break an ingest or fact-check run.
- connect(): gives the least-linked pages a Related section and builds the
  concept/entity pages that several sources share (the "compounding" part).
- ask() / answer_open_questions(): Karpathy's query step. Answers come only from
  the wiki, are saved under reports/answers/, and become a synthesis page in
  wiki/ when they combine two or more pages.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import build_index
import link_graph
import wiki_log
from wiki_common import STATE_DIR, parse_frontmatter, slugify

EXCLUDED = {"00-index.md", "index.md"}
LlmFn = Callable[..., tuple[str, str]]
LogFn = Callable[[str], None]

LINK_RULES = (
    "Linking rules: link pages as [[wiki/<slug>.md|Title]]. Every page ends with a `## Related` section "
    "listing 2-6 related wiki pages, one per line as `- [[wiki/<slug>.md|Title]] — why it is related`. "
    "Link only to pages that exist in wiki/00-index.md or that you create in this run. "
    "Never edit wiki/00-index.md or log.md; scripts rebuild them."
)
TOPIC_PAGE_RULES = (
    "Topic pages: when two or more source pages discuss the same concept (for example a method, a benchmark, "
    "a debate) or entity (a person, lab, model, dataset), create or update wiki/<slug>.md with frontmatter "
    "`type: concept` or `type: entity`, plus title, lang, updated, category and a one-sentence `summary`. "
    "A topic page compares and connects what its sources say, flags where they disagree, and links each source page. "
    "Every factual sentence still needs a verbatim footnote: reuse the exact footnote lines "
    "(path, quote and status unchanged) from the source pages; never invent or shorten a quote."
)


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _pages(wiki_root: Path) -> dict[Path, float]:
    wiki_dir = wiki_root / "wiki"
    if not wiki_dir.is_dir():
        return {}
    return {p: p.stat().st_mtime for p in wiki_dir.glob("*.md") if p.name not in EXCLUDED}


def unverified_count(page: Path) -> int:
    """Footnotes still marked unverified (or with no status) on a page."""
    if not page.exists():
        return 0
    body = page.read_text(encoding="utf-8", errors="replace")
    return sum(1 for m in build_index.FOOTNOTE_RE.finditer(body) if (m.group(3) or "unverified").lower() == "unverified")


def changed_pages(wiki_root: Path, before: dict[Path, float]) -> list[Path]:
    return [p for p, m in sorted(_pages(wiki_root).items()) if p not in before or m > before[p]]


# ---------------------------------------------------------------- refresh


def refresh(wiki_root: Path, op: str, title: str, details: list[str] | None = None, log: LogFn = print) -> None:
    """Deterministic upkeep after any run: frontmatter backfill, index rebuild, log entry."""
    try:
        import migrate_karpathy_align as mig

        filled = mig.fill_missing_frontmatter(wiki_root)
        if filled:
            log(f"Frontmatter backfilled on {len(filled)} page(s)")
        changed, _ = build_index.build_index(wiki_root)
        log("Index rebuilt" if changed else "Index unchanged")
        wiki_log.append_entry(wiki_root, op, title, details)
    except Exception as exc:  # never break the pipeline over bookkeeping
        log(f"Index/log refresh warning: {exc}")


# ---------------------------------------------------------------- connect


def _connect_state_path(state_dir: Path) -> Path:
    return state_dir / "connect_done.json"


def connect(
    wiki_root: Path,
    run_llm: LlmFn,
    post_process: Callable[[list[Path], Path], None] | None = None,
    limit: int = 10,
    per_call: int = 5,
    state_dir: Path = STATE_DIR,
    log: LogFn = print,
) -> list[Path]:
    """Backfill cross-links and topic pages for the least-connected source pages."""
    state_path = _connect_state_path(state_dir)
    done: dict[str, str] = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    targets = link_graph.most_isolated(wiki_root, limit=limit, skip=set(done))
    if not targets:
        log("Connect: every page already has links or was connected before.")
        return []
    before = _pages(wiki_root)
    for i in range(0, len(targets), per_call):
        chunk = targets[i : i + per_call]
        prompt = (
            "Connect pass. Read CLAUDE.md and wiki/00-index.md first, then these weakly linked pages:\n"
            + "\n".join(f"- wiki/{s}.md" for s in chunk)
            + "\nFor each page: find the most related existing pages through the index, add or update its "
            "`## Related` section, and add a reciprocal link on each related page's `## Related` section.\n"
            + TOPIC_PAGE_RULES
            + " Create at most 3 new topic pages in this pass.\n"
            + LINK_RULES
            + "\nDo not change any existing footnote, quote or status. Do not read raw/ except to confirm a quote you reuse."
        )
        engine, _ = run_llm(prompt, wiki_root=wiki_root, timeout=900, model="sonnet", disallowed_tools=["WebSearch", "WebFetch"])
        log(f"Connect pass on {len(chunk)} page(s) via {engine}")
        for s in chunk:
            done[s] = _today()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(done, indent=2), encoding="utf-8")
    touched = changed_pages(wiki_root, before)
    if post_process and touched:
        post_process(touched, wiki_root)
    return touched


# ---------------------------------------------------------------- query

_OPEN_RE = re.compile(r"^- \[ \] (.+)$", re.MULTILINE)


def _answer_prompt(question: str, rel_out: str) -> str:
    return (
        "Query. Answer the question below using ONLY this wiki: read wiki/00-index.md first, then the pages it points to "
        "(and errata.md). Do not use the web and do not read raw/ except to confirm a quote.\n"
        f"Question: {question}\n\n"
        f"Write the answer to `{rel_out}` with YAML frontmatter: title, lang (the question's language), updated, "
        "question, short_answer (one sentence, under 30 words), pages (list of wiki slugs used). "
        "Then the answer: main point first, short paragraphs, a table if it compares things, and verbatim footnotes "
        "copied exactly from the wiki pages you used. Mention contested or refuted claims as such.\n"
        "If the wiki does not contain enough to answer, write only frontmatter with `short_answer: NOT ANSWERABLE` "
        "and a `missing:` line naming the kind of source that would answer it.\n"
        "If the answer combines two or more pages and would help future readers, also save it as a wiki page "
        "wiki/<slug>.md with `type: synthesis`, category, summary and a `## Related` section.\n" + LINK_RULES
    )


def ask(wiki_root: Path, question: str, run_llm: LlmFn, log: LogFn = print) -> Path:
    """Answer one question from the wiki and save it under reports/answers/."""
    out = wiki_root / "reports" / "answers" / f"{_today()}-{slugify(question, max_len=60)}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    rel_out = out.relative_to(wiki_root).as_posix()
    engine, reply = run_llm(
        _answer_prompt(question, rel_out), wiki_root=wiki_root, timeout=600, model="sonnet",
        disallowed_tools=["WebSearch", "WebFetch"],
    )
    if not out.exists() and reply.strip():  # free-router fallback returns text instead of writing files
        text = reply.strip()
        if not text.startswith("---"):
            text = f"---\ntitle: {json.dumps(question, ensure_ascii=False)}\nquestion: {json.dumps(question, ensure_ascii=False)}\n---\n\n{text}"
        out.write_text(text + "\n", encoding="utf-8")
    log(f"Query answered via {engine} -> {rel_out}")
    return out


def _short_answer(path: Path) -> str:
    if not path.exists():
        return ""
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    return " ".join(str(meta.get("short_answer") or "").split())


def mark_answered(wiki_root: Path, question: str, short: str, answer_path: Path) -> bool:
    """Move `- [ ] question` from Open to Answered in questions.md."""
    q_path = wiki_root / "questions.md"
    if not q_path.exists():
        return False
    text = q_path.read_text(encoding="utf-8")
    line = f"- [ ] {question}"
    if line not in text:
        return False
    text = text.replace(line + "\n", "", 1) if line + "\n" in text else text.replace(line, "", 1)
    rel = answer_path.relative_to(wiki_root).as_posix()
    entry = f"- [x] {question} — {short.rstrip('.')}. (see [answer]({rel}))"
    if "## Answered Questions" not in text:
        text = text.rstrip("\n") + "\n\n## Answered Questions\n"
    text = text.rstrip("\n") + "\n\n" + entry + "\n"
    q_path.write_text(text, encoding="utf-8")
    return True


def answer_open_questions(
    wiki_root: Path, run_llm: LlmFn, limit: int = 3, state_dir: Path = STATE_DIR, log: LogFn = print
) -> dict[str, Any]:
    """Answer up to `limit` open questions that the wiki may already cover."""
    q_path = wiki_root / "questions.md"
    if not q_path.exists() or limit <= 0:
        return {"answered": 0, "not_answerable": 0}
    skip_path = state_dir / "answer_skipped.json"
    skipped: dict[str, str] = json.loads(skip_path.read_text(encoding="utf-8")) if skip_path.exists() else {}
    text = q_path.read_text(encoding="utf-8")
    open_part = text.split("## Answered Questions")[0]
    questions = [q.strip() for q in _OPEN_RE.findall(open_part) if q.strip() not in skipped][:limit]
    answered = not_answerable = 0
    for q in questions:
        out = ask(wiki_root, q, run_llm, log=log)
        short = _short_answer(out)
        if not short or short.upper().startswith("NOT ANSWERABLE"):
            skipped[q] = _today()
            not_answerable += 1
            out.unlink(missing_ok=True)
            continue
        if mark_answered(wiki_root, q, short, out):
            answered += 1
    skip_path.parent.mkdir(parents=True, exist_ok=True)
    skip_path.write_text(json.dumps(skipped, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"answered": answered, "not_answerable": not_answerable}
