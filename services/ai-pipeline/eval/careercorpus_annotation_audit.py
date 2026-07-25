"""Audit the dual independent expert scores in the public CareerCorpus.

The scores capture fit of a résumé to its assigned occupational category. They
are useful external human-annotation evidence, but are not candidate-job pairs,
recruiter shortlisting decisions, or bilingual fairness labels.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import pearsonr


REPO = Path(__file__).resolve().parents[3]


def agreement(frame: pd.DataFrame) -> dict[str, float | int | None]:
    left = frame["Annotator-1"].astype(float).to_numpy()
    right = frame["Annotator-2"].astype(float).to_numpy()
    correlation = None if len(frame) < 2 or np.std(left) == 0 or np.std(right) == 0 else float(pearsonr(left, right).statistic)
    return {
        "n": int(len(frame)),
        "pearson_r": None if correlation is None else round(correlation, 4),
        "mae": round(float(np.mean(np.abs(left - right))), 4),
        "mean_consensus_score": round(float(np.mean((left + right) / 2)), 4),
    }


def summarise(frame: pd.DataFrame) -> tuple[dict[str, dict[str, float | int | None]], dict[str, float | int | None]]:
    """Return domain-stratified agreement and a macro-by-domain primary summary.

    Pooled correlation is retained as a diagnostic only. The occupational domains
    have different score distributions, so pooling can overstate agreement.
    """

    by_domain = {str(domain): agreement(group) for domain, group in frame.groupby("Domain", sort=True)}
    valid_correlations = [float(item["pearson_r"]) for item in by_domain.values() if item["pearson_r"] is not None]
    domain_maes = [float(item["mae"]) for item in by_domain.values()]
    pooled = agreement(frame)
    overall = {
        "n_resumes": int(len(frame)),
        "macro_domain_pearson_r": round(float(np.mean(valid_correlations)), 4),
        "macro_domain_mae": round(float(np.mean(domain_maes)), 4),
        "pooled_pearson_r_nonprimary": pooled["pearson_r"],
        "pooled_mae": pooled["mae"],
        "mean_consensus_score": pooled["mean_consensus_score"],
    }
    return by_domain, overall


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=REPO / "data" / "external" / "careercorpus" / "CareerCorpus.xlsx")
    parser.add_argument("--out", type=Path, default=REPO / "reports" / "careercorpus_annotation_audit.json")
    args = parser.parse_args()
    frame = pd.read_excel(args.input)
    required = {"ID", "Domain", "Education", "Skills and Achievements", "Experience", "Job_type", "Annotator-1", "Annotator-2"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise RuntimeError(f"CareerCorpus schema changed; missing columns: {missing}")
    scores = frame[["Annotator-1", "Annotator-2"]].astype(float)
    if not ((scores >= 0).all().all() and (scores <= 1).all().all()):
        raise RuntimeError("CareerCorpus annotation scores must be in [0, 1]")
    by_domain, overall = summarise(frame)
    report = {
        "artifact_type": "public_dual_expert_resume_category_fit_audit",
        "dataset": {
            "name": "CareerCorpus",
            "doi": "10.17632/wzzwn37gmd.1",
            "url": "https://data.mendeley.com/datasets/wzzwn37gmd/1",
            "provider_stated_license": "CC-BY-4.0",
            "language": "English",
            "annotation_target": "continuous fit of a résumé to its assigned occupational category",
        },
        "n_resumes": int(len(frame)),
        "domains": by_domain,
        "overall": overall,
        "limitations": [
            "The expert scores are résumé-to-assigned-category fit, not résumé-to-job relevance labels.",
            "No accept/reject, shortlist, interview, hire, or job-performance outcome is supplied.",
            "The corpus is English-only and cannot establish Amharic performance or language-group fairness.",
            "Macro-by-domain agreement is primary because pooling different occupational categories inflates correlation through between-domain variation.",
            "This audit reports the source's independent score agreement; it does not turn the scores into an ATS decision threshold.",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"n_resumes": report["n_resumes"], "overall": report["overall"]}, indent=2))


if __name__ == "__main__":
    main()
