#!/usr/bin/env python3
"""
build_tier1_corpus.py
=====================
Tier 1 processor for the 1917 Kyiv Historical Newspaper Corpus
(1917-03-01 to 1917-11-01 Julian / Old Style).

Non-destructive pipeline:
  1. Audits all source Markdown transcriptions in `original_language/N01..N07`.
  2. Filters to the target Julian date range (plus undated in-range issues).
  3. Strips local machine paths and inconsistent preambles; assigns persistent
     hierarchical IDs: title -> issue -> page -> item.
  4. Normalizes Markdown formatting, adds YAML frontmatter, page anchors, and
     item ID anchors without modifying historical text or silently deleting
     flagged [ERROR]/[TRUNCATED] blocks.
  5. Segments pages into discrete items with bilingual (ru/uk) type heuristics
     and links issues/pages to `original_scans/` relative paths.
  6. Exports:
       - metadata/titles.tsv, metadata/issues.tsv, metadata/items.tsv
       - markdown/N01..N07/<issue_id>.md
       - jsonl/N01_items.jsonl..N07_items.jsonl
       - xml/N01..N07/<issue_id>.xml
       - diagnostics/diagnostic_issues.tsv, anomalies_to_fix.tsv, diagnostic_report.md
       - README.md
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape, quoteattr as xml_quoteattr

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DEFAULT_INPUT_DIR = Path(
    r"./Desktop\Articles on AI data processing\Scans and Transcription\original_language"
)
DEFAULT_SCANS_DIR = Path(
    r"./Desktop\Articles on AI data processing\Scans and Transcription\original_scans"
)
DEFAULT_OUTPUT_DIR = Path(
    r"./Desktop\Articles on AI data processing\Scans and Transcription\processed"
)

# =============================================================================
# 1. TITLE METADATA REGISTRY (Provenance mapped from Transcription_AI & downloader)
# =============================================================================

TITLES: dict[str, dict[str, Any]] = {
    "N01": {
        "title_id": "N01",
        "title_original": "Кіевлянинъ",
        "title_translit": "Kievlyanin",
        "title_en": "Kievlyanin (The Kievan)",
        "language_iso": "ru",
        "orthography_layer": "modernized_ru",
        "political_affiliation": "Russian Nationalist / Monarchist-Conservative",
        "place_of_publication": "Kyiv",
        "archive_source": "NBUV (irbis-nbuv.gov.ua)",
        "scan_dir_name": "01_Kiyvlyanin_1917",
        "scan_format": "pdf",
        "columns_typical": "6",
        "ocr_model_default": "gemini-3.8-flash",
        "cleaning_model": "gemini-3.7-flash",
        "downloader_script": "downloader/download_irbis.py",
        "ocr_script": "Transcription_AI/transcribe_kievlyanin.py",
        "cleaning_script": "Transcription_AI/kievlyanin_clean.py",
    },
    "N02": {
        "title_id": "N02",
        "title_original": "Кіевская Мысль",
        "title_translit": "Kievskaya Mysl",
        "title_en": "Kievskaya Mysl (Kievan Thought)",
        "language_iso": "ru",
        "orthography_layer": "modernized_ru",
        "political_affiliation": "Liberal / Democratic-Progressive",
        "place_of_publication": "Kyiv",
        "archive_source": "NBUV / local archive scans",
        "scan_dir_name": "02_KM_1917",
        "scan_format": "jpg_dir",
        "columns_typical": "6",
        "ocr_model_default": "gemini-2.5-flash",
        "cleaning_model": "deepseek-chat (KM_clean.py)",
        "downloader_script": "downloader/download_irbis.py",
        "ocr_script": "legacy_batch_ocr (KM_1917)",
        "cleaning_script": "Transcription_AI/KM_clean.py",
    },
    "N03": {
        "title_id": "N03",
        "title_original": "Нова Рада",
        "title_translit": "Nova Rada",
        "title_en": "Nova Rada (New Council)",
        "language_iso": "uk",
        "orthography_layer": "period_1917_uk_normalized_glyphs",
        "political_affiliation": "Ukrainian Liberal-Democratic (TUP / UPSF)",
        "place_of_publication": "Kyiv",
        "archive_source": "historyrussia.org (GPIB)",
        "scan_dir_name": "03_Нова_Рада",
        "scan_format": "jpg_dir",
        "columns_typical": "5",
        "ocr_model_default": "gemini-2.5-flash",
        "cleaning_model": "gemini-3.7-flash",
        "downloader_script": "downloader/download_nova_rada.py",
        "ocr_script": "Transcription_AI/trancribe_nova_rada.py",
        "cleaning_script": "Transcription_AI/nova_rada_clean.py",
    },
    "N04": {
        "title_id": "N04",
        "title_original": "Народня Воля",
        "title_translit": "Narodnya Volya",
        "title_en": "Narodnya Volya (People's Will)",
        "language_iso": "uk",
        "orthography_layer": "period_1917_uk_normalized_glyphs",
        "political_affiliation": "Ukrainian Socialist-Revolutionary / Peasant Union",
        "place_of_publication": "Kyiv",
        "archive_source": "NBUV (irbis-nbuv.gov.ua)",
        "scan_dir_name": "04_Народна_воля",
        "scan_format": "pdf",
        "columns_typical": "4",
        "ocr_model_default": "gemini-2.5-flash",
        "cleaning_model": "gemini-2.5-flash",
        "downloader_script": "downloader/download_irbis.py",
        "ocr_script": "Transcription_AI/transcribe_narodnaya_vola.py",
        "cleaning_script": "Transcription_AI/narodnaya_volya_clean.py",
    },
    "N05": {
        "title_id": "N05",
        "title_original": "Робітнича газета",
        "title_translit": "Robitnycha Hazeta",
        "title_en": "Robitnycha Hazeta (Workers' Gazette)",
        "language_iso": "uk",
        "orthography_layer": "period_1917_uk_normalized_glyphs",
        "political_affiliation": "Ukrainian Social-Democratic Labour Party (USDRP)",
        "place_of_publication": "Kyiv",
        "archive_source": "NBUV (irbis-nbuv.gov.ua)",
        "scan_dir_name": "05_Робітнича_газета",
        "scan_format": "pdf",
        "columns_typical": "4",
        "ocr_model_default": "gemini-2.5-flash",
        "cleaning_model": "gemini-3.7-flash",
        "downloader_script": "downloader/download_irbis.py",
        "ocr_script": "Transcription_AI/transcription_rabochaya.py",
        "cleaning_script": "Transcription_AI/rabochaya_clean.py",
    },
    "N06": {
        "title_id": "N06",
        "title_original": "Знамя труда",
        "title_translit": "Znamya Truda",
        "title_en": "Znamya Truda (Banner of Labour)",
        "language_iso": "ru",
        "orthography_layer": "modernized_ru",
        "political_affiliation": "RSDRP (United / Menshevik-dominated Kyiv Committee)",
        "place_of_publication": "Kyiv",
        "archive_source": "historyrussia.org (GPIB)",
        "scan_dir_name": "06_znamya_truda_1917",
        "scan_format": "jpg_dir",
        "columns_typical": "4",
        "ocr_model_default": "gemini-3.7-flash",
        "cleaning_model": "gemini-3.7-flash",
        "downloader_script": "downloader/download_znamya_truda.py",
        "ocr_script": "Transcription_AI/transcribe_newspapers_znamya_truda.py",
        "cleaning_script": "Transcription_AI/znamya_truda_clean.py",
    },
    "N07": {
        "title_id": "N07",
        "title_original": "Голос социал-демократа",
        "title_translit": "Golos Sotsial-Demokrata",
        "title_en": "Golos Sotsial-Demokrata (Voice of the Social Democrat)",
        "language_iso": "ru",
        "orthography_layer": "modernized_ru",
        "political_affiliation": "RSDRP(b) (Bolshevik Kyiv Committee)",
        "place_of_publication": "Kyiv",
        "archive_source": "historyrussia.org (GPIB)",
        "scan_dir_name": "07_golos_social_democrata",
        "scan_format": "jpg_dir",
        "columns_typical": "3",
        "ocr_model_default": "gemini-2.5-flash",
        "cleaning_model": "gemini-3.7-flash",
        "downloader_script": "downloader/download_znamya_truda.py",
        "ocr_script": "Transcription_AI/transcribe_golos_social_democrata_1917.py",
        "cleaning_script": "Transcription_AI/golos_social_democrata_clean.py",
    },
}

# =============================================================================
# 2. REGEXES & DIAGNOSTIC PATTERNS
# =============================================================================

FILENAME_RE = re.compile(
    r"^(N\d{2})_(\d{4}-\d{2}-\d{2}|1917-XX-XX)_Issue(\d+)(.*)\.md$"
)
PAGE_HDR_RE = re.compile(
    r"^#{1,4}\s*Page\s+(\d+)(?:\s*[—\-]+\s*`?([^`\n]+?)`?)?\s*$",
    re.IGNORECASE,
)
SEP_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,}|(?:\*\s+){2,}\*|(?:\-\s+){2,}\-)\s*$")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
LOCAL_PATH_RE = re.compile(r"(?:[A-Za-z]:\\|/home/|/Users/)")

ERROR_MARKER_RE = re.compile(r"\[ERROR:[^\]]*\]|\[сбой распознавания[^\]]*\]", re.IGNORECASE)
TRUNC_MARKER_RE = re.compile(r"\[TRUNCATED[^\]]*\]", re.IGNORECASE)
ILLEGIBLE_RE = re.compile(
    r"\[(?:нрзб\.?|неразб\.?|неразборчиво|нечит\.?)\]", re.IGNORECASE
)
PRE_REFORM_GLYPH_RE = re.compile(r"[ѣѢѳѲѵѴ]")
WORD_FINAL_YER_RE = re.compile(r"[а-яА-ЯёЁіІїЇєЄґҐ][ъЪ]\b")
SLICE_ARTIFACT_RE = re.compile(
    r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*(?:"
    r"-{2,3}[ \t]*Part[ \t]*\d+[ \t]*/[ \t]*\d+[ \t]*-{2,3}"
    r"|(?:Столбец|Столбецъ|Колонка|Column)[ \t]*№?[ \t]*\d+"
    r"|Header(?:[ \t]*\([^)]*\))?"
    r"|(?:(?:Top|Bottom|Middle)[ \t]+)?(?:Left|Right|Middle-Left|Middle-Right|Upper|Lower)[ \t]+(?:column|corner)(?:[ \t]*\([^)]*\))?"
    r")[ \t]*\]?[ \t]*\**[ \t]*:?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)

# XML 1.0 illegal characters
ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
WORD_RE = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)

# Edition detection (mainly N02 morning/evening pairs)
EVENING_ED_RE = re.compile(r"вечерн(?:ий|ее|яя)\s+(?:выпуск|издание)", re.IGNORECASE)
MORNING_ED_RE = re.compile(r"утренн(?:ий|ее|яя)\s+(?:выпуск|издание)", re.IGNORECASE)

# Bilingual (Russian + Ukrainian) item-type heuristics
MASTHEAD_RE = re.compile(
    r"(?:кіевлянин|киевлянин|кіевская\s+мысль|киевская\s+мысль|нова\s+рада|"
    r"народня\s+воля|робітнича\s+газета|знамя\s+труда|голос\s+социал[\s-]+демократ|"
    r"год\s+издания|рік\s+вид\.?|ежедневн(?:ое|ая)|щоденна\s+(?:народня\s+)?газета)",
    re.IGNORECASE,
)
SERVICE_RE = re.compile(
    r"(?:условия\s+подписки|умови\s+передплати|подписная\s+цена|плата\s+за\s+объявления|"
    r"плата\s+за\s+оголошення|такса\s+за\s+печатание|редакц[иі]я\s+(?:и|і|й)\s+(?:главная\s+)?контора|"
    r"контора\s+(?:открыта|одчинена)|цена\s+отд(?:ельного|\.)|ціна\s+окремого|"
    r"передплата\s+приймається|подписка\s+принимается)",
    re.IGNORECASE,
)
OBIT_RE = re.compile(
    r"(?:скончал(?:ся|ась)|помер(?:ла)?|вынос\s+тела|отпевани[ея]|панихид|панахид|"
    r"погребени|похорон|извещают\s+родных|сповіщають\s+рідних|прискорбн\w+\s+весть)",
    re.IGNORECASE,
)
TELEGRAM_RE = re.compile(
    r"(?:^[А-ЯЁІЇЄҐ][А-ЯЁІЇЄҐ\-]{2,}[.,]\s+\d{1,2}\b|"
    r"по\s+телеграфу|телеграмм[аы]|телеграм[аи]|"
    r"от\s+нашего\s+корреспондента|від\s+нашого\s+кореспондента|"
    r"\bПТА\b|\bСоб\.\s*кор\.)",
    re.IGNORECASE | re.MULTILINE,
)
CHRONICLE_HEAD_RE = re.compile(
    r"(?:хроник[аи]|хроніка|киевская\s+жизнь|київське\s+життя|місцеві\s+вісті|"
    r"происшествия|події|городские\s+новости|разное|різне|в\s+городе|по\s+городу)",
    re.IGNORECASE,
)
AD_CUES_RE = re.compile(
    r"(?:\b(?:продает|продается|продається|продаж|сдает|сдается|здається|"
    r"купл[юя]|покупа|магазин|склад|сеанс|кино|кіно|театр|оперетта|концерт|"
    r"фарс|цирк|зверинец|гастрол|спектакл|бенефис|билеты\s+продаются|"
    r"билет|квитк|урок[иі]|репетитор|ищ[уе]т|шукає|требует|требуются|потрібн|"
    r"врач|лікар|лечебниц|аптек|акушерк|курсы|курси|объявлен|оголошен|"
    r"прейскурант|рассрочк|нонпарел|крещат|хрещат|владимирск|володимирськ)\b|"
    r"\bтел\.?\s*(?:№\s*)?\d{2,}|\b[PР]\d{4,}\b|\d+\s*(?:р\.|руб\.?|карб\.?|к\.|коп\.?))",
    re.IGNORECASE,
)
EDITORIAL_STRONG_RE = re.compile(
    r"(?:резолюц[иія]|заседан[иія]|засіданн|центральн(?:ой|а|ої)\s+рад|временн(?:ое|ого)\s+правительств|"
    r"тимчасов(?:е|ого)\s+правительств|учредительн(?:ое|ого)\s+собран|установч(?:их|і)\s+збор|"
    r"социал-демократ|соціяль-демократ|товарищ[иі]|міністерств|революц[иі]|декларац)",
    re.IGNORECASE,
)


# =============================================================================
# 3. HELPERS
# =============================================================================

def clean_xml_text(s: str) -> str:
    return ILLEGAL_XML_RE.sub("", s)


def yaml_str(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    return json.dumps("" if val is None else str(val), ensure_ascii=False)


def strip_md_inline(s: str) -> str:
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"\1", s)
    s = s.replace("**", "")
    return re.sub(r"\s+", " ", s).strip()


def count_words(text: str) -> int:
    return len(WORD_RE.findall(text))


def build_scan_index(scans_dir: Path) -> dict[str, dict[int, str]]:
    """Index available original scans by title_id -> issue_num -> relative path."""
    index: dict[str, dict[int, str]] = defaultdict(dict)
    if not scans_dir.exists():
        return index

    parent = scans_dir.parent  # Scans and Transcription/
    # N01: 01_Kiyvlyanin_1917/Issue_040.pdf
    p01 = scans_dir / "01_Kiyvlyanin_1917"
    if p01.is_dir():
        for entry in p01.iterdir():
            m = re.match(r"Issue_(\d+)\.pdf$", entry.name, re.I)
            if m:
                index["N01"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N02: 02_KM_1917/100 1917
    p02 = scans_dir / "02_KM_1917"
    if p02.is_dir():
        for entry in p02.iterdir():
            m = re.match(r"(\d+)\s+1917$", entry.name)
            if m:
                index["N02"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N03: 03_Нова_Рада/Issue_002_1917
    p03 = scans_dir / "03_Нова_Рада"
    if p03.is_dir():
        for entry in p03.iterdir():
            m = re.match(r"Issue_(\d+)_1917$", entry.name, re.I)
            if m:
                index["N03"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N04: 04_Народна_воля/1917/Народна_воля_1917_N088.pdf
    p04 = scans_dir / "04_Народна_воля" / "1917"
    if p04.is_dir():
        for entry in p04.iterdir():
            m = re.search(r"_1917_N(\d+)\.pdf$", entry.name, re.I)
            if m:
                index["N04"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N05: 05_Робітнича_газета/1917/*_1917_N002.pdf
    p05 = scans_dir / "05_Робітнича_газета" / "1917"
    if p05.is_dir():
        for entry in p05.iterdir():
            m = re.search(r"_1917_N(\d+)\.pdf$", entry.name, re.I)
            if m:
                index["N05"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N06: 06_znamya_truda_1917/001_1917
    p06 = scans_dir / "06_znamya_truda_1917"
    if p06.is_dir():
        for entry in p06.iterdir():
            m = re.match(r"(\d+)_1917$", entry.name)
            if m:
                index["N06"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # N07: 07_golos_social_democrata/001_1917
    p07 = scans_dir / "07_golos_social_democrata"
    if p07.is_dir():
        for entry in p07.iterdir():
            m = re.match(r"(\d+)_1917$", entry.name)
            if m:
                index["N07"][int(m.group(1))] = entry.relative_to(parent).as_posix()

    # A directory may contain only a transcription. Require a page image.
    for entries in index.values():
        for number, rel in list(entries.items()):
            src = parent / rel
            if src.is_dir() and not page_images(src):
                del entries[number]
    return index


def page_images(directory: Path) -> dict[int, str]:
    """Match both Page_001.jpg and page_01.jpg, as in the benchmark sampler."""
    return {int(m[1]): p.name for p in sorted(directory.iterdir()) if p.is_file()
            and (m := re.fullmatch(r"page[_ ]*(\d+)\.(?:jpg|jpeg|png)",p.name,re.I))}


def classify_item(
    raw_lines: list[str],
    headline: str,
    page_num: int,
    item_seq: int,
) -> str:
    text = "\n".join(raw_lines)
    words = count_words(text)
    is_quote = all(
        l.strip().startswith(">") or not l.strip() or l.strip().startswith("#")
        for l in raw_lines
    )

    if OBIT_RE.search(text) and words <= 220:
        return "obituary"

    if page_num == 1 and item_seq <= 2 and words <= 320:
        if MASTHEAD_RE.search(text) and (
            SERVICE_RE.search(text) or words <= 120 or item_seq == 1
        ):
            return "masthead"

    if SERVICE_RE.search(text) and words <= 350 and not EDITORIAL_STRONG_RE.search(text):
        return "service"

    if TELEGRAM_RE.search(text) and not AD_CUES_RE.search(headline):
        return "telegram"

    if CHRONICLE_HEAD_RE.search(headline) or (
        CHRONICLE_HEAD_RE.search(text[:160]) and words <= 450
    ):
        return "chronicle"

    ad_hits = len(AD_CUES_RE.findall(text))
    if (is_quote and ad_hits >= 1 and words <= 260) or (
        ad_hits >= 2 and words <= 180 and not EDITORIAL_STRONG_RE.search(text)
    ):
        return "advertisement"

    if page_num == 1 and item_seq == 1 and words <= 80 and MASTHEAD_RE.search(text):
        return "masthead"

    return "article"


def segment_page_into_items(page_lines: list[str]) -> list[list[str]]:
    """Deterministic state-machine segmentation handling --- rules, #/## titles, and blockquotes."""
    items: list[list[str]] = []
    buf: list[str] = []
    has_body = False
    in_quote = False

    def flush():
        nonlocal buf, has_body, in_quote
        # Trim leading/trailing blank lines
        while buf and not buf[0].strip():
            buf.pop(0)
        while buf and not buf[-1].strip():
            buf.pop()
        if buf and any(
            l.strip() and not SEP_RE.match(l) for l in buf
        ):
            items.append(buf)
        buf = []
        has_body = False
        in_quote = False

    for raw in page_lines:
        line = raw.rstrip()
        stripped = line.strip()

        if not stripped:
            if buf and buf[-1] != "":
                buf.append("")
            continue

        if SEP_RE.match(stripped):
            flush()
            continue

        mh = HEAD_RE.match(stripped)
        if mh:
            level = len(mh.group(1))
            if level <= 2 and has_body:
                flush()
            elif in_quote:
                flush()
            buf.append(line)
            in_quote = False
            continue

        if stripped.startswith(">"):
            if buf and not in_quote and has_body:
                flush()
            buf.append(line)
            in_quote = True
            has_body = True
            continue

        # Normal text / ### subheading / list / table
        if in_quote:
            flush()
        buf.append(line)
        in_quote = False
        has_body = True

    flush()
    return items


