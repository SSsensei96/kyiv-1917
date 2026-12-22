#!/usr/bin/env python3
"""
download_newspaper.py

Downloads all issues of the newspaper collection at:
    https://newspapers.historyrussia.org/ru/nodes/66589-1917
(e.g., https://newspapers.historyrussia.org/ru/nodes/66590-1-1917)

Pages are downloaded in full high resolution directly from the zoom endpoint:
    https://newspapers.historyrussia.org/pages/{page_id}/zooms/8

USAGE:
    pip install requests beautifulsoup4 pillow

    python download_newspaper.py                        # Download entire 1917 collection
    python download_newspaper.py --limit 3 -v            # Download only first 3 issues (test)
    python download_newspaper.py --output ./my_folder    # Custom output directory
    python download_newspaper.py --zoom 8                # Set zoom level (default: 8)
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://newspapers.historyrussia.org"
DEFAULT_COLLECTION_URL = f"{BASE_URL}/ru/nodes/66589-1917"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
    "inforost-newspaper-downloader/3.3 (archival research)"
)


@dataclass
class Issue:
    number: int
    year: str
    url: str


def build_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "ru,en;q=0.9",
    })
    adapter = requests.adapters.HTTPAdapter(max_retries=4, pool_connections=20, pool_maxsize=20)
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s


# ----------------------------------------------------------------------------
# 1. Collection & Issue Discovery
# ----------------------------------------------------------------------------

def extract_issue_info(href: str, text: str, default_year: str = "1917") -> tuple[int, str] | None:
    # 1. Match slug: /ru/nodes/66590-1-1917
    m = re.search(r"/ru/nodes/\d+-(\d+)-(\d{4})", href)
    if m:
        return int(m.group(1)), m.group(2)

    # 2. Match text: "№ 1 (1917)", "1 / 1917", "№ 1", "1"
    m = re.search(r"№?\s*(\d+)\s*(?:/|\(|\b)\s*(\d{4})?", text)
    if m:
        num = int(m.group(1))
        yr = m.group(2) or default_year
        return num, yr

    # 3. Match slug with number only: /ru/nodes/66590-1
    m = re.search(r"/ru/nodes/\d+-(\d+)", href)
    if m:
        return int(m.group(1)), default_year

    return None


def detect_collection_title(soup: BeautifulSoup, fallback: str = "newspaper_1917") -> str:
    h1 = soup.find("h1")
    if h1:
        t = h1.get_text(strip=True)
        if t:
            clean = re.sub(r'[\\/*?:"<>|]', "", t).strip()
            clean = re.sub(r"\s+", "_", clean)
            return clean[:60]
    return fallback


def parse_issue_list(session: requests.Session, collection_url: str) -> tuple[list[Issue], str]:
    issues: list[Issue] = []
    seen_urls: set[str] = set()
    current_url: str | None = collection_url
    collection_title = "newspaper_1917"

    m_yr = re.search(r"\b(19\d\d|18\d\d|20\d\d)\b", collection_url)
    default_year = m_yr.group(1) if m_yr else "1917"

    first_page = True

    while current_url:
        logging.info("Fetching issue list page: %s", current_url)
        resp = session.get(current_url, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        if first_page:
            collection_title = detect_collection_title(soup, fallback="newspaper_1917")
            first_page = False

        for a in soup.find_all("a", href=True):
            href = urljoin(BASE_URL, a["href"])
            if "/ru/nodes/" not in href or href.rstrip("/") == collection_url.rstrip("/"):
                continue

            text = a.get_text(" ", strip=True)
            info = extract_issue_info(href, text, default_year=default_year)
            if not info:
                continue

            num, yr = info
            clean_url = href.split("#")[0].split("?")[0]
            if clean_url in seen_urls:
                continue

            seen_urls.add(clean_url)
            issues.append(Issue(number=num, year=yr, url=clean_url))

        # Pagination handling
        next_link = (
            soup.find("a", attrs={"rel": "next"})
            or soup.select_one(".pagination .next a")
            or soup.select_one("li.next a")
            or soup.find("a", string=re.compile(r"^(Далее|Следующая|»|>|Вперед)\s*$", re.IGNORECASE))
        )
        if next_link and next_link.get("href"):
            current_url = urljoin(BASE_URL, next_link["href"])
            if current_url in seen_urls:
                break
        else:
            current_url = None

    issues.sort(key=lambda i: i.number)
    logging.info("Found %d issues in collection '%s'.", len(issues), collection_title)
    return issues, collection_title


# ----------------------------------------------------------------------------
# 2. Page ID Extraction & High-Res Zoom Downloader
# ----------------------------------------------------------------------------

def extract_page_ids_from_html(html: str) -> list[int]:
    """Extract ordered unique page IDs from issue HTML."""
    page_ids: list[int] = []

    def add_id(pid: int):
        if pid not in page_ids:
            page_ids.append(pid)

    # 1. Matches /pages/{id}/zooms/
    for m in re.finditer(r"/pages/(\d+)/zooms/", html):
        add_id(int(m.group(1)))

    # 2. Matches data-page-id="..." or data-id="..."
    for m in re.finditer(r'data-(?:page-)?id=["\'](\d+)["\']', html):
        add_id(int(m.group(1)))

    # 3. Matches /system/pages/{000/148/65} partitions and converts to ID
    for m in re.finditer(r'/system/pages/(\d+/\d+/\d+)', html):
        part_str = m.group(1).replace("/", "")
        add_id(int(part_str))

    return page_ids


def download_page_zoom(
    session: requests.Session,
    page_id: int,
    issue_url: str,
    dest_path: Path,
    target_zoom: int = 8
) -> bool:
    """Download full high-res page image from /pages/{id}/zooms/{zoom}."""
    headers = {
        "Referer": issue_url,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    zooms_to_try = [target_zoom] + [z for z in [9, 7, 6, 5, 4, 3] if z != target_zoom]
    temp_path = dest_path.with_suffix(".tmp")

    for z in zooms_to_try:
        url = f"{BASE_URL}/pages/{page_id}/zooms/{z}"
        try:
            r = session.get(url, headers=headers, stream=True, timeout=60)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                with open(temp_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)

                if temp_path.exists() and temp_path.stat().st_size > 50_000:
                    temp_path.replace(dest_path)
                    size_mb = dest_path.stat().st_size / (1024 * 1024)
                    logging.info("  -> Page (ID %d) saved at zoom %d (%.2f MB) -> %s",
                                 page_id, z, size_mb, dest_path.name)
                    return True
                else:
                    if temp_path.exists():
                        temp_path.unlink()
        except requests.RequestException as e:
            logging.debug("Zoom %d failed for page ID %d: %s", z, page_id, e)
            if temp_path.exists():
                temp_path.unlink()
            continue

    return False


def process_issue(session: requests.Session, issue: Issue, output_root: Path, target_zoom: int = 8) -> int:
    folder_name = f"{issue.number:03d}_{issue.year}"
    issue_dir = output_root / folder_name
    issue_dir.mkdir(parents=True, exist_ok=True)

    resp = session.get(issue.url, timeout=30)
    resp.raise_for_status()
    html = resp.text

    page_ids = extract_page_ids_from_html(html)
    if not page_ids:
        logging.warning("[Issue %d] No page IDs found in HTML.", issue.number)
        return 0

    saved_count = 0
    total_pages = len(page_ids)

    for idx, page_id in enumerate(page_ids, start=1):
        dest_file = issue_dir / f"page_{idx:02d}.jpg"

        # If already downloaded and size > 300 KB, skip
        if dest_file.exists() and dest_file.stat().st_size > 300_000:
            size_mb = dest_file.stat().st_size / (1024 * 1024)
            logging.info("[Issue %d] Page %d/%d (ID %d) exists (%.2f MB) -> %s",
                         issue.number, idx, total_pages, page_id, size_mb, dest_file.name)
            saved_count += 1
            continue

        logging.info("[Issue %d] Downloading Page %d/%d (ID %d) at zoom %d...",
                     issue.number, idx, total_pages, page_id, target_zoom)

        success = download_page_zoom(
            session=session,
            page_id=page_id,
            issue_url=issue.url,
            dest_path=dest_file,
            target_zoom=target_zoom,
        )
        if success:
            saved_count += 1
        else:
            logging.error("[Issue %d] Failed to download Page %d/%d (ID %d)", issue.number, idx, total_pages, page_id)

    logging.info("[Issue %d] Successfully saved %d/%d high-res page(s) -> %s",
                 issue.number, saved_count, total_pages, issue_dir)
    return saved_count


# ----------------------------------------------------------------------------
# 3. CLI Main
# ----------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=DEFAULT_COLLECTION_URL, help="Collection URL.")
    parser.add_argument("--output", default=None, help="Output directory (defaults to collection name).")
    parser.add_argument("--zoom", type=int, default=8, help="High-res zoom level (default: 8).")
    parser.add_argument("--issue-delay", type=float, default=0.2, help="Delay between issues in seconds.")
    parser.add_argument("--limit", type=int, default=None, help="Process only first N issues.")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    session = build_session()

    issues, collection_title = parse_issue_list(session, args.url)
    if args.limit:
        issues = issues[:args.limit]

    output_dir_name = args.output if args.output else f"./{collection_title}"
    output_root = Path(output_dir_name)
    output_root.mkdir(parents=True, exist_ok=True)
    logging.info("Saving downloads to: %s", output_root.resolve())

    total_pages = 0
    for issue in issues:
        try:
            total_pages += process_issue(session, issue, output_root, target_zoom=args.zoom)
        except Exception as e:
            logging.error("Issue %d failed: %s", issue.number, e)
        time.sleep(args.issue_delay)

    logging.info("Completed. Processed %d issue(s), saved %d high-resolution pages total to '%s'.",
                 len(issues), total_pages, output_root)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nExecution interrupted by user.")