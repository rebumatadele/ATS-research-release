from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.real_cv_category_benchmark import normalise_text, prepare_records


def test_normalise_text_collapses_whitespace() -> None:
    assert normalise_text("  data\n\tengineering  ") == "data engineering"


def test_prepare_records_removes_exact_text_duplicates_before_split() -> None:
    frame = pd.DataFrame(
        {
            "Resume_str": ["Python\nSQL", "Python   SQL", "Kubernetes", "Design systems", "Design systems v2"],
            "Category": ["TECH", "TECH", "TECH", "DESIGN", "DESIGN"],
        }
    )
    records, summary = prepare_records(frame)
    assert len(records) == 4
    assert summary["exact_duplicate_rows_removed"] == 1
    assert set(records["label"]) == {"TECH", "DESIGN"}