def extract_headline(item_lines: list[str]) -> str:
    for l in item_lines:
        s = l.strip()
        mh = HEAD_RE.match(s)
        if mh:
            return strip_md_inline(mh.group(2))[:200]
        if s.startswith(">"):
            inner = s.lstrip(">").strip()
            mh2 = HEAD_RE.match(inner)
            if mh2:
                return strip_md_inline(mh2.group(2))[:200]
    return ""


def item_to_plain_paragraphs(item_lines: list[str]) -> tuple[str, list[str]]:
    """Extract optional <head> and list of <p> text strings for XML/JSONL."""
    headline = ""
    paras: list[str] = []
    cur: list[str] = []
    head_consumed = False

    def flush_p():
        nonlocal cur
        if cur:
            joined = " ".join(cur).strip()
            if joined:
                paras.append(joined)
            cur = []

    for l in item_lines:
        s = l.strip()
        if s.startswith(">"):
            s = s.lstrip(">").strip()
        if not s:
            flush_p()
            continue
        mh = HEAD_RE.match(s)
        if mh:
            txt = strip_md_inline(mh.group(2))
            if not head_consumed and not headline:
                headline = txt[:200]
                head_consumed = True
            else:
                flush_p()
                if txt:
                    paras.append(txt)
            continue
        cur.append(strip_md_inline(s))
    flush_p()
    return headline, paras


