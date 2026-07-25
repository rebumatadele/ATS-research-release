"""Reproducible *diagnostic* ranking comparison on frozen synthetic queries.

This is deliberately not an end-to-end claim about real hiring. Relevance
grades come from the project synthetic rule scorer, so results reveal whether
implementations behave consistently on the generated task. They cannot prove
that a model ranks real candidates correctly or fairly.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.feature_extraction.text import TfidfVectorizer

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.fairness_eval import demographic_parity_gap, equalized_odds_gap, per_group_ndcg  # noqa: E402
from eval.rank_eval import evaluate_ranking  # noqa: E402
from eval.stats import bootstrap_ci, paired_bootstrap_pvalue  # noqa: E402
from scripts.dataset.build_instruction_dataset import score_pair  # noqa: E402


def grade_from_synthetic_score(score: int) -> int:
    """Predeclared 0--3 relevance bins; >=60 is a binary relevant item."""

    if score >= 80:
        return 3
    if score >= 60:
        return 2
    if score >= 40:
        return 1
    return 0


def skill_coverage_score(resume: dict, job: dict) -> float:
    """Identity-free weighted skill coverage, independent of education/category."""

    candidate_skills = {skill["esco_id"] for skill in resume["skills"]}
    total = sum(float(skill["importance"]) for skill in job["required_skills"])
    matched = sum(
        float(skill["importance"])
        for skill in job["required_skills"]
        if skill["esco_id"] in candidate_skills
    )
    return matched / total if total else 0.0


def _candidate_text(resume: dict) -> str:
    skills = " ".join(skill["label_en"] for skill in resume["skills"])
    titles = " ".join(item["title_en"] for item in resume["experience"])
    degrees = " ".join(item["degree"] for item in resume["education"])
    return f"{skills} {titles} {degrees} {' '.join(resume['certifications'])}"


def _job_text(job: dict) -> str:
    skills = " ".join(skill["label_en"] for skill in job["required_skills"])
    return f"{job['title_en']} {skills} {job['min_education']}"


def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _load_resumes(root: Path) -> dict[str, dict]:
    return {
        resume["id"]: resume
        for path in (root / "test").rglob("*.json")
        for resume in [json.loads(path.read_text(encoding="utf-8"))]
    }


def _load_jobs(root: Path) -> dict[str, dict]:
    return {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in root.glob("*.json")
    }


def _json_metric(metric: dict) -> dict:
    return {key: value for key, value in metric.items() if key != "per_query"}


def _confidence(metric: dict) -> dict:
    return {
        name: asdict(bootstrap_ci(values))
        for name, values in metric["per_query"].items()
        if name in {"ndcg@10", "ap", "rr"}
    }


def _write_figure(results: dict, output: Path) -> None:
    methods = list(results)
    values = [results[name]["ranking"]["ndcg@10"] for name in methods]
    errors = [
        results[name]["confidence_intervals"]["ndcg@10"]["hi"]
        - results[name]["confidence_intervals"]["ndcg@10"]["mean"]
        for name in methods
    ]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bars = ax.bar(methods, values, yerr=errors, capsize=5, color=["#3b82f6", "#10b981"])
    ax.set_ylim(0, 1)
    ax.set_ylabel("nDCG@10")
    ax.set_title("Synthetic rule-label diagnostic (95% bootstrap CI)")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.3f}", ha="center")
    fig.text(0.5, 0.01, "Not a real-hiring or independent-label result.", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180)
    plt.close(fig)


def run_benchmark(queries: list[dict], resumes: dict[str, dict], jobs: dict[str, dict]) -> dict:
    corpus = [_candidate_text(resume) for resume in resumes.values()] + [_job_text(job) for job in jobs.values()]
    vectorizer = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), sublinear_tf=True)
    vectorizer.fit(corpus)

    ranked_relevance = {"tfidf_text": [], "skill_coverage": []}
    groups: list[str] = []
    flat: dict[str, dict[str, list]] = {
        name: {"decisions": [], "labels": [], "groups": []}
        for name in ranked_relevance
    }
    for query in queries:
        resume = resumes[query["resume_id"]]
        candidates = [jobs[job_id] for job_id in query["job_ids"]]
        candidate_vector = vectorizer.transform([_candidate_text(resume)])
        job_vectors = vectorizer.transform([_job_text(job) for job in candidates])
        scores = {
            "tfidf_text": (job_vectors @ candidate_vector.T).toarray().ravel().tolist(),
            "skill_coverage": [skill_coverage_score(resume, job) for job in candidates],
        }
        grades = [grade_from_synthetic_score(score_pair(resume, job)[0]) for job in candidates]
        groups.append(query["group"])
        shortlist_size = max(1, math.ceil(len(candidates) * 0.25))
        for name, values in scores.items():
            order = sorted(range(len(candidates)), key=lambda index: (-values[index], query["job_ids"][index]))
            ranked_relevance[name].append([grades[index] for index in order])
            shortlist = set(order[:shortlist_size])
            flat[name]["decisions"].extend(int(index in shortlist) for index in range(len(candidates)))
            flat[name]["labels"].extend(int(grade >= 2) for grade in grades)
            flat[name]["groups"].extend([query["group"]] * len(candidates))

    results = {}
    for name, runs in ranked_relevance.items():
        ranking = evaluate_ranking(runs)
        results[name] = {
            "ranking": _json_metric(ranking),
            "confidence_intervals": _confidence(ranking),
            "per_language_ndcg10": per_group_ndcg(runs, groups, k=10),
            "shortlist_fairness": {
                "demographic_parity": demographic_parity_gap(flat[name]["decisions"], flat[name]["groups"]),
                "equalized_odds": equalized_odds_gap(flat[name]["decisions"], flat[name]["labels"], flat[name]["groups"]),
            },
            "per_query": ranking["per_query"],
        }
    comparison = {
        "paired_bootstrap_p_skill_coverage_gt_tfidf_ndcg10": paired_bootstrap_pvalue(
            results["skill_coverage"]["per_query"]["ndcg@10"],
            results["tfidf_text"]["per_query"]["ndcg@10"],
        )
    }
    for result in results.values():
        result.pop("per_query")
    return {"results": results, "comparison": comparison}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", type=Path, default=REPO / "data/benchmarks/ranking_synth_200.jsonl")
    ap.add_argument("--resumes", type=Path, default=REPO / "data/synthetic")
    ap.add_argument("--jobs", type=Path, default=REPO / "data/jobs")
    ap.add_argument("--out", type=Path, default=REPO / "reports/benchmark_synthetic_ranking.json")
    ap.add_argument("--figure", type=Path, default=REPO / "reports/figures/synthetic_ranking_benchmark.png")
    args = ap.parse_args()

    report = run_benchmark(_load_jsonl(args.queries), _load_resumes(args.resumes), _load_jobs(args.jobs))
    report.update({
        "artifact_type": "synthetic_rule_label_ranking_diagnostic",
        "queries": str(args.queries.relative_to(REPO)),
        "label_protocol": "score_pair bins: <40=0, 40-59=1, 60-79=2, >=80=3; relevant means >=60",
        "methods": {
            "tfidf_text": "identity-stripped candidate/job text cosine similarity",
            "skill_coverage": "identity-stripped exact ESCO skill coverage weighted by job importance",
        },
        "limitations": [
            "Labels are deterministic synthetic rule scores, not independent recruiter judgments.",
            "Skill coverage shares the synthetic task vocabulary and is expected to benefit from that alignment.",
            "Neither result is a real-CV, production-ranker, causal fairness, or human-evaluation claim.",
        ],
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_figure(report["results"], args.figure)
    print(json.dumps({name: value["ranking"] for name, value in report["results"].items()}, indent=2))
    print(f"Wrote {args.out}")
    print(f"Wrote {args.figure}")


if __name__ == "__main__":
    main()
