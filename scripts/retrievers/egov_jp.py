"""Japan e-Gov Law API v2 retriever (https://laws.e-gov.go.jp/api/2)."""

from __future__ import annotations

from typing import Any

import requests


def fetch(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Search Japanese statutes via e-Gov Law API v2 (open, no API key required)."""
    resp = requests.get(
        "https://laws.e-gov.go.jp/api/2/keyword",
        params={"keyword": query, "limit": limit},
        headers={"Accept": "application/json"},
        timeout=20,
    )
    resp.raise_for_status()
    payload = resp.json()
    items = payload.get("items") or []
    results: list[dict[str, Any]] = []
    for item in items[:limit]:
        law_info = item.get("law_info") or {}
        rev_info = item.get("revision_info") or {}
        law_id = law_info.get("law_id") or ""
        law_num = law_info.get("law_num") or ""
        title = rev_info.get("law_title") or law_num or law_id
        sentences = [s.get("text", "") for s in (item.get("sentences") or []) if isinstance(s, dict) and s.get("text")]
        results.append(
            {
                "id": law_id or law_num,
                "provider": "egov_jp",
                "source_id": "laws-e-gov-go-jp",
                "institution": "Digital Agency of Japan (e-Gov Law API v2)",
                "title": title,
                "date": rev_info.get("amendment_promulgate_date") or law_info.get("promulgation_date"),
                "url": f"https://laws.e-gov.go.jp/law/{law_id}" if law_id else "https://laws.e-gov.go.jp/",
                "content": f"法令番号: {law_num}\n\n" + "\n\n".join(sentences[:10]),
            }
        )
    return results
