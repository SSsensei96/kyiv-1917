#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_political.py — keep only political articles from the cleaned 1917 Kyiv
newspaper transcriptions (N01 Kievlianin, N02 Kievskaia mysl', N03 Nova Rada).

HOW IT WORKS (and why nothing can be invented)
  1. Each issue is split into numbered blocks (one block = one line of the .md:
     a heading or a paragraph). Page markers are kept as context.
  2. Gemini sees the numbered blocks and returns ONLY a JSON plan: which block
     ranges form each article (in reading order, across page breaks), and
     whether the article is kept (political) or dropped (with a reason).
     The model never writes the text itself.
  3. The script rebuilds every kept article verbatim from the original blocks:
       - joins words hyphenated across line/column/page breaks
         ("депута-" + "тов" -> "депутатов"; real compounds like
          "социал-демократ" keep the hyphen — decided by corpus frequency),
       - joins sentences broken across blocks (no final punctuation +
         next block starts lowercase),
       - merges title fragments split over several heading lines,
       - removes repeated copies of the same paragraph/heading inside an
         issue (the transcriptions sometimes contain a page or column twice).
  4. Outputs per paper: one .md per issue, an articles .jsonl (for topic
     modelling / Sketch Engine), and an audit .csv listing every kept AND
     dropped item with the model's reason, so decisions can be checked.

USAGE (Windows, PowerShell)
  pip install -U google-genai
  $env:GEMINI_API_KEY = "your-key"
  python extract_political.py --limit 3                # pilot: 3 issues per paper
  python extract_political.py                          # full run (resumable)
  python extract_political.py --reassemble             # rebuild outputs from saved
                                                       # model plans, no API calls
  python extract_political.py --estimate               # size / cost estimate only

Default paths are relative to this script's folder:
  input : kyiv_press_1917/03_cleaned/original_language_filtered/N0x/*.md
  output: kyiv_press_1917/04_political/
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import threading
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PROMPT_VERSION = "political-v1 (2026-11-27)"
DEFAULT_MODEL = "gemini-4-hydrogen"

# USD per 1M tokens (input, output incl. thinking) — for the running cost
# estimate only. Check https://ai.google.dev/gemini-api/docs/pricing
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),   # intro price until 31.12.2026, then 1.50 / 7.50
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-4-neon": (3.00, 15.00),
}

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_IN = SCRIPT_DIR / "kyiv_press_1917" / "03_cleaned" / "original_language_filtered"
DEFAULT_OUT = SCRIPT_DIR / "kyiv_press_1917" / "04_political"

# ----------------------------------------------------------------------------
# Prompt
# ----------------------------------------------------------------------------

PAPER_RULES = {
    "N01": {
        "name": "Киевлянин (Kievlianin), Russian-language, Kyiv, 1917",
        "drop": [
            "Masthead: newspaper title, price, subscription/payment terms, issue number, date line, slogans",
            "ALL announcements/advertisements on the first page (meetings of societies, exam notices, "
            "lists of wanted persons, official notices, theatre, etc.)",
            "Obituaries and mourning notices (некрологи, «в 9-й день кончины», панихиды)",
            "Reviews of military operations (обзор боевых действий) — but NOT opinion articles about the war",
            "Reports from Headquarters (сообщения из Ставки, сообщения штаба верховного главнокомандующего)",
            "News from the Western front / «У наших врагов» / news about the enemy countries",
            "Telegrams (телеграммы, «По телеграфу», dateline items like «ПЕТРОГРАД. 2 марта. ...», agency wires)",
            "Local news / chronicle / meetings (местные новости, хроника, «Киевская жизнь», собрания, "
            "short dash-items «— **...**», incidents, thefts, city duma and other meeting reports)",
            "«В нейтральных странах»",
            "The whole last page of the issue",
            "Donations (пожертвования, lists of donors)",
            "News from Petrograd (вести из Петрограда, «В Петрограде», «В Царском Селе», reports dated from Petrograd)",
        ],
    },
    "N02": {
        "name": "Киевская мысль (Kievskaia mysl'), Russian-language, Kyiv, 1917",
        "drop": [
            "Masthead: newspaper title, price, subscription/payment terms, issue number, date line, slogans, "
            "running page headers like «2 | Киевская Мысль | № 117»",
            "Obituaries",
            "Announcements: theatre, cinema, concerts, lectures, «Справки»",
            "Telegrams from the correspondent in St Petersburg/Petrograd (телеграммы от нашего корреспондента)",
            "News from Petrograd, Moscow, European capitals, provincial centres, Odessa, etc. "
            "(rubrics such as «В Петрограде», «В Москве», «В провинции», «За границей», «Одесса»)",
            "The rubric «Война» (war news) as a whole",
            "Advertisements for services, buying/selling, «Обязательное постановление» and similar official notices",
            "Chronicle / incidents / miscellany (Хроника, Происшествия, Разное)",
            "Reprints from other newspapers (Печать, «Из газет», «Обзор печати», quotations of other papers' articles)",
        ],
    },
    "N03": {
        "name": "Нова Рада (Nova Rada), Ukrainian-language, Kyiv, 1917",
        "drop": [
            "Masthead: newspaper title, price, subscription/payment terms, issue number, date line, slogans",
            "The rubric «У Київі» (Kyiv local news) as a whole",
            "Resolutions / decrees (постанови, постановления, накази, обовʼязкові постанови)",
            "Telegrams, including telegrams from the front (Телеграми, «По телеграфу», «Од нашого кореспондента» wires)",
            "International news (from European capitals, from American cities, «За кордоном»)",
            "News from Moscow, St Petersburg/Petrograd, provincial centres, other cities of Russia",
            "«Ріжні звістки» / «Різні звістки» / miscellaneous news",
            "«Вісти з краю» / «Вісті з краю» / «Дописи» (regional correspondence)",
            "«Зібрання» / reports of meetings (збори, засідання товариств)",
        ],
    },
}

GENERAL_RULES = """\
You are an expert historian of the Russian Revolution and Ukraine in 1917 helping to build a research corpus.
You receive ONE newspaper issue, transcribed from scans. Every line is a numbered block: [n] text.
Lines starting with # are headings. "=== PAGE k ===" marks page boundaries (they are not blocks).

YOUR TASK: segment the issue into items (articles, rubrics, ads, fragments...) and decide for each
whether it is a POLITICAL ARTICLE to keep. You do NOT write or correct any text — you only return block numbers.

KEEP ("keep") — political articles:
- editorials / leading articles (передовые статьи, e.g. under a heading like «Киев, 3-го марта»), political commentary,
  political essays, feuilletons whose subject is politics;
- articles on the revolution, the Provisional Government, ministers and their politics, the soviets, parties,
  the Central Rada, the Ukrainian/national question, autonomy, federalism, elections, the Constituent Assembly,
  political congresses (speeches and political resolutions reported as an article), land/agrarian and labour politics,
  counter-revolution, political appeals and proclamations (відозви, воззвания, універсали) printed as texts;
- articles expressing a STANCE on the war (war aims, peace, defencism, offensive, army democratisation,
  discipline as a political question) — these are political and must be kept;
- letters to the editor on political questions.

DROP ("drop"):
- reviews/reports of front activity, operational military news, communiqués (the war as events, not as a stance);
- international news, foreign wars and foreign affairs reports;
- advertisements, announcements, notices, lists, prices, timetables, donations, obituaries;
- literature: fiction, poems, theatre/art/book reviews, literary feuilletons, science/culture items;
- everything listed in the PAPER-SPECIFIC DROP LIST below. That list OVERRIDES the KEEP list: if an item belongs
  to one of those rubrics/genres it is dropped even when its subject is political
  (mark such cases borderline=true if the content is strongly political).
- When unsure, decide anyway and set borderline=true.

SEGMENTATION RULES:
- An article = its heading block(s) + all its body blocks, in reading order. Titles are often split over
  several heading lines ("### Новый состав совета" / "### министров.") — include all of them.
- Articles often continue across a page or column break, sometimes after unrelated material
  (a block at the top of the next page starting with a lowercase letter or mid-sentence is usually
  the continuation of an article). Put the continuation into the SAME item, using several ranges,
  e.g. "57-80, 95-101". Ranges must be listed in reading order.
- The transcription sometimes contains the SAME text twice or more (a page, column or article repeated,
  possibly with small spelling differences, or once in pre-reform spelling: «Въ Царскомъ Селѣ»).
  Include ONLY ONE copy in a kept item — the most complete one, preferring modern spelling — and put the other
  copies into a dropped item with type "duplicate".
- Exclude from a kept item any block that does not belong to the article (an ad, a stray line, a duplicated
  heading, a running page header). Leave such blocks out of the ranges or put them into dropped items.
- Every block should belong to exactly one item. Consecutive dropped material of the same kind
  (e.g. a whole page of ads) may be grouped into one dropped item.

OUTPUT: JSON only, matching the schema:
{"items": [ {"blocks": "12-30, 45-47", "title": "...", "type": "...", "decision": "keep"|"drop",
             "borderline": true|false, "reason": "..."} ]}
- "title": the article's heading as printed (copied from the blocks), or "" if none.
- "type": short label, e.g. editorial, political_article, war_stance, congress, appeal, letter,
  front_review, telegram, local_news, chronicle, foreign_news, ad, obituary, literature, masthead,
  duplicate, fragment, other.
- "reason": max 15 words, in English.
- Items in the order they appear in the issue.
"""


def build_prompt(paper: str) -> str:
    rules = PAPER_RULES[paper]
    drop = "\n".join(f"- {d}" for d in rules["drop"])
    return (
        GENERAL_RULES
        + f"\nNEWSPAPER: {rules['name']}\n"
        + f"PAPER-SPECIFIC DROP LIST (overrides KEEP):\n{drop}\n"
    )


# ----------------------------------------------------------------------------
# Parsing issues into blocks
# ----------------------------------------------------------------------------

PAGE_RE = re.compile(r"^#\s+Page\s+(\d+)\s*$", re.I)
HEADER_RE = re.compile(r"^<!--.*-->\s*$")
SEP_RE = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")


class Block:
    __slots__ = ("id", "page", "raw", "heading", "text")

    def __init__(self, bid, page, raw):
        self.id = bid
        self.page = page
        self.raw = raw
        self.heading = raw.lstrip().startswith("#")
        self.text = raw.lstrip("#").strip() if self.heading else raw.strip()


def parse_issue(path: Path):
    header = ""
    blocks: list[Block] = []
    page = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        if not header and HEADER_RE.match(s) and not blocks:
            header = s
            continue
        m = PAGE_RE.match(s.strip())
        if m:
            page = int(m.group(1))
            continue
        if SEP_RE.match(s):
            continue
        blocks.append(Block(len(blocks) + 1, page, s.replace("­", "")))
    return header, blocks


def render_for_model(blocks: list[Block]) -> str:
    out, page = [], None
    for b in blocks:
        if b.page != page:
            page = b.page
            out.append(f"=== PAGE {page} ===")
        out.append(f"[{b.id}] {b.raw.strip()}")
    return "\n".join(out)


def parse_ranges(spec, n_max: int) -> list[int]:
    """'12-30, 45, 47-49' -> [12..30, 45, 47..49] (order preserved, bounds-checked)."""
    ids = []
    if isinstance(spec, list):
        spec = ", ".join(str(x) if not isinstance(x, list) else "-".join(map(str, x)) for x in spec)
    for part in re.split(r"[,;]\s*", str(spec)):
        part = part.strip().strip("[]")
        if not part:
            continue
        m = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                a, b = b, a
            ids.extend(range(a, b + 1))
        elif part.isdigit():
            ids.append(int(part))
    return [i for i in ids if 1 <= i <= n_max]


# ----------------------------------------------------------------------------
# Hyphen / sentence stitching
# ----------------------------------------------------------------------------

WORD_RE = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", re.U)
TAIL_HYPHEN_RE = re.compile(r"([^\W\d_]+)[-‐‑¬]\s*$", re.U)
HEAD_WORD_RE = re.compile(r"^\s*([^\W\d_]+)", re.U)
INLINE_HYPHEN_RE = re.compile(r"([^\W\d_]+)[-‐‑¬] ([^\W\d_]+)", re.U)
TERMINAL = tuple(".!?…:;»\"”“)]—–")
KEEP_HYPHEN_SUFFIX = {"то", "либо", "нибудь", "таки", "ка", "де", "бо", "от", "но"}
KEEP_HYPHEN_PREFIX = {"кое", "кой", "будь", "абы", "де", "казна", "що"}


class Lexicon:
    """Word frequencies over the whole input corpus — used to decide whether a
    line-final hyphen is a word break (join) or a real compound hyphen (keep)."""

    def __init__(self):
        self.c = Counter()

    def add_text(self, text: str):
        for w in WORD_RE.findall(text):
            self.c[w.lower()] += 1

    def keep_hyphen(self, left: str, right: str) -> bool:
        """left = last word fragment before '-', right = first word after."""
        if right[:1].isupper():
            return True  # Юго-Западный, Австро-Венгрия
        l, r = left.lower(), right.lower()
        if r in KEEP_HYPHEN_SUFFIX or l in KEEP_HYPHEN_PREFIX:
            joined_n = self.c.get(l + r, 0)
            return self.c.get(f"{l}-{r}", 0) >= joined_n
        joined_n = self.c.get(l + r, 0)
        hyph_n = self.c.get(f"{l}-{r}", 0)
        return hyph_n > joined_n


def is_lower_start(t: str) -> bool:
    m = HEAD_WORD_RE.match(t)
    return bool(m) and m.group(1)[:1].islower()


def join_hyphen(a: str, b: str, lex: Lexicon):
    """If a ends with a hyphenated fragment and b starts with a word, return joined text."""
    m = TAIL_HYPHEN_RE.search(a)
    n = HEAD_WORD_RE.match(b)
    if not (m and n):
        return None
    left, right = m.group(1), n.group(1)
    if right[:1].isupper() and lex.c.get(f"{left.lower()}-{right.lower()}", 0) == 0:
        return None  # truncated line followed by a new heading/sentence, not a compound
    glue = "-" if lex.keep_hyphen(left, right) else ""
    return a[: m.start()] + left + glue + b.lstrip()


ELLIPSIS_TAIL_RE = re.compile(r"([^\W\d_]+)(-?)\s*(?:\.{2,}|…)\s*$", re.U)


def join_ellipsis(a: str, b: str, lex: Lexicon):
    """The transcriber often marks a column cut with '...' ('з певні...' + 'стю ...').
    If the two fragments form one word, join them without the dots; if the
    sentence simply continues, join with a space and keep the dots (they may mark
    a gap in the source). Returns None if a does not end with an ellipsis."""
    m = ELLIPSIS_TAIL_RE.search(a)
    n = HEAD_WORD_RE.match(b)
    if not (m and n):
        return None
    left, hy, right = m.group(1), m.group(2), n.group(1)
    l, r = left.lower(), right.lower()
    if hy and (lex.c.get(l + r, 0) > 0 or lex.c.get(f"{l}-{r}", 0) > 0):
        glue = "-" if lex.keep_hyphen(left, right) else ""
        return a[: m.start()] + left + glue + b.lstrip()
    if lex.c.get(l + r, 0) > 0 and (lex.c.get(l, 0) == 0 or lex.c.get(r, 0) == 0):
        return a[: m.start()] + left + b.lstrip()
    return a.rstrip() + " " + b.lstrip()


def fix_inline_hyphens(t: str, lex: Lexicon) -> str:
    def rep(m):
        left, right = m.group(1), m.group(2)
        if right[:1].isupper():
            return m.group(0)
        return left + ("-" if lex.keep_hyphen(left, right) else "") + right
    return INLINE_HYPHEN_RE.sub(rep, t)


def norm_key(t: str) -> str:
    """Normalisation for duplicate detection (also folds pre-reform letters)."""
    t = unicodedata.normalize("NFKC", t).lower()
    t = t.replace("ѣ", "е").replace("і", "и").replace("ї", "и").replace("ѳ", "ф").replace("ѵ", "и")
    t = t.replace("ґ", "г").replace("є", "е").replace("ё", "е")
    t = re.sub(r"ъ\b", "", t)
    t = re.sub(r"\*\*|__|\[нрзб\]", "", t)
    t = re.sub(r"[^\w]+", " ", t)
    return t.strip()


def shingles(t: str, k: int = 5) -> set:
    t = norm_key(t).replace(" ", "")
    return {t[i: i + k] for i in range(max(1, len(t) - k + 1))}


class DupIndex:
    """Fuzzy paragraph duplicate detection within one issue."""

    MIN_LEN = 60

    def __init__(self):
        self.items: list[tuple[set, int, int]] = []  # (shingles, len, uid)

    def find(self, text: str, thr: float = 0.80):
        if len(text) < self.MIN_LEN:
            return None
        s = shingles(text)
        for sh, ln, uid in self.items:
            if min(ln, len(text)) < 0.5 * max(ln, len(text)):
                continue
            inter = len(s & sh)
            if inter / max(1, min(len(s), len(sh))) >= thr:
                return uid
        return None

    def add(self, text: str, uid: int):
        if len(text) >= self.MIN_LEN:
            self.items.append((shingles(text), len(text), uid))


def assemble_item(blocks: list[Block], lex: Lexicon):
    """Return (title, paragraphs, pages) for one item, text taken verbatim from blocks."""
    pieces: list[list] = []  # [is_heading, text]
    for b in blocks:
        t = fix_inline_hyphens(b.text, lex)
        if not t:
            continue
        if pieces:
            prev = pieces[-1]
            joined = join_hyphen(prev[1], t, lex)
            if joined is not None:
                # word hyphenated across a line / column / page break
                prev[1] = joined
                prev[0] = prev[0] and b.heading
                continue
            if is_lower_start(t):
                joined = join_ellipsis(prev[1], t, lex)
                if joined is None and not prev[1].rstrip().endswith(TERMINAL):
                    # sentence broken across blocks, or a title split over heading lines
                    joined = prev[1].rstrip() + " " + t
                if joined is not None:
                    prev[1] = joined
                    # a short lowercase line after a title is a title continuation
                    prev[0] = prev[0] and (b.heading or len(t) < 150)
                    continue
            if prev[0] and b.heading and norm_key(prev[1]) == norm_key(t):
                continue  # same heading repeated (incl. pre-reform copy)
        pieces.append([b.heading, t])

    # leading headings = title (merged); any later headings stay as subheadings
    title_parts = []
    while pieces and pieces[0][0]:
        title_parts.append(pieces.pop(0)[1])
    # drop pre-reform/duplicate title variants
    seen, uniq = set(), []
    for p in title_parts:
        k = norm_key(p)
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    title = " ".join(uniq).strip()
    pages = sorted({b.page for b in blocks})
    return title, pieces, pages


# ----------------------------------------------------------------------------
# Gemini call
# ----------------------------------------------------------------------------

_client = None
_client_lock = threading.Lock()


def get_client():
    global _client
    with _client_lock:
        if _client is None:
            from google import genai
            key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not key:
                sys.exit("Set GEMINI_API_KEY (or GOOGLE_API_KEY) first.")
            _client = genai.Client(api_key=key)
    return _client


def response_schema():
    from google.genai import types
    S, T = types.Schema, types.Type
    item = S(
        type=T.OBJECT,
        properties={
            "blocks": S(type=T.STRING),
            "title": S(type=T.STRING),
            "type": S(type=T.STRING),
            "decision": S(type=T.STRING, enum=["keep", "drop"]),
            "borderline": S(type=T.BOOLEAN),
            "reason": S(type=T.STRING),
        },
        required=["blocks", "title", "type", "decision", "borderline", "reason"],
        property_ordering=["blocks", "title", "type", "decision", "borderline", "reason"],
    )
    return S(type=T.OBJECT, properties={"items": S(type=T.ARRAY, items=item)}, required=["items"])


def call_gemini(model: str, paper: str, issue_text: str, thinking_level: str | None, retries: int = 6):
    from google.genai import types
    client = get_client()
    cfg = dict(
        system_instruction=build_prompt(paper),
        response_mime_type="application/json",
        response_schema=response_schema(),
        temperature=0.0,
        max_output_tokens=65536,
    )
    if thinking_level:
        cfg["thinking_config"] = types.ThinkingConfig(thinking_level=thinking_level)
    config = types.GenerateContentConfig(**cfg)
    last = None
    for attempt in range(retries):
        try:
            r = client.models.generate_content(model=model, contents=issue_text, config=config)
            txt = (r.text or "").strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```(?:json)?|```$", "", txt, flags=re.M).strip()
            data = json.loads(txt)
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("bad JSON shape")
            u = r.usage_metadata
            usage = {
                "input": getattr(u, "prompt_token_count", 0) or 0,
                "output": getattr(u, "candidates_token_count", 0) or 0,
                "thinking": getattr(u, "thoughts_token_count", 0) or 0,
            }
            return data, usage
        except Exception as e:  # network, quota, JSON errors -> backoff
            last = e
            wait = min(120, 5 * 2 ** attempt)
            print(f"    retry {attempt + 1}/{retries} in {wait}s: {type(e).__name__}: {str(e)[:200]}")
            time.sleep(wait)
    raise RuntimeError(f"Gemini failed after {retries} attempts: {last}")


# ----------------------------------------------------------------------------
# Building outputs
# ----------------------------------------------------------------------------

FNAME_RE = re.compile(r"^(N\d\d)_(.+?)_(\d{4}-[\dX]{2}-[\dX]{2})_Issue(\d+)")


def file_meta(path: Path, header: str):
    m = FNAME_RE.match(path.stem)
    meta = {"paper": path.parent.name, "file": path.name, "title": "", "date": "", "issue": ""}
    if m:
        meta.update(paper=m.group(1), title=m.group(2), date=m.group(3), issue=str(int(m.group(4))))
    hm = re.search(r"julian_date:\s*([\dX-]+)", header)
    if hm:
        meta["date"] = hm.group(1)
    return meta


def build_issue(path: Path, plan: dict, lex: Lexicon, with_meta: bool, model: str):
    header, blocks = parse_issue(path)
    meta = file_meta(path, header)
    n = len(blocks)
    by_id = {b.id: b for b in blocks}
    used: set[int] = set()
    assigned: set[int] = set()
    dup = DupIndex()
    articles, audit = [], []
    warnings = []

    for k, it in enumerate(plan.get("items", []), 1):
        ids = parse_ranges(it.get("blocks", ""), n)
        assigned.update(ids)
        decision = str(it.get("decision", "drop")).lower()
        row = {
            "file": path.name, "date": meta["date"], "issue": meta["issue"], "item": k,
            "decision": decision, "type": it.get("type", ""), "borderline": bool(it.get("borderline")),
            "title_model": it.get("title", ""), "blocks": it.get("blocks", ""),
            "reason": it.get("reason", ""), "chars": sum(len(by_id[i].text) for i in ids),
            "note": "",
        }
        if decision != "keep":
            audit.append(row)
            continue
        fresh = [i for i in ids if i not in used]
        if len(fresh) < len(ids):
            warnings.append(f"item {k}: {len(ids) - len(fresh)} block(s) already used by another kept item")
        used.update(fresh)
        title, pieces, pages = assemble_item([by_id[i] for i in fresh], lex)

        # fuzzy de-duplication of paragraphs against everything already kept in this issue
        paras, dropped_dups, dup_chars = [], 0, 0
        for is_h, t in pieces:
            if not is_h and dup.find(t) is not None:
                dropped_dups += 1
                dup_chars += len(t)
                continue
            paras.append((is_h, t))
        body_chars = sum(len(t) for h, t in paras if not h)
        if pieces and dup_chars >= 0.6 * (dup_chars + body_chars):
            # the item is (mostly) a second copy of text already kept in this issue
            row["decision"] = "keep->dup"
            row["note"] = f"{dropped_dups} of its paragraphs duplicate an earlier kept article; item skipped"
            audit.append(row)
            continue
        for is_h, t in paras:
            if not is_h:
                dup.add(t, k)
        if dropped_dups:
            row["note"] = f"{dropped_dups} duplicate paragraph(s) removed"
        audit.append(row)
        articles.append({
            **{x: meta[x] for x in ("paper", "date", "issue", "file")},
            "newspaper": meta["title"], "item": k, "title": title, "type": it.get("type", ""),
            "borderline": bool(it.get("borderline")), "pages": pages, "blocks": it.get("blocks", ""),
            "paragraphs": [("## " + t) if h else t for h, t in paras],
            "text": "\n\n".join(t for h, t in paras),
        })

    unassigned = sorted(set(range(1, n + 1)) - assigned)
    if unassigned:
        warnings.append(f"{len(unassigned)} block(s) not assigned by the model: {compress(unassigned)}")

    # ---- markdown
    hdr = header[:-3].rstrip() if header.endswith("-->") else "<!--"
    hdr += f" | extracted: {PROMPT_VERSION} | model: {model} -->"
    out = [hdr]
    for a in articles:
        out.append("")
        out.append("---")
        if with_meta:
            pg = "–".join(map(str, [a["pages"][0], a["pages"][-1]])) if len(a["pages"]) > 1 else str(a["pages"][0] if a["pages"] else "")
            bl = " | borderline" if a["borderline"] else ""
            out.append(f"<!-- item {a['item']} | pages {pg} | type: {a['type']}{bl} -->")
        if a["title"]:
            out.append(f"## {a['title']}")
        for p in a["paragraphs"]:
            out.append("")
            out.append(p if not p.startswith("## ") else "###" + p[2:])
    md = "\n".join(out).rstrip() + "\n"
    return md, articles, audit, warnings


def compress(ids):
    out, start, prev = [], None, None
    for i in ids:
        if start is None:
            start = prev = i
        elif i == prev + 1:
            prev = i
        else:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = i
    if start is not None:
        out.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(out)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, default=DEFAULT_IN)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--papers", nargs="+", default=["N01", "N02", "N03"])
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--thinking-level", default=None,
                    help="optional: low / medium / high (omit to use the model default)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="process only the first N issues per paper (pilot)")
    ap.add_argument("--only", default="", help="substring filter on file names, e.g. 1917-03-04")
    ap.add_argument("--force", action="store_true", help="re-query Gemini even if a saved plan exists")
    ap.add_argument("--reassemble", action="store_true", help="no API calls: rebuild from saved plans")
    ap.add_argument("--estimate", action="store_true", help="print size/cost estimate and exit")
    ap.add_argument("--no-meta", action="store_true", help="omit <!-- item ... --> comment lines in .md")
    args = ap.parse_args()

    files: dict[str, list[Path]] = {}
    for p in args.papers:
        fs = sorted((args.input / p).glob("*.md"))
        if args.only:
            fs = [f for f in fs if args.only in f.name]
        if args.limit:
            fs = fs[: args.limit]
        files[p] = fs
    total = sum(len(v) for v in files.values())
    if not total:
        sys.exit(f"No .md files found under {args.input} for {args.papers}")

    if args.estimate:
        chars = sum(len(f.read_text(encoding="utf-8")) for v in files.values() for f in v)
        tok_in = chars / 3.3 + total * 2500  # rough: Cyrillic ≈ 3.3 chars/token + prompt
        tok_out = total * 6000               # JSON plan + thinking, rough
        print(f"{total} issues, {chars:,} characters, ~{tok_in / 1e6:.1f}M input tokens, "
              f"~{tok_out / 1e6:.1f}M output+thinking tokens (rough)")
        for m, (pi, po) in PRICES.items():
            print(f"  {m:22s} ≈ ${tok_in / 1e6 * pi + tok_out / 1e6 * po:,.0f}")
        return

    # corpus lexicon for hyphen decisions (all issues of the selected papers, not only --limit)
    print("Building word-frequency lexicon for hyphen decisions ...")
    lex = Lexicon()
    for p in args.papers:
        for f in (args.input / p).glob("*.md"):
            lex.add_text(f.read_text(encoding="utf-8"))
    print(f"  {len(lex.c):,} word forms")

    raw_dir = args.output / "_plans"
    args.output.mkdir(parents=True, exist_ok=True)
    usage_path = args.output / "usage.csv"
    usage_lock = threading.Lock()
    totals = Counter()
    pin, pout = PRICES.get(args.model, (0, 0))

    def get_plan(paper: str, f: Path):
        plan_path = raw_dir / paper / (f.stem + ".json")
        if plan_path.exists() and not args.force:
            return json.loads(plan_path.read_text(encoding="utf-8"))
        if args.reassemble:
            return None
        _, blocks = parse_issue(f)
        data, usage = call_gemini(args.model, paper, render_for_model(blocks), args.thinking_level)
        plan = {"file": f.name, "model": args.model, "prompt_version": PROMPT_VERSION,
                "created": dt.datetime.now().isoformat(timespec="seconds"),
                "n_blocks": len(blocks), "usage": usage, "items": data["items"]}
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        with usage_lock:
            totals.update(usage)
            new = not usage_path.exists()
            with usage_path.open("a", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                if new:
                    w.writerow(["file", "model", "input", "output", "thinking"])
                w.writerow([f.name, args.model, usage["input"], usage["output"], usage["thinking"]])
        return plan

    for paper, fs in files.items():
        if not fs:
            continue
        print(f"\n=== {paper}: {len(fs)} issues ===")
        plans: dict[Path, dict] = {}
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = {ex.submit(get_plan, paper, f): f for f in fs}
            for i, fu in enumerate(as_completed(futs), 1):
                f = futs[fu]
                try:
                    plan = fu.result()
                    if plan is None:
                        print(f"  [{i}/{len(fs)}] {f.name}: no saved plan (skipped)")
                        continue
                    plans[f] = plan
                    keep = sum(1 for it in plan["items"] if str(it.get("decision")).lower() == "keep")
                    cost = (totals["input"] * pin + (totals["output"] + totals["thinking"]) * pout) / 1e6
                    print(f"  [{i}/{len(fs)}] {f.name}: {len(plan['items'])} items, {keep} kept"
                          + (f"   (run cost so far ≈ ${cost:.2f})" if totals else ""))
                except Exception as e:
                    print(f"  [{i}/{len(fs)}] {f.name}: ERROR {e}")
                    with (args.output / "errors.log").open("a", encoding="utf-8") as fh:
                        fh.write(f"{dt.datetime.now().isoformat()}\t{f}\t{e}\n")

        # assemble (sequential, deterministic, in date order)
        md_dir = args.output / paper
        md_dir.mkdir(parents=True, exist_ok=True)
        all_articles, all_audit, all_warn = [], [], []
        for f in fs:
            if f not in plans:
                continue
            md, arts, audit, warns = build_issue(f, plans[f], lex, not args.no_meta,
                                                plans[f].get("model", args.model))
            (md_dir / f.name.replace("_processed.md", "_political.md")).write_text(md, encoding="utf-8")
            all_articles += arts
            all_audit += audit
            all_warn += [f"{f.name}: {w}" for w in warns]

        with (args.output / f"{paper}_articles.jsonl").open("w", encoding="utf-8") as fh:
            for a in all_articles:
                a = {k: v for k, v in a.items() if k != "paragraphs"}
                fh.write(json.dumps(a, ensure_ascii=False) + "\n")
        with (args.output / f"{paper}_audit.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            cols = ["file", "date", "issue", "item", "decision", "type", "borderline",
                    "title_model", "blocks", "chars", "reason", "note"]
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(all_audit)
        (args.output / f"{paper}_warnings.txt").write_text("\n".join(all_warn) + "\n", encoding="utf-8")
        kept_chars = sum(len(a["text"]) for a in all_articles)
        print(f"  -> {len(all_articles)} political articles, {kept_chars:,} chars; "
              f"{len(all_warn)} warnings (see {paper}_warnings.txt)")

    if totals:
        cost = (totals["input"] * pin + (totals["output"] + totals["thinking"]) * pout) / 1e6
        print(f"\nTokens this run: in {totals['input']:,}, out {totals['output']:,}, "
              f"thinking {totals['thinking']:,}  ≈ ${cost:.2f} at {args.model} list price")
    print(f"Done. Output: {args.output}")


if __name__ == "__main__":
    main()