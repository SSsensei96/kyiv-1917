#!/usr/bin/env python3
"""
clean_newspaper.py
------------------
Batch cleaner for pre-1918 Russian newspaper OCR transcriptions (DeepSeek API).

Pipeline per page:
  1. Deterministic strip of slice/column artefacts   (Python, zero hallucination risk)
  2. LLM pass: stitch + deduplicate + modernise orthography, with a continuation
     loop so output is never silently cut at max_tokens
  3. Deterministic audit: residual pre-reform chars, dropped numbers, dropped rare
     words, summarisation phrases, unsupported (hallucinated) sentences

Usage:
    python clean_newspaper.py -i input_dir --dry-run
    python clean_newspaper.py -i input_dir -o cleaned/ --api-key YOUR_DEEPSEEK_KEY
    python clean_newspaper.py -i cleaned/Issue_247_clean.md --audit-only \
        --source input_dir/Issue_247_transcribed.md
"""

import os
import re
import sys
import json
import time
import signal
import argparse
from pathlib import Path
from typing import List, Tuple, Dict, Optional

try:
    from openai import OpenAI, APIError, RateLimitError, AuthenticationError
except ImportError:
    OpenAI = None

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# --------------------------------------------------------------------------
# Pricing. VERIFY at https://platform.deepseek.com/api-docs/pricing before a
# large run - DeepSeek has repriced several times. Override with --price-*.
# --------------------------------------------------------------------------
PRICING_TABLE = {
    "deepseek-chat": {"in_miss": 0.27, "in_hit": 0.07, "out": 1.10},
    "deepseek-reasoner": {"in_miss": 0.55, "in_hit": 0.14, "out": 2.19},
}
DEFAULT_MODEL = "deepseek-chat"

# Pre-reform Cyrillic tokenises far worse than modern Russian: rare glyphs
# (ѣ і ѳ ѵ) and word-final ъ break BPE merges. 2.2 chars/token is optimistic;
# 1.6 is a safer planning figure. Calibrated automatically after each real run.
CHARS_PER_TOKEN = 1.6

MAX_OUT_TOKENS = 8192          # hard per-response cap for deepseek-chat
MAX_CONTINUATIONS = 6          # continuation calls allowed per page

SYSTEM_PROMPT = """Вы — текстолог, восстанавливающий цельный текст газетной страницы 1917 года («Киевлянинъ») из перекрывающихся OCR-срезов.

ЗАДАЧА (ровно три операции, ничего сверх них):

1. СШИВКА. Соединить разорванные предложения, абзацы, статьи, списки и таблицы в связный текст. Порядок материалов — как в источнике.

2. ДЕДУПЛИКАЦИЯ. Срезы (Part 1-6) перекрываются, поэтому фрагменты повторяются. Каждая статья, заметка, объявление, строка таблицы должны встречаться ровно один раз.
   ВАЖНО: перекрытие составляет лишь около 15-20% текста. Если вы удаляете больше — вы удаляете уникальный материал. Два похожих объявления или две похожие телеграммы — обычно РАЗНЫЕ тексты, а не дубликаты. Удаляйте только дословные повторы.
   КОНФЛИКТЫ OCR: один и тот же фрагмент в разных срезах может быть распознан по-разному (напр. «№ 770» и «№ 710», «Н. Я. Оглоблина» и «В. Я. Оглоблина»). Возьмите вариант из более раннего среза и добавьте сразу после него пометку `<!-- разночтение: 710 -->`. Не смешивайте варианты и не выбирайте «правдоподобный».

3. ОРФОГРАФИЯ. Дореформенная → современная:
   ѣ → е (ё только в закрытом списке: звёзды, гнёзда, сёдла, издёвка, надёванный, зёвывать, обрёл, приобрёл, цвёл, расцвёл);
   і, ѵ → и; ѳ → ф; ять в приставках и корнях — по современной норме;
   убрать «ъ» на конце слов; ер внутри слова (объ-, съ-) сохранить;
   без-/бес-, воз-/вос-, из-/ис-, раз-/рас- — по современным нормам;
   -аго/-яго → -ого/-его; -ыя/-ія (мн. ч. прилагательных) → -ые/-ие;
   ея → её; онѣ → они; однѣ → одни; -ыя/-ія в существительных → -ия (Россія → Россия).
   Имена, фамилии, топонимы, названия учреждений, суммы, даты, номера — переносить без изменений (только орфография).

ЗАПРЕЩЕНО:
— Сокращать, обобщать, «сворачивать» списки, биржевые таблицы, расписания, некрологи, мелкие объявления. Каждая строка — полностью. Никаких «...и другие объявления», «[далее список]», «[и т. д.]».
— Добавлять факты, продолжения, связки, заголовки, пояснения, которых нет в источнике.
— Исправлять фактические ошибки, опечатки, цифры и странные формулировки источника.
— Писать что-либо от себя: ни вступления, ни комментариев, ни завершающих фраз. Только текст газеты в Markdown.

Если фрагмент оборван в источнике и не продолжается ни в одном срезе — оставьте его оборванным и поставьте `...`.

ФОРМАТ: Markdown. Заголовки (`#`, `##`, `###`) — только те, что были в источнике. Некрологи и объявления — цитатами `>`, как в источнике.
"""

