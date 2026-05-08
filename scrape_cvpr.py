"""
CVPR 2026 Paper Scraper
-----------------------
Strategy:
1. Fetch the papers list page with plain requests — paper IDs are embedded in the raw HTML
   (no JS rendering needed, ~585 KB page with 4000+ IDs already present).
2. Fetch each individual paper page (no login required) to scrape title, authors, abstract.
3. Save results to a JSON file.
"""

import json
import re
import time
import argparse
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

BASE_URL = "https://cvpr.thecvf.com"
PAPERS_LIST_URL = "https://cvpr.thecvf.com/virtual/2026/papers.html"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


# ---------------------------------------------------------------------------
# Step 1: Get all paper URLs from the list page (plain requests)
# ---------------------------------------------------------------------------

def get_paper_urls(session: requests.Session) -> list:
    """
    Fetch the CVPR papers list page (raw HTML) and extract all poster/oral/highlight
    paper URLs.  The IDs are embedded directly in the static HTML — no JS needed.
    """
    print(f"[Fetching] {PAPERS_LIST_URL} ...")
    resp = session.get(PAPERS_LIST_URL, timeout=30)
    resp.raise_for_status()

    html = resp.text
    print(f"[Fetching] Page size: {len(html):,} bytes")

    # IDs appear as href="/virtual/2026/poster/XXXXX" or oral/highlight/spotlight
    pattern = re.compile(r'/virtual/2026/(poster|oral|highlight|spotlight)/(\d+)')
    seen = set()
    paper_urls = []
    for match in pattern.finditer(html):
        ptype, pid = match.group(1), match.group(2)
        key = (ptype, pid)
        if key not in seen:
            seen.add(key)
            paper_urls.append(f"{BASE_URL}/virtual/2026/{ptype}/{pid}")

    print(f"[Fetching] Found {len(paper_urls)} unique paper URLs.")
    return paper_urls


# ---------------------------------------------------------------------------
# Step 2: Scrape individual paper page (no login required)
# ---------------------------------------------------------------------------

def scrape_paper_page(url: str, session: requests.Session) -> Optional[dict]:
    """
    Fetch a single CVPR paper page and extract:
      - title
      - authors
      - abstract
      - paper_type (poster / oral / highlight / spotlight)
      - url
    """
    try:
        resp = session.get(url, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"  [WARN] Failed to fetch {url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # -- Title --
    title_tag = soup.find("h1") or soup.find("h2")
    title = title_tag.get_text(strip=True) if title_tag else "N/A"

    # -- Authors: typically in a <div> or <p> with author names between the title and abstract --
    authors = "N/A"
    # The author line on individual pages is usually a plain text block between title and abstract
    # Inspect: "Guangzhao Dai ⋅ Shuo Wang ⋅ ..."
    author_candidates = soup.find_all(string=re.compile(r"⋅"))
    if author_candidates:
        # Pick the longest match as the author string
        authors = max(author_candidates, key=len).strip()

    # -- Abstract --
    abstract = "N/A"
    # The abstract section has a heading "Abstract" followed by the text
    abstract_heading = soup.find(lambda tag: tag.name in ("h3", "h4", "h5", "strong", "b")
                                  and tag.get_text(strip=True).lower() == "abstract")
    if abstract_heading:
        # Collect text from following siblings
        parts = []
        for sib in abstract_heading.find_next_siblings():
            text = sib.get_text(separator=" ", strip=True)
            if text:
                # Stop if we hit another heading-level element
                if sib.name in ("h1", "h2", "h3", "h4", "h5"):
                    break
                parts.append(text)
                if len(" ".join(parts)) > 3000:  # cap
                    break
        abstract = " ".join(parts)

    # Fall back: look for a <section> or <div> labelled "abstract"
    if abstract == "N/A":
        for tag in soup.find_all(["section", "div"]):
            aria = tag.get("aria-label", "").lower()
            id_ = tag.get("id", "").lower()
            cls = " ".join(tag.get("class", [])).lower()
            if "abstract" in (aria + id_ + cls):
                abstract = tag.get_text(separator=" ", strip=True)
                break

    # -- Paper type from URL --
    match = re.search(r"/virtual/2026/(poster|oral|highlight|spotlight)/(\d+)", url)
    paper_type = match.group(1) if match else "unknown"
    paper_id   = match.group(2) if match else "unknown"

    return {
        "id": paper_id,
        "type": paper_type,
        "title": title,
        "authors": authors,
        "abstract": abstract,
        "url": url,
    }


# ---------------------------------------------------------------------------
# Step 3: Orchestrate
# ---------------------------------------------------------------------------

def scrape_all(
    output_path: str = "cvpr2026_papers.json",
    max_papers: Optional[int] = None,
    delay: float = 0.3,
):
    out = Path(output_path)

    session = requests.Session()
    session.headers.update(HEADERS)

    # --- Get paper URLs ---
    paper_urls = get_paper_urls(session)

    if not paper_urls:
        print("[ERROR] No paper URLs found. Check if login is required or the page structure changed.")
        return

    if max_papers:
        paper_urls = paper_urls[:max_papers]
        print(f"[INFO] Limited to first {max_papers} papers for testing.")

    # --- Scrape each paper ---
    papers = []
    print(f"\n[INFO] Scraping {len(paper_urls)} paper pages ...")
    for url in tqdm(paper_urls):
        paper = scrape_paper_page(url, session)
        if paper:
            papers.append(paper)
        time.sleep(delay)

    # --- Save ---
    out.write_text(json.dumps(papers, indent=2, ensure_ascii=False))
    print(f"\n[Done] Saved {len(papers)} papers to '{out}'.")

    # --- Quick sanity check ---
    if papers:
        print("\n--- Sample paper ---")
        p = papers[0]
        print(f"  Title   : {p['title'][:80]}")
        print(f"  Authors : {p['authors'][:80]}")
        print(f"  Type    : {p['type']}")
        print(f"  Abstract: {p['abstract'][:200]} ...")

    return papers


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape CVPR 2026 papers.")
    parser.add_argument("--output", default="cvpr2026_papers.json",
                        help="Output JSON file path")
    parser.add_argument("--max-papers", type=int, default=None,
                        help="Limit number of papers (for testing)")
    parser.add_argument("--delay", type=float, default=0.3,
                        help="Delay (seconds) between requests")
    args = parser.parse_args()

    scrape_all(
        output_path=args.output,
        max_papers=args.max_papers,
        delay=args.delay,
    )
