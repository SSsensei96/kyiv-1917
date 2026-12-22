#!/usr/bin/env python3
"""
Fast, Multithreaded NBUV Newspaper Downloader.
"""

import argparse
import os
import re
import sys
import time
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, parse_qs, unquote

import requests
from requests.adapters import HTTPAdapter

BASE = "https://irbis-nbuv.gov.ua"
PDF_URL_TMPL = BASE + "/E_LIB/PDF/{doc_id}/{issue}.pdf"

# Direct reader URL for Doc ID 00007089
DEFAULT_URL = (
    "https://irbis-nbuv.gov.ua/cgi-bin/irbis_ir/cgiirbis_64.exe?"
    "Z21ID=&I21DBN=ELIB&P21DBN=ELIB&S21STN=1&S21REF=10&S21FMT=online_G&"
    "C21COM=S&S21CNR=20&S21P01=0&S21P02=0&S21P03=FF=&S21STR=00007089/26"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": BASE + "/",
}

print_lock = threading.Lock()


def safe_print(msg: str):
    with print_lock:
        print(msg)


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip()
    text = re.sub(r"[\s-]+", "_", text)
    return text[:60] or "newspaper"


def create_session(workers: int) -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(
        pool_connections=workers * 2,
        pool_maxsize=workers * 2,
        max_retries=3,
    )
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(HEADERS)
    return session


def get_doc_id(collection_url: str) -> str:
    qs = parse_qs(urlparse(collection_url).query)
    s21str = qs.get("S21STR", [""])[0]
    m = re.search(r"(\d+)", s21str)
    if not m:
        raise ValueError(f"Could not find a numeric document id in URL: {collection_url}")
    return m.group(1).zfill(8)


def extract_metadata(html: str, url: str) -> tuple[str, str]:
    title_raw = "newspaper"
    m_title = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m_title:
        title_raw = unquote(m_title.group(1)).strip()
        title_raw = re.sub(
            r"^Національна бібліотека України імені В\. І\. Вернадського\s*-\s*", "", title_raw
        )

    # Detect 4-digit year from title or URL
    year_match = re.search(r"\b(18\d\d|19\d\d|20\d\d)\b", title_raw + " " + url)
    year = year_match.group(1) if year_match else "1917"

    clean_title = re.sub(r"\b(18\d\d|19\d\d|20\d\d)\b", "", title_raw)
    slug_title = slugify(clean_title)

    return slug_title, year


def extract_issue_numbers(html: str, doc_id: str) -> list[int]:
    doc_id_short = str(int(doc_id))
    pattern = re.compile(rf"(?:{re.escape(doc_id)}|{re.escape(doc_id_short)})(?:%2F|/)(\d+)")
    matches = pattern.findall(html)
    return sorted(set(int(n) for n in matches))


def download_single_issue(
    session: requests.Session,
    doc_id: str,
    issue: int,
    out_dir: str,
    prefix: str,
    progress_info: dict,
) -> bool:
    issue_str = str(issue).zfill(2)
    url = PDF_URL_TMPL.format(doc_id=doc_id, issue=issue_str)
    filename = f"{prefix}_N{issue:03d}.pdf"
    out_path = os.path.join(out_dir, filename)

    # Fast skip if already present
    if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
        with progress_info["lock"]:
            progress_info["done"] += 1
            current = progress_info["done"]
            total = progress_info["total"]
        safe_print(f"[{current:03d}/{total:03d}] [SKIP] {filename} (already downloaded)")
        return True

    try:
        resp = session.get(url, timeout=35, stream=True)
        if resp.status_code == 404:
            safe_print(f"  [404]  Issue #{issue:02d} not found ({url})")
            return False
        resp.raise_for_status()

        first_bytes = next(resp.iter_content(chunk_size=4), b"")
        if first_bytes[:4] != b"%PDF" and "pdf" not in resp.headers.get("Content-Type", "").lower():
            safe_print(f"  [FAIL] Issue #{issue:02d} returned non-PDF format")
            return False

        tmp_path = out_path + ".part"
        total_bytes = len(first_bytes)
        with open(tmp_path, "wb") as f:
            f.write(first_bytes)
            for chunk in resp.iter_content(chunk_size=128 * 1024):
                f.write(chunk)
                total_bytes += len(chunk)

        os.replace(tmp_path, out_path)
        mb_size = total_bytes / (1024 * 1024)

        with progress_info["lock"]:
            progress_info["done"] += 1
            current = progress_info["done"]
            total = progress_info["total"]

        safe_print(f"[{current:03d}/{total:03d}] [ OK ] {filename} ({mb_size:.2f} MB)")
        return True

    except Exception as e:
        safe_print(f"  [FAIL] Issue #{issue:02d}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Fast parallel downloader for NBUV newspapers.")
    parser.add_argument("url", nargs="?", default=DEFAULT_URL, help="Newspaper collection URL.")
    parser.add_argument("-o", "--output", default="downloads", help="Output directory (default: 'downloads').")
    parser.add_argument("-w", "--workers", type=int, default=6, help="Parallel worker threads (default: 6).")
    args = parser.parse_args()

    session = create_session(args.workers)

    print("Fetching collection index...")
    try:
        resp = session.get(args.url, timeout=30)
        resp.raise_for_status()
        if resp.encoding is None or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "windows-1251"
        html = resp.text
    except Exception as e:
        print(f"Fatal error fetching URL: {e}", file=sys.stderr)
        sys.exit(1)

    doc_id = get_doc_id(args.url)
    title_slug, year = extract_metadata(html, args.url)

    target_dir = os.path.join(args.output, title_slug, year)
    os.makedirs(target_dir, exist_ok=True)
    file_prefix = f"{title_slug}_{year}"

    issues = extract_issue_numbers(html, doc_id)
    if not issues:
        print(f"No issue numbers found for Doc ID {doc_id} on the page.", file=sys.stderr)
        sys.exit(1)

    print("=" * 65)
    print(f"Newspaper:  {title_slug}")
    print(f"Year:       {year}")
    print(f"Doc ID:     {doc_id}")
    print(f"Issues:     {len(issues)} (from #{issues[0]:02d} to #{issues[-1]:02d})")
    print(f"Directory:  {target_dir}")
    print(f"Workers:    {args.workers}")
    print("=" * 65 + "\n")

    progress_info = {
        "done": 0,
        "total": len(issues),
        "lock": threading.Lock(),
    }

    start_time = time.time()
    ok_count = 0

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                download_single_issue,
                session,
                doc_id,
                issue,
                target_dir,
                file_prefix,
                progress_info,
            ): issue
            for issue in issues
        }

        for future in as_completed(futures):
            if future.result():
                ok_count += 1

    elapsed = time.time() - start_time
    print("\n" + "=" * 65)
    print(f"Done: {ok_count}/{len(issues)} files downloaded in {elapsed:.1f}s.")
    print(f"Saved to: {os.path.abspath(target_dir)}")
    print("=" * 65)


if __name__ == "__main__":
    main()