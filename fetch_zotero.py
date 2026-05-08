"""
fetch_zotero.py
---------------
Fetches all papers (title + abstract) from your Zotero library using the
pyzotero API. Returns a list of dicts with keys: title, abstract, date_added.

Usage:
    python fetch_zotero.py --user-id 12345678 --api-key AB5tZ877... --output zotero_papers.json
"""

import json
import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Dict


def fetch_zotero_papers(
    user_id: str,
    api_key: str,
    include_path: List[str] = None,  # e.g. ["2025/**", "reading-group/**"]
) -> List[Dict]:
    """
    Fetch all items from the Zotero library and return those with a title.
    Items without abstracts are kept (title-only similarity still works).

    Args:
        user_id:      Zotero numeric user ID
        api_key:      Zotero API key with read access
        include_path: Optional list of glob-style collection path patterns to
                      restrict which collections are included.  None = all.

    Returns:
        List of dicts: {title, abstract, date_added, zotero_key}
    """
    try:
        from pyzotero import zotero
    except ImportError:
        raise ImportError("pyzotero not installed. Run: pip install pyzotero")

    import fnmatch

    zot = zotero.Zotero(user_id, "user", api_key)
    print(f"[Zotero] Fetching library for user {user_id} ...")

    # If include_path patterns given, first build a set of allowed collection keys
    allowed_collection_keys = None
    if include_path:
        print(f"[Zotero] Filtering by collection paths: {include_path}")
        all_collections = zot.everything(zot.collections())

        # Build a key→parent map so we can reconstruct full paths like "2025/reading-group"
        key_to_data = {col["key"]: col["data"] for col in all_collections}

        def get_full_path(key: str) -> str:
            parts = []
            visited = set()
            while key and key not in visited:
                visited.add(key)
                data = key_to_data.get(key, {})
                parts.append(data.get("name", ""))
                key = data.get("parentCollection") or ""
            return "/".join(reversed(parts))

        key_to_path = {key: get_full_path(key) for key in key_to_data}

        allowed_collection_keys = set()
        for key, path in key_to_path.items():
            if any(fnmatch.fnmatch(path, pat) for pat in include_path):
                allowed_collection_keys.add(key)

        print(f"[Zotero] Matched {len(allowed_collection_keys)} collections.")

    # Fetch all top-level items
    print("[Zotero] Downloading items (this may take a moment for large libraries)...")
    all_items = zot.everything(zot.top())
    print(f"[Zotero] Retrieved {len(all_items)} total items.")

    # Filter to allowed collections if needed
    if allowed_collection_keys is not None:
        all_items = [
            item for item in all_items
            if any(col in allowed_collection_keys
                   for col in item["data"].get("collections", []))
        ]
        print(f"[Zotero] After collection filter: {len(all_items)} items.")

    papers = []
    for item in all_items:
        data = item["data"]
        item_type = data.get("itemType", "")

        # Skip attachments, notes, etc.
        if item_type in ("attachment", "note", "annotation"):
            continue

        title = data.get("title", "").strip()
        if not title:
            continue

        abstract = data.get("abstractNote", "").strip()
        date_added = data.get("dateAdded", "")

        papers.append({
            "zotero_key": item["key"],
            "title": title,
            "abstract": abstract,
            "date_added": date_added,
            "item_type": item_type,
        })

    print(f"[Zotero] Kept {len(papers)} papers with titles.")
    return papers


def main():
    parser = argparse.ArgumentParser(description="Fetch Zotero library papers.")
    parser.add_argument("--user-id",  required=True, help="Zotero numeric user ID")
    parser.add_argument("--api-key",  required=True, help="Zotero API key (read access)")
    parser.add_argument("--output",   default="zotero_papers.json")
    parser.add_argument("--include-path", nargs="*", default=None,
                        help="Glob patterns for collection paths to include, e.g. '2025/**'")
    args = parser.parse_args()

    papers = fetch_zotero_papers(args.user_id, args.api_key, args.include_path)

    Path(args.output).write_text(json.dumps(papers, indent=2, ensure_ascii=False))
    print(f"[Zotero] Saved {len(papers)} papers to '{args.output}'.")

    if papers:
        print("\n--- Sample Zotero paper ---")
        p = papers[0]
        print(f"  Title:    {p['title'][:80]}")
        print(f"  Abstract: {p['abstract'][:150]}...")
        print(f"  Added:    {p['date_added']}")


if __name__ == "__main__":
    main()
