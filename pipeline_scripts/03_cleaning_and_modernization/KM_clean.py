#!/usr/bin/env python3
"""
clean_kievskaya_mysl_deepseek.py
--------------------------------
Очистка, сшивка и перевод в современную орфографию газеты "Кіевская Мысль" (1917)
через DeepSeek API с использованием актуальной модели deepseek-flash.
"""

import os
import re
import sys
import time
import asyncio
import argparse
from pathlib import Path
from typing import List, Tuple

try:
    from openai import AsyncOpenAI, RateLimitError
except ImportError:
    print("Установите библиотеку openai: pip install openai")
    sys.exit(1)

# Конфигурация модели
MODEL_NAME = "deepseek-flash"
MAX_CONCURRENT_PAGES = 5  # Параллельные запросы к API
MAX_OUT_TOKENS = 8192
MAX_CONTINUATIONS = 3  # Число дозапросов, если страница превышает 8k токенов

SYSTEM_PROMPT = """Вы — профессиональный архивист и текстолог. Вы восстанавливаете цельный текст газетной страницы 1917 года («Киевская Мысль») из перекрывающихся OCR-срезов.

ВАША ЗАДАЧА:
1. СШИВКА И УДАЛЕНИЕ ДУБЛЕЙ:
   - Текст нарезан перекрывающимися кусками (Part 1-6). Текст, статьи, объявления и строки таблиц, повторенные на стыках срезов, сведите к ОДНОМУ экземпляру.
   - Соедините разорванные фразы на стыках колонок и срезов в единый связный текст.
   - Списки объявлений, некрологи, расписания, сводки с фронта передавайте ПОЛНОСТЬЮ. Любые сокращения вида «...и другие», «[список пропущен]» КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНЫ.
   - Если в срезах встречается зацикливание одного объявления (повтор десятки раз) — оставьте только одно вхождение.

2. ПЕРЕВОД В СОВРЕМЕННУЮ ОРФОГРАФИЮ:
   - ѣ → е (ё только в корнях: звёзды, гнёзда, сёдла, обрёл, цвёл);
   - і, ѵ → и; ѳ → ф;
   - Удалить немой «ъ» на конце слов (хлѣбъ → хлеб, былъ → был). Разделительный ъ (съезд, объявление) сохранить;
   - Приставки без-/бес-, воз-/вос-, из-/ис-, раз-/рас- — по современным нормам;
   - Окончания: -аго/-яго → -ого/-его; -ыя/-ія → -ые/-ие (в прилагательных);
   - Местоимения: ея → её, онѣ → они, однѣ → одни.
   - Имена собственные, фамилии, топонимы сохранять точно как в источнике (меняя только орфографию букв).
   - Если встречаются фрагменты на украинском языке (напр. приказы Рады, афиши) — сохранять их на украинском языке, убрав лишь дореформенные буквы.

3. ФОРМАТИРОВАНИЕ:
   - Чистый Markdown. Заголовки статей — ## или ###.
   - Никаких вводных слов, приветствий, рассуждений и мета-комментариев. Только очищенный текст газеты.
"""

CONTINUE_PROMPT = (
    "Продолжайте вывод строго с того места, на котором прервались. "
    "Не повторяйте уже написанный текст, не начинайте сначала."
)

# Очистка технического мусора перед отправкой в LLM (экономит входные токены)
ARTIFACT_PATTERNS = [
    r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*-{2,3}[ \t]*Part[ \t]*\d+[ \t]*/[ \t]*\d+[ \t]*-{2,3}[ \t]*\]?[ \t]*\**[ \t]*:?[ \t]*$",
    r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*(?:Столбец|Столбецъ|Колонка|Колонна|Column|Срез|Срезъ|Slice)[^\n]{0,30}\]?[ \t]*\**[ \t]*:?[ \t]*$",
    r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*(?:Лѣвая|Левая|Правая|Средняя|Верхняя|Нижняя)[^\n]{0,30}(?:колонка|сторона|часть)[^\n]{0,20}\]?[ \t]*\**[ \t]*:?[ \t]*$",
    r"^[ \t]*Ниже представлена транскрипц[^\n]{0,80}$",
    r"^[ \t]*Это транскрипц[^\n]{0,80}$",
    r"^[ \t]*\[?текст[ \t]+(?:обр[еѣ]зан|обрыва[ею]тся|прерыва[ею]тся)\]?[ \t]*$",
]
COMPILED_ARTIFACTS = [re.compile(p, re.MULTILINE | re.IGNORECASE) for p in ARTIFACT_PATTERNS]

PRE_REFORM_MAP = str.maketrans({
    "ѣ": "е", "Ѣ": "Е",
    "і": "и", "І": "И",
    "ѳ": "ф", "Ѳ": "Ф",
    "ѵ": "и", "Ѵ": "И"
})


def strip_artifacts(text: str) -> str:
    for rx in COMPILED_ARTIFACTS:
        text = rx.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def deterministic_modernize(text: str) -> str:
    """Страховочная подчистка на Python (исправляет то, что модель могла случайно пропустить)."""
    text = text.translate(PRE_REFORM_MAP)
    text = re.sub(r"[ъЪ](?![а-яёА-ЯЁ])", "", text)
    text = re.sub(r"\b(\w{2,})аго\b", r"\1ого", text)
    text = re.sub(r"\b(\w{2,})яго\b", r"\1его", text)
    text = re.sub(r"\b(\w{3,})ыя\b", r"\1ые", text)
    text = re.sub(r"\bея\b", "её", text)
    text = re.sub(r"\bЕя\b", "Её", text)
    text = re.sub(r"\bонѣ\b", "они", text)
    text = re.sub(r"\bОнѣ\b", "Они", text)
    return text


