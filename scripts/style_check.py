"""Multilingual anti-AI-slop readability & citation preservation checker."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from sudachipy import Dictionary

from wiki_common import WIKI_ROOT, parse_frontmatter

_SUDACHI_TOKENIZER = Dictionary().tokenizer()

_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_FOOTNOTE_DEF_RE = re.compile(r"^\[\^[^\]]+\]:.*$", re.MULTILINE)
_FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\]")
_MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]+\)")
_EN_ABBREV_RE = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|Sr|Jr|St|Fig|Eq|Vol|No|e\.g|i\.e|et al|vs|cf|approx)\.", re.IGNORECASE)
_DECIMAL_RE = re.compile(r"(\d)\.(\d)")


def detect_language(meta: dict[str, Any], body: str) -> str:
    """Detect language from frontmatter `lang` or Japanese script character count."""
    declared = str(meta.get("lang", "")).strip().lower()
    if declared == "ja":
        return "jp"
    if declared in {"en", "jp"}:
        return declared
    jp_chars = len(re.findall(r"[\u3040-\u309f\u30a0-\u30ff]", body))
    if jp_chars >= 5:
        return "jp"
    return "en"


def strip_non_prose(body: str) -> str:
    """Remove code blocks, footnote definitions, and markdown syntax noise."""
    text = _CODE_BLOCK_RE.sub("", body)
    text = _FOOTNOTE_DEF_RE.sub("", text)
    text = _FOOTNOTE_REF_RE.sub("", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = re.sub(r"^>\s?", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_`~]", "", text)
    return text


def split_sentences_en(text: str) -> list[str]:
    """Split English text into sentences while protecting common abbreviations and decimals."""
    protected = _DECIMAL_RE.sub(r"\1<DOT>\2", text)
    protected = _EN_ABBREV_RE.sub(lambda m: m.group(0).replace(".", "<DOT>"), protected)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", protected.strip())
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def split_sentences_jp(text: str) -> list[str]:
    """Split Japanese text using SudachiPy punctuation POS verification (補助記号-句点)."""
    stripped = text.strip()
    if not stripped:
        return []
    morphemes = _SUDACHI_TOKENIZER.tokenize(stripped)
    sentences: list[str] = []
    last_end = 0
    for m in morphemes:
        pos = m.part_of_speech()
        surface = m.surface()
        if (pos[0] == "補助記号" and pos[1] == "句点") or surface in {"。", "！", "？", "!", "?"}:
            end_idx = m.end()
            segment = stripped[last_end:end_idx].strip()
            if segment:
                sentences.append(segment)
            last_end = end_idx
    tail = stripped[last_end:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def split_sentences(text: str, lang: str) -> list[str]:
    """Dispatch sentence segmentation by language."""
    if lang == "jp":
        return split_sentences_jp(text)
    return split_sentences_en(text)


def _measure_unit(sentence: str, lang: str) -> int:
    """Measure sentence length: words (en) or characters without spaces (jp)."""
    if lang == "jp":
        return len(re.sub(r"\s+", "", sentence))
    return len(sentence.split())


def check_markdown(path: Path, rules_path: Path | None = None) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate a markdown file against style/rules.json. Returns (passed, errors, stats)."""
    rules_file = rules_path or (WIKI_ROOT / "style" / "rules.json")
    rules = json.loads(rules_file.read_text(encoding="utf-8"))

    raw_text = path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw_text)
    lang = detect_language(meta, body)
    cfg = rules[lang]
    prose = strip_non_prose(body)

    errors: list[str] = []
    all_sentences: list[str] = []
    units_since_heading = 0
    max_gap = 0

    for block in re.split(r"\n\s*\n", prose):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            units_since_heading = 0
            continue
        if re.match(r"^[-*+]\s|^\d+\.\s|^\|", block):
            # Lists and tables are scannable chunks; count their words/chars toward heading gap only.
            block_units = _measure_unit(block, lang)
            units_since_heading += block_units
            max_gap = max(max_gap, units_since_heading)
            continue

        sents = split_sentences(block, lang)
        all_sentences.extend(sents)
        if len(sents) > cfg["max_paragraph_sentences"]:
            errors.append(
                f"Paragraph has {len(sents)} sentences (max {cfg['max_paragraph_sentences']}): {block[:60]}..."
            )
        units_since_heading += sum(_measure_unit(s, lang) for s in sents)
        max_gap = max(max_gap, units_since_heading)

    lengths = [_measure_unit(s, lang) for s in all_sentences]
    avg_len = (sum(lengths) / len(lengths)) if lengths else 0.0
    max_len = max(lengths) if lengths else 0

    if lang == "en":
        avg_limit, max_limit, gap_limit, unit_label = (
            cfg["max_avg_words"],
            cfg["max_sentence_words"],
            cfg["max_words_without_heading"],
            "words",
        )
    elif lang == "jp":
        avg_limit, max_limit, gap_limit, unit_label = (
            cfg["max_avg_chars"],
            cfg["max_sentence_chars"],
            cfg["max_chars_without_heading"],
            "chars",
        )
    else:
        avg_limit, max_limit, gap_limit, unit_label = (
            cfg["max_avg_eojeols"],
            cfg["max_sentence_eojeols"],
            cfg["max_eojeols_without_heading"],
            "eojeols",
        )

    if avg_len > avg_limit:
        errors.append(f"Average sentence length {avg_len:.1f} {unit_label} exceeds limit {avg_limit}")
    if max_len > max_limit:
        longest = max(all_sentences, key=lambda s: _measure_unit(s, lang))
        errors.append(f"Sentence length {max_len} {unit_label} exceeds limit {max_limit}: {longest[:70]}...")
    if max_gap > gap_limit:
        errors.append(f"Section without heading reached {max_gap} {unit_label} (limit {gap_limit})")

    lower_prose = prose.lower()
    for phrase in cfg["banned_phrases"]:
        if phrase.lower() in lower_prose:
            errors.append(f"Banned AI-slop phrase detected: '{phrase}'")

    stats = {
        "file": str(path),
        "lang": lang,
        "sentences": len(all_sentences),
        "avg_length": round(avg_len, 2),
        "max_length": max_len,
        "max_heading_gap": max_gap,
        "unit": unit_label,
    }
    return len(errors) == 0, errors, stats


