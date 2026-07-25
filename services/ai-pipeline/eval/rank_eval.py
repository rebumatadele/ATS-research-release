"""
Ranking metrics for candidate-job matching: nDCG@k, MAP, MRR.

All functions take per-query relevance lists; nothing here knows about
models. Inputs are plain floats so any ranker (ours or a baseline) can be
scored identically.

Conventions
-----------
- A "run" for one query is the list of gold relevance grades in the order
  the system ranked the items (index 0 = system's top hit).
- Graded relevance is supported for nDCG (e.g. 0/1/2/3); MAP and MRR
  binarize with `rel > 0`.
"""

from __future__ import annotations

import math


def dcg_at_k(rels: list[float], k: int) -> float:
    """Standard log2 discount, graded gains: sum((2^rel - 1) / log2(i + 2))."""
    return sum((2.0 ** r - 1.0) / math.log2(i + 2) for i, r in enumerate(rels[:k]))


def ndcg_at_k(rels: list[float], k: int) -> float:
    """nDCG@k for one query. 0.0 when the query has no relevant items."""
    ideal = dcg_at_k(sorted(rels, reverse=True), k)
    if ideal == 0.0:
        return 0.0
    return dcg_at_k(rels, k) / ideal


def average_precision(rels: list[float]) -> float:
    """AP over the full ranking; relevance binarized at rel > 0."""
    hits, precision_sum = 0, 0.0
    for i, r in enumerate(rels):
        if r > 0:
            hits += 1
            precision_sum += hits / (i + 1)
    return precision_sum / hits if hits else 0.0


def reciprocal_rank(rels: list[float]) -> float:
    for i, r in enumerate(rels):
        if r > 0:
            return 1.0 / (i + 1)
    return 0.0


def evaluate_ranking(runs: list[list[float]], ks: tuple[int, ...] = (1, 5, 10)) -> dict:
    """Aggregate over queries. `runs[q]` = gold grades in system rank order.

    Returns {"ndcg@1": ..., "ndcg@5": ..., "ndcg@10": ..., "map": ..., "mrr": ...,
             "per_query": {"ndcg@10": [...], ...}} — per-query lists are kept so
    stats.py can bootstrap over them.
    """
    per_query: dict[str, list[float]] = {f"ndcg@{k}": [] for k in ks}
    per_query["ap"] = []
    per_query["rr"] = []
    for rels in runs:
        for k in ks:
            per_query[f"ndcg@{k}"].append(ndcg_at_k(rels, k))
        per_query["ap"].append(average_precision(rels))
        per_query["rr"].append(reciprocal_rank(rels))

    n = max(1, len(runs))
    out: dict = {f"ndcg@{k}": sum(per_query[f"ndcg@{k}"]) / n for k in ks}
    out["map"] = sum(per_query["ap"]) / n
    out["mrr"] = sum(per_query["rr"]) / n
    out["n_queries"] = len(runs)
    out["per_query"] = per_query
    return out
