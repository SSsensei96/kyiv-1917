#!/usr/bin/env python3
"""
download_nova_rada.py

Downloader for newspapers.historyrussia.org.
Supports:
  1. Year/collection nodes: https://newspapers.historyrussia.org/ru/nodes/67576-1917
  2. Single issue nodes:    https://newspapers.historyrussia.org/ru/nodes/84353-5-1917#mode/inspect/page/1/zoom/8
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://newspapers.historyrussia.org"
DEFAULT_COLLECTION_URL = f"{BASE_URL}/ru/nodes/67576-1917"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@dataclass
class Issue:
    number: int
    year: str
    url: str
    label: str


def build_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "ru,uk,en;q=0.9",
    })
    adapter = requests.adapters.HTTPAdapter(max_retries=3, pool_connections=20, pool_maxsize=20)
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s


def clean_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def extract_node_id(url: str) -> str:
    m = re.search(r"/nodes/(\d+)", url)
    return m.group(1) if m else ""


def is_single_issue(url: str, html: str) -> bool:
    """
    Identifies whether the URL is a concrete issue (has an image viewer)
    or a collection folder (has sub-items / children).
    """
    # If the URL explicitly contains issue numbering e.g. /nodes/84353-5-1917
    if re.search(r"/nodes/\d+-\d+-\d{4}", url):
        return True

    # If the page HTML contains viewer tile/zoom structures for pages
    if "/pages/" in html and ("/zooms/" in html or 'class="page"' in html or '"pages":' in html):
        # But verify it's not just a parent collection listing items
        if not re.search(r'class=["\'](?:grid_item|node_item|child_node|tree_item)["\']', html):
            return True

    return False


def parse_issue_number_and_year(text: str, href: str, default_year: str = "1917") -> tuple[int, str]:
    # 1. Match slug: /ru/nodes/84353-5-1917 -> #5, 1917
    m = re.search(r"/ru/nodes/\d+-(\d+)-(\d{4})", href)
    if m:
        return int(m.group(1)), m.group(2)

    # 2. Match text patterns like: "№ 5 (1917)", "5 / 1917", "№ 5", "5"
    m = re.search(r"№?\s*(\d+)\s*(?:/|\(|\b)\s*(\d{4})?", text)
    if m:
        num = int(m.group(1))
        yr = m.group(2) or default_year
        return num, yr

    # 3. Match digits anywhere in text
    digits = re.findall(r"\d+", text)
    if digits:
        return int(digits[0]), default_year

    return 0, default_year


# ----------------------------------------------------------------------------
# 1. Collection & Issue Discovery
# ----------------------------------------------------------------------------

def get_issues_from_collection(session: requests.Session, target_url: str) -> tuple[list[Issue], str]:
    clean_target = clean_url(target_url)
    root_id = extract_node_id(clean_target)

    m_yr = re.search(r"\b(18\d\d|19\d\d|20\d\d)\b", clean_target)
    default_year = m_yr.group(1) if m_yr else "1917"

    resp = session.get(clean_target, timeout=30)
    resp.raise_for_status()
    html = resp.text
    soup = BeautifulSoup(html, "html.parser")

    # Title detection
    h1 = soup.find("h1")
    title_text = h1.get_text(strip=True) if h1 else f"newspaper_{default_year}"
    collection_title = re.sub(r'[\\/*?:"<>|]', "", title_text).strip()
    collection_title = re.sub(r"\s+", "_", collection_title)[:60]

    # Check if target is a single issue
    if is_single_issue(clean_target, html):
        num, yr = parse_issue_number_and_year("", clean_target, default_year)
        logging.info("Direct single issue mode: Issue #%d (%s)", num, yr)
        return [Issue(number=num, year=yr, url=clean_target, label=f"Issue_{num:03d}")], collection_title

    # Otherwise scan collection and handle pagination
    logging.info("Scanning collection: %s", clean_target)
    issues: list[Issue] = []
    seen_nodes: set[str] = set()
    current_page_url: str | None = clean_target

    while current_page_url:
        if current_page_url != clean_target:
            r = session.get(current_page_url, timeout=30)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")

        # Collect child node links
        for a in soup.find_all("a", href=True):
            href = urljoin(BASE_URL, a["href"])
            c_href = clean_url(href)
            node_id = extract_node_id(c_href)

            if not node_id or node_id == root_id or node_id in seen_nodes:
                continue

            text = a.get_text(" ", strip=True)

            # Skip non-content utility links
            if not text or len(text) > 50 or "скачать" in text.lower():
                continue

            # Must contain node number pattern (e.g. /nodes/84353-5-1917 or has digit text)
            if re.search(r"/nodes/\d+-\d+", c_href) or re.search(r"\d+", text):
                num, yr = parse_issue_number_and_year(text, c_href, default_year)
                seen_nodes.add(node_id)
                issues.append(Issue(number=num, year=yr, url=c_href, label=text))

        # Check next page link
        next_a = (
            soup.find("a", attrs={"rel": "next"})
            or soup.select_one(".pagination .next a")
            or soup.find("a", string=re.compile(r"^(Далее|Следующая|»|>|Вперед)\s*$", re.IGNORECASE))
        )
        if next_a and next_a.get("href"):
            next_url = urljoin(BASE_URL, next_a["href"])
            if next_url == current_page_url:
                break
            current_page_url = next_url
        else:
            current_page_url = None

    issues.sort(key=lambda x: (x.year, x.number))
    logging.info("Found %d issue(s) in collection.", len(issues))
    return issues, collection_title


# ----------------------------------------------------------------------------
# 2. Page Extraction & High-Res Zoom Downloader
# ----------------------------------------------------------------------------

def extract_real_page_ids(html: str) -> list[int]:
    """Extracts actual page IDs from the issue viewer."""
    page_ids: list[int] = []

    def add_id(pid: int):
        if pid > 0 and pid not in page_ids:
            page_ids.append(pid)

    # 1. Matches "pages": [ {"id": 12345, ...}, ... ]
    m_json = re.search(r'"pages"\s*:\s*(\[\s*\{.*?\}\s*\])', html, re.DOTALL)
    if m_json:
        try:
            for item in json.loads(m_json.group(1)):
                if isinstance(item, dict) and "id" in item:
                    add_id(int(item["id"]))
        except Exception:
            pass

    # 2. Matches /pages/{id}/zooms/
    for m in re.finditer(r'/pages/(\d+)/zooms/', html):
        add_id(int(m.group(1)))

    # 3. Matches data-page-id="..." or data-id="..."
    for m in re.finditer(r'data-page-id=["\'](\d+)["\']', html):
        add_id(int(m.group(1)))

    # 4. Matches page thumbnail links e.g. /system/pages/000/123/456
    for m in re.finditer(r'/system/pages/(\d+/\d+/\d+)', html):
        add_id(int(m.group(1).replace("/", "")))

    return page_ids


def download_page_zoom(
    session: requests.Session,
    page_id: int,
    issue_url: str,
    dest_path: Path,
    target_zoom: int = 8,
) -> bool:
    headers = {
        "Referer": issue_url,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    zooms_to_try = [target_zoom] + [z for z in [9, 7, 6, 5, 4, 3] if z != target_zoom]
    temp_path = dest_path.with_suffix(".tmp")

    for z in zooms_to_try:
        url = f"{BASE_URL}/pages/{page_id}/zooms/{z}"
        try:
            r = session.get(url, headers=headers, stream=True, timeout=40)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                with open(temp_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)

                if temp_path.exists() and temp_path.stat().st_size > 30_000:
                    temp_path.replace(dest_path)
                    size_mb = dest_path.stat().st_size / (1024 * 1024)
                    logging.info("  -> Page (ID %d) saved at zoom %d (%.2f MB) -> %s",
                                 page_id, z, size_mb, dest_path.name)
                    return True
                else:
                    if temp_path.exists():
                        temp_path.unlink()
        except requests.RequestException:
            if temp_path.exists():
                temp_path.unlink()
            continue

    return False


def process_issue(session: requests.Session, issue: Issue, output_root: Path, target_zoom: int = 8) -> int:
    folder_name = f"Issue_{issue.number:03d}_{issue.year}"
    issue_dir = output_root / folder_name
    issue_dir.mkdir(parents=True, exist_ok=True)

    resp = session.get(issue.url, timeout=30)
    resp.raise_for_status()
    html = resp.text

    page_ids = extract_real_page_ids(html)
    if not page_ids:
        logging.warning("[Issue %d] No page IDs found in HTML for %s", issue.number, issue.url)
        return 0

    saved_count = 0
    total_pages = len(page_ids)

    for idx, page_id in enumerate(page_ids, start=1):
        dest_file = issue_dir / f"page_{idx:02d}.jpg"

        if dest_file.exists() and dest_file.stat().st_size > 200_000:
            size_mb = dest_file.stat().st_size / (1024 * 1024)
            logging.info("[Issue %d] Page %d/%d exists (%.2f MB) -> %s",
                         issue.number, idx, total_pages, size_mb, dest_file.name)
            saved_count += 1
            continue

        logging.info("[Issue %d] Downloading Page %d/%d (ID %d)...",
                     issue.number, idx, total_pages, page_id)

        ok = download_page_zoom(session, page_id, issue.url, dest_file, target_zoom=target_zoom)
        if ok:
            saved_count += 1
        else:
            logging.error("[Issue %d] Failed to download Page %d/%d (ID %d)",
                          issue.number, idx, total_pages, page_id)

    logging.info("[Issue %d] Saved %d/%d page(s) -> %s", issue.number, saved_count, total_pages, issue_dir)
    return saved_count


# ----------------------------------------------------------------------------
# 3. CLI Main
# ----------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", nargs="?", default=DEFAULT_COLLECTION_URL, help="Collection or Issue URL.")
    parser.add_argument("--output", default=None, help="Output folder.")
    parser.add_argument("--zoom", type=int, default=8, help="Zoom level (default: 8).")
    parser.add_argument("--issue-delay", type=float, default=0.2, help="Delay between issues (seconds).")
    parser.add_argument("--limit", type=int, default=None, help="Download only first N issues.")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    session = build_session()

    issues, collection_title = get_issues_from_collection(session, args.url)
    if not issues:
        logging.error("No issues found to process.")
        sys.exit(1)

    if args.limit:
        issues = issues[:args.limit]

    out_folder = Path(args.output) if args.output else Path(f"./{collection_title}")
    out_folder.mkdir(parents=True, exist_ok=True)
    logging.info("Output directory: %s", out_folder.resolve())

    total_pages = 0
    for idx, issue in enumerate(issues, start=1):
        logging.info("[%d/%d] Starting Issue #%d (%s)...", idx, len(issues), issue.number, issue.year)
        try:
            total_pages += process_issue(session, issue, out_folder, target_zoom=args.zoom)
        except Exception as e:
            logging.error("Failed processing issue #%d: %s", issue.number, e)
        time.sleep(args.issue_delay)

    logging.info("Done! Processed %d issue(s), saved %d pages total.", len(issues), total_pages)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nExecution interrupted by user.")