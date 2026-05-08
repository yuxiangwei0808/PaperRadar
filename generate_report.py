"""
generate_report.py
------------------
Renders the ranked CVPR papers into a self-contained, searchable HTML report.

Features:
  - Color-coded badges: ORAL (red), HIGHLIGHT (orange), AWARD ★ (gold), POSTER (grey)
  - Papers listed in order of relevance score
  - Live search/filter bar (by title, author, or keyword)
  - Score bar for visual relevance indication
  - Collapsible abstracts
  - Direct link to CVPR virtual page for each paper

Usage:
    python generate_report.py --input ranked_papers.json --output report.html
"""

import json
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>CVPR 2026 — Personalised Recommendations</title>
<style>
  :root {{
    --oral:      #c0392b;
    --highlight: #e67e22;
    --award:     #f1c40f;
    --poster:    #7f8c8d;
    --bg:        #f5f6fa;
    --card:      #ffffff;
    --text:      #2c3e50;
    --muted:     #7f8c8d;
    --accent:    #2980b9;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
    padding: 24px 16px;
  }}
  header {{
    max-width: 900px;
    margin: 0 auto 24px;
    text-align: center;
  }}
  header h1 {{ font-size: 1.9rem; margin-bottom: 6px; }}
  header p  {{ color: var(--muted); font-size: 0.9rem; }}
  #search {{
    display: block;
    max-width: 900px;
    margin: 0 auto 20px;
    width: 100%;
    padding: 10px 16px;
    font-size: 1rem;
    border: 1.5px solid #ddd;
    border-radius: 8px;
    outline: none;
  }}
  #search:focus {{ border-color: var(--accent); }}
  #stats {{
    max-width: 900px;
    margin: 0 auto 12px;
    font-size: 0.85rem;
    color: var(--muted);
  }}
  .card {{
    background: var(--card);
    border-radius: 10px;
    box-shadow: 0 1px 4px rgba(0,0,0,.08);
    padding: 16px 20px;
    max-width: 900px;
    margin: 0 auto 14px;
    border-left: 5px solid var(--poster);
  }}
  .card.oral      {{ border-left-color: var(--oral); }}
  .card.highlight {{ border-left-color: var(--highlight); }}
  .card.award     {{ border-left-color: var(--award); }}
  .card-header {{ display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; }}
  .rank {{ font-size: 1.1rem; font-weight: 700; color: var(--muted); min-width: 36px; }}
  .title {{
    flex: 1;
    font-size: 1.02rem;
    font-weight: 600;
    line-height: 1.4;
  }}
  .title a {{ color: var(--text); text-decoration: none; }}
  .title a:hover {{ color: var(--accent); text-decoration: underline; }}
  .badges {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-top: 2px; }}
  .badge {{
    font-size: 0.72rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 12px;
    color: #fff;
    white-space: nowrap;
  }}
  .badge-oral      {{ background: var(--oral); }}
  .badge-highlight {{ background: var(--highlight); }}
  .badge-award     {{ background: var(--award); color: #333; }}
  .badge-poster    {{ background: var(--poster); }}
  .authors {{
    font-size: 0.82rem;
    color: var(--muted);
    margin: 8px 0 4px;
  }}
  .score-row {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 8px 0 4px;
  }}
  .score-label {{ font-size: 0.78rem; color: var(--muted); white-space: nowrap; }}
  .score-bar-bg {{
    flex: 1;
    height: 6px;
    background: #e0e0e0;
    border-radius: 3px;
    overflow: hidden;
  }}
  .score-bar {{
    height: 100%;
    background: linear-gradient(90deg, var(--accent), #6dd5fa);
    border-radius: 3px;
  }}
  details {{ margin-top: 8px; }}
  summary {{
    cursor: pointer;
    font-size: 0.82rem;
    color: var(--accent);
    user-select: none;
  }}
  summary:hover {{ text-decoration: underline; }}
  .abstract {{
    font-size: 0.85rem;
    line-height: 1.6;
    color: #444;
    margin-top: 8px;
    padding-left: 4px;
    border-left: 3px solid #e0e0e0;
  }}
  .hidden {{ display: none !important; }}
  @media (max-width: 600px) {{
    .card {{ padding: 12px 14px; }}
  }}
</style>
</head>
<body>
<header>
  <h1>🎓 CVPR 2026 — Personalised Recommendations</h1>
  <p>Generated {date} · {total} papers ranked by similarity to your Zotero library</p>
</header>

<input id="search" type="text" placeholder="🔍  Search by title, author or keyword …" oninput="filterCards()"/>

<div id="stats">{shown_label}</div>

<div id="cards">
{cards}
</div>

<script>
function filterCards() {{
  const q = document.getElementById('search').value.toLowerCase();
  const cards = document.querySelectorAll('.card');
  let visible = 0;
  cards.forEach(c => {{
    const text = c.dataset.search;
    if (!q || text.includes(q)) {{
      c.classList.remove('hidden');
      visible++;
    }} else {{
      c.classList.add('hidden');
    }}
  }});
  document.getElementById('stats').textContent =
    q ? `Showing ${{visible}} of {total} papers matching "${{q}}"` : '{shown_label}';
}}
</script>
</body>
</html>"""

CARD_TEMPLATE = """<div class="card {card_class}" data-search="{search_data}">
  <div class="card-header">
    <span class="rank">#{rank}</span>
    <div style="flex:1">
      <div class="title"><a href="{url}" target="_blank">{title}</a></div>
      <div class="badges">{badges}</div>
    </div>
  </div>
  <div class="authors">{authors}</div>
  <div class="score-row">
    <span class="score-label">Relevance {score_pct}%</span>
    <div class="score-bar-bg"><div class="score-bar" style="width:{score_pct}%"></div></div>
  </div>
  <details>
    <summary>Show abstract</summary>
    <p class="abstract">{abstract}</p>
  </details>
</div>"""


def build_badges(paper: Dict) -> tuple:
    """Returns (html_badges_str, css_class_for_card)."""
    badges = []
    card_class = "poster"

    ptype = paper.get("type", "poster")
    oral  = paper.get("oral_session")
    hl    = paper.get("highlight", False)
    award = paper.get("award_candidate", False)

    if oral:
        badges.append(f'<span class="badge badge-oral">ORAL · {oral}</span>')
        card_class = "oral"
    elif hl:
        badges.append('<span class="badge badge-highlight">HIGHLIGHT</span>')
        card_class = "highlight"
    else:
        badges.append('<span class="badge badge-poster">POSTER</span>')

    if award:
        badges.append('<span class="badge badge-award">★ AWARD CANDIDATE</span>')
        card_class = "award"

    return " ".join(badges), card_class


def escape_html(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;"))


def generate_report(
    ranked_papers: List[Dict],
    output_path: str = "report.html",
    score_min: float = None,
    score_max: float = None,
):
    if not ranked_papers:
        print("[Report] No papers to render.")
        return

    # Normalise scores to 0-100% relative to the best paper
    if score_max is None:
        score_max = ranked_papers[0]["score"]
    if score_min is None:
        score_min = ranked_papers[-1]["score"]
    score_range = max(score_max - score_min, 1e-9)

    cards_html = []
    for rank, p in enumerate(ranked_papers, 1):
        badges_html, card_class = build_badges(p)

        # Percentage relative to top paper
        score_pct = int(((p["score"] - score_min) / score_range) * 100)
        # Clamp to 5-100 so even the last paper shows a visible bar
        score_pct = max(5, score_pct)

        title   = escape_html(p.get("title", "N/A"))
        authors = escape_html(p.get("authors", ""))
        abstract = escape_html(p.get("abstract", "No abstract available."))
        url     = p.get("url", "#")

        search_data = escape_html(
            f"{p.get('title','')} {p.get('authors','')} {p.get('abstract','')}".lower()
        )

        cards_html.append(CARD_TEMPLATE.format(
            rank=rank,
            card_class=card_class,
            title=title,
            authors=authors,
            badges=badges_html,
            score_pct=score_pct,
            abstract=abstract,
            url=url,
            search_data=search_data,
        ))

    total = len(ranked_papers)
    orals      = sum(1 for p in ranked_papers if p.get("oral_session"))
    highlights = sum(1 for p in ranked_papers if p.get("highlight") and not p.get("oral_session"))
    awards     = sum(1 for p in ranked_papers if p.get("award_candidate"))

    shown_label = (
        f"Showing top {total} papers · "
        f"{orals} oral · {highlights} highlight · {awards} award candidates"
    )

    html = HTML_TEMPLATE.format(
        date=datetime.now().strftime("%Y-%m-%d %H:%M"),
        total=total,
        shown_label=shown_label,
        cards="\n".join(cards_html),
    )

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"[Report] HTML report saved to '{output_path}' ({len(html):,} bytes).")
    print(f"[Report] {total} papers · {orals} oral · {highlights} highlight · {awards} award candidates")


def main():
    parser = argparse.ArgumentParser(description="Generate HTML report from ranked papers.")
    parser.add_argument("--input",  default="ranked_papers.json")
    parser.add_argument("--output", default="report.html")
    args = parser.parse_args()

    ranked = json.loads(Path(args.input).read_text())
    generate_report(ranked, args.output)


if __name__ == "__main__":
    main()
