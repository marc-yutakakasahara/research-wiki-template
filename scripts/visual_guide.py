"""Generate a bilingual (EN/JP) single-image SVG visual summary card from markdown."""

from __future__ import annotations

import argparse
import html
import re
import textwrap
from pathlib import Path
from typing import Any

from style_check import detect_language, strip_non_prose
from wiki_common import WIKI_ROOT, parse_frontmatter, slugify

_FOOTNOTE_DEF_RE = re.compile(
    r"^\[\^([^\]]+)\]:\s*([^|\n]+?)\s*\|\s*\"([^\"]+)\"\s*(?:\|\s*status:\s*(\w+))?",
    re.MULTILINE,
)


def _wrap_line(text: str, lang: str, width_en: int = 74, width_cjk: int = 38) -> list[str]:
    width = width_cjk if lang in {"jp", "ja"} else width_en
    return textwrap.wrap(text.strip(), width=width) or [""]


def build_svg_summary(md_path: Path, wiki_root: Path = WIKI_ROOT) -> Path:
    """Parse a markdown document and render a structured SVG visual guide."""
    raw = md_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)
    lang = detect_language(meta, body)
    title = str(meta.get("title") or "").strip()
    if not title:
        h1 = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        title = h1.group(1).strip() if h1 else md_path.stem
    updated = str(meta.get("updated") or meta.get("date") or "")

    footnotes = _FOOTNOTE_DEF_RE.findall(body)
    counts = {"supported": 0, "contested": 0, "unverified": 0, "refuted": 0}
    sources_seen: list[str] = []
    for _, src_path, _, status in footnotes:
        st = (status or "unverified").lower()
        counts[st] = counts.get(st, 0) + 1
        src_clean = src_path.strip()
        if src_clean not in sources_seen:
            sources_seen.append(src_clean)

    prose = strip_non_prose(body)
    paragraphs = [
        " ".join(p.splitlines()).strip()
        for p in re.split(r"\n\s*\n", prose)
        if p.strip() and not p.strip().startswith("#")
    ]
    thesis = paragraphs[0] if paragraphs else title
    takeaways = paragraphs[1:5] if len(paragraphs) > 1 else []

    headings = re.findall(r"^##\s+(.+)$", body, re.MULTILINE)[:5]
    out_dir = wiki_root / "reports" / "visual-guides"
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{slugify(md_path.stem)}.svg"

    # Layout dimensions calculated dynamically to prevent text clipping.
    y = 48
    svg_parts: list[str] = []
    width = 960

    def add_text_block(lines: list[str], x: int, start_y: int, size: int, fill: str, weight: str = "400", line_h: int = 24) -> int:
        cur_y = start_y
        for ln in lines:
            svg_parts.append(
                f'<text x="{x}" y="{cur_y}" font-size="{size}" font-weight="{weight}" fill="{fill}">{html.escape(ln)}</text>'
            )
            cur_y += line_h
        return cur_y

    # Header
    title_lines = _wrap_line(title, lang, width_en=42, width_cjk=24)[:2]
    y = add_text_block(title_lines, 44, y + 18, 28, "#F8FAFC", "700", 36)
    badge = f"LANG: {lang.upper()}   |   CITATIONS: {len(footnotes)}   |   SUPPORTED: {counts['supported']}   CONTESTED: {counts['contested']}   UNVERIFIED: {counts['unverified']}"
    if updated:
        badge = f"{updated}   |   {badge}"
    svg_parts.append(f'<text x="44" y="{y + 6}" font-size="13" fill="#94A3B8">{html.escape(badge)}</text>')
    y += 38

    # Core Thesis Card
    thesis_lines = _wrap_line(thesis, lang, width_en=78, width_cjk=40)[:4]
    thesis_h = 48 + len(thesis_lines) * 23
    svg_parts.append(
        f'<rect x="40" y="{y}" width="{width - 80}" height="{thesis_h}" rx="12" fill="#1E293B" stroke="#38BDF8" stroke-width="1.5"/>'
    )
    svg_parts.append(f'<text x="58" y="{y + 26}" font-size="12" font-weight="700" fill="#38BDF8">CORE TAKEAWAY</text>')
    add_text_block(thesis_lines, 58, y + 50, 16, "#E2E8F0", "400", 23)
    y += thesis_h + 24

    # Key Sections / Takeaways
    svg_parts.append(f'<text x="44" y="{y}" font-size="14" font-weight="700" fill="#94A3B8">KEY SECTIONS &amp; EVIDENCE</text>')
    y += 18
    cards = takeaways if takeaways else headings
    if not cards:
        cards = ["Synthesized summary ready in wiki."]

    for idx, item in enumerate(cards[:4], 1):
        wrapped = _wrap_line(item, lang, width_en=76, width_cjk=38)[:3]
        card_h = 26 + len(wrapped) * 22
        svg_parts.append(
            f'<rect x="40" y="{y}" width="{width - 80}" height="{card_h}" rx="10" fill="#0F172A" stroke="#334155" stroke-width="1"/>'
        )
        svg_parts.append(
            f'<circle cx="64" cy="{y + 22}" r="11" fill="#0284C7"/><text x="64" y="{y + 26}" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">{idx}</text>'
        )
        add_text_block(wrapped, 86, y + 26, 15, "#CBD5E1", "400", 22)
        y += card_h + 12

    # Sources Footer
    y += 10
    src_line = ", ".join(sources_seen[:4]) if sources_seen else "No raw citations recorded"
    svg_parts.append(
        f'<text x="44" y="{y}" font-size="12" fill="#64748B">Sources: {html.escape(src_line[:110])}</text>'
    )
    total_h = y + 34

    svg_doc = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{total_h}" viewBox="0 0 {width} {total_h}">\n'
        f'  <defs>\n'
        f'    <style>text {{ font-family: "Hiragino Sans", "Apple SD Gothic Neo", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}</style>\n'
        f'    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">\n'
        f'      <stop offset="0%" stop-color="#020617"/>\n'
        f'      <stop offset="100%" stop-color="#0F172A"/>\n'
        f'    </linearGradient>\n'
        f'  </defs>\n'
        f'  <rect width="{width}" height="{total_h}" fill="url(#bg)"/>\n'
        + "\n".join(f"  {p}" for p in svg_parts)
        + "\n</svg>\n"
    )
    svg_path.write_text(svg_doc, encoding="utf-8")
    return svg_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate single-image SVG visual guide from markdown")
    parser.add_argument("file", help="Input markdown path")
    parser.add_argument("--wiki-root", default=str(WIKI_ROOT))
    args = parser.parse_args()

    out = build_svg_summary(Path(args.file).expanduser().resolve(), Path(args.wiki_root).expanduser().resolve())
    print(f"Visual guide written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
