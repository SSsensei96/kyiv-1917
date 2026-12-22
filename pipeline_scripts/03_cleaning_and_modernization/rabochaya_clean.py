"""
Clean, stitch, and normalize orthography for "Робітнича Газета" (Kyiv, 1917 — USDRP).
Reads *_transcribed.md files and outputs *_cleaned.md.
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

ROOT_FOLDER = r"./data\downloader\downloads\Робітнича_газета_центральнии_орган_Украінськоі_соціал_демокр\1917"
TRANSCRIBED_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"

MAX_CONCURRENT_CALLS = 8
client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# PROMPT
# ===========================================================================

RECONCILE_PROMPT = """You are an expert historian and editor of 1917 Ukrainian revolutionary periodicals.

Below is an OCR transcription of a single newspaper page from "Робітнича Газета" (Kyiv, 1917 — central organ of the Ukrainian Social-Democratic Labour Party).
It contains a Page head (on page 1) and 4 vertical columns (Column 1, Column 2, Column 3, Column 4).

Your task is to STITCH the reading flow and REMOVE ARCHAIC LETTERS while strictly preserving authentic 1917 Ukrainian vocabulary and style.

1. Reconstruction & Reading Flow:
   - On Page 1: Put the clean Page Head (newspaper title, issue number, date, subscription box) at the very top.
   - CRITICAL: At the tops of Column 1, 2, 3, and 4 on Page 1, there are shredded fragments of the masthead (e.g. '[ка] Соціяль-Демокр...', 'тична Робітниця', price snippets). DELETE these fragments completely so the body text starts cleanly.
   - Flow text smoothly across columns: join sentences that begin at the bottom of Column 1 and continue in Column 2, Column 3, and Column 4.
   - Reconstruct multi-column banner headlines, election appeals, and telegram sections that were split across strips.
   - Delete all internal column tags ('### Page head', '### Column 1', '### Column 2', '### Column 3', '### Column 4').
   - Remove any '[TRUNCATED]' markers, stray marginalia, duplicate lines, or repetition artifacts.

2. Orthography (REMOVE ARCHAIC LETTERS ONLY — DO NOT MODERNIZE VOCABULARY):
   - In Ukrainian text:
     * Replace 'ѣ' with 'і' (e.g., 'хлѣбъ' -> 'хліб', 'дѣло' -> 'діло', 'вѣра' -> 'віра').
     * Drop all silent word-final 'ъ' (e.g., 'робітникъ' -> 'робітник', 'въ' -> 'в', 'вінъ' -> 'він').
     * Replace medial 'ъ' with apostrophe (e.g., 'зъїзд' -> 'з'їзд', 'объява' -> 'об'ява').
     * Replace 'ѳ' with 'ф'.
   - In Russian notices/advertisements (if present): replace ѣ->е, і->и, ѳ->ф, drop final ъ.
   - STRICT PRESERVATION OF 1917 VOCABULARY & GRAMMAR:
     * DO NOT modernize vocabulary or grammar into 21st-century Ukrainian!
     * DO NOT translate to Russian or alter word forms.
     * KEEP authentic period Ukrainian words exactly as written: 'соціяль-демократичний', 'кляса', 'орґанізація', 'сьвято', 'инший', 'ріжний', 'людности', 'катедра', 'в Київі', 'декабря', 'салдацький'.

3. Formatting:
   - Format article titles with '## ' and sub-headlines/datelines with '### '.
   - Keep resolutions, numbered points ('1)', '2)'), and accounting/donation lists structured and readable.
   - If a word is truly illegible, keep '[нрзб]'.
   - Output ONLY the cleaned Markdown text. Do NOT wrap the entire output in ```markdown code fences.

Raw text to process:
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
                        temperature=0.0,
                        max_output_tokens=8192,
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

    print(f"Cleaning {os.path.basename(md_path)}...")
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Split by '## Page <number>'
    parts = re.split(r"(## Page \d+)", content)
    doc_header = parts[0]

    cleaned_output = [doc_header.strip()]

    # Collect tasks to process all pages of this issue in parallel
    page_tasks = []
    page_titles = []

    for i in range(1, len(parts), 2):
        page_title = parts[i].strip()
        page_body = parts[i + 1] if (i + 1) < len(parts) else ""
        page_titles.append(page_title)
        page_tasks.append(
            clean_page(
                page_body,
                f"{os.path.basename(md_path)} {page_title}",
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
# MAIN ENTRY POINT
# ===========================================================================

async def main():
    if not os.path.exists(TRANSCRIBED_FOLDER):
        print(f"Folder not found: {TRANSCRIBED_FOLDER}")
        return

    sem = asyncio.Semaphore(MAX_CONCURRENT_CALLS)

    files = sorted(
        [
            f for f in glob.glob(os.path.join(TRANSCRIBED_FOLDER, "*_transcribed.md"))
            if not f.endswith("_cleaned.md")
        ],
        key=lambda p: natural_sort_key(os.path.basename(p))
    )

    print(f"Found {len(files)} transcribed file(s) in {TRANSCRIBED_FOLDER}\n")

    for md_file in files:
        await process_file(md_file, sem)


if __name__ == "__main__":
    asyncio.run(main())