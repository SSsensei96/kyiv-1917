#!/usr/bin/env python3
"""
prepare_sketchengine.py — turn cleaned newspaper transcriptions (Markdown, modern
Russian orthography) into a Sketch Engine–ready corpus with metadata.

Input : one .md file per issue (output of the Gemini transcription + cleaning stage)
Output: <out>/corpus/<doc_id>.txt   one file per issue, with structures:
            <doc ...metadata...>
              <page n="1">
                <article id="..." type="text|ad|obituary|service" heading="...">
                  <head> headline </head>   (headlines are searchable text)
                  <p> plain text </p>
        <out>/issues.tsv     one row per issue  (check dates / numbers here!)
        <out>/articles.tsv   one row per article (check the type column here!)
        <out>/report.txt     warnings + totals
        <out>/corpus.zip     the corpus/ folder zipped, ready to upload

Usage:
    python prepare_sketchengine.py INPUT [INPUT ...] -o OUTDIR
        INPUT = .md files and/or folders (searched recursively for *.md)

Optional corrections (re-run after editing):
    --issue-overrides issues_fix.tsv     columns: source_file + any of
                                         newspaper, issue, date, calendar, edition
    --type-overrides  articles_fix.tsv   columns: article_id, type
    --drop-types ad,service              leave these article types out entirely
                                         (default: keep everything, filter in SkE)

Only the Python standard library is needed (Python 3.8+).
"""
import argparse, csv, datetime as dt, hashlib, html, re, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. NEWSPAPER REGISTRY — add your other papers here.
#    path_re  : matched against the "Source:" path in the file header + filename
#    title_re : matched against the first lines of page 1 (masthead)
#    Fill in "orientation" / "language" yourself; they become doc attributes.
# ---------------------------------------------------------------------------
NEWSPAPERS = [
    dict(code="kievlyanin", name="Киевлянин", language="ru", orientation="National",
         path_re=r"kievl|киевлян", title_re=r"КИЕВЛЯНИН"),
    dict(code="kmysl", name="Киевская мысль", language="ru", orientation="Liberal",
         path_re=r"(^|[\\/_ ])KM_|kievskaya|kiev_?mysl", title_re=r"Киевская\s+Мысль"),
    dict(code="golos_sd", name="Голос социал-демократа", language="ru", orientation="Bolshevikscd",
         path_re=r"golos", title_re=r"Голос\s+Социал[\s-]*Демократа"),
    dict(code="znamya_truda", name="Знамя труда", language="ru", orientation="Mensheviks",
         path_re=r"znamya|znamia", title_re=r"ЗНАМЯ\s+ТРУДА"),
]

