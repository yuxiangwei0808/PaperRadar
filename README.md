# PaperRadar 📡

**PaperRadar**  recommends conference papers you may be interested in, ranked by semantic similarity to your personal **Zotero library**. It outputs a self-contained, searchable HTML report you can browse before attending.

Currently supports **CVPR 2026** (4,069 papers scraped and ready to use). Inspired by [zotero-arxiv-daily](https://github.com/TideDra/zotero-arxiv-daily).

![PaperRadar preview](assets/front.png)

---

## How It Works

```
Zotero library (your papers)
        │
        ▼
  [fetch_zotero.py]  ──→  zotero_papers.json
                                  │
CVPR virtual site                 │
        │                         ▼
  [scrape_cvpr.py]        [embed_rank.py]
        │                  Sentence-Transformer embeddings
        ▼                  Weighted cosine similarity
  cvpr2026_papers.json             │
        │                         ▼
  [enrich_metadata.py]    ranked_papers.json
  (oral/highlight/award,           │
   optional)                       ▼
                          [generate_report.py]
                                   │
                                   ▼
                              report.html  ✅
```

**Scoring**: each CVPR paper is scored as the weighted average cosine similarity between its abstract embedding and all your Zotero paper embeddings. Papers you added to Zotero more recently receive exponentially higher weight, so your current research interests are prioritised.

---

## File Structure

```
PaperRadar/
├── main.py               # ← Run this to execute the full pipeline
├── config.yaml           # ← Edit this with your credentials & settings
├── scrape_cvpr.py        # Scrapes all paper titles/abstracts from CVPR virtual site
├── enrich_metadata.py    # (Optional) Adds oral/highlight/award flags from Excel sheet
├── fetch_zotero.py       # Fetches your Zotero library via API
├── embed_rank.py         # Embeds abstracts and ranks papers by similarity
├── generate_report.py    # Renders the ranked list as an HTML report
├── requirements.txt      # Python dependencies
├── Posters Orals .xlsx   # Excel sheet with oral/highlight/award metadata (optional)
└── cvpr2026_papers.json  # Already scraped — no need to re-scrape
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

> **PyTorch note**: `sentence-transformers` requires **PyTorch ≥ 2.1**. If your environment has an older version, upgrade it first:
> ```bash
> pip install torch --upgrade
> ```

### 2. Get your Zotero credentials

You need two things from [zotero.org](https://www.zotero.org):

| What | Where to find it |
|---|---|
| **User ID** | https://www.zotero.org/settings/keys → "Your userID for use in API calls" (a number, e.g. `12345678`) |
| **API Key** | https://www.zotero.org/settings/keys → "Create new private key" (read-only access is enough) |

### 3. Fill in `config.yaml`

```yaml
zotero:
  user_id: "12345678"      # ← your numeric user ID
  api_key:  "AB5tZ877..."  # ← your API key
```

See the full [Config Reference](#config-reference) below.

### 4. Run

```bash
# Full pipeline — fetch Zotero, embed, rank, generate report:
python main.py --config config.yaml

# Also add oral/highlight/award badges (requires "Posters Orals .xlsx"):
python main.py --enrich

# Override credentials without editing config.yaml:
python main.py --zotero-id 12345678 --zotero-key AB5tZ877Xyz...

# Or use environment variables:
export ZOTERO_ID=12345678
export ZOTERO_KEY=AB5tZ877Xyz...
python main.py
```

Open `report.html` in any browser when done.

### 5. Re-running

| Scenario | Command |
|---|---|
| Update your Zotero library | Delete `zotero_papers.json`, then re-run `main.py` |
| Re-scrape CVPR papers | `python main.py --rescrape` |
| Change how many papers appear | `python main.py --top-k 300` |
| Use a different output path | `python main.py --output my_report.html` |

---

## Config Reference

```yaml
zotero:
  user_id: "12345678"      # Your numeric Zotero user ID (NOT your username)
  api_key:  "AB5tZ877..."  # API key with read access

  # Optional: restrict to specific Zotero collections using glob patterns.
  # null means use your entire library (recommended for best coverage).
  # Patterns match the full collection path, e.g. "2025/reading-group".
  # Examples:
  #   include_path: ["2025/**"]              # only papers in the 2025 folder
  #   include_path: ["CV/**", "NLP/**"]      # specific top-level collections
  include_path: null

embedding:
  # Sentence-Transformer model for abstract embeddings (downloaded automatically).
  # "BAAI/bge-small-en-v1.5" is fast (~130 MB) and works out-of-the-box.
  # For higher quality (slower): "BAAI/bge-large-en-v1.5" (~1.3 GB)
  model: "BAAI/bge-small-en-v1.5"

  # Reduce if you run into memory errors.
  batch_size: 64

ranking:
  # Number of top-ranked papers to include in the HTML report.
  top_k: 200

paths:
  cvpr_json:   "cvpr2026_papers.json"  # already scraped — leave as-is
  zotero_json: "zotero_papers.json"    # auto-created on first run, then cached
  ranked_json: "ranked_papers.json"    # intermediate ranked output
  report_html: "report.html"           # final HTML report

cache:
  # true  = reuse zotero_papers.json if it exists (faster subsequent runs)
  # false = always re-fetch from the Zotero API
  zotero: true

enrich:
  # Add oral/highlight/award-candidate badges to the report.
  # Requires "Posters Orals .xlsx" to be present in the same directory.
  # Can also be enabled at runtime with: python main.py --enrich
  enabled: false
  excel: "Posters Orals .xlsx"
```

### Credentials via environment variables

If you prefer not to store credentials in `config.yaml` (recommended for shared machines):

```bash
export ZOTERO_ID=12345678
export ZOTERO_KEY=AB5tZ877Xyz...
python main.py
```

Environment variables always take precedence over `config.yaml`.

> ⚠️ **Never commit `config.yaml` with real credentials** — add it to `.gitignore` if needed.

---

## Running Individual Steps

Each module can be run independently:

```bash
# Re-scrape CVPR papers from the web (not needed — already provided):
python scrape_cvpr.py --output cvpr2026_papers.json

# (Optional) Enrich with oral/highlight/award info from Excel
# Download sheet: https://docs.google.com/spreadsheets/d/1Tq6j5YjsaLaYO5QAHLJNEW-eZRCarVbI_2PQFvlw5PQ
python enrich_metadata.py --excel "Posters Orals .xlsx"

# Fetch your Zotero library:
python fetch_zotero.py --user-id 12345678 --api-key AB5tZ877... --output zotero_papers.json

# Rank papers:
python embed_rank.py --cvpr cvpr2026_papers.json --zotero zotero_papers.json --top-k 200

# Generate HTML report from existing ranked JSON:
python generate_report.py --input ranked_papers.json --output report.html
```

---

## Report Features

The generated `report.html` is self-contained (no server needed) and includes:

- 🔴 **ORAL** / 🟠 **HIGHLIGHT** / ⭐ **AWARD CANDIDATE** badges (when `--enrich` is used)
- Relevance score bar (relative to top-ranked paper)
- Collapsible abstracts
- Live search bar — filter instantly by title, author, or any keyword
- Direct links to each paper's CVPR virtual site page

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `torch has no attribute 'compiler'` | Upgrade PyTorch: `pip install torch --upgrade` |
| `JinaEmbeddingsV5Model has no attribute 'prepare_inputs_for_generation'` | Switch model to `BAAI/bge-small-en-v1.5` in `config.yaml` |
| `No module named 'pyzotero'` | `pip install pyzotero` |
| `No Zotero papers found` | Check that `user_id` is numeric (not your username) and the API key has read access |
| `include_path` matches 0 collections | Collection paths are case-sensitive; nested paths look like `"Parent/Child"` |
| Report is empty or irrelevant | Try `top_k: 500`; ensure your Zotero items have abstracts (`abstractNote` field) |
| Slow embedding on CPU | Reduce `batch_size` to 32, or switch to `sentence-transformers/all-MiniLM-L6-v2` |
| Scraper finds 0 papers | The CVPR virtual site structure may have changed; open an issue |

---

## Privacy Note

- `zotero_papers.json` contains your personal Zotero library. It is listed in `.gitignore` and should not be committed.
- `config.yaml` may contain API credentials. Either keep it in `.gitignore` or use environment variables instead.

---

## Dependencies

| Package | Purpose |
|---|---|
| `sentence-transformers` | Local abstract embedding model |
| `pyzotero` | Zotero API client |
| `requests` + `beautifulsoup4` | CVPR paper scraping |
| `numpy` | Cosine similarity computation |
| `openpyxl` | Reading the oral/highlight Excel sheet |
| `pyyaml` | Config file parsing |
| `tqdm` | Progress bars |

---

## License

MIT
