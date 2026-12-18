---
name: wiki-retrieve
description: Retrieve primary government and institutional records (Japan e-Gov Law API v2, US Federal Register, EDINET) directly into raw/.
---

# Government & Institutional API Retriever (`wiki-retrieve`)

Use `python scripts/api_retrieve.py` to fetch primary legal and institutional records into `raw/`.

## Available Providers

- `egov_jp`: Japan e-Gov Law API v2 (open, no key required)
- `fedreg_us`: US Federal Register API (open, no key required)
- `edinet_jp`: Japan FSA EDINET API v2 (requires `EDINET_API_KEY` in `.env`)

## Example

```bash
python scripts/api_retrieve.py \
  --provider egov_jp --query "個人情報保護" --limit 3 --save
```
