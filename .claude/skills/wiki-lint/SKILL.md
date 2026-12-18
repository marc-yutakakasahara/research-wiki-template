---
name: wiki-lint
description: Run a full health check across wiki/, sources/, errata.md, and style/ rules.
---

# On-Demand Wiki Lint (`wiki-lint`)

Run the automated full-wiki lint pipeline:

```bash
python scripts/wiki_runner.py lint
```

Checks contradictions, missing verbatim quotes, broken wikilinks, `caution`/`blocked` source citations needing recheck, and `style_check.py` compliance across `wiki/*.md`, then commits the updated findings report.
