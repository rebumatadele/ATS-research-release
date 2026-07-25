"""
Known-answer tests for the evaluation harness.

Every expected value below is computed by hand (shown in comments), so a
regression here means the metric math itself broke — not a model.

Run:  python -m pytest services/ai-pipeline/eval/test_metrics.py -q
"""

from __future__ import annotations

import math

import pytest

from eval.fairness_eval import (demographic_parity_gap, equalized_odds_gap,
                                per_group_ndcg)
from eval.rank_eval import (average_precision, dcg_at_k, evaluate_ranking,
                            ndcg_at_k, reciprocal_rank)
from eval.stats import bonferroni, bootstrap_ci, paired_bootstrap_pvalue


# ---------------------------------------------------------------------------
# rank_eval
# ---------------------------------------------------------------------------

def test_dcg_hand_computed():
    # rels [3, 2, 0, 1], k=4:
    # (2^3-1)/log2(2) + (2^2-1)/log2(3) + 0 + (2^1-1)/log2(5)
    expected = 7.0 / 1.0 + 3.0 / math.log2(3) + 0.0 + 1.0 / math.log2(5)
    assert dcg_at_k([3, 2, 0, 1], 4) == pytest.approx(expected)


def test_ndcg_perfect_ranking_is_one():
    assert ndcg_at_k([3, 2, 1, 0], 4) == pytest.approx(1.0)


def test_ndcg_worst_ranking_hand_computed():
    # system order [0, 1, 2, 3] vs ideal [3, 2, 1, 0], k=4
    got = 0.0 + 1.0 / math.log2(3) + 3.0 / math.log2(4) + 7.0 / math.log2(5)
    ideal = 7.0 + 3.0 / math.log2(3) + 1.0 / math.log2(4) + 0.0
    assert ndcg_at_k([0, 1, 2, 3], 4) == pytest.approx(got / ideal)


def test_ndcg_no_relevant_items_is_zero():
    assert ndcg_at_k([0, 0, 0], 10) == 0.0


def test_ndcg_k_cuts_the_run():
    # only the top-1 counts at k=1; rel 0 at rank 1 -> 0
    assert ndcg_at_k([0, 3, 3], 1) == 0.0


def test_average_precision_hand_computed():
    # rels [1, 0, 1, 0]: hits at ranks 1 and 3 -> (1/1 + 2/3) / 2
    assert average_precision([1, 0, 1, 0]) == pytest.approx((1.0 + 2.0 / 3.0) / 2)


def test_reciprocal_rank():
    assert reciprocal_rank([0, 0, 1]) == pytest.approx(1.0 / 3.0)
    assert reciprocal_rank([0, 0, 0]) == 0.0


def test_evaluate_ranking_aggregates_mean():
    runs = [[1, 0], [0, 1]]  # RR = 1.0 and 0.5 -> MRR 0.75
    out = evaluate_ranking(runs, ks=(1,))
    assert out["mrr"] == pytest.approx(0.75)
    assert out["n_queries"] == 2
    assert len(out["per_query"]["rr"]) == 2


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------

def test_bootstrap_ci_constant_sample_is_degenerate():
    ci = bootstrap_ci([0.8] * 50)
    assert ci.mean == pytest.approx(0.8)
    assert ci.lo == pytest.approx(0.8)
    assert ci.hi == pytest.approx(0.8)


def test_bootstrap_ci_brackets_mean_and_is_deterministic():
    values = [0.1, 0.4, 0.35, 0.8, 0.95, 0.2, 0.6, 0.75, 0.5, 0.3]
    a = bootstrap_ci(values)
    b = bootstrap_ci(values)
    assert (a.lo, a.hi) == (b.lo, b.hi)          # same seed -> same interval
    assert a.lo <= a.mean <= a.hi


def test_paired_bootstrap_detects_clear_winner():
    a = [0.9] * 30
    b = [0.1] * 30
    assert paired_bootstrap_pvalue(a, b) == 0.0   # A always beats B
    assert paired_bootstrap_pvalue(b, a) == 1.0   # and never the reverse


def test_bonferroni_threshold():
    out = bonferroni({"t1": 0.004, "t2": 0.009}, alpha=0.01)
    assert out["t1"]["threshold"] == pytest.approx(0.005)
    assert out["t1"]["significant"] is True
    assert out["t2"]["significant"] is False


# ---------------------------------------------------------------------------
# fairness_eval
# ---------------------------------------------------------------------------

def test_dp_gap_hand_computed():
    # group a: 2/4 shortlisted = 0.5; group b: 3/4 = 0.75 -> gap 0.25
    decisions = [1, 1, 0, 0, 1, 1, 1, 0]
    groups = ["a", "a", "a", "a", "b", "b", "b", "b"]
    out = demographic_parity_gap(decisions, groups)
    assert out["gap"] == pytest.approx(0.25)
    assert out["rates"]["a"] == pytest.approx(0.5)
    assert out["rates"]["b"] == pytest.approx(0.75)


def test_dp_gap_zero_when_equal():
    out = demographic_parity_gap([1, 0, 1, 0], ["a", "a", "b", "b"])
    assert out["gap"] == 0.0


def test_eo_gap_hand_computed():
    # group a: TPR 1/2, FPR 0/1 ; group b: TPR 2/2, FPR 1/1
    # TPR gap 0.5, FPR gap 1.0 -> EO gap 1.0
    decisions = [1, 0, 0, 1, 1, 1]
    labels =    [1, 1, 0, 1, 1, 0]
    groups =    ["a", "a", "a", "b", "b", "b"]
    out = equalized_odds_gap(decisions, labels, groups)
    assert out["tpr"]["a"] == pytest.approx(0.5)
    assert out["tpr"]["b"] == pytest.approx(1.0)
    assert out["gap"] == pytest.approx(1.0)


def test_per_group_ndcg_gap():
    runs = [[3, 2, 1], [0, 1, 3], [3, 2, 1]]   # perfect, poor, perfect
    groups = ["en", "am", "en"]
    out = per_group_ndcg(runs, groups, k=3)
    assert out["ndcg"]["en"] == pytest.approx(1.0)
    assert out["ndcg"]["am"] < 1.0
    assert out["gap"] == pytest.approx(1.0 - out["ndcg"]["am"])
    assert out["n"] == {"en": 2, "am": 1}


# ---------------------------------------------------------------------------
# error paths
# ---------------------------------------------------------------------------

def test_empty_inputs_raise():
    with pytest.raises(ValueError):
        bootstrap_ci([])
    with pytest.raises(ValueError):
        paired_bootstrap_pvalue([1.0], [1.0, 2.0])
    with pytest.raises(ValueError):
        demographic_parity_gap([], [])
