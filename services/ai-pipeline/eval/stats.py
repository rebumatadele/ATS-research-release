"""
Statistical layer the reports claim: bootstrap CIs (n=1000), paired
bootstrap significance, Bonferroni correction.

Everything is seeded — the same inputs always produce the same intervals.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class BootstrapCI:
    mean: float
    lo: float
    hi: float
    n_resamples: int
    confidence: float


def bootstrap_ci(values: list[float], n_resamples: int = 1000,
                 confidence: float = 0.95, seed: int = 1729) -> BootstrapCI:
    """Percentile bootstrap CI over per-query metric values."""
    if not values:
        raise ValueError("bootstrap_ci: empty sample")
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(n_resamples))
    alpha = (1.0 - confidence) / 2.0
    lo_idx = int(alpha * n_resamples)
    hi_idx = min(n_resamples - 1, int((1.0 - alpha) * n_resamples))
    return BootstrapCI(mean=sum(values) / n, lo=means[lo_idx], hi=means[hi_idx],
                       n_resamples=n_resamples, confidence=confidence)


def paired_bootstrap_pvalue(a: list[float], b: list[float],
                            n_resamples: int = 1000, seed: int = 1729) -> float:
    """One-sided paired bootstrap: p = P(mean(a) <= mean(b)) under resampling
    of per-query pairs. Small p ⇒ system A reliably beats system B.
    `a[q]` and `b[q]` must be the same query's metric under the two systems.
    """
    if len(a) != len(b) or not a:
        raise ValueError("paired_bootstrap_pvalue: samples must be non-empty and aligned")
    rng = random.Random(seed)
    diffs = [x - y for x, y in zip(a, b)]
    n = len(diffs)
    worse = 0
    for _ in range(n_resamples):
        if sum(rng.choices(diffs, k=n)) / n <= 0.0:
            worse += 1
    return worse / n_resamples


def bonferroni(pvalues: dict[str, float], alpha: float = 0.01) -> dict[str, dict]:
    """Family-wise correction: each test is significant iff p < alpha / m."""
    m = len(pvalues)
    threshold = alpha / m if m else alpha
    return {name: {"p": p, "threshold": threshold, "significant": p < threshold}
            for name, p in pvalues.items()}