def detect_duplicate_blocks(full_body: str) -> int:
    """Count verbatim duplicate substantial paragraphs (>250 chars) within an issue."""
    blocks = [
        re.sub(r"\s+", " ", b.strip())
        for b in re.split(r"\n{2,}", full_body)
        if len(b.strip()) > 250
    ]
    seen: set[str] = set()
    dups = 0
    for b in blocks:
        if b in seen:
            dups += 1
        else:
            seen.add(b)
    return dups


# =============================================================================
# 4. CORE BUILDER
# =============================================================================

def process_corpus(
    input_dir: Path,
    scans_dir: Path,
    output_dir: Path,
    start_date: str,
    end_date: str,
    overlay_dir: Path | None = None,
) -> None:
    scan_index = build_scan_index(scans_dir)
    if overlay_dir is None:
        cand_overlay = output_dir / "repaired_sources"
        if cand_overlay.is_dir():
            overlay_dir = cand_overlay

    # Create output directories
    for sub in ["metadata", "markdown", "jsonl", "xml", "diagnostics"]:
        (output_dir / sub).mkdir(parents=True, exist_ok=True)
    for tid in TITLES:
        (output_dir / "markdown" / tid).mkdir(parents=True, exist_ok=True)
        (output_dir / "xml" / tid).mkdir(parents=True, exist_ok=True)

    issue_records: list[dict[str, Any]] = []
    all_items: list[dict[str, Any]] = []
    seen_issue_ids: set[str] = set()
    unparsed_files: list[str] = []
    skipped_out_of_range: dict[str, int] = Counter()

    # Pass 1: discover, filter, parse, clean, segment
    for tid in sorted(TITLES.keys()):
        tinfo = TITLES[tid]
        tdir = input_dir / tid
        if not tdir.is_dir():
            print(f"[WARN] Missing source folder: {tdir}")
            continue

        md_files = sorted(tdir.glob("*.md"))
        for fpath in md_files:
            bn = fpath.name
            m = FILENAME_RE.match(bn)
            if not m:
                unparsed_files.append(f"{tid}/{bn}")
                continue

            f_tid, date_raw, iss_str, suffix = m.groups()
            iss_num = int(iss_str)

            if date_raw == "1917-XX-XX":
                # Include undated issue if it falls within an active title's 1917 range (e.g. N05 Issue005)
                date_julian = ""
                date_gregorian = ""
                date_status = "undated_filename"
                ymd_key = "1917XXXX"
            else:
                if not (start_date <= date_raw <= end_date):
                    skipped_out_of_range[tid] += 1
                    continue
                date_julian = date_raw
                date_gregorian = (
                    dt.date.fromisoformat(date_julian) + dt.timedelta(days=13)
                ).isoformat()
                date_status = "dated"
                ymd_key = date_julian.replace("-", "")

            issue_id = f"kyiv1917-{tid}-{ymd_key}-i{iss_num:03d}"
            if suffix:
                clean_suf = re.sub(r"[^A-Za-z0-9]+", "", suffix)
                if clean_suf:
                    issue_id = f"{issue_id}-{clean_suf}"
            if issue_id in seen_issue_ids:
                raise RuntimeError(f"Duplicate issue_id generated: {issue_id} ({bn})")
            seen_issue_ids.add(issue_id)

            overlay_fp = (overlay_dir / tid / bn) if (overlay_dir is not None) else None
            if overlay_fp is not None and overlay_fp.is_file():
                read_fp = overlay_fp
                repaired_in_tier1 = True
            else:
                read_fp = fpath
                repaired_in_tier1 = False

            raw_text = read_fp.read_text(encoding="utf-8-sig", errors="replace")
            raw_text = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n").replace("\r", "\n"))
            lines = raw_text.split("\n")

            # Find first Page heading
            page_matches: list[tuple[int, int, str]] = []
            for idx, l in enumerate(lines):
                mp = PAGE_HDR_RE.match(l.strip())
                if mp:
                    pnum = int(mp.group(1))
                    pref = (mp.group(2) or "").strip()
                    page_matches.append((idx, pnum, pref))

            if not page_matches:
                raise RuntimeError(f"No Page headings found in {fpath}")

            preamble = "\n".join(lines[: page_matches[0][0]])
            local_path_stripped = bool(LOCAL_PATH_RE.search(preamble))
            m_model = re.search(r"\*\*Model:\*\*\s*([^\|\n]+)", preamble)
            ocr_model = (
                m_model.group(1).strip() if m_model else tinfo["ocr_model_default"]
            )

            # Check scan link
            scan_rel = scan_index.get(tid, {}).get(iss_num, "")
            scan_available = bool(scan_rel)

            # Detect edition (morning/evening/regular) from first page lines
            p1_start = page_matches[0][0] + 1
            p1_end = page_matches[1][0] if len(page_matches) > 1 else len(lines)
            p1_head_blob = "\n".join(lines[p1_start : min(p1_end, p1_start + 35)])
            if EVENING_ED_RE.search(p1_head_blob):
                edition = "evening"
            elif MORNING_ED_RE.search(p1_head_blob):
                edition = "morning"
            else:
                edition = "regular"

            # Process pages & segment items
            pages_struct: list[dict[str, Any]] = []
            issue_items: list[dict[str, Any]] = []
            all_clean_body_parts: list[str] = []

            for p_idx, (line_idx, pnum, scan_page_ref) in enumerate(page_matches):
                next_idx = (
                    page_matches[p_idx + 1][0]
                    if p_idx + 1 < len(page_matches)
                    else len(lines)
                )
                page_raw_lines = lines[line_idx + 1 : next_idx]
                page_id = f"{issue_id}-p{pnum:02d}"

                if scan_available and (scans_dir.parent / scan_rel).is_dir():
                    scan_page_ref = page_images(scans_dir.parent / scan_rel).get(pnum, "")

                raw_items = segment_page_into_items(page_raw_lines)
                page_items_struct: list[dict[str, Any]] = []

                for seq, item_lines in enumerate(raw_items, start=1):
                    item_id = f"{page_id}-a{seq:03d}"
                    headline = extract_headline(item_lines)
                    itype = classify_item(item_lines, headline, pnum, seq)
                    _, paras = item_to_plain_paragraphs(item_lines)
                    item_md = "\n".join(item_lines).strip()
                    item_md = re.sub(r"\n{3,}", "\n\n", item_md)
                    plain_text = "\n\n".join(
                        ([headline] if headline else []) + paras
                    ).strip() or strip_md_inline(item_md)

                    wc = count_words(plain_text)
                    cc = len(plain_text)
                    has_err = bool(ERROR_MARKER_RE.search(item_md))
                    has_trunc = bool(TRUNC_MARKER_RE.search(item_md))
                    illeg_cnt = len(ILLEGIBLE_RE.findall(item_md))
                    pre_cnt = len(PRE_REFORM_GLYPH_RE.findall(item_md)) + len(
                        WORD_FINAL_YER_RE.findall(item_md)
                    )

                    item_obj = {
                        "item_id": item_id,
                        "issue_id": issue_id,
                        "page_id": page_id,
                        "title_id": tid,
                        "title_original": tinfo["title_original"],
                        "language_iso": tinfo["language_iso"],
                        "orthography_layer": tinfo["orthography_layer"],
                        "political_affiliation": tinfo["political_affiliation"],
                        "issue_number": iss_num,
                        "date_julian": date_julian,
                        "date_gregorian": date_gregorian,
                        "edition": edition,
                        "page_number": pnum,
                        "item_seq": seq,
                        "item_type": itype,
                        "headline": headline,
                        "word_count": wc,
                        "char_count": cc,
                        "illegible_count": illeg_cnt,
                        "pre_reform_chars": pre_cnt,
                        "has_clean_error": has_err,
                        "has_truncated": has_trunc,
                        "scan_path_rel": scan_rel,
                        "scan_page_ref": scan_page_ref,
                        "markdown": item_md,
                        "text": plain_text,
                        "paragraphs": paras,
                    }
                    page_items_struct.append(item_obj)
                    issue_items.append(item_obj)
                    all_items.append(item_obj)

                pages_struct.append(
                    {
                        "page_id": page_id,
                        "page_number": pnum,
                        "scan_page_ref": scan_page_ref,
                        "items": page_items_struct,
                    }
                )
                all_clean_body_parts.append("\n".join(page_raw_lines))

            full_body_text = "\n\n".join(all_clean_body_parts)
            issue_words = sum(it["word_count"] for it in issue_items)
            issue_chars = sum(it["char_count"] for it in issue_items)
            err_cnt = len(ERROR_MARKER_RE.findall(full_body_text))
            trunc_cnt = len(TRUNC_MARKER_RE.findall(full_body_text))
            illeg_cnt = len(ILLEGIBLE_RE.findall(full_body_text))
            pre_cnt = len(PRE_REFORM_GLYPH_RE.findall(full_body_text)) + len(
                WORD_FINAL_YER_RE.findall(full_body_text)
            )
            slice_cnt = len(SLICE_ARTIFACT_RE.findall(full_body_text))
            dup_cnt = detect_duplicate_blocks(full_body_text)

            rec = {
                "issue_id": issue_id,
                "title_id": tid,
                "source_filename": bn,
                "issue_number": iss_num,
                "date_julian": date_julian,
                "date_gregorian": date_gregorian,
                "date_status": date_status,
                "edition": edition,
                "language_iso": tinfo["language_iso"],
                "orthography_layer": tinfo["orthography_layer"],
                "ocr_model": ocr_model,
                "cleaning_model": tinfo["cleaning_model"],
                "page_count": len(pages_struct),
                "item_count": len(issue_items),
                "word_count": issue_words,
                "char_count": issue_chars,
                "scan_available": scan_available,
                "scan_path_rel": scan_rel,
                "local_path_stripped": local_path_stripped,
                "repaired_in_tier1": repaired_in_tier1,
                "error_marker_count": err_cnt,
                "trunc_marker_count": trunc_cnt,
                "illegible_marker_count": illeg_cnt,
                "pre_reform_char_count": pre_cnt,
                "slice_artifact_count": slice_cnt,
                "dup_block_count": dup_cnt,
                "pages_struct": pages_struct,
                "flags": [],
                "quality_tier": "pass",
            }
            issue_records.append(rec)

    # Pass 2: Cross-issue diagnostics per title (duplicate dates, inversions, size outliers)
    by_title: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in issue_records:
        by_title[rec["title_id"]].append(rec)

    for tid, recs in by_title.items():
        # Median word count for outlier detection
        wcs = [r["word_count"] for r in recs if r["word_count"] > 0]
        med_wc = statistics.median(wcs) if wcs else 0

        # Duplicate date checks
        date_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in recs:
            if r["date_julian"]:
                date_groups[r["date_julian"]].append(r)

        for dstr, grp in date_groups.items():
            if len(grp) > 1:
                eds = {g["edition"] for g in grp}
                if tid == "N02" and "evening" in eds and len(grp) == 2:
                    # Legitimate morning/evening pair
                    continue
                for g in grp:
                    g["flags"].append("dup_date_check")

        # Date vs. issue-number monotonicity check per edition series
        series_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in recs:
            if r["issue_number"] == 0:
                r["flags"].append("missing_issue_number")
                continue
            if not r["date_julian"]:
                continue
            ed_series = "evening" if (tid == "N02" and r["edition"] == "evening") else "main"
            series_groups[ed_series].append(r)

        for _, s_recs in series_groups.items():
            s_sorted = sorted(s_recs, key=lambda x: (x["issue_number"], x["source_filename"]))
            for idx_s in range(len(s_sorted) - 1):
                a = s_sorted[idx_s]
                b = s_sorted[idx_s + 1]
                if b["issue_number"] > a["issue_number"] and b["date_julian"] < a["date_julian"]:
                    # Identify whether `a` spiked forward or `b` dropped backward
                    nxt = s_sorted[idx_s + 2] if idx_s + 2 < len(s_sorted) else None
                    if nxt and a["date_julian"] > nxt["date_julian"]:
                        if "date_order_inversion" not in a["flags"]:
                            a["flags"].append("date_order_inversion")
                    else:
                        if "date_order_inversion" not in b["flags"]:
                            b["flags"].append("date_order_inversion")

        # Per-issue quality flags & tier
        for r in recs:
            if r["date_status"] == "undated_filename":
                r["flags"].append("undated_filename")
            if r["error_marker_count"] > 0:
                r["flags"].append("clean_error")
            if r["trunc_marker_count"] > 0:
                r["flags"].append("truncated")
            if r["slice_artifact_count"] > 0:
                r["flags"].append("slice_artifact")
            if r["pre_reform_char_count"] > 20:
                r["flags"].append("residual_prereform")
            if r["dup_block_count"] > 0:
                r["flags"].append("dup_blocks")
            if r["word_count"] < 500 or r["page_count"] < 2:
                r["flags"].append("low_word_count")
            elif med_wc and r["word_count"] > 3.0 * med_wc:
                r["flags"].append("high_word_outlier")

            if (
                r["error_marker_count"] > 0
                or r["trunc_marker_count"] > 0
                or r["slice_artifact_count"] > 0
                or r["pre_reform_char_count"] > 20
            ):
                r["quality_tier"] = "needs_reclean"
            elif any(
                f in r["flags"]
                for f in (
                    "undated_filename",
                    "missing_issue_number",
                    "date_order_inversion",
                    "dup_date_check",
                    "dup_blocks",
                    "low_word_count",
                )
            ):
                r["quality_tier"] = "warn"
            else:
                r["quality_tier"] = "pass"

    # Pass 3: Write cleaned Markdown and XML files
    for rec in issue_records:
        tid = rec["title_id"]
        tinfo = TITLES[tid]
        issue_id = rec["issue_id"]
        flags_str = ",".join(rec["flags"]) if rec["flags"] else "none"

        # 3a. Markdown with YAML frontmatter + page/item anchors
        md_out: list[str] = [
            "---",
            f"issue_id: {yaml_str(issue_id)}",
            f"title_id: {yaml_str(tid)}",
            f"title_original: {yaml_str(tinfo['title_original'])}",
            f"title_translit: {yaml_str(tinfo['title_translit'])}",
            f"language_iso: {yaml_str(rec['language_iso'])}",
            f"orthography_layer: {yaml_str(rec['orthography_layer'])}",
            f"political_affiliation: {yaml_str(tinfo['political_affiliation'])}",
            f"issue_number: {rec['issue_number']}",
            f"date_julian: {yaml_str(rec['date_julian'])}",
            f"date_gregorian: {yaml_str(rec['date_gregorian'])}",
            f"date_status: {yaml_str(rec['date_status'])}",
            f"edition: {yaml_str(rec['edition'])}",
            f"page_count: {rec['page_count']}",
            f"item_count: {rec['item_count']}",
            f"word_count: {rec['word_count']}",
            f"ocr_model: {yaml_str(rec['ocr_model'])}",
            f"cleaning_model: {yaml_str(rec['cleaning_model'])}",
            f"archive_source: {yaml_str(tinfo['archive_source'])}",
            f"scan_available: {yaml_str(rec['scan_available'])}",
            f"scan_path_rel: {yaml_str(rec['scan_path_rel'])}",
            f"repaired_in_tier1: {yaml_str(rec['repaired_in_tier1'])}",
            f"quality_tier: {yaml_str(rec['quality_tier'])}",
            f"quality_flags: {yaml_str(flags_str)}",
            "---",
            "",
            f"# {tinfo['title_original']} — № {rec['issue_number']} ({rec['date_julian'] or 'undated'} OS / {rec['date_gregorian'] or 'undated'} NS)",
            "",
        ]

        for p in rec["pages_struct"]:
            sref = p["scan_page_ref"] or "none"
            md_out.append(f"## Page {p['page_number']}")
            md_out.append(f"<!-- page_id: {p['page_id']}; scan_ref: {sref} -->")
            md_out.append("")
            for idx_it, it in enumerate(p["items"]):
                if idx_it > 0:
                    md_out.append("---")
                    md_out.append("")
                md_out.append(
                    f"<!-- item_id: {it['item_id']}; type: {it['item_type']} -->"
                )
                md_out.append(it["markdown"])
                md_out.append("")

        md_path = output_dir / "markdown" / tid / f"{issue_id}.md"
        md_path.write_text("\n".join(md_out).rstrip() + "\n", encoding="utf-8")

        # 3b. Well-formed PressMint / Sketch Engine-style XML
        xml_lines: list[str] = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            "<doc "
            + " ".join(
                [
                    f"id={xml_quoteattr(issue_id)}",
                    f"title_id={xml_quoteattr(tid)}",
                    f"title={xml_quoteattr(clean_xml_text(tinfo['title_original']))}",
                    f"language={xml_quoteattr(rec['language_iso'])}",
                    f"orthography={xml_quoteattr(rec['orthography_layer'])}",
                    f"political_affiliation={xml_quoteattr(tinfo['political_affiliation'])}",
                    f"issue_number={xml_quoteattr(str(rec['issue_number']))}",
                    f"date_julian={xml_quoteattr(rec['date_julian'])}",
                    f"date_gregorian={xml_quoteattr(rec['date_gregorian'])}",
                    f"date_status={xml_quoteattr(rec['date_status'])}",
                    f"edition={xml_quoteattr(rec['edition'])}",
                    f"ocr_model={xml_quoteattr(rec['ocr_model'])}",
                    f"cleaning_model={xml_quoteattr(rec['cleaning_model'])}",
                    f"scan_available={xml_quoteattr('true' if rec['scan_available'] else 'false')}",
                    f"scan_path_rel={xml_quoteattr(rec['scan_path_rel'])}",
                    f"quality_tier={xml_quoteattr(rec['quality_tier'])}",
                    f"quality_flags={xml_quoteattr(flags_str)}",
                ]
            )
            + ">",
        ]
        for p in rec["pages_struct"]:
            xml_lines.append(
                f"  <page id={xml_quoteattr(p['page_id'])} "
                f"n={xml_quoteattr(str(p['page_number']))} "
                f"scan_ref={xml_quoteattr(p['scan_page_ref'] or '')}>"
            )
            for it in p["items"]:
                hd_attr = clean_xml_text(it["headline"])
                xml_lines.append(
                    f"    <item id={xml_quoteattr(it['item_id'])} "
                    f"seq={xml_quoteattr(str(it['item_seq']))} "
                    f"type={xml_quoteattr(it['item_type'])} "
                    f"word_count={xml_quoteattr(str(it['word_count']))} "
                    f"headline={xml_quoteattr(hd_attr)}>"
                )
                if hd_attr:
                    xml_lines.append(f"      <head>{xml_escape(hd_attr)}</head>")
                paras = it["paragraphs"] or [clean_xml_text(it["text"])]
                for para in paras:
                    clean_p = clean_xml_text(para).strip()
                    if clean_p:
                        xml_lines.append(f"      <p>{xml_escape(clean_p)}</p>")
                xml_lines.append("    </item>")
            xml_lines.append("  </page>")
        xml_lines.append("</doc>")

        xml_path = output_dir / "xml" / tid / f"{issue_id}.xml"
        xml_path.write_text("\n".join(xml_lines) + "\n", encoding="utf-8")

    # Pass 4: Export JSONL per title
    items_by_title: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in all_items:
        items_by_title[it["title_id"]].append(it)

    for tid in sorted(TITLES.keys()):
        jpath = output_dir / "jsonl" / f"{tid}_items.jsonl"
        with jpath.open("w", encoding="utf-8") as jf:
            for it in items_by_title.get(tid, []):
                rec_json = {
                    "item_id": it["item_id"],
                    "issue_id": it["issue_id"],
                    "page_id": it["page_id"],
                    "title_id": it["title_id"],
                    "title_original": it["title_original"],
                    "language_iso": it["language_iso"],
                    "orthography_layer": it["orthography_layer"],
                    "political_affiliation": it["political_affiliation"],
                    "issue_number": it["issue_number"],
                    "date_julian": it["date_julian"],
                    "date_gregorian": it["date_gregorian"],
                    "edition": it["edition"],
                    "page_number": it["page_number"],
                    "item_seq": it["item_seq"],
                    "item_type": it["item_type"],
                    "headline": it["headline"],
                    "word_count": it["word_count"],
                    "char_count": it["char_count"],
                    "illegible_count": it["illegible_count"],
                    "pre_reform_chars": it["pre_reform_chars"],
                    "has_clean_error": it["has_clean_error"],
                    "has_truncated": it["has_truncated"],
                    "scan_path_rel": it["scan_path_rel"],
                    "scan_page_ref": it["scan_page_ref"],
                    "text": it["text"],
                }
                jf.write(json.dumps(rec_json, ensure_ascii=False) + "\n")

    # Pass 5: Export TSV metadata tables
    # 5a. titles.tsv
    titles_cols = [
        "title_id", "title_original", "title_translit", "title_en",
        "language_iso", "orthography_layer", "political_affiliation",
        "place_of_publication", "archive_source", "columns_typical",
        "issue_count", "page_count", "item_count", "word_count",
        "date_julian_min", "date_julian_max", "scans_matched",
        "ocr_model_default", "cleaning_model",
        "downloader_script", "ocr_script", "cleaning_script",
    ]
    with (output_dir / "metadata" / "titles.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=titles_cols, delimiter="\t")
        w.writeheader()
        for tid in sorted(TITLES.keys()):
            tinfo = TITLES[tid]
            recs = by_title.get(tid, [])
            dates = sorted(r["date_julian"] for r in recs if r["date_julian"])
            w.writerow({
                "title_id": tid,
                "title_original": tinfo["title_original"],
                "title_translit": tinfo["title_translit"],
                "title_en": tinfo["title_en"],
                "language_iso": tinfo["language_iso"],
                "orthography_layer": tinfo["orthography_layer"],
                "political_affiliation": tinfo["political_affiliation"],
                "place_of_publication": tinfo["place_of_publication"],
                "archive_source": tinfo["archive_source"],
                "columns_typical": tinfo["columns_typical"],
                "issue_count": len(recs),
                "page_count": sum(r["page_count"] for r in recs),
                "item_count": sum(r["item_count"] for r in recs),
                "word_count": sum(r["word_count"] for r in recs),
                "date_julian_min": dates[0] if dates else "",
                "date_julian_max": dates[-1] if dates else "",
                "scans_matched": sum(1 for r in recs if r["scan_available"]),
                "ocr_model_default": tinfo["ocr_model_default"],
                "cleaning_model": tinfo["cleaning_model"],
                "downloader_script": tinfo["downloader_script"],
                "ocr_script": tinfo["ocr_script"],
                "cleaning_script": tinfo["cleaning_script"],
            })

    # 5b. issues.tsv
    issues_cols = [
        "issue_id", "title_id", "issue_number", "date_julian", "date_gregorian",
        "date_status", "edition", "language_iso", "orthography_layer",
        "page_count", "item_count", "word_count", "char_count",
        "ocr_model", "cleaning_model", "scan_available", "scan_path_rel",
        "repaired_in_tier1", "quality_tier", "quality_flags", "markdown_rel", "xml_rel",
    ]
    with (output_dir / "metadata" / "issues.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=issues_cols, delimiter="\t")
        w.writeheader()
        for r in issue_records:
            w.writerow({
                "issue_id": r["issue_id"],
                "title_id": r["title_id"],
                "issue_number": r["issue_number"],
                "date_julian": r["date_julian"],
                "date_gregorian": r["date_gregorian"],
                "date_status": r["date_status"],
                "edition": r["edition"],
                "language_iso": r["language_iso"],
                "orthography_layer": r["orthography_layer"],
                "page_count": r["page_count"],
                "item_count": r["item_count"],
                "word_count": r["word_count"],
                "char_count": r["char_count"],
                "ocr_model": r["ocr_model"],
                "cleaning_model": r["cleaning_model"],
                "scan_available": "true" if r["scan_available"] else "false",
                "scan_path_rel": r["scan_path_rel"],
                "repaired_in_tier1": "true" if r["repaired_in_tier1"] else "false",
                "quality_tier": r["quality_tier"],
                "quality_flags": ",".join(r["flags"]) if r["flags"] else "none",
                "markdown_rel": f"markdown/{r['title_id']}/{r['issue_id']}.md",
                "xml_rel": f"xml/{r['title_id']}/{r['issue_id']}.xml",
            })

    # 5c. items.tsv
    items_cols = [
        "item_id", "issue_id", "page_id", "title_id", "date_julian",
        "date_gregorian", "page_number", "item_seq", "item_type",
        "headline", "word_count", "char_count", "illegible_count",
        "pre_reform_chars", "has_clean_error", "has_truncated",
        "scan_path_rel", "scan_page_ref",
    ]
    with (output_dir / "metadata" / "items.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=items_cols, delimiter="\t")
        w.writeheader()
        for it in all_items:
            w.writerow({
                "item_id": it["item_id"],
                "issue_id": it["issue_id"],
                "page_id": it["page_id"],
                "title_id": it["title_id"],
                "date_julian": it["date_julian"],
                "date_gregorian": it["date_gregorian"],
                "page_number": it["page_number"],
                "item_seq": it["item_seq"],
                "item_type": it["item_type"],
                "headline": it["headline"].replace("\t", " ").replace("\n", " "),
                "word_count": it["word_count"],
                "char_count": it["char_count"],
                "illegible_count": it["illegible_count"],
                "pre_reform_chars": it["pre_reform_chars"],
                "has_clean_error": "true" if it["has_clean_error"] else "false",
                "has_truncated": "true" if it["has_truncated"] else "false",
                "scan_path_rel": it["scan_path_rel"],
                "scan_page_ref": it["scan_page_ref"],
            })

    # Pass 6: Diagnostics TSV + Anomalies TSV + Report
    diag_cols = [
        "issue_id", "title_id", "source_filename", "issue_number", "date_julian",
        "edition", "page_count", "item_count", "word_count", "char_count",
        "error_marker_count", "trunc_marker_count", "illegible_marker_count",
        "pre_reform_char_count", "slice_artifact_count", "dup_block_count",
        "local_path_stripped", "repaired_in_tier1", "scan_available", "quality_tier", "quality_flags",
    ]
    with (output_dir / "diagnostics" / "diagnostic_issues.tsv").open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=diag_cols, delimiter="\t")
        w.writeheader()
        for r in issue_records:
            w.writerow({
                "issue_id": r["issue_id"],
                "title_id": r["title_id"],
                "source_filename": r["source_filename"],
                "issue_number": r["issue_number"],
                "date_julian": r["date_julian"],
                "edition": r["edition"],
                "page_count": r["page_count"],
                "item_count": r["item_count"],
                "word_count": r["word_count"],
                "char_count": r["char_count"],
                "error_marker_count": r["error_marker_count"],
                "trunc_marker_count": r["trunc_marker_count"],
                "illegible_marker_count": r["illegible_marker_count"],
                "pre_reform_char_count": r["pre_reform_char_count"],
                "slice_artifact_count": r["slice_artifact_count"],
                "dup_block_count": r["dup_block_count"],
                "local_path_stripped": "true" if r["local_path_stripped"] else "false",
                "repaired_in_tier1": "true" if r["repaired_in_tier1"] else "false",
                "scan_available": "true" if r["scan_available"] else "false",
                "quality_tier": r["quality_tier"],
                "quality_flags": ",".join(r["flags"]) if r["flags"] else "none",
            })

    anomalies = [r for r in issue_records if r["quality_tier"] != "pass"]
    tier_rank = {"needs_reclean": 0, "warn": 1}
    anomalies.sort(key=lambda r: (tier_rank.get(r["quality_tier"], 9), r["issue_id"]))
    with (output_dir / "diagnostics" / "anomalies_to_fix.tsv").open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=diag_cols, delimiter="\t")
        w.writeheader()
        for r in anomalies:
            w.writerow({
                "issue_id": r["issue_id"],
                "title_id": r["title_id"],
                "source_filename": r["source_filename"],
                "issue_number": r["issue_number"],
                "date_julian": r["date_julian"],
                "edition": r["edition"],
                "page_count": r["page_count"],
                "item_count": r["item_count"],
                "word_count": r["word_count"],
                "char_count": r["char_count"],
                "error_marker_count": r["error_marker_count"],
                "trunc_marker_count": r["trunc_marker_count"],
                "illegible_marker_count": r["illegible_marker_count"],
                "pre_reform_char_count": r["pre_reform_char_count"],
                "slice_artifact_count": r["slice_artifact_count"],
                "dup_block_count": r["dup_block_count"],
                "local_path_stripped": "true" if r["local_path_stripped"] else "false",
                "repaired_in_tier1": "true" if r["repaired_in_tier1"] else "false",
                "scan_available": "true" if r["scan_available"] else "false",
                "quality_tier": r["quality_tier"],
                "quality_flags": ",".join(r["flags"]) if r["flags"] else "none",
            })

    # Pass 6b: Write diagnostic_report.md
    write_diagnostic_report(
        output_dir / "diagnostics" / "diagnostic_report.md",
        issue_records,
        all_items,
        by_title,
        skipped_out_of_range,
        unparsed_files,
        start_date,
        end_date,
    )

    # Pass 7: Write README.md
    write_readme(output_dir / "README.md", issue_records, all_items, start_date, end_date)

    print(
        f"DONE: {len(issue_records)} issues | "
        f"{sum(r['page_count'] for r in issue_records):,} pages | "
        f"{len(all_items):,} items | "
        f"{sum(r['word_count'] for r in issue_records):,} words -> {output_dir}"
    )


def write_diagnostic_report(
    out_path: Path,
    issue_records: list[dict[str, Any]],
    all_items: list[dict[str, Any]],
    by_title: dict[str, list[dict[str, Any]]],
    skipped_out_of_range: dict[str, int],
    unparsed_files: list[str],
    start_date: str,
    end_date: str,
) -> None:
    total_issues = len(issue_records)
    total_pages = sum(r["page_count"] for r in issue_records)
    total_items = len(all_items)
    total_words = sum(r["word_count"] for r in issue_records)
    total_scans = sum(1 for r in issue_records if r["scan_available"])
    tier_counts = Counter(r["quality_tier"] for r in issue_records)
    type_counts = Counter(it["item_type"] for it in all_items)

    lines: list[str] = [
        "# Tier 1 Diagnostic Report — 1917 Kyiv Press Corpus",
        "",
        f"**Target Julian Date Window:** `{start_date}` to `{end_date}` (Gregorian: `1917-03-14` to `1917-11-14`)",
        f"**Total In-Range Issues:** **{total_issues}** (excluded out-of-range: {sum(skipped_out_of_range.values())})",
        f"**Total Pages:** **{total_pages:,}** | **Total Segmented Items:** **{total_items:,}** | **Total Words:** **{total_words:,}**",
        f"**Scans Matched Locally:** **{total_scans}/{total_issues}** ({100.0 * total_scans / max(total_issues, 1):.1f}%)",
        f"**Quality Tiers:** `pass` = **{tier_counts['pass']}**, `warn` = **{tier_counts['warn']}**, `needs_reclean` = **{tier_counts['needs_reclean']}**",
        "",
        "## 1. Per-Title Corpus & Diagnostic Summary",
        "",
        "| ID | Title | Lang | Issues | Pages | Items | Words | Scans | `pass` | `warn` | `needs_reclean` | `[ERROR]` | `[TRUNC]` | `[нрзб]` | Pre-reform |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for tid in sorted(TITLES.keys()):
        tinfo = TITLES[tid]
        recs = by_title.get(tid, [])
        tc = Counter(r["quality_tier"] for r in recs)
        lines.append(
            f"| {tid} | {tinfo['title_original']} | {tinfo['language_iso']} | "
            f"{len(recs)} | {sum(r['page_count'] for r in recs):,} | "
            f"{sum(r['item_count'] for r in recs):,} | {sum(r['word_count'] for r in recs):,} | "
            f"{sum(1 for r in recs if r['scan_available'])} | "
            f"{tc['pass']} | {tc['warn']} | {tc['needs_reclean']} | "
            f"{sum(r['error_marker_count'] for r in recs)} | "
            f"{sum(r['trunc_marker_count'] for r in recs)} | "
            f"{sum(r['illegible_marker_count'] for r in recs):,} | "
            f"{sum(r['pre_reform_char_count'] for r in recs):,} |"
        )

    lines.extend(
        [
            "",
            "## 2. Segmented Item Types (Bilingual Heuristics)",
            "",
            "| Item Type | Count | Share |",
            "| :--- | ---: | ---: |",
        ]
    )
    for k, v in type_counts.most_common():
        lines.append(f"| `{k}` | {v:,} | {100.0 * v / max(total_items, 1):.1f}% |")

    lines.extend(["", "## 3. Critical Issues Requiring Re-Cleaning (`needs_reclean`)", ""])
    reclean = [r for r in issue_records if r["quality_tier"] == "needs_reclean"]
    if not reclean:
        lines.append("None.")
    else:
        lines.append(
            "| Issue ID | Source File | Flags | `[ERROR]` | `[TRUNC]` | Pre-reform | Slice Artifacts |"
        )
        lines.append("| :--- | :--- | :--- | ---: | ---: | ---: | ---: |")
        for r in reclean:
            lines.append(
                f"| `{r['issue_id']}` | `{r['source_filename']}` | `{','.join(r['flags'])}` | "
                f"{r['error_marker_count']} | {r['trunc_marker_count']} | "
                f"{r['pre_reform_char_count']} | {r['slice_artifact_count']} |"
            )

    lines.extend(["", "## 4. Warnings & Calendar/Ordering Checks (`warn`)", ""])
    warns = [r for r in issue_records if r["quality_tier"] == "warn"]
    lines.append(f"Total `warn` issues: **{len(warns)}** (see `diagnostics/anomalies_to_fix.tsv` for full table).")
    lines.append("")
    # Summarize flag frequencies
    flag_freq = Counter(f for r in issue_records for f in r["flags"])
    for fl, cnt in flag_freq.most_common():
        lines.append(f"- `{fl}`: **{cnt}** issues")

    # Specifically list date_order_inversion, missing_issue_number, dup_date_check, and undated_filename
    inversions = [
        r for r in issue_records
        if any(f in r["flags"] for f in ("date_order_inversion", "missing_issue_number", "dup_date_check", "undated_filename"))
    ]
    if inversions:
        lines.extend(["", "### Date-Ordering Inversions, Duplicate Dates & Missing/Undated Numbers", ""])
        for r in inversions:
            lines.append(
                f"- `{r['issue_id']}` (`{r['source_filename']}`): flags=`{','.join(r['flags'])}`, "
                f"date_julian=`{r['date_julian'] or 'NONE'}`, issue_number=`{r['issue_number']}`"
            )

    # Check N02 evening editions detected
    n02_eve = [r for r in by_title.get("N02", []) if r["edition"] == "evening"]
    repaired_cnt = sum(1 for r in issue_records if r["repaired_in_tier1"])
    lines.extend(
        [
            "",
            "## 5. Edition, Hygiene & Tier 1 Repair Notes",
            "",
            f"- **Repairs Applied (`repaired_sources/` overlay):** **{repaired_cnt}/{total_issues}** issues incorporated repaired source text (Stage A Gemini re-clean + Stage B slice stripping, glyph normalization, and block deduplication).",
            f"- **Morning/Evening Editions (`N02`):** Detected **{len(n02_eve)}** evening issues (`edition=evening`) alongside morning/regular issues.",
            f"- **Local Paths Stripped:** Removed machine-specific filesystem paths from **{sum(1 for r in issue_records if r['local_path_stripped'])}/{total_issues}** source preambles.",
            f"- **Unparsed Filenames:** {len(unparsed_files)} ({', '.join(unparsed_files) if unparsed_files else 'none'}).",
            f"- **Out-of-Range Issues Excluded (`< {start_date}` or `> {end_date}`):** {dict(sorted(skipped_out_of_range.items()))}",
            "",
        ]
    )

    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_readme(
    out_path: Path,
    issue_records: list[dict[str, Any]],
    all_items: list[dict[str, Any]],
    start_date: str,
    end_date: str,
) -> None:
    content = f"""# 1917 Kyiv Historical Newspaper Corpus — Tier 1 Processed Release

**Temporal Scope:** `{start_date}` to `{end_date}` (Julian / Old Style; Gregorian `1917-03-14` to `1917-11-14`)  
**Scale:** {len(issue_records)} issues | {sum(r['page_count'] for r in issue_records):,} pages | {len(all_items):,} segmented items | {sum(r['word_count'] for r in issue_records):,} words  
**Languages:** Russian (`ru`) and Ukrainian (`uk`) across 7 Kyiv daily/party newspapers (`N01`–`N07`).

## Directory Structure

- `metadata/titles.tsv` — Title-level bibliography, political orientation, orthography layer, and pipeline provenance (`N01`–`N07`).
- `metadata/issues.tsv` — Issue-level inventory with persistent IDs, Julian/Gregorian dates, edition tags, relative scan links, and quality tiers.
- `metadata/items.tsv` — Item-level index (`item_id`, `item_type`, `headline`, word/character counts, scan page reference).
- `markdown/<N0x>/<issue_id>.md` — Cleaned Markdown issues with YAML frontmatter, `<!-- page_id: ... -->`, and `<!-- item_id: ... -->` anchors.
- `jsonl/<N0x>_items.jsonl` — Machine-readable item records (UTF-8 JSON Lines) with full issue metadata and plain text.
- `xml/<N0x>/<issue_id>.xml` — Validated PressMint / Sketch Engine-style XML (`<doc><page><item><head/><p/></item></page></doc>`).
- `diagnostics/` — Full audit (`diagnostic_report.md`, `diagnostic_issues.tsv`, `anomalies_to_fix.tsv`).
- `scripts/build_tier1_corpus.py` — Deterministic, reproducible builder script (no LLM/API calls).

## Persistent Identifier Scheme

- **Title ID:** `N01` .. `N07`
- **Issue ID:** `kyiv1917-{{title_id}}-{{YYYYMMDD}}-i{{issue_number:03d}}` (Julian date; `1917XXXX` if undated in source filename)
- **Page ID:** `{{issue_id}}-p{{page_number:02d}}`
- **Item ID:** `{{page_id}}-a{{item_seq:03d}}`

## Orthography & Quality Policy

- `N01`, `N02`, `N06`, `N07`: Modernized Russian orthography (`modernized_ru`).
- `N03`, `N04`, `N05`: 1917 Ukrainian period vocabulary and morphology preserved with archaic Cyrillic glyphs normalized (`period_1917_uk_normalized_glyphs`).
- Pages marked `[ERROR: Failed to clean ...]` or `[TRUNCATED...]` in source files are **preserved verbatim** and flagged in `quality_tier=needs_reclean` so no historical text is silently dropped.
"""
    out_path.write_text(content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--scans", type=Path, default=DEFAULT_SCANS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--overlay", type=Path, default=None)
    parser.add_argument("--start-date", default="1917-03-01")
    parser.add_argument("--end-date", default="1917-11-01")
    args = parser.parse_args()

    process_corpus(
        input_dir=args.input,
        scans_dir=args.scans,
        output_dir=args.output,
        start_date=args.start_date,
        end_date=args.end_date,
        overlay_dir=args.overlay,
    )


if __name__ == "__main__":
    main()
