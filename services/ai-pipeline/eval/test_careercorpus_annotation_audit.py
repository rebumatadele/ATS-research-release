from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.careercorpus_annotation_audit import summarise


def test_summary_uses_macro_by_domain_as_primary_agreement() -> None:
    frame = pd.DataFrame({
        "Domain": ["A", "A", "A", "B", "B", "B"],
        "Annotator-1": [0.1, 0.5, 0.9, 0.2, 0.5, 0.8],
        "Annotator-2": [0.9, 0.5, 0.1, 0.2, 0.5, 0.8],
    })
    domains, overall = summarise(frame)
    assert domains["A"]["pearson_r"] == -1.0
    assert domains["B"]["pearson_r"] == 1.0
    assert overall["macro_domain_pearson_r"] == 0.0
    assert "pooled_pearson_r_nonprimary" in overall