def split_pages(content: str) -> Tuple[str, List[Tuple[str, str]]]:
    """
    Разделяет документ по заголовкам страниц вида:
    # Page 1 (File: Page_001.jpg), ## Page 2, # Page 3 и т.д.
    """
    rx = re.compile(r"^#+\s*Page\s*(\d+)[^\n]*$", re.MULTILINE | re.IGNORECASE)
    matches = list(rx.finditer(content))
    if not matches:
        return "", [("Page 1", content)]

    preamble = content[: matches[0].start()].strip()
    pages = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        title = f"Page {m.group(1)}"
        body = content[m.end(): end].strip()
        pages.append((title, body))
    return preamble, pages


class UsageTracker:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.in_tokens = 0
        self.out_tokens = 0

    async def add(self, usage):
        if not usage:
            return
        async with self.lock:
            self.in_tokens += getattr(usage, "prompt_tokens", 0) or 0
            self.out_tokens += getattr(usage, "completion_tokens", 0) or 0


async def process_page_with_continuation(client: AsyncOpenAI, title: str, body: str, tracker: UsageTracker) -> str:
    cleaned_input = strip_artifacts(body)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",
         "content": f"Сшейте срезы страницы ({title}), удалите дубликаты и переведите в современную орфографию:\n\n{cleaned_input}"}
    ]

    full_text = ""
    for round_idx in range(MAX_CONTINUATIONS + 1):
        for attempt in range(4):
            try:
                # Отключаем thinking_mode, чтобы все токены уходили на полезный текст
                response = await client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=messages,
                    max_tokens=MAX_OUT_TOKENS,
                    temperature=0.1,
                    extra_body={"thinking": {"type": "disabled"}}
                )
                break
            except RateLimitError:
                await asyncio.sleep(4 * (attempt + 1))
            except Exception as e:
                if attempt == 3:
                    print(f"  [Ошибка API на {title}]: {e}")
                    return full_text or body
                await asyncio.sleep(2 * (attempt + 1))

        choice = response.choices[0]
        chunk = choice.message.content or ""
        await tracker.add(response.usage)

        full_text += chunk

        if choice.finish_reason == "length":
            print(f"  [{title}] Лимит 8K достигнут. Дописываю страницу ({round_idx + 1})...")
            messages.append({"role": "assistant", "content": chunk})
            messages.append({"role": "user", "content": CONTINUE_PROMPT})
        else:
            break

    return deterministic_modernize(full_text)


async def process_issue(fp: Path, out_file: Path, client: AsyncOpenAI, tracker: UsageTracker, sem: asyncio.Semaphore):
    async with sem:
        print(f"В работе: {fp.name}")
        try:
            raw = fp.read_text(encoding="utf-8")
        except Exception as e:
            print(f"Ошибка чтения {fp.name}: {e}")
            return

        preamble, pages = split_pages(raw)

        # Параллельная обработка страниц одного номера
        page_tasks = [
            process_page_with_continuation(client, title, body, tracker)
            for title, body in pages
        ]
        cleaned_bodies = await asyncio.gather(*page_tasks)

        out_parts = []
        for (title, _), body in zip(pages, cleaned_bodies):
            out_parts.append(f"# {title}\n\n{body}")

        doc = ((preamble + "\n\n") if preamble else "") + "\n\n---\n\n".join(out_parts) + "\n"
        out_file.write_text(doc, encoding="utf-8")
        print(f"  ✓ Сохранено: {out_file.name}")


async def main():
    parser = argparse.ArgumentParser(description="Очистка транскрипций через DeepSeek Flash")
    parser.add_argument("-i", "--input", required=True, help="Папка с транскрипциями (*_transcribed.md)")
    parser.add_argument("--api-key", default=None, help="API ключ DeepSeek")
    args = parser.parse_args()

    api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        sys.exit("Ошибка: укажите ключ через --api-key или переменную окружения DEEPSEEK_API_KEY.")

    in_dir = Path(args.input)
    if not in_dir.exists():
        sys.exit(f"Папка не найдена: {in_dir}")

    # Сканируем папку и отбираем только необработанные файлы
    all_files = sorted(in_dir.glob("*_transcribed.md"))
    files_to_process = []

    for fp in all_files:
        # Пропускаем файлы, которые сами являются очищенными
        if "_clean" in fp.name:
            continue
        out_file = fp.with_name(fp.stem + "_clean.md")
        # Пропускаем, если уже есть готовый результат
        if out_file.exists():
            continue
        files_to_process.append((fp, out_file))

    if not files_to_process:
        print("Все файлы в указанной папке уже очищены (*_clean.md найдены)!")
        return

    print(f"Найдено для обработки: {len(files_to_process)} номеров.")

    client = AsyncOpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    tracker = UsageTracker()
    sem = asyncio.Semaphore(MAX_CONCURRENT_PAGES)

    t0 = time.time()
    tasks = [process_issue(fp, out_file, client, tracker, sem) for fp, out_file in files_to_process]
    await asyncio.gather(*tasks)
    elapsed = time.time() - t0

    print("\n" + "=" * 60)
    print(f"Готово! Обработано номеров: {len(files_to_process)}")
    print(f"Время: {elapsed / 60:.1f} мин.")
    print(f"Входных токенов: {tracker.in_tokens:,}")
    print(f"Выходных токенов: {tracker.out_tokens:,}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())