MONTHS = {"январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6,
          "июл": 7, "август": 8, "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12}
MONTH_RE = r"(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)"
WEEKDAYS = {"понедельник": 0, "вторник": 1, "сред": 2, "четверг": 3, "пятниц": 4,
            "суббот": 5, "воскресенье": 6}
WEEKDAY_RE = r"(понедельник|вторник|среда|среду|четверг|пятница|пятницу|суббота|субботу|воскресенье)"
DATE_RE = re.compile(
    rf"(?:{WEEKDAY_RE}\s*,?\s*)?(\d{{1,2}})(?:\s*\((\d{{1,2}})\))?(?:\s*-?\s*го)?\s+{MONTH_RE}\s+(\d{{4}})",
    re.I)

# ---------------------------------------------------------------------------
# 2. ARTICLE-TYPE HEURISTICS (rough — check articles.tsv and override)
# ---------------------------------------------------------------------------
AD_WORDS = re.compile(
    r"\b(продает|продаю|продаетс|прода[её]тся|сдает|сдаетс|сда[её]тся|купл|покупа|магазин|склад|"
    r"контор|прием|прейскурант|цен[аыу]\b|дешев|бесплатн|адрес|тел\.|телеф|крещат|"
    r"сеанс|кино|театр|концерт|билет|урок|репетитор|ищет|ищу|требует|требуетс|нужна|нужен|"
    r"фирм|товар|выбор|фасон|аптек|врач|д-р|доктор|лечебниц|часы приема|курсы|"
    r"подписк|подписн|объявлен|рассрочк|нонпарел|с доставк|пересылк)",
    re.I)
PRICE_RE = re.compile(r"\d+\s*(р\.|руб|к\.|коп)", re.I)
OBIT_RE = re.compile(r"(скончал|вынос тела|отпевани|панихид[аы] по|погребени|кончин[еы]|извещают родных)", re.I)
CLASSIFIED_HEAD_RE = re.compile(
    r"(объявлени|квартир|прислуг|уроки|занятия|продажа|купля|врачи|лечебниц|акушерк|курсы и|"
    r"учебные заведения|предложени[ея] и спрос|спрос и предложени|труд и предлож|разные$)", re.I)
# telegram dateline in CAPITALS ("ПЕТРОГРАД, 31 декабря") or report vocabulary
NEWS_RE = re.compile(r"(^[А-ЯЁ][А-ЯЁ-]{2,}[,.]\s+\d{1,2}\b|(?i:\(от наш|\(по телеграфу|состоял[оа]сь|"
                     r"постановил[аио]?|заседани|собрани[ея] ))")
SERVICE_RE = re.compile(r"(условия подписки|подписная цена|плата за объявления|подписка принимается|"
                        r"редакция .{0,20}открыта|цена отд|цена отдельного|ц\. \d+ коп|часы приема)", re.I)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
PAGE_RE = re.compile(r"^#{1,3}\s*Page\s+(\d+)\b.*$", re.I)
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
SEP_RE = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
ILLEGIBLE_RE = re.compile(r"\[(нрзб\.?|неразб\.?|неразборчиво|\.\.\.|…)\]", re.I)
TRUNC_RE = re.compile(r"\[(текст|цифры|окончание|продолжение)?\s*(прерывается|обрезан[аоы]?|оборван[аоы]?|отсутствует)[^\]]*\]", re.I)
WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.U)


def word_count(text):
    return len(WORD_RE.findall(text))


def attr(value):
    """Make a safe attribute value (SkE wants straight double quotes, no raw ")."""
    value = re.sub(r"\s+", " ", str(value)).strip()
    value = value.replace('"', "'").replace("<", "‹").replace(">", "›").replace("&", "and")
    return value[:200]


def strip_md_inline(s):
    s = re.sub(r"`[^`]*`", " ", s)                    # code spans = ad codes like `12-2P27684-`
    s = re.sub(r"\b[PР]\d{4,}\b", " ", s)             # bare ad codes like P27141
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)         # bold
    s = re.sub(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"\1", s)  # italics
    s = s.replace("**", "")
    s = re.sub(r"^\s*(->|<-|→|←|⇒)\s*", "", s)       # chronicle bullets
    s = re.sub(r"^\s*[-*+]\s+(?=\S)", "", s)          # md list bullets
    return s


def normalise_quotes(s):
    s = re.sub(r"„(.*?)[“”\"]", r"«\1»", s)
    s = re.sub(r"“(.*?)”", r"«\1»", s)
    return s


# ---------------------------------------------------------------------------
# 3. FILE PARSING
# ---------------------------------------------------------------------------
def read_pages(text):
    """Split a transcription into header lines and [(page_no, [lines])]."""
    header, pages, cur = [], [], None
    for line in text.splitlines():
        m = PAGE_RE.match(line.strip())
        if m:
            cur = (int(m.group(1)), [])
            pages.append(cur)
        elif cur is None:
            header.append(line)
        else:
            cur[1].append(line)
    if not pages:                       # no page markers: treat all as page 1
        pages = [(1, header)]
        header = []
    return header, pages


