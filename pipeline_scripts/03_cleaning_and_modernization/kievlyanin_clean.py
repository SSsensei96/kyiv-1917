"""
Clean, stitch, and modernize orthography for "Кіевлянинъ" (Kyiv, 1917).
- Skips any file that already has a corresponding *_clean.md file.
- Deduplicates slice seams and modernizes pre-1918 Russian into modern Russian.
- Reads:  Issue_*_transcribed.md
- Writes: Issue_*_transcribed_clean.md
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

ROOT_DOWNLOADS = r"./data\downloader\downloads"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"

MAX_CONCURRENT_CALLS = 6
MAX_OUTPUT_TOKENS = 16384

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def get_target_folder():
    """Finds the Kievlyanin directory dynamically."""
    candidates = glob.glob(os.path.join(ROOT_DOWNLOADS, "*kievlyanin*")) + \
                 glob.glob(os.path.join(ROOT_DOWNLOADS, "*Киевлянин*"))
    if candidates:
        return candidates[0]
    return os.path.join(ROOT_DOWNLOADS, "Kievlyanin_1917")


# ===========================================================================
# PROMPT
# ===========================================================================

RECONCILE_PROMPT = """You are an expert archivist and editor of 1917 Russian historical press.

Below is the raw OCR transcription of a single newspaper page from the daily newspaper "Кіевлянинъ" (Kyiv, 1917), edited by V. V. Shulgin.
Because the page was scanned and sliced into overlapping sections, there are redundant/stuttering lines at the seams between slices ('### --- Part X/Y ---') and column tags (e.g. '[Колонка 1]', '[Верхній лѣвый блокъ]').

Your task is to STITCH the reading flow into a coherent whole, REMOVE DUPLICATE SLICES, and MODERNIZE the text into clean, standard contemporary Russian.

-----------------------------------------------------------------------------
1. RECONSTRUCTION & DEDUPLICATION:
-----------------------------------------------------------------------------
- PAGE HEADER:
  * On Page 1, place the full Masthead / Newspaper Header (title "КИЕВЛЯНИН", issue number, date, subscription rates) neatly at the top.
  * On other pages, preserve the page number, date line, and issue number.
- DEDUPLICATE OVERLAPS:
  * The raw text comes from overlapping slices ('Part 1/6', 'Part 2/6', etc.). Deduplicate all repeated paragraphs, phrases, and advertisements.
  * Connect sentences that begin at the end of one slice or column and continue in the next.
- STRIP METADATA & ARTIFACTS:
  * Delete all slice markers: '### --- Part 1/6 ---', '### --- Part 2/6 ---', etc.
  * Delete all column labels: '[Колонка 1]', '**[Колонка 2]****', '[Верхній лѣвый уголъ]', etc.
  * Delete any prompt echoing or OCR meta-text like 'Ниже представлена транскрипція...', 'Это транскрипція текста...', '[текст обрывается]'.
  * Separate distinct articles, notices, and telegram blocks with '---'.

-----------------------------------------------------------------------------
2. ORTHOGRAPHY (FULL 1918 RUSSIAN REFORM):
-----------------------------------------------------------------------------
- Standardize all pre-revolutionary Russian spelling into MODERN RUSSIAN:
  * Replace 'ѣ' with 'е' (хлѣбъ -> хлеб, дѣло -> дело, бѣлый -> белый).
  * Replace 'і' with 'и' (Кіевъ -> Киев, Россія -> Россия, міръ -> мир).
  * Replace 'ѳ' with 'ф' (Ѳедоръ -> Федор, орѳографія -> орфография).
  * Replace 'ѵ' with 'и' (мѵро -> миро).
  * Drop all silent word-final 'ъ' (городъ -> город, былъ -> был, нашъ -> наш).
  * Replace medial 'ъ' before vowels with standard modern usage (съѣздъ -> съезд, объединеніе -> объединение, изъятіе -> изъятие).
  * Modernize prefixes ending in з/с before voiceless consonants:
    - без- -> бес- (безполезный -> бесполезный, безплодный -> бесплодный)
    - из- -> ис- (изслѣдованіе -> исследование, изчезновеніе -> исчезновение)
    - раз-/роз- -> рас-/рос- (разсмотрѣніе -> рассмотрение, росписаніе -> расписание)
    - воз- -> вос- (возстановленіе -> восстановление, воззваніе -> воззвание)
    - чрез-/через- -> черес- (чрезмѣрный -> чрезмерный/чересчур)
  * Modernize adjective and participle endings:
    - -аго / -яго -> -ого / -его (краснаго -> красного, синяго -> синего)
    - -ыя / -ія -> -ые / -ие (русскія войска -> русские войска, новыя формы -> новые формы)
  * Modernize archaic pronouns:
    - ея -> её
    - онѣ -> они
    - однѣ / однѣхъ -> одни / одних
  * If the page contains occasional Ukrainian or Polish quotes/documents, preserve their authentic language while removing only obsolete pre-reform Cyrillic characters.