CONTINUE_INSTRUCTION = (
    "Продолжайте ровно с того символа, на котором обрыв. "
    "Не повторяйте уже выданное, не начинайте заново, не подводите итогов."
)

# --------------------------------------------------------------------------
# Deterministic artefact stripping (done in Python, not by the model)
# --------------------------------------------------------------------------
# Markers in the wild appear as bare lines, Markdown headings, bracketed, bolded,
# or any combination: "### --- Part 1/6 ---", "### Столбецъ 1", "## [Колонка 1]**",
# "**[Верхній лѣвый уголъ]****", "*Top Right (Text column):*"
_PRE = r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*"
_POST = r"[ \t]*\]?[ \t]*\**[ \t]*:?[ \t]*$"
_CYR = r"[а-яёѣіѳѵъь]"

ARTIFACT_PATTERNS = [
    (_PRE + r"-{2,3}[ \t]*Part[ \t]*\d+[ \t]*/[ \t]*\d+[ \t]*-{2,3}" + _POST,
     "part markers"),
    (_PRE + r"(?:Столбец|Столбецъ|Колонка|Колонна|Column)[ \t]*№?[ \t]*\d+" + _POST,
     "column markers (numeric)"),
    (_PRE + r"(?:Перв|Втор|Трет|Четв[её]рт|Пят|Шест|Седьм|Восьм)" + _CYR +
     r"*[ \t]+(?:колонка|колонки|столбец|столбецъ)" + _POST,
     "column markers (ordinal)"),
    (_PRE + r"(?:Лев|Прав|Верхн|Нижн|Средн)" + _CYR + r"*(?:[ \t]+" + _CYR +
     r"+)?[ \t]+(?:колонка|колонки|столбец|столбецъ|угол|уголъ|часть|сторона|половина)" +
     _CYR + r"*" + _POST,
     "corner/side markers"),
    (_PRE + r"\*?(?:Top|Bottom|Left|Right|Upper|Lower|Middle)[^\n]{0,60}"
     r"(?:column|Column|corner|Corner)[^\n]{0,20}\*?" + _POST,
     "english layout markers"),
    (_PRE + r"текст[ \t]+(?:обр[еѣ]зан|обрыва[ею]тся|прерыва[ею]тся|не[ \t]+читается)" +
     _CYR + r"*" + _POST,
     "ocr truncation notes"),
    (_PRE + r"(?:Correct\.?|Final check[^\n]*|Verified[^\n]*|Note:[^\n]*|OCR[^\n]{0,40})" + _POST,
     "ocr model chatter"),
]

# Lines that look like layout notes but no rule caught - reported, never deleted.
SUSPECT_RESIDUE = re.compile(r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[[^\]\n]{1,60}\][ \t]*\**[ \t]*$",
                             re.MULTILINE)
COMPILED_ARTIFACTS = [(re.compile(p, re.MULTILINE | re.IGNORECASE), name) for p, name in ARTIFACT_PATTERNS]

SUMMARISATION_PHRASES = [
    r"и\s+друг(?:ие|их)\s+объявлени",
    r"\[?\s*дал(?:ее|ьше)\s+(?:следует\s+)?(?:список|перечень|таблиц)",
    r"\[?\s*и\s+т\.?\s*д\.?\s*\]",
    r"\[?\s*аналогичн[а-яё]+\s+(?:объявлени|заметк|сообщени)",
    r"\(?\s*остальн[а-яё]+\s+(?:строк|пункт|объявлени)[а-яё]*\s+опущен",
    r"\[?\s*полный\s+список\s+опущен",
]
COMPILED_SUMMARISATION = [re.compile(p, re.IGNORECASE) for p in SUMMARISATION_PHRASES]

PRE_REFORM_CHARS = "ѣѢіІѳѲѵѴ"

SHUTDOWN = False


def sigint_handler(signum, frame):
    global SHUTDOWN
    if SHUTDOWN:
        print("\n[Прерывание] Повторный Ctrl+C — выхожу немедленно.")
        sys.exit(130)
    SHUTDOWN = True
    print("\n\n[Прерывание] Сохраняю прогресс в контрольную точку и останавливаюсь...")


signal.signal(signal.SIGINT, sigint_handler)


# --------------------------------------------------------------------------
# Text utilities
# --------------------------------------------------------------------------
def strip_artifacts(text: str) -> Tuple[str, Dict[str, int]]:
    """Remove slice/column/OCR-chatter lines deterministically."""
    counts: Dict[str, int] = {}
    for rx, name in COMPILED_ARTIFACTS:
        text, n = rx.subn("", text)
        if n:
            counts[name] = counts.get(name, 0) + n
    for m in SUSPECT_RESIDUE.finditer(text):
        key = f"НЕ РАСПОЗНАНО, оставлено как есть: {m.group(0).strip()}"
        counts[key] = counts.get(key, 0) + 1
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), counts


