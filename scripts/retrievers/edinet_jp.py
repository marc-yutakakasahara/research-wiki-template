"""Japan FSA EDINET API v2 retriever (requires EDINET_API_KEY in .env)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from wiki_common import get_secret


def fetch(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Search recent EDINET filing metadata matching query (date or company substring)."""
    api_key = get_secret("EDINET_API_KEY")
    if not api_key:
        raise RuntimeError("EDINET_API_KEY is not set in .env")
    # Use query as YYYY-MM-DD if formatted as date, otherwise check yesterday's filings and filter by filerName/docDescription.
    date_str = query if len(query) == 10 and query[4] == "-" else (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    resp = requests.get(
        "https://api.edinet-fsa.go.jp/api/v2/documents.json",
        params={"date": date_str, "type": 2, "Subscription-Key": api_key},
        timeout=20,
    )
    resp.raise_for_status()
    docs = resp.json().get("results") or []
    matched = [
        d for d in docs
        if date_str == query
        or query.lower() in str(d.get("filerName", "")).lower()
        or query.lower() in str(d.get("docDescription", "")).lower()
    ][:limit]
    return [
        {
            "id": d.get("docID") or "edinet",
            "provider": "edinet_jp",
            "source_id": "edinet-fsa-go-jp",
            "institution": d.get("filerName") or "Japan FSA EDINET",
            "title": d.get("docDescription") or d.get("docID") or "EDINET Filing",
            "date": d.get("submitDateTime"),
            "url": f"https://disclosure2.edinet-fsa.go.jp/",
            "content": f"Filer: {d.get('filerName')}\nEDINET Code: {d.get('edinetCode')}\nDoc ID: {d.get('docID')}",
        }
        for d in matched
    ]