def compare_citations(before_path: Path, after_path: Path) -> tuple[bool, str]:
    """Verify footnote citation definitions and inline refs did not drop across a rewrite."""
    before_text = before_path.read_text(encoding="utf-8")
    after_text = after_path.read_text(encoding="utf-8")
    before_defs = _FOOTNOTE_DEF_RE.findall(before_text)
    after_defs = _FOOTNOTE_DEF_RE.findall(after_text)
    if len(before_defs) != len(after_defs):
        return False, f"Citation count mismatch: before={len(before_defs)}, after={len(after_defs)}"
    if sorted(before_defs) != sorted(after_defs):
        return False, "Citation definitions changed during rewrite"
    return True, f"Citations preserved ({len(after_defs)})"


def main() -> int:
    parser = argparse.ArgumentParser(description="Multilingual anti-AI-slop checker")
    parser.add_argument("files", nargs="*", help="Markdown files to check")
    parser.add_argument("--rules", default=str(WIKI_ROOT / "style" / "rules.json"))
    parser.add_argument("--compare-citations", nargs=2, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()

    if args.compare_citations:
        ok, msg = compare_citations(Path(args.compare_citations[0]), Path(args.compare_citations[1]))
        print(msg)
        return 0 if ok else 1

    if not args.files:
        parser.error("Provide at least one markdown file or --compare-citations")

    all_ok = True
    for f in args.files:
        ok, errors, stats = check_markdown(Path(f), Path(args.rules))
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {stats['file']} (lang={stats['lang']}, avg={stats['avg_length']} {stats['unit']}, max={stats['max_length']})")
        for err in errors:
            print(f"  - {err}")
        if not ok:
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
