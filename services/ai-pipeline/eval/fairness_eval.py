"""
Fairness metrics for O4: demographic-parity gap, equalized-odds gap, and
per-group ranking quality.

Groups are opaque strings (e.g. language "am"/"en", or gender). Decisions
are binary shortlist outcomes; scores are the ranker's outputs.
"""

from __future__ import annotations

from .rank_eval import ndcg_at_k


def demographic_parity_gap(decisions: list[int], groups: list[str]) -> dict:
    """DP gap = max_g P(shortlist | g) - min_g P(shortlist | g).

    Returns {"gap": float, "rates": {group: rate}, "n": {group: count}}.
    """
    if len(decisions) != len(groups) or not decisions:
        raise ValueError("demographic_parity_gap: aligned non-empty inputs required")
    totals: dict[str, int] = {}
    positives: dict[str, int] = {}
    for d, g in zip(decisions, groups):
        totals[g] = totals.get(g, 0) + 1
        positives[g] = positives.get(g, 0) + int(bool(d))
    rates = {g: positives[g] / totals[g] for g in totals}
    return {"gap": max(rates.values()) - min(rates.values()),
            "rates": rates, "n": totals}


def equalized_odds_gap(decisions: list[int], labels: list[int],
                       groups: list[str]) -> dict:
    """EO gap = max over {TPR, FPR} of the max-min per-group difference.

    Returns {"gap", "tpr": {g: ...}, "fpr": {g: ...}}. Groups with no
    positives (or no negatives) are excluded from the TPR (FPR) comparison.
    """
    if not (len(decisions) == len(labels) == len(groups)) or not decisions:
        raise ValueError("equalized_odds_gap: aligned non-empty inputs required")
    tp: dict[str, int] = {}
    fn: dict[str, int] = {}
    fp: dict[str, int] = {}
    tn: dict[str, int] = {}
    for d, y, g in zip(decisions, labels, groups):
        bucket = (tp if d else fn) if y else (fp if d else tn)
        bucket[g] = bucket.get(g, 0) + 1
    all_groups = set(groups)
    tpr = {g: tp.get(g, 0) / (tp.get(g, 0) + fn.get(g, 0))
           for g in all_groups if tp.get(g, 0) + fn.get(g, 0) > 0}
    fpr = {g: fp.get(g, 0) / (fp.get(g, 0) + tn.get(g, 0))
           for g in all_groups if fp.get(g, 0) + tn.get(g, 0) > 0}
    gaps = []
    if len(tpr) >= 2:
        gaps.append(max(tpr.values()) - min(tpr.values()))
    if len(fpr) >= 2:
        gaps.append(max(fpr.values()) - min(fpr.values()))
    return {"gap": max(gaps) if gaps else 0.0, "tpr": tpr, "fpr": fpr}


def per_group_ndcg(runs: list[list[float]], run_groups: list[str],
                   k: int = 10) -> dict:
    """nDCG@k per group (e.g. per résumé language) + the max-min gap."""
    if len(runs) != len(run_groups) or not runs:
        raise ValueError("per_group_ndcg: aligned non-empty inputs required")
    by_group: dict[str, list[float]] = {}
    for rels, g in zip(runs, run_groups):
        by_group.setdefault(g, []).append(ndcg_at_k(rels, k))
    means = {g: sum(v) / len(v) for g, v in by_group.items()}
    gap = (max(means.values()) - min(means.values())) if len(means) >= 2 else 0.0
    return {"ndcg": means, "gap": gap,
            "n": {g: len(v) for g, v in by_group.items()}}
