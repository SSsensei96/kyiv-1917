"""
Clean, stitch, and normalize 1917 Ukrainian orthography for "Народня Воля" (Kyiv).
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

ROOT_FOLDER = r"./data\downloader\downloads\Народна_воля\1917"
TRANSCRIBED_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")

API_KEY = ""
MODEL_ID = "gemini-2.5-flash"

MAX_CONCURRENT_CALLS = 8
client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# PROMPT
# ===========================================================================

RECONCILE_PROMPT = """You are an expert archivist and editor of early 20th-century Ukrainian periodicals.

Below is an OCR transcription of a single page from the 1917 Kyiv Ukrainian newspaper "Народня Воля".
It contains a page header and 4 vertical column strips (Column 1, Column 2, Column 3, Column 4).

Your task is to STITCH the reading flow and REMOVE ARCHAIC LETTERS while preserving authentic 1917 Ukrainian vocabulary and style.

1. Reconstruction & Reading Flow:
   - Integrate the Page Head (masthead, date line, issue number) at the very top.
   - Stitch text across columns: join sentences that start at the bottom of Column 1 and continue into Column 2, Column 3, and Column 4.
   - Delete all internal markers: '### Page head', '### Column 1', '### Column 2', '### Column 3', '### Column 4'.
   - Rejoin words hyphenated or broken across column borders.
   - Delete any duplicate sentences, stutters, or stray edge fragments.

2. Remove Archaic Orthography (DO NOT TRANSLATE OR MODERNIZE VOCABULARY):
   - In Ukrainian text:
     * Replace 'ѣ' with 'і' (e.g., 'хлѣбъ' -> 'хліб', 'дѣло' -> 'діло', 'вѣстникъ' -> 'вістник').
     * Remove silent word-final 'ъ' (e.g., 'народъ' -> 'народ', 'вінъ' -> 'він', 'въ' -> 'в').
     * Replace medial 'ъ' with an apostrophe where appropriate (e.g., 'зъїзд' -> 'з'їзд', 'объява' -> 'об'ява').
     * Replace 'ѳ' with 'ф'.
     * If pre-reform Russian ads/notices appear: replace ѣ->е, і->и, drop final ъ.
   - DO NOT translate into modern Russian or modern standard Ukrainian.
   - DO NOT alter historical or dialectal Ukrainian vocabulary, grammar, or word forms (e.g., KEEP 'Народня', 'соціялістичний', 'сьвято', 'катедра', 'руський', 'инший', 'в Київі').

3. Formatting:
   - Format article titles with '## ' and subheadings with '### '.
   - Keep dates, signatures, lists, and official announcements cleanly structured.
   - If a word is truly illegible, keep '[нрзб]'.
   - Output ONLY the clean Markdown text. Do NOT wrap the entire response in ```markdown code fences.

Raw page text:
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
    doc_header = parts[0]  # The initial # Issue title and metadata

    cleaned_output = [doc_header.strip()]

    # Collect tasks for all pages to process in parallel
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

    # Find all transcribed .md files that haven't been cleaned yet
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