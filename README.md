# Personal Research Wiki (GitHub Actions + Obsidian + Claude Pro)

An automated, bilingual (`en` / `jp`) personal knowledge base built around Andrej Karpathy's LLM Wiki pattern. Drop Markdown (`.md`) or plain text (`.txt`) notes into Google Drive (or locally), and GitHub Actions turns them into a linked, verbatim-cited Obsidian wiki using your Claude Pro subscription—no paid Anthropic API billing and no always-on server required.

```mermaid
flowchart LR
    Drop["Google Drive raw/<br/>(.md, .txt)"] -->|rclone fetch| GHA["GitHub Actions<br/>.github/workflows/wiki.yml"]
    GHA -->|"Claude Pro (CLAUDE_CODE_OAUTH_TOKEN)"| Repo["Private GitHub Repo<br/>(wiki/, sources/, .wiki-state/)"]
    Repo <-->|"Obsidian Git (10m pull/push)"| Obsidian["Obsidian Vault<br/>(karpathy-wiki-companion)"]
```

## Key Features

- **Zero-Idle-Cost Cloud Runner (`.github/workflows/wiki.yml`)**:
  - Checks Google Drive and local `raw/` every 4 hours via a 1-second Python stdlib gate (`scripts/ci_gate.py`)—exits immediately when nothing is new.
  - Uses your Claude Pro subscription via `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`), pausing cleanly on exit code `42` if Pro usage resets are hit and resuming on the next run.
  - Private repo stays well within GitHub Free's ~2,000 Linux minutes/month.
- **Compounding Knowledge Graph (`scripts/karpathy_ops.py`, `scripts/link_graph.py`)**:
  - Weekly `lint` and on-demand `connect` passes build reciprocal `## Related` links and synthesize shared `type: concept` / `type: entity` pages.
  - Deterministic checks detect orphans, broken links, missing frontmatter, and duplicate titles; `scripts/fix_link.py` repoints renamed links without touching footnotes.
- **EN / JP Readability & Citation Safety (`scripts/style_check.py`)**:
  - Language-aware sentence length limits (English, Japanese via `SudachiPy`) and `--compare-citations` invariance checks preserve exact footnote counts and verbatim quotes across rewrites.
- **Obsidian Companion Plugin (`scripts/obsidian-plugin/`, `.obsidian/plugins/karpathy-wiki-companion/`)**:
  - Side-by-side cited source viewer with quote highlighting, credibility breakdown panel, model context meter, and open-questions progress.

## Repository Layout

```text
.
├── .github/workflows/wiki.yml       # Scheduled & manual GitHub Actions pipeline (Node 24 @v7)
├── .claude/                         # Claude Code permissions & /wiki-* skills
├── .obsidian/                       # Vault settings & prebuilt karpathy-wiki-companion plugin
├── .wiki-state/                     # Committed JSON state (ingested.json)
├── scripts/
│   ├── wiki_runner.py               # Main CLI: ingest, lint, newsletter, connect, answer, ask
│   ├── ci_gate.py                   # Stdlib pre-flight work detector for GitHub Actions
│   ├── fetch_new_sources.py         # rclone Drive fetcher for new .md / .txt sources
│   ├── karpathy_ops.py              # Index/log refresh, connect, and query/ask synthesis
│   ├── link_graph.py                # Deterministic orphan/broken-link/frontmatter linter
│   ├── style_check.py               # EN/JP readability & citation-preservation verifier
│   ├── tally_sources.py             # Deterministic source citation counter
│   ├── findings_diff.py             # Source credibility snapshot diffing & weekly rollups
│   ├── build_index.py               # Frontmatter-driven wiki/00-index.md generator
│   ├── fix_link.py                  # Safe link repointing tool (never touches footnotes/raw paths)
│   └── tests/                       # Pytest suite (34 unit & integration tests)
├── style/                           # Writing rules for en, jp + rules.json
├── CLAUDE.md / GEMINI.md            # Vault schema & agent rules (mirrored automatically)
├── LICENSE                          # MIT License
├── requirements.txt                 # Python dependencies for GitHub Actions and local runs
└── SETUP.md                         # Complete step-by-step setup guide
```

## Quick Start

Follow **[SETUP.md](SETUP.md)** to create your **private** repository from this template, add your GitHub Actions secrets, and connect Obsidian Git.

> [!IMPORTANT]
> Always keep your personal wiki repository **Private**. `CLAUDE_CODE_OAUTH_TOKEN` is tied to your personal Claude Pro/Max subscription and is intended for single-owner private workflows triggered by `schedule` or `workflow_dispatch`.

## Credits & License

- Architecture inspired by Andrej Karpathy's LLM Wiki pattern.
- Independent template designed for use with Claude Code CLI, Obsidian, GitHub Actions, `SudachiPy`, and `rclone` (all product names and trademarks belong to their respective owners).
- Released under the **[MIT License](LICENSE)**.