def detect_newspaper(path, header, pages):
    src = " ".join(header) + " " + str(path)
    for np_ in NEWSPAPERS:
        if re.search(np_["path_re"], src, re.I):
            return np_, "path"
    first = "\n".join(pages[0][1][:40]) if pages else ""
    best = None
    for np_ in NEWSPAPERS:
        m = re.search(np_["title_re"], first, re.I)
        if m and (best is None or m.start() < best[1]):
            best = (np_, m.start())
    if best:
        return best[0], "title"
    return dict(code="unknown", name="UNKNOWN", language="ru", orientation=""), "none"


def weekday_of(name):
    name = name.lower()
    for k, v in WEEKDAYS.items():
        if name.startswith(k):
            return v
    return None


def julian_to_gregorian(d):
    # valid for 1900-02-28 .. 2100-02-28 (difference 13 days)
    return d + dt.timedelta(days=13)


def detect_date(pages):
    """Return dict(date_printed, date_greg, calendar, weekday_check, date_line)."""
    cands = []
    for pi, (pno, lines) in enumerate(pages[:2]):
        for li, line in enumerate(lines[:80] if pi == 0 else lines[:30]):
            for m in DATE_RE.finditer(line):
                wd, day, day2, mon, year = m.groups()
                try:
                    d = dt.date(int(year), MONTHS[[k for k in MONTHS if mon.lower().startswith(k)][0]], int(day))
                except (ValueError, IndexError):
                    continue
                score = 0
                if wd: score += 10
                if "№" in line: score += 4
                if pi == 0 and li < 25: score += 2
                if pi == 0: score += 1
                cands.append((score, -pi, -li, d, wd, day2, line.strip()))
    if not cands:
        return dict(date_printed="", date_greg="", calendar="unknown", weekday_check="", date_line="")
    cands.sort(reverse=True)
    _, _, _, d, wd, day2, line = cands[0]
    out = dict(date_printed=d.isoformat(), date_line=line[:120])
    if day2:                                             # "3 (16) февраля 1918"
        try:
            g = d.replace(day=int(day2))
            if int(day2) < d.day:                        # month rolled over
                g = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=int(day2))
            out.update(date_greg=g.isoformat(), calendar="julian(double-dated)", weekday_check="")
            return out
        except ValueError:
            pass
    jul_g = julian_to_gregorian(d)
    if wd:
        target = weekday_of(wd)
        if jul_g.weekday() == target and d.weekday() != target:
            out.update(date_greg=jul_g.isoformat(), calendar="julian", weekday_check="ok")
        elif d.weekday() == target and jul_g.weekday() != target:
            out.update(date_greg=d.isoformat(), calendar="gregorian", weekday_check="ok")
        else:
            cal, g = default_calendar(d)
            out.update(date_greg=g, calendar=cal, weekday_check="MISMATCH")
        return out
    cal, g = default_calendar(d)
    out.update(date_greg=g, calendar=cal, weekday_check="no weekday")
    return out


def default_calendar(d):
    if d < dt.date(1918, 2, 1):
        return "julian(assumed)", julian_to_gregorian(d).isoformat()
    if d >= dt.date(1918, 3, 1):
        return "gregorian(assumed)", d.isoformat()
    return "UNCERTAIN", ""


def detect_issue_no(pages, date_line):
    m = re.search(r"№\.?\s*(\d{1,4})", date_line or "")
    if m:
        return m.group(1)
    for line in (pages[0][1][:60] if pages else []):
        m = re.search(r"№\.?\s*(\d{1,4})", line)
        if m:
            return m.group(1)
    return ""


def detect_edition(pages):
    first = "\n".join(pages[0][1][:30]) if pages else ""
    m = re.search(r"(утренний|вечерний|экстренный)\s+выпуск", first, re.I)
    return m.group(1).lower() if m else ""


# ---------------------------------------------------------------------------
# 4. HYPHENATION LEXICON (built from the whole input so it adapts to the corpus)
# ---------------------------------------------------------------------------
def build_hyphen_lexicon(texts):
    lex = Counter()
    for t in texts:
        for w in re.findall(r"\b[^\W\d_]+-[^\W\d_]+\b", t):
            lex[w.lower()] += 1
    return lex