def split_pages(content: str) -> Tuple[str, List[Tuple[str, str]]]:
    """Split on '# Page N' headers (anchored). Returns (preamble, [(title, body)])."""
    rx = re.compile(r"^#\s*Page\s+(\d+)\s*$", re.MULTILINE)
    matches = list(rx.finditer(content))
    if not matches:
        return "", [("Page 1", content)]
    preamble = content[: matches[0].start()].strip()
    pages = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        pages.append((f"Page {m.group(1)}", content[m.end(): end]))
    return preamble, pages


def _case_like(src: str, out: str) -> str:
    if src.isupper() and len(src) > 1:
        return out.upper()
    if src[:1].isupper():
        return out[:1].upper() + out[1:]
    return out


# ѣ becomes ё in a small closed set of roots; everywhere else it becomes е.
YO_ROOTS = ["звѣзд", "гнѣзд", "сѣдл", "издѣвк", "надѣв", "обрѣл", "приобрѣл",
            "зѣвыв", "цвѣл", "расцвѣл", "вымѣл", "подмѣл", "медвѣд"]
_YO_RX = re.compile("|".join(YO_ROOTS), re.IGNORECASE)

# Prefixes that assimilate before voiceless consonants under modern rules.
VOICELESS = "кпстфхцчшщ"
PREFIXES = [("без", "бес"), ("воз", "вос"), ("из", "ис"),
            ("низ", "нис"), ("раз", "рас"), ("роз", "рос"), ("чрез", "чрес")]

WHOLE_WORDS = {"ея": "её", "онѣ": "они", "однѣ": "одни", "оне": "они"}

# -аго is a genitive adjective ending, except in these
AGO_KEEP = {"благо", "чикаго", "сантьяго", "лаго"}

# -ія is a noun ending (Россія→Россия) but an adjective plural after these stems
# (прежнія→прежние). Undecidable without a lexicon - reported, not guessed.
AMBIGUOUS_IYA = re.compile(r"\b\w*(?:н|к|г|х|ж|ш|ч|щ)ія\b", re.IGNORECASE)


def modernize(text: str) -> Tuple[str, set]:
    """Deterministic pre-reform → modern orthography. Returns (text, words to review)."""
    review = {w.group(0) for w in AMBIGUOUS_IYA.finditer(text)}

    # 1. whole-word forms, before the glyphs are translated away
    def _ww(m):
        return _case_like(m.group(0), WHOLE_WORDS[m.group(0).lower()])
    text = re.sub(r"\b(?:" + "|".join(WHOLE_WORDS) + r")\b", _ww, text, flags=re.IGNORECASE)

    # 2. ѣ → ё in the closed root list
    text = _YO_RX.sub(lambda m: _case_like(m.group(0), m.group(0).lower().replace("ѣ", "ё")), text)

    # 3. glyph translation
    text = text.translate(str.maketrans({"ѣ": "е", "Ѣ": "Е", "і": "и", "І": "И",
                                         "ѳ": "ф", "Ѳ": "Ф", "ѵ": "и", "Ѵ": "И"}))

    # 4. word-final hard sign (the ер inside объ-, съ- is kept)
    text = re.sub(r"[ъЪ](?![а-яёА-ЯЁ])", "", text)

    # 5. assimilating prefixes
    for old, new in PREFIXES:
        text = re.sub(r"\b" + old + r"(?=[" + VOICELESS + VOICELESS.upper() + r"])",
                      lambda m, n=new: _case_like(m.group(0), n), text, flags=re.IGNORECASE)

    # 6. adjective / pronoun endings
    def _ago(m):
        return m.group(0) if m.group(0).lower() in AGO_KEEP else _case_like(m.group(0), m.group(1) + "ого")
    text = re.sub(r"\b(\w{2,})аго\b", _ago, text)
    text = re.sub(r"\b(\w{2,})яго\b", lambda m: _case_like(m.group(0), m.group(1) + "его"), text)
    text = re.sub(r"\b(\w{3,})ыя\b", lambda m: _case_like(m.group(0), m.group(1) + "ые"), text)
    text = re.sub(r"\b(\w{2,})ыхъ\b", lambda m: _case_like(m.group(0), m.group(1) + "ых"), text)

    return text, review


def crude_modernize(text: str) -> str:
    """Normalisation used for source/output comparison in the audit."""
    return modernize(text)[0]


def stem_tokens(text: str) -> List[str]:
    """Tokenise to 5-char stems so ending reforms (-аго/-ого) don't break matching."""
    text = crude_modernize(text).lower()
    return [w[:5] for w in re.findall(r"[а-яё0-9]+", text) if len(w) > 1]


def ngrams(tokens: List[str], n: int = 6) -> set:
    return {tuple(tokens[i:i + n]) for i in range(max(0, len(tokens) - n + 1))}


