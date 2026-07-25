from __future__ import annotations

import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.mehyaar_skill_span_benchmark import metrics, span_counts, valid_gold_spans


def test_exact_span_metrics_use_micro_counts() -> None:
    counts = span_counts({(1, 4), (7, 10)}, {(1, 4), (12, 15)})
    assert counts == {"tp": 1, "fp": 1, "fn": 1}
    assert metrics(counts) == {"precision": 0.5, "recall": 0.5, "f1": 0.5}


def test_invalid_or_non_skill_annotations_are_excluded() -> None:
    spans, invalid = valid_gold_spans("Python and SQL", [[0, 6, "SKILL"], [11, 14, "SKILL"], [0, 2, "ORG"], [3, 99, "SKILL"]])
    assert spans == {(0, 6), (11, 14)}
    assert invalid == 2
