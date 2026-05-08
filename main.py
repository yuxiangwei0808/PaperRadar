"""
main.py
-------
Orchestrates the full CVPR 2026 paper recommendation pipeline:

  1. (Optional) Re-scrape CVPR papers          → scrape_cvpr.py
  2. (Optional) Enrich with oral/award metadata → enrich_metadata.py
  3. Fetch Zotero library                       → fetch_zotero.py
  4. Embed & rank                               → embed_rank.py
  5. Generate HTML report                       → generate_report.py

Usage:
    # Quickstart (uses existing cvpr2026_papers.json):
    python main.py --config config.yaml

    # Also enrich with oral/highlight/award info from Excel:
    python main.py --enrich

    # Override Zotero credentials inline:
    python main.py --zotero-id 12345678 --zotero-key AB5tZ877...

    # Re-scrape CVPR papers from scratch:
    python main.py --rescrape

Environment variables (override config.yaml):
    ZOTERO_ID, ZOTERO_KEY
"""

import argparse
import json
import os
import sys
from pathlib import Path

# ---- optional yaml support ----
def load_config(config_path: str) -> dict:
    try:
        import yaml
    except ImportError:
        print("[Config] PyYAML not installed — using defaults. Run: pip install pyyaml")
        return {}
    path = Path(config_path)
    if not path.exists():
        print(f"[Config] '{config_path}' not found, using defaults.")
        return {}
    with open(path) as f:
        return yaml.safe_load(f) or {}


def deep_get(d: dict, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict):
            return default
        d = d.get(k, {})
    return d if d != {} else default


def main():
    parser = argparse.ArgumentParser(description="CVPR 2026 paper recommender")
    parser.add_argument("--config",      default="config.yaml")
    parser.add_argument("--zotero-id",   default=None, help="Override Zotero user ID")
    parser.add_argument("--zotero-key",  default=None, help="Override Zotero API key")
    parser.add_argument("--top-k",       type=int, default=None)
    parser.add_argument("--rescrape",    action="store_true",
                        help="Re-run scrape_cvpr.py to re-download all CVPR papers")
    parser.add_argument("--enrich",      action="store_true",
                        help="Run enrich_metadata.py to add oral/highlight/award flags from Excel")
    parser.add_argument("--excel",       default=None,
                        help="Path to the oral/highlight Excel file (default: from config or 'Posters Orals .xlsx')")
    parser.add_argument("--output",      default=None, help="Override report HTML path")
    args = parser.parse_args()

    cfg = load_config(args.config)

    # ------------------------------------------------------------------ paths
    cvpr_json   = deep_get(cfg, "paths", "cvpr_json",   default="cvpr2026_papers.json")
    zotero_json = deep_get(cfg, "paths", "zotero_json", default="zotero_papers.json")
    ranked_json = deep_get(cfg, "paths", "ranked_json", default="ranked_papers.json")
    report_html = args.output or deep_get(cfg, "paths", "report_html", default="report.html")

    # ---------------------------------------------------------------- credentials
    zotero_id  = (args.zotero_id
                  or os.environ.get("ZOTERO_ID")
                  or deep_get(cfg, "zotero", "user_id", default=""))
    zotero_key = (args.zotero_key
                  or os.environ.get("ZOTERO_KEY")
                  or deep_get(cfg, "zotero", "api_key", default=""))

    include_path = deep_get(cfg, "zotero", "include_path", default=None)

    # --------------------------------------------------------------- embedding
    model_name   = deep_get(cfg, "embedding", "model",      default="BAAI/bge-small-en-v1.5")
    batch_size   = deep_get(cfg, "embedding", "batch_size", default=64)
    top_k        = args.top_k or deep_get(cfg, "ranking", "top_k", default=200)
    cache_zotero = deep_get(cfg, "cache", "zotero", default=True)

    # ---------------------------------------------------------- enrich settings
    do_enrich  = args.enrich or deep_get(cfg, "enrich", "enabled", default=False)
    excel_path = (args.excel
                  or deep_get(cfg, "enrich", "excel", default="Posters Orals .xlsx"))

    # ================================================================ STEP 1: CVPR data
    if args.rescrape or not Path(cvpr_json).exists():
        print("\n=== STEP 1: Scraping CVPR 2026 papers ===")
        from scrape_cvpr import scrape_all
        scrape_all(output_path=cvpr_json)
    else:
        print(f"[Main] Using existing '{cvpr_json}' (pass --rescrape to refresh).")

    # ================================================================ STEP 1b: Enrich (optional)
    if do_enrich:
        if Path(excel_path).exists():
            print(f"\n=== STEP 1b: Enriching with Excel metadata ('{excel_path}') ===")
            from enrich_metadata import enrich
            enrich(papers_json=cvpr_json, excel_path=excel_path, output_path=cvpr_json)
        else:
            print(f"[WARN] --enrich requested but Excel file not found: '{excel_path}'. Skipping.")
    else:
        print("[Main] Skipping metadata enrichment (pass --enrich to add oral/highlight/award flags).")

    cvpr_papers = json.loads(Path(cvpr_json).read_text())
    print(f"[Main] Loaded {len(cvpr_papers)} CVPR papers.")

    # ================================================================ STEP 2: Zotero
    print("\n=== STEP 2: Fetching Zotero library ===")
    if cache_zotero and Path(zotero_json).exists():
        zotero_papers = json.loads(Path(zotero_json).read_text())
        print(f"[Main] Loaded {len(zotero_papers)} Zotero papers from cache '{zotero_json}'.")
        print(f"       Delete '{zotero_json}' to force a fresh fetch.")
    else:
        if not zotero_id or not zotero_key:
            print("[ERROR] Zotero credentials missing.")
            print("  Set them in config.yaml (zotero.user_id / zotero.api_key)")
            print("  or pass --zotero-id / --zotero-key")
            print("  or set env vars ZOTERO_ID / ZOTERO_KEY")
            sys.exit(1)

        from fetch_zotero import fetch_zotero_papers
        zotero_papers = fetch_zotero_papers(zotero_id, zotero_key, include_path)
        Path(zotero_json).write_text(json.dumps(zotero_papers, indent=2, ensure_ascii=False))
        print(f"[Main] Saved {len(zotero_papers)} Zotero papers to '{zotero_json}'.")

    if not zotero_papers:
        print("[ERROR] No Zotero papers found. Check your credentials and library.")
        sys.exit(1)

    # ================================================================ STEP 3: Rank
    print("\n=== STEP 3: Embedding & ranking ===")
    from embed_rank import rank_cvpr_papers
    ranked = rank_cvpr_papers(
        cvpr_papers, zotero_papers,
        model_name=model_name,
        top_k=top_k,
        batch_size=batch_size,
    )
    Path(ranked_json).write_text(json.dumps(ranked, indent=2, ensure_ascii=False))
    print(f"[Main] Saved ranked papers to '{ranked_json}'.")

    # ================================================================ STEP 4: Report
    print("\n=== STEP 4: Generating HTML report ===")
    from generate_report import generate_report
    generate_report(ranked, output_path=report_html)

    print(f"\n✅  Done!  Open '{report_html}' in your browser to explore recommendations.")


if __name__ == "__main__":
    main()