def join_lines(lines, hyph_lex, stats):
    """Join soft-wrapped lines of one paragraph block; returns list of paragraphs."""
    paras, cur = [], ""
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if not cur:
            cur = ln
            continue
        m = re.search(r"([^\W\d_]+)-$", cur)
        n = re.match(r"([^\W\d_]+)", ln)
        if m and n and ln[0].islower():                  # word broken at line end
            left, right = m.group(1), n.group(1)
            if f"{left}-{right}".lower() in hyph_lex:
                cur = cur + ln                           # keep real hyphen (социал-демократ)
            else:
                cur = cur[:-1] + ln                      # озна- / чения -> означения
                stats["dehyphenated"] += 1
        elif re.search(r"[.!?…»\"]$", cur) and re.match(r"[A-ZА-ЯЁ0-9«—\"„]", ln) and len(cur) < 70 \
                and not re.search(r"\b(г|гг|т|тов|ул|д|им|ст|р|к|см|вып)\.$", cur):
            # one-line-per-paragraph layout vs. short wrapped line: start a new paragraph
            paras.append(cur)
            cur = ln
        elif re.search(r"[.!?…»]$", cur) and re.match(r"[A-ZА-ЯЁ«—]", ln) and len(cur) >= 70:
            paras.append(cur)                            # long line ending a sentence = paragraph
            cur = ln
        else:
            cur = cur + " " + ln
    if cur:
        paras.append(cur)
    return paras


# ---------------------------------------------------------------------------
# 5. SEGMENTATION INTO ARTICLES
# ---------------------------------------------------------------------------
def is_running_head(line, np_name, pno):
    t = re.sub(r"[#*>\s]+", " ", line).strip(" .")
    if not t:
        return False
    if re.fullmatch(r"\d{1,2}", t):
        return True
    if re.fullmatch(r"№\.?\s*\d+", t):
        return True
    if pno > 1 and len(t) < 70 and DATE_RE.search(t) and "№" in t:
        return True
    if pno > 1 and len(t) < 60 and np_name != "UNKNOWN":
        if re.search(re.escape(np_name.split()[0][:6]), t, re.I):
            return True
    return False


