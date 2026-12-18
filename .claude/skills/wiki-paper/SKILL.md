---
name: wiki-paper
description: Generate an academic-paper-tier whole-wiki synthesis with full verbatim-quote citations, open-questions progress, adversarial peer-review grilling, recommended trajectory, and style validation.
---

# Whole-Wiki Academic Paper Generator (`wiki-paper`)

Follow `CLAUDE.md` strictly throughout.

## Workflow

1. **Pre-flight & Context Budget:**
   - Run `python scripts/context_stats.py` to inspect available model context window.
   - Read `wiki/00-index.md`, `errata.md`, `questions.md`, and the matching `style/{en,jp}.md` guide.
   - Work **section-by-section** (opening only the relevant `wiki/*.md` and `sources/*.md` pages for each section) so context stays lean.

2. **Paper Structure (`reports/paper-YYYY-MM-DD.md`):**
   - YAML frontmatter: `title`, `lang`, `date`, `type: academic-paper`.
   - **Abstract & Core Thesis** (inverted pyramid: main conclusion first).
   - **Open-Questions Progress Bar:** Calculate `answered / total` from `questions.md` and list key unanswered questions.
   - **Synthesized Evidence Sections:** Every factual claim MUST carry a verbatim-quote footnote (`[^n]: raw/... | "exact quote" | status: ...`) and respect `errata.md`.
   - **Adversarial Peer-Review Grilling:** Critically grill the synthesis across four axes:
     1. Methodological & sampling limitations in the underlying sources
     2. Missing primary evidence or `unverified`/`contested` claims
     3. Strongest counterarguments
     4. Source-credibility weak spots (citing `sources/*.md` statuses)
   - **Recommended Research Trajectory:** Concrete next searches (`wiki-search`), primary API retrievals (`wiki-retrieve`), and open questions to resolve.

## 3. Quality Gates
- Save draft, run `python scripts/style_check.py <paper_path>`, and rewrite any failing section while verifying `--compare-citations` invariance.
- Perform a stateless fresh-context reader pass for clarity and zero AI slop.
