"""Academic & scholarly source searcher (OpenAlex, Semantic Scholar, arXiv, CiNii)."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import requests

from wiki_common import WIKI_ROOT, dump_frontmatter, get_secret, slugify


def _reconstruct_openalex_abstract(inv_index: dict[str, list[int]] | None) -> str:
    if not inv_index:
        return ""
    words: dict[int, str] = {}
    for token, positions in inv_index.items():
        for pos in positions:
            words[pos] = token
    return " ".join(words[i] for i in sorted(words))


def search_openalex(query: str, limit: int = 5, lang_filter: str | None = None) -> list[dict[str, Any]]:
    """Query OpenAlex works endpoint (free, optional OPENALEX_EMAIL polite pool)."""
    params: dict[str, Any] = {"search": query, "per-page": limit}
    if lang_filter:
        params["filter"] = f"language:{lang_filter}"
    email = get_secret("OPENALEX_EMAIL")
    if email:
        params["mailto"] = email
    resp = requests.get("https://api.openalex.org/works", params=params, timeout=20)
    resp.raise_for_status()
    results = []
    for item in resp.json().get("results", [])[:limit]:
        authorships = item.get("authorships") or []
        authors = [a.get("author", {}).get("display_name", "") for a in authorships if a.get("author")]
        insts = sorted(
            {
                inst.get("display_name", "")
                for a in authorships
                for inst in (a.get("institutions") or [])
                if inst.get("display_name")
            }
        )
        results.append(
            {
                "source": "openalex" if not lang_filter else f"openalex-{lang_filter}",
                "title": item.get("title") or "Untitled",
                "authors": authors[:8],
                "institutions": insts[:6],
                "year": item.get("publication_year"),
                "doi": item.get("doi"),
                "url": item.get("doi") or item.get("id"),
                "abstract": _reconstruct_openalex_abstract(item.get("abstract_inverted_index")),
            }
        )
    return results


def search_s2(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Query Semantic Scholar Graph API."""
    headers = {}
    key = get_secret("S2_API_KEY")
    if key:
        headers["x-api-key"] = key
    resp = requests.get(
        "https://api.semanticscholar.org/graph/v1/paper/search",
        params={"query": query, "limit": limit, "fields": "title,authors,year,abstract,url,externalIds"},
        headers=headers,
        timeout=20,
    )
    resp.raise_for_status()
    results = []
    for item in resp.json().get("data", [])[:limit]:
        ext = item.get("externalIds") or {}
        doi = f"https://doi.org/{ext['DOI']}" if ext.get("DOI") else None
        results.append(
            {
                "source": "semanticscholar",
                "title": item.get("title") or "Untitled",
                "authors": [a.get("name", "") for a in (item.get("authors") or [])[:8]],
                "institutions": [],
                "year": item.get("year"),
                "doi": doi,
                "url": item.get("url") or doi,
                "abstract": item.get("abstract") or "",
            }
        )
    return results


def search_arxiv(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Query arXiv Atom export API."""
    resp = requests.get(
        "https://export.arxiv.org/api/query",
        params={"search_query": f"all:{query}", "start": 0, "max_results": limit},
        timeout=35,
    )
    resp.raise_for_status()
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(resp.text)
    results = []
    for entry in root.findall("atom:entry", ns)[:limit]:
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ns)).split())
        summary = " ".join((entry.findtext("atom:summary", default="", namespaces=ns)).split())
        published = entry.findtext("atom:published", default="", namespaces=ns)
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        authors = [a.findtext("atom:name", default="", namespaces=ns) for a in entry.findall("atom:author", ns)]
        url = entry.findtext("atom:id", default="", namespaces=ns)
        results.append(
            {
                "source": "arxiv",
                "title": title,
                "authors": authors[:8],
                "institutions": [],
                "year": year,
                "doi": None,
                "url": url,
                "abstract": summary,
            }
        )
    return results


def search_cinii(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Query CiNii Research OpenSearch JSON if CINII_APPID is set, else OpenAlex Japanese filter."""
    appid = get_secret("CINII_APPID")
    if not appid:
        items = search_openalex(query, limit=limit, lang_filter="ja")
        for it in items:
            it["note"] = "CINII_APPID not set; served via OpenAlex language:ja fallback"
        return items
    resp = requests.get(
        "https://cir.nii.ac.jp/opensearch/all",
        params={"q": query, "count": limit, "format": "json", "appid": appid},
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("items") or data.get("@graph", [{}])[0].get("items") or []
    results = []
    for item in items[:limit]:
        results.append(
            {
                "source": "cinii",
                "title": item.get("title") or "Untitled",
                "authors": [c.get("name", "") if isinstance(c, dict) else str(c) for c in (item.get("dc:creator") or [])],
                "institutions": [],
                "year": item.get("prism:publicationDate"),
                "doi": None,
                "url": item.get("link", {}).get("@id") if isinstance(item.get("link"), dict) else item.get("@id"),
                "abstract": item.get("description") or "",
            }
        )
    return results


SEARCHERS = {
    "openalex": search_openalex,
    "s2": search_s2,
    "arxiv": search_arxiv,
    "cinii": search_cinii,
}


def save_results_to_raw(items: list[dict[str, Any]], wiki_root: Path = WIKI_ROOT) -> list[str]:
    """Save search results as ingest-ready raw/*.md files with provenance frontmatter."""
    raw_dir = wiki_root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for item in items:
        slug = slugify(f"{item['source']}-{item.get('title', 'paper')}", max_len=55)
        out = raw_dir / f"search-{slug}.md"
        meta = {
            "source_type": "scholarly_search",
            "source_id": slugify(item["source"]),
            "title": item.get("title"),
            "authors": item.get("authors") or [],
            "institutions": item.get("institutions") or [],
            "year": item.get("year"),
            "doi": item.get("doi"),
            "url": item.get("url"),
        }
        body = f"# {item.get('title')}\n\n"
        if item.get("authors"):
            body += f"**Authors:** {', '.join(item['authors'])}\n\n"
        if item.get("institutions"):
            body += f"**Institutions:** {', '.join(item['institutions'])}\n\n"
        if item.get("url"):
            body += f"**URL:** {item['url']}\n\n"
        if item.get("note"):
            body += f"> [!NOTE] {item['note']}\n\n"
        body += f"## Abstract / Summary\n\n{item.get('abstract') or '(No abstract returned by API.)'}\n"
        out.write_text(dump_frontmatter(meta, body), encoding="utf-8")
        saved.append(out.relative_to(wiki_root).as_posix())
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-database scholarly source searcher")
    parser.add_argument("--query", required=True)
    parser.add_argument("--sources", default="openalex,s2,arxiv", help="Comma-separated: openalex,s2,arxiv,cinii")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--save", action="store_true", help="Write results into raw/")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()

    all_items: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for name in [s.strip().lower() for s in args.sources.split(",") if s.strip()]:
        fn = SEARCHERS.get(name)
        if not fn:
            errors.append({"source": name, "error": "Unknown source"})
            continue
        try:
            all_items.extend(fn(args.query, limit=args.limit))
        except Exception as exc:
            errors.append({"source": name, "error": str(exc)})

    saved_paths = save_results_to_raw(all_items, Path(args.wiki_root).expanduser().resolve()) if args.save else []
    print(json.dumps({"results": all_items, "saved": saved_paths, "errors": errors}, indent=2, ensure_ascii=False))
    return 0 if all_items or not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