def segment(pages, np_info, hyph_lex, stats):
    """Yield articles: dict(page, heading, paras, note, illegible, truncated)."""
    articles = []
    np_name = np_info["name"]

    def new_article(page, heading="", note=""):
        a = dict(page=page, heading=heading, note=note, blocks=[[]], illegible=0, truncated=0)
        articles.append(a)
        return a

    cur = None
    for pno, lines in pages:
        # drop running heads among the first non-empty lines of each page
        cleaned, seen = [], 0
        for line in lines:
            if line.strip() and seen < 4:
                seen += 1
                if is_running_head(line, np_name, pno) and not (pno == 1 and seen == 1 and False):
                    stats["running_heads_removed"] += 1
                    continue
            cleaned.append(line)
        lines = cleaned

        # continuation of the previous page's article?
        first = next((l.strip() for l in lines if l.strip() and not SEP_RE.match(l)), "")
        first_txt = re.sub(r"^[>*#\s]+", "", first)
        if cur is not None and first_txt and (first_txt.startswith("...") or first_txt.startswith("…")
                                              or first_txt[:1].islower()):
            cur["blocks"].append([])
            stats["page_continuations"] += 1
        else:
            cur = new_article(pno)
        last_was_heading = False

        for raw in lines:
            line = raw.rstrip()
            s = line.strip()
            if s.startswith("**Source") or s.startswith("**Model") or s.startswith("**Pages"):
                continue
            if SEP_RE.match(s):
                if any(b for b in cur["blocks"]) or cur["heading"]:
                    cur = new_article(pno)
                last_was_heading = False
                continue
            if TABLE_SEP_RE.match(s) and "|" in s:
                continue
            # blockquote marker
            s = re.sub(r"^(>\s?)+", "", s)
            hm = HEAD_RE.match(s)
            bare = strip_md_inline(s).strip()
            whole_bracket = re.fullmatch(r"\*{0,2}\[([^\]]{3,})\]\*{0,2}", s)
            if whole_bracket and not ILLEGIBLE_RE.fullmatch(s.strip("*")) and not TRUNC_RE.fullmatch(s.strip("*")):
                # editorial note added by the transcriber, e.g. [Некрологи]
                cur = new_article(pno, note=whole_bracket.group(1))
                last_was_heading = True
                continue
            if hm:
                htxt = strip_md_inline(hm.group(2)).strip()
                if not htxt:
                    continue
                has_body = any(any(l.strip() for l in b) for b in cur["blocks"])
                if last_was_heading or (not has_body and not cur["heading"]):
                    cur["heading"] = (cur["heading"] + " / " + htxt).strip(" /")
                else:
                    cur = new_article(pno, heading=htxt)
                last_was_heading = True
                continue
            if not s:                                     # blank line: paragraph break
                cur["blocks"].append([])
                continue
            last_was_heading = False
            if "|" in s:                                  # markdown table row
                s = re.sub(r"\s*\|\s*", " ; ", s).strip(" ;")
            cur["blocks"][-1].append(s)

    # turn blocks into paragraphs; drop paragraphs repeated within the issue
    # (overlapping column slices make Gemini transcribe some passages twice)
    out, seen_paras = [], set()
    for a in articles:
        paras = []
        for b in a["blocks"]:
            if not b:
                continue
            for p in join_lines([strip_md_inline(x) for x in b], hyph_lex, stats):
                p, ill, tr = clean_inline(p)
                a["illegible"] += ill
                a["truncated"] += tr
                if not word_count(p):
                    continue
                key = re.sub(r"[^\w]", "", p.lower())
                if len(key) >= 60:
                    if key in seen_paras or key[:120] in seen_paras:
                        stats["duplicate_paras_removed"] += 1
                        continue
                    seen_paras.add(key)
                    seen_paras.add(key[:120])
                paras.append(p)
        if paras:
            a["paras"] = paras
            out.append(a)
        elif a["heading"] and out:
            pass   # heading without text: dropped (usually slogan/rubric)
    return out


def clean_inline(p):
    ill = 0
    # words containing an illegible marker are removed entirely (fragments distort counts)
    def kill(m):
        nonlocal ill
        ill += 1
        return " "
    p, n_tr = TRUNC_RE.subn(" ", p)
    p = re.sub(r"\S*\[(?:нрзб\.?|неразб\.?|неразборчиво|\.\.\.|…)\]\S*", kill, p, flags=re.I)
    p = re.sub(r"\[([^\]]{1,40})\]", r"\1", p)        # transcriber restorations: К-[том] -> К-том
    p = normalise_quotes(p)
    p = re.sub(r"\s+", " ", p).strip()
    p = re.sub(r"\s+([,.;:!?])", r"\1", p)
    return p, ill, n_tr


def classify(a, pno, title_re=None):
    text = " ".join(a["paras"])
    head = (a["heading"] + " " + a["note"]).strip()
    n = max(word_count(text), 1)
    if pno == 1 and title_re and re.search(title_re, head, re.I) and n < 80:
        return "service"                                 # masthead block
    news = bool(NEWS_RE.search(text[:300])) or "письмо в редакцию" in head.lower()
    if SERVICE_RE.search(head + " " + text[:200]) and not news:
        return "service"
    if "некролог" in head.lower() or (OBIT_RE.search(text[:250]) and n < 150 and not news):
        return "obituary"
    if head and CLASSIFIED_HEAD_RE.search(head) and "известия" not in head.lower():
        return "ad"
    ad_hits = len(AD_WORDS.findall(text)) + 2 * len(PRICE_RE.findall(text))
    density = ad_hits / n
    if news:
        return "ad" if density > 0.12 else "text"
    avg_para = n / max(len(a["paras"]), 1)
    if n > 150:
        return "ad" if density > 0.07 else "text"
    if density > 0.05 or (density > 0.03 and avg_para < 60):
        return "ad"
    return "text"