def duplication_ratio(body: str) -> float:
    """Fraction of the page that is redundant across overlapping slices."""
    parts = [p for p in re.split(r"#{0,6}\s*-{2,3}\s*Part\s*\d+\s*/\s*\d+\s*-{2,3}", body) if len(p) > 50]
    if len(parts) < 2:
        return 0.0
    seen, total, unique = set(), 0, 0
    for p in parts:
        g = ngrams(stem_tokens(p), 5)
        total += len(g)
        unique += len(g - seen)
        seen |= g
    return 1.0 - (unique / total) if total else 0.0


def join_continuation(prev: str, nxt: str, max_overlap: int = 400) -> str:
    """Concatenate, removing any accidental repetition at the seam."""
    if not prev:
        return nxt
    window = prev[-max_overlap:]
    for size in range(min(len(window), len(nxt)), 20, -1):
        if window[-size:] == nxt[:size]:
            return prev + nxt[size:]
    sep = "" if prev.endswith(("\n", " ", "-")) or nxt.startswith((" ", "\n")) else ""
    return prev + sep + nxt


# --------------------------------------------------------------------------
# Cost accounting
# --------------------------------------------------------------------------
class CostTracker:
    def __init__(self, pricing: Dict[str, float]):
        self.p = pricing
        self.hit = self.miss = self.out = 0
        self.out_chars = 0

    def add(self, usage, out_text: str):
        if usage is None:
            return
        hit = getattr(usage, "prompt_cache_hit_tokens", None)
        miss = getattr(usage, "prompt_cache_miss_tokens", None)
        if hit is None or miss is None:
            miss, hit = getattr(usage, "prompt_tokens", 0), 0
        self.hit += hit or 0
        self.miss += miss or 0
        self.out += getattr(usage, "completion_tokens", 0) or 0
        self.out_chars += len(out_text)

    @property
    def usd(self) -> float:
        return (self.miss / 1e6 * self.p["in_miss"]
                + self.hit / 1e6 * self.p["in_hit"]
                + self.out / 1e6 * self.p["out"])

    def report(self) -> str:
        cpt = self.out_chars / self.out if self.out else 0
        return (f"Токены: вход {self.miss + self.hit:,} (кэш-хит {self.hit:,}), "
                f"выход {self.out:,}\nФактическая стоимость: ${self.usd:.3f}\n"
                f"Измерено символов на токен (выход): {cpt:.2f}")


# --------------------------------------------------------------------------
# API layer
# --------------------------------------------------------------------------
def stream_completion(client, model: str, messages: List[dict], temperature: float,
                      max_tokens: int) -> Tuple[str, str, object]:
    """Streamed call. Returns (text, finish_reason, usage)."""
    kwargs = dict(model=model, messages=messages, max_tokens=max_tokens,
                  stream=True, stream_options={"include_usage": True})
    if not model.endswith("reasoner"):
        kwargs["temperature"] = temperature

    text, finish, usage = [], None, None
    for chunk in client.chat.completions.create(**kwargs):
        if getattr(chunk, "usage", None):
            usage = chunk.usage
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        piece = getattr(delta, "content", None)
        if piece:
            text.append(piece)
        if chunk.choices[0].finish_reason:
            finish = chunk.choices[0].finish_reason
    return "".join(text), finish or "stop", usage


def call_with_retry(client, model: str, messages: List[dict], temperature: float,
                    max_tokens: int, label: str, tracker: CostTracker,
                    max_retries: int = 6) -> Tuple[str, str]:
    for attempt in range(1, max_retries + 1):
        if SHUTDOWN:
            raise KeyboardInterrupt
        try:
            text, finish, usage = stream_completion(client, model, messages, temperature, max_tokens)
            tracker.add(usage, text)
            if not text.strip():
                raise RuntimeError(f"пустой ответ ({label})")
            return text.strip(), finish
        except AuthenticationError as e:
            print(f"\n[Fatal] Неверный API-ключ: {e}")
            raise
        except RateLimitError as e:
            wait = min(attempt * 6, 60)
            print(f"\n[Rate limit] {label}: пауза {wait}s ({attempt}/{max_retries})")
            time.sleep(wait)
        except APIError as e:
            msg = str(e).lower()
            if any(k in msg for k in ("balance", "insufficient", "402")):
                print("\n" + "!" * 64)
                print("FATAL: недостаточно средств на балансе DeepSeek.")
                print("Все готовые страницы сохранены в .cache — пополните счёт и запустите ту же команду.")
                print("!" * 64)
                sys.exit(1)
            wait = min(attempt * 5, 45)
            print(f"\n[API error] {label}: {e} — повтор через {wait}s ({attempt}/{max_retries})")
            time.sleep(wait)
        except Exception as e:
            wait = min(attempt * 4, 30)
            print(f"\n[Error] {label}: {e} — повтор через {wait}s ({attempt}/{max_retries})")
            time.sleep(wait)
    raise RuntimeError(f"{label}: не удалось получить ответ за {max_retries} попыток")


