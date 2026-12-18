---
name: wiki-report
description: Generate a tailored deep-research report from the wiki on a specific topic or question, supporting academic, blog, and newsletter output modes.
---

# Tailored Deep-Research Report Generator (`wiki-report`)

Follow `CLAUDE.md` strictly throughout.

## Supported Modes

Determine the requested output mode from the user's prompt (default `academic`):
- **`academic`** -> `reports/<slug>.md`: Rigorous cited synthesis + peer-review weak points + recommended trajectory.
- **`blog`** -> `reports/blogs/<slug>.md`: Accessible narrative grounded in checked wiki claims with citations.
- **`newsletter`** -> `reports/newsletters/YYYY-MM-DD.md`: Digest + findings rollup.

## Workflow

1. Read `wiki/00-index.md` and `errata.md` first; open only the relevant `wiki/*.md` and `sources/*.md` pages.
2. Read `style/{en,jp}.md` matching the target language (keep one language per output).
3. Draft the tailored report with verbatim-quote footnote citations (`[^n]: raw/... | "quote" | status: ...`). Log any unanswered sub-questions in `questions.md`.
4. Run `python scripts/style_check.py <report_path>` and fix failures while verifying `--compare-citations`.
