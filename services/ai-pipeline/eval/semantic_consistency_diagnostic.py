"""Compare structural, lexical, and multilingual semantic matching signals.

This is a bilingual *synthetic diagnostic*: relevance grades come from the
project's deterministic score rule.  It answers whether the implemented
signals behave differently on the frozen benchmark, but it cannot establish
real hiring quality, layout/readability validity, or recruiter agreement.

Run:
    .\\.venv\\Scripts\\python.exe services\\ai-pipeline\\eval\\semantic_consistency_diagnostic.py --device cuda
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Iterable

import numpy as np
from scipy.stats import spearmanr
from sentence_transformers import SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer


REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.rank_eval import evaluate_ranking  # noqa: E402
from eval.stats import bootstrap_ci  # noqa: E402
from eval.synthetic_rank_benchmark import (  # noqa: E402
    _candidate_text,
    _job_text,
    _load_jsonl,
    _load_jobs,
    _load_resumes,
    grade_from_synthetic_score,
    skill_coverage_score,
)
from scripts.dataset.build_instruction_dataset import score_pair  # noqa: E402


DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
SEED = 1729


def _safe_spearman(left: list[float], right: list[float]) -> float | None:
    """Return a rounded rho or None when one score has no variation."""

    result = spearmanr(left, right)
    if not np.isfinite(result.statistic):
        return None
    return float(result.statistic)


def _confidence(metric: dict) -> dict:
    return {
        name: asdict(bootstrap_ci(values))
        for name, values in metric["per_query"].items()
        if name in {"ndcg@10", "ap", "rr"}
    }


def _serialise_ranking(metric: dict) -> dict:
    return {key: value for key, value in metric.items() if key != "per_query"}


def run_diagnostic(
    queries: list[dict],
    resumes: dict[str, dict],
    jobs: dict[str, dict],
    model_name: str = DEFAULT_MODEL,
    device: str | None = None,
) -> dict:
    """Evaluate three matching signals and their cross-signal correlations."""

    resume_ids = sorted({query["resume_id"] for query in queries})
    job_ids = sorted({job_id for query in queries for job_id in query["job_ids"]})
    candidate_text = {resume_id: _candidate_text(resumes[resume_id]) for resume_id in resume_ids}
    job_text = {job_id: _job_text(jobs[job_id]) for job_id in job_ids}

    vectorizer = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), sublinear_tf=True)
    vectorizer.fit([*candidate_text.values(), *job_text.values()])
    candidate_tfidf = {
        resume_id: vectorizer.transform([text]) for resume_id, text in candidate_text.items()
    }
    job_tfidf = {job_id: vectorizer.transform([text]) for job_id, text in job_text.items()}

    encoder = SentenceTransformer(model_name, device=device)
    embeddings = encoder.encode(
        [*candidate_text.values(), *job_text.values()],
        batch_size=32,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    candidate_embedding = {
        resume_id: embeddings[index] for index, resume_id in enumerate(resume_ids)
    }
    job_embedding = {
        job_id: embeddings[len(resume_ids) + index] for index, job_id in enumerate(job_ids)
    }

    methods = {"structural_skill_alignment": [], "lexical_tfidf": [], "semantic_sbert": []}
    raw = {name: [] for name in methods}
    groups: list[str] = []
    for query in queries:
        resume = resumes[query["resume_id"]]
        pair_jobs = [jobs[job_id] for job_id in query["job_ids"]]
        grades = [grade_from_synthetic_score(score_pair(resume, job)[0]) for job in pair_jobs]
        scores = {
            "structural_skill_alignment": [skill_coverage_score(resume, job) for job in pair_jobs],
            "lexical_tfidf": [
                float((candidate_tfidf[query["resume_id"]] @ job_tfidf[job_id].T).toarray()[0, 0])
                for job_id in query["job_ids"]
            ],
            "semantic_sbert": [
                float(np.dot(candidate_embedding[query["resume_id"]], job_embedding[job_id]))
                for job_id in query["job_ids"]
            ],
        }
        groups.append(query["group"])
        for name, values in scores.items():
            order = sorted(range(len(values)), key=lambda index: (-values[index], query["job_ids"][index]))
            methods[name].append([grades[index] for index in order])
            raw[name].extend(values)

    ranking = {}
    for name, runs in methods.items():
        metric = evaluate_ranking(runs)
        ranking[name] = {"ranking": _serialise_ranking(metric), "confidence_intervals": _confidence(metric)}

    correlations = {"overall": {}, "by_language": {}}
    semantic = raw["semantic_sbert"]
    correlations["overall"] = {
        "structural_vs_semantic": _safe_spearman(raw["structural_skill_alignment"], semantic),
        "lexical_vs_semantic": _safe_spearman(raw["lexical_tfidf"], semantic),
    }
    pairs_per_query = len(queries[0]["job_ids"])
    for group in sorted(set(groups)):
        indexes = [index for index, query_group in enumerate(groups) if query_group == group]
        pair_indexes = [offset for index in indexes for offset in range(index * pairs_per_query, (index + 1) * pairs_per_query)]
        correlations["by_language"][group] = {
            "structural_vs_semantic": _safe_spearman(
                [raw["structural_skill_alignment"][index] for index in pair_indexes],
                [semantic[index] for index in pair_indexes],
            ),
            "lexical_vs_semantic": _safe_spearman(
                [raw["lexical_tfidf"][index] for index in pair_indexes],
                [semantic[index] for index in pair_indexes],
            ),
            "queries": len(indexes),
            "pairs": len(pair_indexes),
        }
    return {
        "results": ranking,
        "correlations": correlations,
        "n_queries": len(queries),
        "pairs_per_query": pairs_per_query,
        "n_pairs": len(queries) * pairs_per_query,
        "groups": {group: groups.count(group) for group in sorted(set(groups))},
        "semantic_model": model_name,
        "device": device or "auto",
    }


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", type=Path, default=REPO / "data" / "benchmarks" / "ranking_synth_200.jsonl")
    parser.add_argument("--resumes", type=Path, default=REPO / "data" / "synthetic")
    parser.add_argument("--jobs", type=Path, default=REPO / "data" / "jobs")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--device", default=None)
    parser.add_argument("--out", type=Path, default=REPO / "reports" / "semantic_consistency_synthetic.json")
    args = parser.parse_args(argv)
    report = run_diagnostic(
        _load_jsonl(args.queries), _load_resumes(args.resumes), _load_jobs(args.jobs), args.model, args.device
    )
    report.update({
        "artifact_type": "synthetic_bilingual_structural_lexical_semantic_diagnostic",
        "query_source": str(args.queries.relative_to(REPO)).replace("\\", "/"),
        "methods": {
            "structural_skill_alignment": "identity-free exact ESCO skill coverage weighted by job importance",
            "lexical_tfidf": "identity-free candidate/job word TF-IDF (1-2 grams) cosine similarity",
            "semantic_sbert": "multilingual Sentence-BERT cosine similarity using the recorded model",
        },
        "label_protocol": "Synthetic score_pair grades: <40=0, 40-59=1, 60-79=2, >=80=3",
        "limitations": [
            "Relevance grades are deterministic project synthetic scores, not recruiter relevance labels.",
            "Structural alignment here means skill-profile structure, not PDF/DOCX layout quality.",
            "Lexical TF-IDF is not a language-independent readability measure.",
            "Correlations compare model signals; they do not establish semantic truth, fairness, or hiring suitability.",
            "This diagnostic does not answer the proposal's real-CV layout/readability research question; consented bilingual CV annotation is still required.",
        ],
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"n_pairs": report["n_pairs"], "results": report["results"], "correlations": report["correlations"]}, indent=2))


if __name__ == "__main__":
    main()
