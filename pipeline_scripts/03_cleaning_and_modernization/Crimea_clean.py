"""
Clean, stitch, and normalize orthography for "Крымъ" (Simferopol, 1918).
Reads Issue_*_transcribed.md files and outputs Issue_*_cleaned.md.
"""

import os
import re
import glob
import asyncio
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\downloader\downloads\Крым_Общественно_политическая_и_литературная_газета\1918"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"  # or "gemini-3.7-flash"

MAX_CONCURRENT_CALLS = 6
MAX_OUTPUT_TOKENS = 16384

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# PROMPT
# ===========================================================================

RECONCILE_PROMPT = """Вы — профессиональный историк-архивист, текстолог и редактор дореволюционной периодики.

Ниже представлена сырая построчная транскрипция одной газетной страницы симферопольской газеты «Крымъ» (1918 год), состоящая из 6 колонок (некоторые разбиты на часть 1 и часть 2 из-за высоты страницы).

ВАША ЗАДАЧА:
Сшить срезы в единый связный текст страницы, устранить дублирование строк на стыках срезов и перевести текст в СОВРЕМЕННУЮ РУССКУЮ ОРФОГРАФИЮ. Передайте весь текст ПОЛНОСТЬЮ, без сокращений.

-----------------------------------------------------------------------------
1. СШИВКА И УСТРАНЕНИЕ ПОВТОРОВ (DEDUPLICATION):
-----------------------------------------------------------------------------
- ЗАГОЛОВОК СТРАНИЦЫ (HEADER / ШАПКА):
  * На Странице 1 разместите шапку газеты («Крымъ», дата, номер, цена, подписка, адрес редакции) в самом верху.
  * На последующих страницах укажите номер, название и дату вверху одной строкой.
- СШИВКА СРЕЗОВ КОЛОНОК:
  * Колонки с несколькими частями ('часть 1' и 'часть 2') нарезались с перекрытием в 2–5 строк.
  * Найдите место перекрытия и сведите повторяющиеся строки к ОДНОМУ связному предложению, чтобы текст не двоился.
- ЧТЕНИЕ ПО КОЛОНКАМ И ШИРОКИЕ БЛОКИ:
  * На Странице 1 объявления слева («Columns 1-2 (Объявленія)») идут единым широким блоком. Сохраните структуру объявлений («Типографія Миллетъ», торговые дома, врачи и т.д.).
  * На Странице 2 нижние статьи (фельетоны, подвал) аккуратно сведите в последовательный связный текст по их заголовкам.
  * Соединяйте разорванные слова и предложения, переходящие из одной колонки в другую.
- ОЧИСТКА:
  * Удалите все технические теги разметки ('### Header', '### Column 1', '### Columns 1-2 (Объявленія) (часть 1)', 'часть 2' и т.п.).
  * Удалите служебные маркеры сканирования, случайный мусор и зацикливания.
  * Отделяйте смысловые статьи и заметки одинарной горизонтальной линией '---'.

-----------------------------------------------------------------------------
2. ПЕРЕВОД В СОВРЕМЕННУЮ ОРФОГРАФИЮ (MODERN RUSSIAN):
-----------------------------------------------------------------------------
- Буквы дореформенного алфавита:
  * ѣ → е (букву «ё» ставьте только там, где она нормативна: звёзды, сёдла, обрёл, всё, ещё).
  * і, ѵ → и; ѳ → ф.
  * Удалите немой конечный «ъ» (Крымъ → Крым, городъ → город, банкъ → банк, былъ → был, отъ → от).
  * Сохраните разделительный «ъ» внутри слов (съезд, объявление, отъезд, разъяснение).
- Приставки и окончания по современным нормам:
  * Приставки на з-/с- по глухости/звонкости следующего согласного: без-/бес-, из-/ис-, раз-/рас-, воз-/вос- (бесполезный, расписание, воспрещается).
  * Окончания прилагательных и причастий: -аго/-яго → -ого/-его (новаго → нового, русскаго → русского); -ыя/-ія → -ые/-ие (разныя → разные, военныя → военные).
  * Местоимения: ея → её, онѣ → они, однѣ → одни.
- ИМЕНА СОБСТВЕННЫЕ, ТОПОНИМЫ И ТЕРМИНЫ:
  * Сохраняйте исторические имена, крымскотатарские фамилии и топонимы строго в аутентичном виде (Симферополь, Карасубазар, Бахчисарай, Ялта, Джанкой, Севастополь, Курултай, Меджлис, Джафер Сейдамет, Сулькевич, Скоропадский, Деникин).
- АРАБСКАЯ ВЯЗЬ:
  * Если в объявлении или шапке стоит маркер [Текст арабской вязью] или [Арабская вязь] — оставьте его в тексте как [Текст арабской вязью]. Не выдумывайте текст вместо него.
- ЦИТАТЫ И ФРАГМЕНТЫ НА УКРАИНСКОМ ЯЗЫКЕ:
  * Официальные документы украинской власти (грамоты гетмана, приказы) оставляйте на украинском языке, лишь устранив русскую дореформенную графику.

-----------------------------------------------------------------------------
3. ФОРМАТИРОВАНИЕ:
-----------------------------------------------------------------------------
- Заголовки крупных разделов и статей оформляйте через '## '.
- Подзаголовки, телеграфные локации ('### ПЕТРОГРАДЪ.', '### КІЕВЪ.') оформляйте через '### '.
- Списки, списки цен, объявлений и постановлений передавайте ПОЛНОСТЬЮ. Ничего не сокращайте и не пропускайте.
- Сохраняйте '[нрзб]' для действительно неразборчивых фрагментов.
- Выведите ТОЛЬКО чистый Markdown-текст без внешних тройных кавычек ```markdown.

Транскрипция страницы для обработки:
{page_text}"""