def is_restart(existing: str, chunk: str) -> bool:
    """True if the model began the page again instead of resuming."""
    head = " ".join(stem_tokens(existing)[:25])
    new_head = " ".join(stem_tokens(chunk)[:25])
    if head and new_head and head == new_head:
        return True
    # or the chunk opens with material already seen well before the cut point
    probe = " ".join(stem_tokens(chunk)[:20])
    return bool(probe) and probe in " ".join(stem_tokens(existing)[:-40])


def process_page(client, model: str, page_title: str, page_body: str,
                 temperature: float, tracker: CostTracker, use_prefix: bool,
                 expected_chars: int = 0) -> Tuple[str, bool]:
    """Run the page through the model, continuing until the model stops naturally."""
    user_msg = (
        f"Фрагменты страницы ({page_title}) со всеми срезами и повторами. "
        f"Сшейте, уберите дословные повторы, переведите в современную орфографию, "
        f"передайте все таблицы и объявления без сокращений:\n\n{page_body}"
    )
    base = [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg}]

    text, finish = call_with_retry(client, model, base, temperature, MAX_OUT_TOKENS,
                                   page_title, tracker)
    rounds = 0
    while finish == "length" and rounds < MAX_CONTINUATIONS and not SHUTDOWN:
        rounds += 1
        label = f"{page_title} (продолжение {rounds})"
        print(f"\n  → {label}: ответ упёрся в лимит {MAX_OUT_TOKENS} токенов, дописываю")
        if use_prefix:
            msgs = base + [{"role": "assistant", "content": text, "prefix": True}]
        else:
            msgs = base + [{"role": "assistant", "content": text},
                           {"role": "user", "content": CONTINUE_INSTRUCTION}]
        try:
            chunk, finish = call_with_retry(client, model, msgs, temperature,
                                            MAX_OUT_TOKENS, label, tracker)
        except Exception as e:
            print(f"  [!] Продолжение не удалось ({e}). Текст останется обрезанным.")
            return text, False

        # A restart re-emits the page from the top. Appending it is what inflates
        # files to 500 KB while the real ending is never generated at all.
        if is_restart(text, chunk):
            if use_prefix:
                print("  [!] Модель начала страницу заново — перехожу на "
                      "многоходовой режим продолжения.")
                use_prefix = False
                continue
            print("  [!] Модель снова начала заново. Прекращаю продолжения, "
                  "чтобы не дублировать текст.")
            return text, False

        text = join_continuation(text, chunk)

        if expected_chars and len(text) > expected_chars * 1.35:
            print(f"  [!] Вывод превысил ожидаемый объём "
                  f"({len(text):,} > {int(expected_chars * 1.35):,} симв.). "
                  f"Останавливаю страницу — вероятен цикл повторов.")
            return text, False

    complete = finish != "length"
    if not complete:
        print(f"  [!] {page_title}: не удалось дописать за {MAX_CONTINUATIONS} продолжений — текст обрезан.")
    return text, complete


# --------------------------------------------------------------------------
# Audit
# --------------------------------------------------------------------------
def audit(source: str, output: str) -> List[str]:
    issues: List[str] = []
    src_clean, _ = strip_artifacts(source)

    left = [c for c in PRE_REFORM_CHARS if c in output]
    if left:
        n = sum(output.count(c) for c in left)
        issues.append(f"ОРФОГРАФИЯ: осталось {n} дореформенных знаков ({' '.join(left)})")

    if re.search(r"[ъЪ](?![а-яёА-ЯЁ])", output):
        n = len(re.findall(r"[ъЪ](?![а-яёА-ЯЁ])", output))
        issues.append(f"ОРФОГРАФИЯ: {n} слов оканчиваются на «ъ»")

    for rx, name in COMPILED_ARTIFACTS:
        if rx.search(output):
            issues.append(f"РАЗМЕТКА: в выводе остались {name}")

    for rx in COMPILED_SUMMARISATION:
        m = rx.search(output)
        if m:
            issues.append(f"СОКРАЩЕНИЕ: найдена обобщающая формулировка «{m.group(0).strip()}»")

    src_nums = set(re.findall(r"\d[\d\s.,/-]{0,12}\d|\d", src_clean))
    out_nums = set(re.findall(r"\d[\d\s.,/-]{0,12}\d|\d", output))
    missing = {n.strip() for n in src_nums} - {n.strip() for n in out_nums}
    missing = {n for n in missing if len(n) > 1}
    if missing:
        issues.append(f"ПОТЕРЯ ДАННЫХ: {len(missing)} чисел из источника отсутствуют в выводе "
                      f"(напр.: {', '.join(sorted(missing)[:12])})")

    src_words = set(stem_tokens(src_clean))
    out_words = set(stem_tokens(output))
    lost = {w for w in src_words - out_words if len(w) >= 5 and not w.isdigit()}
    if len(lost) > 12:
        issues.append(f"ПОТЕРЯ ТЕКСТА: {len(lost)} основ слов исчезли "
                      f"(напр.: {', '.join(sorted(lost)[:12])})")

    src_grams = ngrams(stem_tokens(src_clean), 6)
    unsupported = []
    for sent in re.split(r"(?<=[.!?])\s+|\n{2,}", output):
        toks = stem_tokens(sent)
        if len(toks) < 12:
            continue
        g = ngrams(toks, 6)
        if g and len(g & src_grams) / len(g) < 0.35:
            unsupported.append(sent.strip()[:110])
    if unsupported:
        issues.append(f"ВОЗМОЖНАЯ ГАЛЛЮЦИНАЦИЯ: {len(unsupported)} предложений не находят "
                      f"опоры в источнике:\n      - " + "\n      - ".join(unsupported[:5]))

    # Repeated blocks: checkpoint collisions and restarted continuations both
    # produce verbatim repeats that every other check happily ignores.
    blocks = [b.strip() for b in re.split(r"\n{2,}", output) if len(b.strip()) > 300]
    seen, repeats = set(), []
    for b in blocks:
        sig = " ".join(stem_tokens(b)[:40])
        if sig in seen:
            repeats.append(b[:100])
        seen.add(sig)
    if repeats:
        issues.append(f"ПОВТОР В ВЫВОДЕ: {len(repeats)} крупных блоков продублированы "
                      f"(напр.: «{repeats[0]}...»)")

    expected = len(src_clean) * (1 - duplication_ratio(source))
    if expected and len(output) > expected * 1.25:
        issues.append(f"ОБЪЁМ: вывод {len(output):,} симв. против ожидаемых ~{int(expected):,} "
                      f"({100 * len(output) / expected:.0f}%) — вероятно, текст продублирован")
    if expected and len(output) < expected * 0.75:
        issues.append(f"ОБЪЁМ: вывод {len(output):,} симв. против ожидаемых ~{int(expected):,} "
                      f"({100 * len(output) / expected:.0f}%) — вероятно, потерян материал")
    return issues


