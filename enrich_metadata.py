"""
enrich_metadata.py
------------------
Merges the oral / highlight / award-candidate flags from the CVPR Excel sheet
into the scraped cvpr2026_papers.json.

Matching is done by normalised title (lowercase, strip whitespace) since the
Paper IDs in the Excel use a different numbering scheme than the website URLs.
"""

import json
import re
import argparse
from pathlib import Path

import openpyxl


def normalise(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def enrich(
    papers_json: str = "cvpr2026_papers.json",
    excel_path: str = "Posters Orals .xlsx",
    output_path: str = "cvpr2026_papers.json",   # overwrite by default
):
    # ---- Load scraped papers ----
    papers = json.loads(Path(papers_json).read_text())
    print(f"[Enrich] Loaded {len(papers)} scraped papers.")

    # ---- Build lookup: normalised_title → row info ----
    wb = openpyxl.load_workbook(excel_path)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(h).strip() if h else "" for h in rows[0]]

    col = {h: i for i, h in enumerate(headers)}
    title_col      = col.get("Title", 3)
    oral_col       = col.get("Oral Paper", 5)
    award_col      = col.get("Award Candidate", 6)
    highlight_col  = col.get("Highlight Paper", 7)
    session_col    = col.get("Poster Session #", 0)

    excel_lookup = {}
    for row in rows[1:]:
        title = row[title_col]
        if not title:
            continue
        excel_lookup[normalise(str(title))] = {
            "oral_session": row[oral_col] if oral_col < len(row) else None,
            "award_candidate": bool(row[award_col]) if award_col < len(row) else False,
            "highlight": bool(row[highlight_col]) if highlight_col < len(row) else False,
            "poster_session": row[session_col] if session_col < len(row) else None,
        }

    print(f"[Enrich] Excel rows: {len(excel_lookup)}")

    # ---- Merge ----
    matched = 0
    for p in papers:
        key = normalise(p["title"])
        meta = excel_lookup.get(key)
        if meta:
            p.update(meta)
            # Promote type based on oral session info
            if meta.get("oral_session"):
                p["type"] = "oral"
            elif meta.get("highlight"):
                p["type"] = "highlight"
            matched += 1
        else:
            # Defaults for unmatched
            p.setdefault("oral_session", None)
            p.setdefault("award_candidate", False)
            p.setdefault("highlight", False)
            p.setdefault("poster_session", None)

    print(f"[Enrich] Matched {matched}/{len(papers)} papers with Excel metadata.")

    orals      = sum(1 for p in papers if p["type"] == "oral")
    highlights = sum(1 for p in papers if p["type"] == "highlight")
    awards     = sum(1 for p in papers if p.get("award_candidate"))
    print(f"[Enrich]  → Orals: {orals}, Highlights: {highlights}, Award candidates: {awards}")

    Path(output_path).write_text(json.dumps(papers, indent=2, ensure_ascii=False))
    print(f"[Enrich] Saved enriched data to '{output_path}'.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--papers-json", default="cvpr2026_papers.json")
    parser.add_argument("--excel",       default="Posters Orals .xlsx")
    parser.add_argument("--output",      default="cvpr2026_papers.json")
    args = parser.parse_args()
    enrich(args.papers_json, args.excel, args.output)
