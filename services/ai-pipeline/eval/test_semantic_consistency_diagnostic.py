from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.semantic_consistency_diagnostic import _safe_spearman


def test_spearman_is_one_for_identical_ordering() -> None:
    assert _safe_spearman([0.1, 0.4, 0.3, 0.9], [1.0, 4.0, 3.0, 9.0]) == 1.0


def test_spearman_returns_none_for_constant_signal() -> None:
    assert _safe_spearman([0.5, 0.5, 0.5], [0.1, 0.2, 0.3]) is None
