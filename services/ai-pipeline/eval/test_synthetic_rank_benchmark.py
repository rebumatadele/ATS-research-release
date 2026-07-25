from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.synthetic_rank_benchmark import grade_from_synthetic_score, skill_coverage_score


def test_relevance_bins_are_predeclared_and_exhaustive() -> None:
    assert [grade_from_synthetic_score(score) for score in (0, 39, 40, 59, 60, 79, 80, 100)] == [
        0, 0, 1, 1, 2, 2, 3, 3
    ]


def test_weighted_skill_coverage_is_identity_free() -> None:
    resume = {
        "name": "Must Not Matter",
        "skills": [{"esco_id": "a"}],
    }
    job = {
        "required_skills": [
            {"esco_id": "a", "importance": 0.7},
            {"esco_id": "b", "importance": 0.3},
        ]
    }
    assert skill_coverage_score(resume, job) == 0.7