-----------------------------------------------------------------------------
3. FORMATTING:
-----------------------------------------------------------------------------
- Format main article titles with '## '.
- Format subheadings, section titles, and telegram datelines with '### ' (e.g. '### ПЕТРОГРАД, 25 сентября.').
- Format advertisements, theater playbills, and announcements clearly using Markdown quotes ('> ') or bullet lists.
- Keep tabular data (like price comparisons, stock quotes, or passenger train lists) formatted in clean Markdown tables.
- Return ONLY the modernized Markdown text. Do NOT wrap the entire output in ```markdown code fences.

Raw text of the page to process:
{page_text}"""


# ===========================================================================
# ASYNC CLEANING WORKER
# ===========================================================================

async def clean_page(page_text: str, page_tag: str, sem: asyncio.Semaphore) -> str:
    async with sem:
        clean_input = re.sub(r"<details>.*?</details>", "", page_text, flags=re.DOTALL)
        clean_input = re.sub(r"<!--.*?-->", "", clean_input).strip()

        for attempt in range(3):
            try:
                resp = await client.aio.models.generate_content(
                    model=MODEL_ID,
                    contents=RECONCILE_PROMPT.format(page_text=clean_input),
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
    # Matches your existing "_transcribed_clean.md" naming scheme
    out_path = md_path.replace("_transcribed.md", "_transcribed_clean.md")
    if out_path == md_path:
        out_path = md_path.replace(".md", "_clean.md")

    if os.path.exists(out_path):
        print(f"Skipping {os.path.basename(md_path)} (already cleaned)")
        return

    print(f"Processing {os.path.basename(md_path)}...")
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Split by '# Page <N>' or '## Page <N>'
    parts = re.split(r"(^#{1,2}\s*Page\s*\d+.*$)", content, flags=re.MULTILINE)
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

def discover_files(folder: str):
    """Discovers transcribed files that do not yet have a cleaned counterpart."""
    unprocessed = []
    for dirpath, _, filenames in os.walk(folder):
        for fname in filenames:
            # Only look at transcribed markdown files, ignore anything with _clean
            if fname.endswith(".md") and "_transcribed" in fname and "_clean" not in fname:
                full_path = os.path.join(dirpath, fname)
                out_path = full_path.replace("_transcribed.md", "_transcribed_clean.md")

                # Check if already cleaned
                if not os.path.exists(out_path):
                    unprocessed.append(full_path)

    unprocessed.sort(key=lambda p: natural_sort_key(os.path.basename(p)))
    return unprocessed


async def main():
    folder = get_target_folder()
    if not os.path.exists(folder):
        raise SystemExit(f"Target folder not found: {folder}")

    print(f"Scanning folder: {folder}")
    files_to_process = discover_files(folder)

    if not files_to_process:
        print("All transcribed issues have already been cleaned! Nothing to do.")
        return

    print(f"Found {len(files_to_process)} uncleaned issue(s) to process.\n")
    sem = asyncio.Semaphore(MAX_CONCURRENT_CALLS)

    for md_file in files_to_process:
        await process_file(md_file, sem)


if __name__ == "__main__":
    asyncio.run(main())