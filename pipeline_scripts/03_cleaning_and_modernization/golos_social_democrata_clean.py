import os
import re
import asyncio
import threading
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================
FOLDER = r"./data\downloader\golos_social_democrata_1917"
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"  # Highly capable for text editing & very cheap

MAX_CONCURRENT = 5
client = genai.Client(api_key=API_KEY)

# ===========================================================================
# RECONCILIATION & MODERNIZATION PROMPT
# ===========================================================================
RECONCILE_PROMPT = """You are an expert historian and editor of 1917 Russian newspapers.

Below is an OCR transcription of a single newspaper page, transcribed in columns (Column 1, Column 2, Column 3).

Your task is to produce a clean, publication-ready, MODERN RUSSIAN version of the page.

Instructions:
1. Reconstruct Reading Order & Flow:
   - Reconstruct the top masthead / newspaper title if it was fragmented across column headers.
   - Flow text across columns: join sentences that start at the bottom of Column 1 and continue in Column 2, etc.
   - Remove '### Column 1', '### Column 2', '### Column 3' markers.
   - Remove any duplicate sentences or accidental stutters.

2. Modernize Russian Orthography (1918 Spelling Reform):
   - Replace ѣ -> е, і -> и, ѳ -> ф, ѵ -> и.
   - Remove word-final 'ъ' (e.g. "миръ" -> "мир", "въ" -> "в").
   - Update prefixes: без/из/воз/низ/раз/через before voiceless consonants become бес/ис/вос/нис/рас/черес (e.g. "безполезный" -> "бесполезный", "изслѣдованіе" -> "исследование").
   - Update archaic endings (-аго/-яго -> -ого/-его, -ыя/-ія -> -ые/-ие).
   - Update archaic pronouns ("онѣ" -> "они", "ея" -> "её" or "ее", "однѣ" -> "одни").

3. Formatting:
   - Format headlines with Markdown (`##`, `###`).
   - Keep lists, financials, and donation reports clearly structured.
   - If a word is truly illegible, keep `[нрзб]`.
   - Output ONLY the cleaned Markdown text. Do not wrap in ```markdown code blocks.

Raw text to process:
{page_text}"""


async def reconcile_page(page_text, sem):
    async with sem:
        # Remove old diff blocks if any exist
        clean_input = re.sub(r"<details>.*?</details>", "", page_text, flags=re.DOTALL).strip()
        clean_input = re.sub(r"<!--.*?-->", "", clean_input).strip()

        resp = await client.aio.models.generate_content(
            model=MODEL_ID,
            contents=RECONCILE_PROMPT.format(page_text=clean_input),
            config=types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=8192,
            )
        )
        return resp.text.strip()


async def process_file(md_path, sem):
    out_path = md_path.replace(".md", "_cleaned.md")
    if os.path.exists(out_path):
        print(f"Skipping {os.path.basename(md_path)} (already cleaned)")
        return

    print(f"Processing {os.path.basename(md_path)}...")
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Split by pages
    pages = re.split(r"(## Page \d+ — `.*?`)", content)
    header = pages[0]

    cleaned_pages = [header]

    for i in range(1, len(pages), 2):
        page_title = pages[i]
        page_body = pages[i + 1] if (i + 1) < len(pages) else ""

        print(f"  Cleaning {page_title.strip()}...")
        cleaned_body = await reconcile_page(page_body, sem)
        cleaned_pages.append(f"\n{page_title}\n\n{cleaned_body}\n\n---\n")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("".join(cleaned_pages))
    print(f"✓ Saved: {os.path.basename(out_path)}")


async def main():
    sem = asyncio.Semaphore(MAX_CONCURRENT)
    files = [os.path.join(FOLDER, f) for f in os.listdir(FOLDER)
             if f.startswith("Issue_") and f.endswith(".md") and not f.endswith("_cleaned.md")]

    print(f"Found {len(files)} files to reconcile.\n")
    for f in files:
        await process_file(f, sem)


if __name__ == "__main__":
    asyncio.run(main())