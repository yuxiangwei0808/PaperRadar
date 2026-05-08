"""
embed_rank.py
-------------
Embeds CVPR and Zotero paper abstracts using a local sentence-transformer model,
then scores each CVPR paper by its weighted cosine similarity to your Zotero library.

Weighting: newer Zotero papers (by date_added) receive higher weight, following
the same strategy as zotero-arxiv-daily.

Usage:
    python embed_rank.py \
        --cvpr   cvpr2026_papers.json \
        --zotero zotero_papers.json   \
        --output ranked_papers.json   \
        --top-k  200
"""

import json
import argparse
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_model(model_name: str = MODEL_NAME):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise ImportError("sentence-transformers not installed. Run: pip install sentence-transformers")

    print(f"[Embed] Loading model '{model_name}' ...")
    model = SentenceTransformer(model_name)
    return model


def make_text(paper: Dict) -> str:
    """Combine title + abstract into a single string for embedding."""
    title    = paper.get("title", "")
    abstract = paper.get("abstract", "")
    if abstract and abstract != "N/A":
        return f"{title}. {abstract}"
    return title


def embed_papers(model, papers: List[Dict], batch_size: int = 64) -> np.ndarray:
    texts = [make_text(p) for p in papers]
    print(f"[Embed] Encoding {len(texts)} texts (batch_size={batch_size}) ...")
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,   # cosine sim = dot product after L2-norm
        convert_to_numpy=True,
    )
    return embeddings  # shape: (N, D)


def compute_recency_weights(zotero_papers: List[Dict]) -> np.ndarray:
    """
    Exponential recency weighting: papers added more recently get higher weight.
    w_i = exp( (rank_i / N) * scale ) where rank_i is 0 for oldest, N-1 for newest.
    """
    scale = 3.0  # controls how much recency matters (higher = newer papers dominate more)

    def parse_date(d: str) -> datetime:
        for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%Y"):
            try:
                return datetime.strptime(d, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        return datetime(1970, 1, 1, tzinfo=timezone.utc)

    dates = [parse_date(p.get("date_added", "")) for p in zotero_papers]
    # Rank by date (oldest=0, newest=N-1)
    order = sorted(range(len(dates)), key=lambda i: dates[i])
    ranks = [0] * len(dates)
    for rank, idx in enumerate(order):
        ranks[idx] = rank

    n = len(zotero_papers)
    weights = np.array([math.exp((r / max(n - 1, 1)) * scale) for r in ranks])
    weights = weights / weights.sum()   # normalise to sum=1
    return weights


# ---------------------------------------------------------------------------
# Main ranking function
# ---------------------------------------------------------------------------

def rank_cvpr_papers(
    cvpr_papers: List[Dict],
    zotero_papers: List[Dict],
    model_name: str = MODEL_NAME,
    top_k: int = 200,
    batch_size: int = 64,
) -> List[Dict]:
    """
    Returns a ranked list of CVPR papers (length = min(top_k, len(cvpr_papers))),
    each with an added 'score' field (float, 0–1 range).
    """
    model = load_model(model_name)

    # Embed
    print("[Rank] Embedding CVPR papers ...")
    cvpr_embs = embed_papers(model, cvpr_papers, batch_size)   # (N_cvpr, D)

    print("[Rank] Embedding Zotero papers ...")
    zot_embs  = embed_papers(model, zotero_papers, batch_size) # (N_zot, D)

    # Recency weights
    weights = compute_recency_weights(zotero_papers)           # (N_zot,)

    # Score: weighted average similarity
    # sim_matrix shape: (N_cvpr, N_zot) — dot product since embeddings are L2-normalised
    sim_matrix = cvpr_embs @ zot_embs.T                        # (N_cvpr, N_zot)
    scores = sim_matrix @ weights                              # (N_cvpr,)

    print(f"[Rank] Score range: min={scores.min():.4f}, max={scores.max():.4f}, "
          f"mean={scores.mean():.4f}")

    # Sort
    ranked_indices = np.argsort(scores)[::-1][:top_k]

    ranked = []
    for idx in ranked_indices:
        paper = dict(cvpr_papers[idx])
        paper["score"] = float(scores[idx])
        ranked.append(paper)

    actual_k = len(ranked)
    print(f"[Rank] Top-{actual_k} papers selected. "
          f"Top score: {ranked[0]['score']:.4f}, "
          f"#{actual_k} score: {ranked[-1]['score']:.4f}")
    return ranked


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Rank CVPR papers by Zotero similarity.")
    parser.add_argument("--cvpr",   default="cvpr2026_papers.json")
    parser.add_argument("--zotero", default="zotero_papers.json")
    parser.add_argument("--output", default="ranked_papers.json")
    parser.add_argument("--top-k",  type=int, default=200)
    parser.add_argument("--model",  default=MODEL_NAME)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()

    cvpr_papers   = json.loads(Path(args.cvpr).read_text())
    zotero_papers = json.loads(Path(args.zotero).read_text())

    print(f"[Rank] CVPR papers: {len(cvpr_papers)}, Zotero papers: {len(zotero_papers)}")

    ranked = rank_cvpr_papers(
        cvpr_papers, zotero_papers,
        model_name=args.model,
        top_k=args.top_k,
        batch_size=args.batch_size,
    )

    Path(args.output).write_text(json.dumps(ranked, indent=2, ensure_ascii=False))
    print(f"[Rank] Saved {len(ranked)} ranked papers to '{args.output}'.")

    print("\n--- Top 5 recommended CVPR papers ---")
    for i, p in enumerate(ranked[:5], 1):
        print(f"  {i}. [{p['type'].upper()}] {p['title'][:70]} (score={p['score']:.4f})")


if __name__ == "__main__":
    main()