# ===========================================================================
# ASYNC CLEANING WORKER
# ===========================================================================

async def clean_page(page_text: str, page_tag: str, sem: asyncio.Semaphore) -> str:
    async with sem:
        for attempt in range(3):
            try:
                resp = await client.aio.models.generate_content(
                    model=MODEL_ID,
                    contents=RECONCILE_PROMPT.format(page_text=page_text),
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        max_output_tokens=MAX_OUTPUT_TOKENS,
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                    )
                )
                return resp.text.strip()
            except Exception as e:
                wait = (attempt + 1) * 3
                print(f"  [retry {attempt + 1}/3] {page_tag}: {e} (waiting {wait}s)")
                await asyncio.sleep(wait)

    return f"[ERROR: Failed to clean {page_tag}]\n\n{page_text}"


# ===========================================================================
# FILE PROCESSOR
# ===========================================================================

async def process_file(md_path: str, sem: asyncio.Semaphore):
    out_path = md_path.replace("_transcribed.md", "_cleaned.md")
    if os.path.exists(out_path):
        print(f"Skipping {os.path.basename(md_path)} (already cleaned)")
        return

    print(f"Processing {os.path.basename(md_path)}...")
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Split issue by '## Страница <N>' or '## Page <N>'
    parts = re.split(r"(## (?:Страница|Page) \d+.*?\n)", content)
    doc_header = parts[0].strip()

    cleaned_output = [f"{doc_header}\n\n---\n"]

    page_tasks = []
    page_titles = []

    for i in range(1, len(parts), 2):
        page_title_line = parts[i].strip()
        page_body = parts[i + 1] if (i + 1) < len(parts) else ""

        page_titles.append(page_title_line)
        page_tasks.append(
            clean_page(
                page_body,
                f"{os.path.basename(md_path)} {page_title_line}",
                sem
            )
        )

    cleaned_bodies = await asyncio.gather(*page_tasks)

    for title, body in zip(page_titles, cleaned_bodies):
        cleaned_output.append(f"\n\n{title}\n\n{body}\n\n---")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("".join(cleaned_output))

    print(f"✓ Saved: {os.path.basename(out_path)}\n")


# ===========================================================================
# DISCOVERY & ENTRY POINT
# ===========================================================================

def discover_transcribed_files(root: str):
    found = []
    for dirpath, _, filenames in os.walk(root):
        for fname in filenames:
            if fname.endswith("_transcribed.md") and not fname.endswith("_cleaned.md"):
                found.append(os.path.join(dirpath, fname))
    found.sort(key=lambda p: natural_sort_key(os.path.basename(p)))
    return found


async def main():
    if not os.path.exists(ROOT_FOLDER):
        raise SystemExit(f"Folder not found: {ROOT_FOLDER}")

    sem = asyncio.Semaphore(MAX_CONCURRENT_CALLS)
    files = discover_transcribed_files(ROOT_FOLDER)

    if not files:
        print(f"No *_transcribed.md files found in {ROOT_FOLDER}")
        return

    print(f"Found {len(files)} file(s) to clean in {ROOT_FOLDER}\n")

    for md_file in files:
        await process_file(md_file, sem)


if __name__ == "__main__":
    asyncio.run(main())