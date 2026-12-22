"""
Clean, stitch, and normalize orthography for "Нова Рада" (Kyiv, 1917).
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

ROOT_FOLDER = r"./data\downloader\downloads\Нова_рада_1917"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"

MAX_CONCURRENT_CALLS = 6
MAX_OUTPUT_TOKENS = 16384

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# PROMPT
# ===========================================================================

RECONCILE_PROMPT = """You are an expert historian, archivist, and editor of 1917 Ukrainian revolutionary newspapers.

Below is the raw OCR transcription of a single newspaper page from "Нова Рада" (Kyiv, 1917), consisting of 5 columns (some split into part 1 and part 2).

Your task is to STITCH the text into a clean, coherent reading flow and REMOVE ARCHAIC LETTERS while STRICTLY preserving authentic 1917 Ukrainian vocabulary and period grammar.

-----------------------------------------------------------------------------
1. RECONSTRUCTION & READING FLOW:
-----------------------------------------------------------------------------
- PAGE HEADER:
  * On Page 1, place the full Masthead / Page Header at the very top.
  * On subsequent pages, include the issue number and date line at the top, if present.
- MULTI-PART SLICE DEDUPLICATION:
  * Columns with multiple parts (e.g. 'Column 1 (part 1)' and 'Column 1 (part 2)') were sliced with a vertical overlap.
  * At the junction between part 1 and part 2, there are 2 to 5 DUPLICATED lines. DEDUPLICATE them seamlessly so the article reads continuously without repeating words.
- CROSS-COLUMN READING FLOW:
  * Join sentences and paragraphs that start at the bottom of one column and continue at the top of the next column.
  * Remove stray running heads (e.g. 'реда, 20 грудня 1917 року.', '№ 213.', '4') that were sliced from the top margins of inner columns.
- MULTI-COLUMN HEADERS & BANNERS:
  * Reconstruct banner headlines, wide announcements, and subscription notices that were sliced across multiple columns (e.g. the list of authors/contributors on Page 1).
- CLEANUP:
  * Remove all structural tags ('### Header', '### Column 1 (part 1)', '### Column 2', etc.).
  * Remove any '[TRUNCATED]' markers, repeat loops, and scanner noise.
  * Separate distinct articles with a single '---' horizontal rule.

-----------------------------------------------------------------------------
2. ORTHOGRAPHY (REMOVE PRE-REFORM LETTERS ONLY — DO NOT MODERNIZE VOCABULARY):
-----------------------------------------------------------------------------
- IN UKRAINIAN TEXT:
  * Replace 'ѣ' with 'і' (e.g., 'хлѣбъ' -> 'хліб', 'дѣло' -> 'діло', 'вѣра' -> 'віра', 'свѣтъ' -> 'світ').
  * Drop all silent word-final 'ъ' (e.g., 'робітникъ' -> 'робітник', 'вінъ' -> 'він', 'народъ' -> 'народ').
  * Replace medial 'ъ' with an apostrophe (e.g., 'зъїзд' -> 'з'їзд', 'объява' -> 'об'ява').
  * Replace 'ѳ' with 'ф' (e.g., 'Ѳедір' -> 'Федір').
  * In rare cases where pre-reform Russian letters (ѣ, ъ, ѳ, ѵ) were used in Ukrainian words due to mixed fonts, normalize to Ukrainian standard equivalents.
- IN PRE-1918 RUSSIAN TEXT (e.g., quotes from Petrograd, Russian telegrams, advertisements):
  * Replace ѣ -> е, і -> и, ѳ -> ф, and drop word-final ъ.
- STRICT PRESERVATION OF 1917 UKRAINIAN PERIOD VOCABULARY & SPELLING:
  * DO NOT modernize vocabulary, grammar, or word endings to 21st-century norms!
  * DO NOT translate to Russian or contemporary Ukrainian.
  * KEEP authentic 1917 period Ukrainian spelling exactly as printed:
    - 'соціялістичний', 'орґанізація', 'кляса', 'катедра', 'анексія'
    - 'инший', 'инакше'
    - 'ріжний', 'перемирря', 'сьвято'
    - 'людности', 'на Вкраїні', 'в Київі', 'декабря', 'салдацький'
    - 'ґ' and soft 'ль' ('робились', 'були-б')

-----------------------------------------------------------------------------
3. FORMATTING:
-----------------------------------------------------------------------------
- Use '## ' for main article titles.
- Use '### ' for section headers, subheadings, and official telegram datelines (e.g., '### ПЕТРОГРАД, 19.').
- Keep lists, numbered items ('1.', '2.'), and resolutions clear and structured.
- Keep '[нрзб]' for genuinely illegible text.
- Output ONLY the clean Markdown text. Do NOT wrap the entire response in ```markdown code fences.

Raw page transcription to process:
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

    # Split issue by '## Page <N>'
    parts = re.split(r"(## Page \d+.*?\n)", content)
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