import os
import re
import asyncio
from google import genai
from google.genai import types

API_KEY = os.environ.get("GEMINI_API_KEY", "API_KEY")
MODEL_ID = "gemini-3.7-flash"
FOLDER = r"./data\downloader\znamya_truda_1917"

client = genai.Client(api_key=API_KEY)

RECONCILE_PROMPT = """You are an expert editor of Russian historical documents.

Below is a raw OCR transcription of a 1917 newspaper page. vertical slicing caused some duplicate lines/stutters.

Tasks:
1. Remove all accidental duplicate/stuttered sentences from image seams.
2. Convert the text into clean, standard MODERN Russian orthography:
   - Replace ѣ with е, і with и, ѳ with ф, ѵ with и.
   - Remove word-final ъ.
   - Update prefixes (безполезный -> бесполезный, изслѣдованіе -> исследование).
   - Update endings (-аго/-яго -> -ого/-его, -ыя/-ія -> -ые/-ие).
   - Update archaic pronouns (онѣ -> они, ея -> её).
3. Preserve paragraph breaks and headings (##).
4. Output ONLY the modernized Russian text.

Raw text to clean:
{page_text}"""


async def reconcile_page(page_text, sem):
    async with sem:
        # Strip out the <details> diff box from the raw text
        clean_input = re.sub(r"<details>.*?</details>", "", page_text, flags=re.DOTALL).strip()
        clean_input = re.sub(r"<!--.*?-->", "", clean_input).strip()

        resp = await client.aio.models.generate_content(
            model=MODEL_ID,
            contents=RECONCILE_PROMPT.format(page_text=clean_input),
            config=types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=16384,
            )
        )
        return resp.text.strip()


async def process_file(md_path, sem):
    out_path = md_path.replace(".md", "_cleaned.md")
    if os.path.exists(out_path):
        print(f"Skipping {os.path.basename(md_path)} (already cleaned)")
        return

    print(f"Reconciling {os.path.basename(md_path)}...")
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
    print(f"Saved: {os.path.basename(out_path)}")


async def main():
    sem = asyncio.Semaphore(10)
    files = [os.path.join(FOLDER, f) for f in os.listdir(FOLDER)
             if f.startswith("Issue_") and f.endswith(".md") and not f.endswith("_cleaned.md")]

    print(f"Found {len(files)} files to reconcile.")
    for f in files:
        await process_file(f, sem)


if __name__ == "__main__":
    asyncio.run(main())