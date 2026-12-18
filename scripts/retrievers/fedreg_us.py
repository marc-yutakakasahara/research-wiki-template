"""US Federal Register API retriever (open, no API key required)."""

from __future__ import annotations

from typing import Any

import requests


def fetch(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Query US Federal Register documents API."""
    resp = requests.get(
        "https://www.federalregister.gov/api/v1/documents.json",
        params={"conditions[term]": query, "per_page": limit},
        timeout=20,
    )
    resp.raise_for_status()
    results: list[dict[str, Any]] = []
    for doc in resp.json().get("results", [])[:limit]:
        agencies = [a.get("name", "") for a in (doc.get("agencies") or []) if a.get("name")]
        results.append(
            {
                "id": doc.get("document_number") or "doc",
                "provider": "fedreg_us",
                "source_id": "federalregister-gov",
                "institution": ", ".join(agencies) or "US Federal Register",
                "title": doc.get("title") or "Untitled",
                "date": doc.get("publication_date"),
                "url": doc.get("html_url"),
                "content": doc.get("abstract") or "(No abstract provided.)",
            }
        )
    return results
