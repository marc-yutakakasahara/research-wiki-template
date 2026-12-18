---
name: wiki-search
description: Search scholarly databases (OpenAlex, Semantic Scholar, arXiv, CiNii) and save selected papers into raw/ for wiki ingestion.
---

# Scholarly Source Searcher (`wiki-search`)

Use `python scripts/source_search.py` to query academic databases and stage results into `raw/`.

## Commands

Preview results:
```bash
python scripts/source_search.py \
  --query "<topic>" --sources openalex,s2,arxiv,cinii --limit 5
```

Save into `raw/`:
```bash
python scripts/source_search.py \
  --query "<topic>" --sources openalex,s2,arxiv --limit 5 --save
```

Notes:
- `cinii` uses `CINII_APPID` from `.env` if present, otherwise falls back cleanly to OpenAlex Japanese results.
- After saving into `raw/`, run `wiki-ingest` (or GitHub Actions) to synthesize into `wiki/`.