# ---------------------------------------------------------------------------
# 6. MAIN
# ---------------------------------------------------------------------------
def load_overrides(path, key):
    if not path:
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r[key]: r for r in csv.DictReader(f, delimiter="\t") if r.get(key)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--out", default="ske_corpus")
    ap.add_argument("--issue-overrides")
    ap.add_argument("--type-overrides")
    ap.add_argument("--drop-types", default="")
    args = ap.parse_args()

    files = []
    for i in args.inputs:
        p = Path(i)
        files += sorted(p.rglob("*.md")) if p.is_dir() else [p]
    if not files:
        sys.exit("No .md files found.")

    out = Path(args.out)
    (out / "corpus").mkdir(parents=True, exist_ok=True)
    for old in (out / "corpus").glob("*.txt"):
        old.unlink()
    issue_fix = load_overrides(args.issue_overrides, "source_file")
    type_fix = {k: v["type"] for k, v in load_overrides(args.type_overrides, "article_id").items()}
    drop = {t.strip() for t in args.drop_types.split(",") if t.strip()}

    texts = {f: f.read_text(encoding="utf-8", errors="replace") for f in files}
    hyph_lex = build_hyphen_lexicon(texts.values())

    seen_hash, used_ids = {}, Counter()
    issue_rows, art_rows, warnings = [], [], []
    totals = Counter()

    for f in files:
        text = texts[f]
        h = hashlib.md5(re.sub(r"\s+", "", text).encode()).hexdigest()
        if h in seen_hash:
            warnings.append(f"DUPLICATE skipped: {f.name} == {seen_hash[h]}")
            continue
        seen_hash[h] = f.name

        stats = Counter()
        header, pages = read_pages(text)
        np_info, np_how = detect_newspaper(f, header, pages)
        date = detect_date(pages)
        issue_no = detect_issue_no(pages, date["date_line"])
        edition = detect_edition(pages)

        fix = issue_fix.get(f.name, {})
        if fix:
            for k in ("issue", "edition"):
                if fix.get(k):
                    issue_no = fix[k] if k == "issue" else issue_no
                    edition = fix[k] if k == "edition" else edition
            if fix.get("newspaper"):
                np_info = next((n for n in NEWSPAPERS if n["code"] == fix["newspaper"]), np_info)
            if fix.get("date"):
                cal = fix.get("calendar") or "julian"
                d = dt.date.fromisoformat(fix["date"])
                g = julian_to_gregorian(d) if cal.startswith("julian") else d
                date.update(date_printed=d.isoformat(), date_greg=g.isoformat(), calendar=cal + "(manual)",
                            weekday_check="manual")

        g = date["date_greg"]
        base = f"{np_info['code']}_{g or date['date_printed'] or 'nodate'}_{issue_no or 'x'}"
        if edition:
            base += f"_{edition[:4]}"
        used_ids[base] += 1
        doc_id = base if used_ids[base] == 1 else f"{base}_{used_ids[base]}"

        articles = segment(pages, np_info, hyph_lex, stats)

        doc_attrs = dict(
            id=doc_id, newspaper=np_info["name"], newspaper_code=np_info["code"],
            language=np_info["language"], orientation=np_info["orientation"],
            issue=issue_no, edition=edition,
            date=g, date_printed=date["date_printed"], calendar=date["calendar"],
            year=(g or date["date_printed"])[:4], month=(g or date["date_printed"])[:7],
            source_file=f.name)
        lines_out = ["<doc " + " ".join(f'{k}="{attr(v)}"' for k, v in doc_attrs.items()) + ">"]
        cur_page, n_words, n_art = None, Counter(), 0
        for ai, a in enumerate(articles, 1):
            aid = f"{doc_id}_a{ai:03d}"
            atype = type_fix.get(aid) or classify(a, a["page"], np_info.get("title_re"))
            words = sum(word_count(p) for p in a["paras"])
            art_rows.append(dict(article_id=aid, doc_id=doc_id, page=a["page"], type=atype,
                                 words=words, heading=a["heading"] or a["note"],
                                 illegible=a["illegible"], truncated=a["truncated"],
                                 start=a["paras"][0][:100]))
            n_words[atype] += words
            if atype in drop:
                continue
            if a["page"] != cur_page:
                if cur_page is not None:
                    lines_out.append("</page>")
                lines_out.append(f'<page n="{a["page"]}">')
                cur_page = a["page"]
            n_art += 1
            lines_out.append(
                f'<article id="{aid}" type="{atype}" heading="{attr(a["heading"])}" '
                f'note="{attr(a["note"])}" illegible="{a["illegible"]}" '
                f'truncated="{"yes" if a["truncated"] else "no"}">')
            for h in filter(None, a["heading"].split(" / ")):   # headlines are text too
                lines_out += ["<head>", html.escape(clean_inline(h)[0], quote=False), "</head>"]
            for p in a["paras"]:
                lines_out.append("<p>")
                lines_out.append(html.escape(p, quote=False))
                lines_out.append("</p>")
            lines_out.append("</article>")
        if cur_page is not None:
            lines_out.append("</page>")
        lines_out.append("</doc>")
        (out / "corpus" / f"{doc_id}.txt").write_text("\n".join(lines_out) + "\n", encoding="utf-8")

        row = dict(source_file=f.name, doc_id=doc_id, newspaper=np_info["name"], detected_by=np_how,
                   issue=issue_no, edition=edition, date_printed=date["date_printed"],
                   date_greg=g, calendar=date["calendar"], weekday_check=date["weekday_check"],
                   date_line=date["date_line"], pages=len(pages), articles=len(articles),
                   words_total=sum(n_words.values()),
                   **{f"words_{t}": n_words[t] for t in ("text", "ad", "obituary", "service")},
                   dehyphenated=stats["dehyphenated"],
                   duplicate_paras_removed=stats["duplicate_paras_removed"])
        issue_rows.append(row)
        totals.update(n_words)
        totals["issues"] += 1
        if np_info["code"] == "unknown":
            warnings.append(f"NEWSPAPER not recognised: {f.name} — add it to NEWSPAPERS")
        if not g:
            warnings.append(f"DATE missing/uncertain: {f.name} ({date['calendar']}) — fix via --issue-overrides")
        if date["weekday_check"] == "MISMATCH":
            warnings.append(f"WEEKDAY does not match date in either calendar: {f.name}: {date['date_line']}")
        if not issue_no:
            warnings.append(f"ISSUE NUMBER not found: {f.name}")

    def write_tsv(path, rows):
        if not rows:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter="\t")
            w.writeheader()
            w.writerows(rows)
    write_tsv(out / "issues.tsv", issue_rows)
    write_tsv(out / "articles.tsv", art_rows)

    with zipfile.ZipFile(out / "corpus.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted((out / "corpus").glob("*.txt")):
            z.write(p, p.name)

    tw = sum(v for k, v in totals.items() if k != "issues")
    rep = [f"Issues processed: {totals['issues']}", f"Words total: {tw:,}"]
    for t in ("text", "ad", "obituary", "service"):
        rep.append(f"  {t:9s}: {totals[t]:>10,}  ({100 * totals[t] / max(tw, 1):.1f}%)")
    if drop:
        rep.append(f"Dropped types: {', '.join(sorted(drop))}")
    rep.append("")
    rep += warnings or ["No warnings."]
    (out / "report.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    print(f"\nOutput in {out.resolve()}")


if __name__ == "__main__":
    main()