# --------------------------------------------------------------------------
# Dry run
# --------------------------------------------------------------------------
def dry_run(files: List[Path], model: str, pricing: Dict[str, float], cpt: float):
    print("\n" + "=" * 74)
    print(f"ОЦЕНКА ЗАТРАТ (модель: {model}, {cpt} симв./токен)")
    print("=" * 74)
    miss = hit = tot_out = 0.0
    pages_total = calls_total = 0
    sys_tok = len(SYSTEM_PROMPT) / 3.5

    for fp in files:
        content = fp.read_text(encoding="utf-8")
        _, pages = split_pages(content)
        risky, dups = [], []
        for title, body in pages:
            dup = duplication_ratio(body)      # measured BEFORE markers are stripped
            dups.append(dup)
            body, _ = strip_artifacts(body)
            in_tok = len(body) / cpt + sys_tok
            out_tok = (len(body) * (1 - dup)) / cpt
            calls = 1 + int(out_tok // MAX_OUT_TOKENS)
            # First call: full cache miss. Continuations resend an identical
            # prefix (system + page), so that part is a cache hit; only the
            # accumulated assistant text is billed as a miss.
            miss += in_tok + sum(min(out_tok, MAX_OUT_TOKENS * k) for k in range(1, calls))
            hit += in_tok * (calls - 1)
            tot_out += out_tok
            calls_total += calls
            pages_total += 1
            if calls > 1:
                risky.append(f"{title} (~{int(out_tok):,} ток. → {calls} вызова)")
        avg = sum(dups) / len(dups) * 100 if dups else 0
        print(f"\n{fp.name}: {len(pages)} стр., дублирование срезов ~{avg:.0f}%")
        if risky:
            print("  Превышают лимит 8192 токенов за один ответ, будут дописываться: "
                  + "; ".join(risky))

    cost = miss / 1e6 * pricing["in_miss"] + hit / 1e6 * pricing["in_hit"] + tot_out / 1e6 * pricing["out"]
    worst = (miss + hit) / 1e6 * pricing["in_miss"] + tot_out / 1e6 * pricing["out"]

    print("\n" + "-" * 74)
    print(f"Файлов: {len(files)}   Страниц: {pages_total}   Запросов к API: {calls_total}")
    print(f"Входных токенов:  ~{int(miss + hit):,} (из них кэш-хит ~{int(hit):,})")
    print(f"Выходных токенов: ~{int(tot_out):,}")
    print(f"Оценка стоимости: ${cost:.3f}   (худший случай без кэша: ${worst:.3f})")
    print("Цены зашиты в скрипт — сверьтесь с platform.deepseek.com или задайте --price-*")
    print("=" * 74 + "\n")


# --------------------------------------------------------------------------
# File processing
# --------------------------------------------------------------------------
def process_file(fp: Path, out_file: Path, cache_dir: Path, client, model: str,
                 temperature: float, delay: float, tracker: CostTracker,
                 use_prefix: bool, post_fix: bool = True,
                 budget: float = 0.0) -> Tuple[bool, int]:
    raw = fp.read_text(encoding="utf-8")
    preamble, pages = split_pages(raw)
    ckpt = cache_dir / f"{fp.stem}.checkpoint.json"

    cached: Dict[str, dict] = {}
    if ckpt.exists():
        try:
            cached = json.loads(ckpt.read_text(encoding="utf-8"))
        except Exception:
            cached = {}

    # Page titles are NOT unique - a number can repeat within one issue - so the
    # checkpoint is keyed by position. Migrate old title-keyed checkpoints only
    # when titles happen to be unique, otherwise discard rather than mix pages up.
    titles = [t for t, _ in pages]
    dupe_titles = {t for t in titles if titles.count(t) > 1}
    if cached and not any("|" in k for k in cached):
        if dupe_titles:
            print(f"  [!] Старый чекпоинт несовместим (повторяются номера страниц: "
                  f"{', '.join(sorted(dupe_titles))}) — страницы будут пересчитаны.")
            cached = {}
        else:
            cached = {f"{i:03d}|{t}": v for i, (t, _) in enumerate(pages)
                      for k, v in cached.items() if k == t}
    if dupe_titles:
        print(f"  [i] В файле повторяются номера страниц: {', '.join(sorted(dupe_titles))} "
              f"— обрабатываются как отдельные страницы.")

    out_parts, all_complete = [], True
    for idx, (title, body) in enumerate(pages):
        key = f"{idx:03d}|{title}"
        if SHUTDOWN:
            return False, -1
        if budget and tracker.usd >= budget:
            print(f"\n  [СТОП] Достигнут лимит бюджета ${budget:.2f}. "
                  f"Готовые страницы сохранены в контрольной точке.")
            return False, -1
        body, removed = strip_artifacts(body)
        if key in cached and cached[key].get("text") and cached[key].get("complete"):
            text = cached[key]["text"]
        else:
            if removed:
                print(f"\n  {title}: удалено служебных строк — "
                      + ", ".join(f"{k}: {v}" for k, v in removed.items()))
            expected_chars = int(len(body) * (1 - duplication_ratio(body)))
            text, complete = process_page(client, model, title, body, temperature,
                                          tracker, use_prefix, expected_chars)
            cached[key] = {"text": text, "complete": complete}
            ckpt.write_text(json.dumps(cached, ensure_ascii=False, indent=2), encoding="utf-8")
            all_complete &= complete
            if delay:
                time.sleep(delay)
        out_parts.append(f"# {title}\n\n{text}")

    doc = ((preamble + "\n\n") if preamble else "") + "\n\n---\n\n".join(out_parts) + "\n"

    # Deterministic safety net: the model's orthography compliance decays over long
    # verbatim output, so the rules engine sweeps whatever it missed. Idempotent.
    review: set = set()
    if post_fix:
        before = sum(doc.count(c) for c in PRE_REFORM_CHARS) + len(re.findall(r"[ъЪ](?![а-яёА-ЯЁ])", doc))
        doc, review = modernize(doc)
        if before:
            print(f"\n  Пост-обработка: исправлено {before:,} дореформенных написаний, "
                  f"пропущенных моделью")

    out_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_file.with_name(out_file.name + ".tmp")
    tmp.write_text(doc, encoding="utf-8")
    os.replace(tmp, out_file)          # atomic on POSIX and Windows

    if review:
        out_file.with_name(out_file.stem + ".review.txt").write_text(
            "Окончание -ія: прилагательное (-ие) или существительное (-ия)?\n"
            "Правилами не решается, оставлено как -ия. Проверьте вручную:\n\n"
            + "\n".join(sorted(review)) + "\n", encoding="utf-8")

    issues = audit(raw, doc)
    report = out_file.with_name(out_file.stem + ".audit.txt")
    if issues:
        report.write_text(f"{fp.name} → {out_file.name}\n\n" + "\n\n".join(f"[!] {i}" for i in issues)
                          + "\n", encoding="utf-8")
        print(f"\n  ПРОВЕРКА {out_file.name}: найдено проблем — {len(issues)} → {report.name}")
        for i in issues[:4]:
            print(f"     [!] {i.splitlines()[0]}")
    else:
        report.write_text(f"{fp.name} → {out_file.name}\n\nПроверка пройдена без замечаний.\n",
                          encoding="utf-8")
        print(f"\n  ПРОВЕРКА {out_file.name}: замечаний нет")

    if all_complete and not issues:
        ckpt.unlink(missing_ok=True)   # keep checkpoint whenever anything is off
    return True, len(issues)


def main():
    ap = argparse.ArgumentParser(description="Очистка дореформенных газетных OCR-транскрипций через DeepSeek.")
    ap.add_argument("-i", "--input", required=True, help="Файл .md или папка с .md")
    ap.add_argument("-o", "--output", help="Папка для результатов (по умолчанию ./cleaned_transcriptions/)")
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=list(PRICING_TABLE))
    ap.add_argument("--dry-run", action="store_true", help="Оценить объём и стоимость без вызовов API")
    ap.add_argument("--audit-only", action="store_true", help="Только проверить готовый результат")
    ap.add_argument("--source", help="Исходный файл для --audit-only")
    ap.add_argument("--skip-existing", action="store_true", help="Пропускать файлы с чистой проверкой")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--delay", type=float, default=0.0)
    ap.add_argument("--chars-per-token", type=float, default=CHARS_PER_TOKEN)
    ap.add_argument("--timeout", type=float, default=900.0)
    ap.add_argument("--budget", type=float, default=0.0,
                    help="Остановиться, когда фактические траты достигнут этой суммы (USD)")
    ap.add_argument("--manifest", default=None,
                    help="CSV-сводка по всем файлам прогона")
    ap.add_argument("--no-post-fix", action="store_true",
                    help="Не применять детерминированную орфографическую пост-обработку")
    ap.add_argument("--no-prefix", action="store_true",
                    help="Не использовать beta-режим prefix для продолжений")
    ap.add_argument("--price-in-miss", type=float)
    ap.add_argument("--price-in-hit", type=float)
    ap.add_argument("--price-out", type=float)
    ap.add_argument("--api-key")
    args = ap.parse_args()

    in_path = Path(args.input)
    if in_path.is_file():
        files = [in_path]
    elif in_path.is_dir():
        files = sorted(in_path.glob("*.md"))
    else:
        sys.exit(f"Ошибка: путь '{args.input}' не найден.")
    if not files:
        sys.exit("Файлы .md не найдены.")

    pricing = dict(PRICING_TABLE[args.model])
    for key, val in (("in_miss", args.price_in_miss), ("in_hit", args.price_in_hit),
                     ("out", args.price_out)):
        if val is not None:
            pricing[key] = val

    if args.audit_only:
        for fp in files:
            src = Path(args.source).read_text(encoding="utf-8") if args.source else fp.read_text(encoding="utf-8")
            issues = audit(src, fp.read_text(encoding="utf-8"))
            print(f"\n=== {fp.name} ===")
            print("\n".join(f"[!] {i}" for i in issues) if issues else "Замечаний нет.")
        return

    if args.dry_run:
        dry_run(files, args.model, pricing, args.chars_per_token)
        return

    if OpenAI is None:
        sys.exit("Установите зависимости: pip install openai")

    api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        sys.exit("Ошибка: нет API-ключа (--api-key или $DEEPSEEK_API_KEY).")

    use_prefix = not args.no_prefix
    client = OpenAI(api_key=api_key,
                    base_url="https://api.deepseek.com/beta" if use_prefix else "https://api.deepseek.com",
                    timeout=args.timeout)

    # -o may name a directory or a single .md file; resolve before creating anything
    single_out = None
    if in_path.is_file() and args.output and Path(args.output).suffix.lower() == ".md":
        single_out = Path(args.output)
        out_dir = single_out.parent if str(single_out.parent) else Path(".")
    else:
        out_dir = Path(args.output) if args.output else Path("./cleaned_transcriptions")
    cache_dir = out_dir / ".cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    tracker = CostTracker(pricing)
    manifest = []
    print(f"\nЗапуск: {len(files)} файл(ов), модель {args.model}, "
          f"продолжения {'через prefix' if use_prefix else 'многоходовые'}.\n")

    for fp in files:
        if SHUTDOWN:
            print("\nОстановлено. Запустите ту же команду для продолжения с контрольной точки.")
            break
        out_file = single_out or (out_dir / f"{fp.stem}_clean.md")
        audit_file = out_file.with_name(out_file.stem + ".audit.txt")
        if args.skip_existing and out_file.exists() and audit_file.exists() \
                and "без замечаний" in audit_file.read_text(encoding="utf-8"):
            print(f"Пропуск {fp.name} (готов и проверен).")
            continue
        print(f"\n=== {fp.name} ===")
        spent_before = tracker.usd
        try:
            ok, n_issues = process_file(fp, out_file, cache_dir, client, args.model,
                                        args.temperature, args.delay, tracker, use_prefix,
                                        not args.no_post_fix, args.budget)
            manifest.append((fp.name, "готов" if not n_issues else f"замечаний: {n_issues}",
                             round(tracker.usd - spent_before, 4)))
            if not ok:
                break
        except KeyboardInterrupt:
            print("\nОстановлено пользователем.")
            break
        except Exception as e:
            print(f"\n[Ошибка] {fp.name}: {e}")
            manifest.append((fp.name, f"ОШИБКА: {str(e)[:80]}", round(tracker.usd - spent_before, 4)))

    print("\n" + "-" * 60)
    print(tracker.report())
    bad = [m for m in manifest if m[1] != "готов"]
    print(f"Файлов обработано: {len(manifest)}, из них требуют внимания: {len(bad)}")
    for name, status, usd in bad[:20]:
        print(f"  {name}: {status}")
    if args.manifest:
        import csv as _csv
        with open(args.manifest, "w", newline="", encoding="utf-8-sig") as fh:
            w = _csv.writer(fh, delimiter=";")
            w.writerow(["файл", "статус", "usd"])
            w.writerows(manifest)
        print(f"Сводка: {args.manifest}")
    print("-" * 60)


if __name__ == "__main__":
    main()