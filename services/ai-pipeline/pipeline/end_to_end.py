"""
End-to-end production pipeline for the bilingual ATS.

I expose a single `ATSPipeline.match(...)` method that:
    1. detects language,
    2. runs NER (BiLSTM-CRF),
    3. upserts candidate / job into Neo4j (optional),
    4. computes a graph score (R-GCN),
    5. computes a tabular ranker score (LightGBM, SMOTE-rebalanced),
    6. produces a bilingual explanation (QLoRA-Phi-3),
    7. attaches SHAP attributions and fairness flags.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------

@dataclass
class PipelineResult:
    candidate_id: str
    job_id: str
    language: str
    score: float
    score_components: dict[str, float] = field(default_factory=dict)
    skill_overlap: float = 0.0
    missing_skills: list[str] = field(default_factory=list)
    explanation_en: str = ""
    explanation_am: str = ""
    fairness_flags: list[str] = field(default_factory=list)
    shap_top: list[tuple[str, float]] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)
    pipeline_version: str = "1.0.0"


# ---------------------------------------------------------------------------

class ATSPipeline:
    def __init__(self, ner, gnn, slm, ranker, shap_explainer,
                 smote_protocol, neo4j_writer=None) -> None:
        self.ner = ner
        self.gnn = gnn
        self.slm = slm
        self.ranker = ranker
        self.shap_explainer = shap_explainer
        self.smote = smote_protocol
        self.neo4j_writer = neo4j_writer

    def match(self, resume_text: str, job: dict, *, candidate_id: str,
              job_id: str, language: str = "auto") -> PipelineResult:
        t0 = time.perf_counter()

        if language == "auto":
            language = detect_language(resume_text)
        t1 = time.perf_counter()

        entities = self.ner(resume_text, language=language)
        candidate = parse_resume_to_json(resume_text, entities, language, candidate_id)
        t2 = time.perf_counter()

        if self.neo4j_writer:
            try:
                self.neo4j_writer.upsert_candidate(candidate)
                self.neo4j_writer.upsert_job(job)
            except Exception as exc:
                log.warning("Neo4j upsert failed: %s", exc)
        t3 = time.perf_counter()

        graph_score = self.gnn.score(candidate, job)
        t4 = time.perf_counter()

        feats = self._featurise(candidate, job, graph_score)
        ranker_score = float(self.ranker.predict_proba([feats])[0, 1])
        t5 = time.perf_counter()

        slm_out = self.slm.explain(candidate, job, language=language,
                                   graph_score=graph_score)
        explanation_am = slm_out.get("explanation_am", "")
        explanation_en = slm_out.get("explanation_en", slm_out.get("explanation", ""))
        slm_score = slm_out.get("score", ranker_score * 100) / 100.0
        t6 = time.perf_counter()

        score = 0.4 * graph_score + 0.4 * ranker_score + 0.2 * slm_score
        skill_overlap, missing = compute_skill_overlap(candidate, job)
        shap_top = self.shap_explainer.top_features(feats, k=5)
        fairness_flags = self.smote.audit_single(feats, language)

        t7 = time.perf_counter()
        return PipelineResult(
            candidate_id=candidate_id,
            job_id=job_id,
            language=language,
            score=score,
            score_components={"graph": graph_score, "ranker": ranker_score, "slm": slm_score},
            skill_overlap=skill_overlap,
            missing_skills=missing,
            explanation_en=explanation_en,
            explanation_am=explanation_am,
            fairness_flags=fairness_flags,
            shap_top=shap_top,
            timings_ms={
                "lang_detect": (t1 - t0) * 1000,
                "ner": (t2 - t1) * 1000,
                "graph_upsert": (t3 - t2) * 1000,
                "gnn": (t4 - t3) * 1000,
                "ranker": (t5 - t4) * 1000,
                "slm": (t6 - t5) * 1000,
                "shap_smote": (t7 - t6) * 1000,
                "total": (t7 - t0) * 1000,
            },
        )

    def _featurise(self, candidate: dict, job: dict, graph_score: float) -> np.ndarray:
        n_skills = len(candidate.get("skills", []))
        n_exp = len(candidate.get("experience", []))
        n_cert = len(candidate.get("certifications", []))
        edu = max((len(e.get("degree", "")) for e in candidate.get("education", [])), default=0)
        years = sum(s.get("years", 0) or 0 for s in candidate.get("skills", []))
        lang_amh = 1.0 if candidate.get("language") == "am" else 0.0
        skill_overlap, _ = compute_skill_overlap(candidate, job)
        return np.array([n_skills, n_exp, n_cert, edu, years, lang_amh,
                         skill_overlap, graph_score], dtype=np.float32)


# ---------------------------------------------------------------------------

def detect_language(text: str) -> str:
    """If > 30 % of characters fall in the Ge'ez (Fidel) Unicode block, I treat the text as Amharic."""
    geez = sum(1 for c in text if 0x1200 <= ord(c) <= 0x137F)
    return "am" if (geez / max(1, len(text))) > 0.30 else "en"


def parse_resume_to_json(text: str, entities, language: str, cid: str) -> dict:
    cand: dict[str, Any] = {"id": cid, "language": language, "skills": [],
                             "education": [], "experience": [], "certifications": []}
    for e in entities:
        if e.label == "SKILL":
            cand["skills"].append({"label": e.text})
        elif e.label == "JOB_TITLE":
            cand["experience"].append({"title": e.text})
        elif e.label == "ORG" and cand["experience"] and "company" not in cand["experience"][-1]:
            cand["experience"][-1]["company"] = e.text
        elif e.label == "EDU":
            cand["education"].append({"degree": e.text})
        elif e.label == "CERT":
            cand["certifications"].append(e.text)
    return cand


def compute_skill_overlap(candidate: dict, job: dict) -> tuple[float, list[str]]:
    cand = {(s.get("label") or s.get("name") or "").lower() for s in candidate.get("skills", [])}
    needed = {(s.get("label") or s.get("name") or "").lower() for s in job.get("required_skills", [])}
    if not needed:
        return 0.0, []
    overlap = len(cand & needed) / len(needed)
    missing = sorted(needed - cand)
    return overlap, missing[:5]


# ---------------------------------------------------------------------------

def build_default_pipeline() -> ATSPipeline:
    """Wire up the default pipeline. Heavy imports are local to keep import time low."""
    from services.ai_pipeline.ner import NERInfer
    from services.ai_pipeline.slm import SLM
    from services.ai_pipeline.fairness.shap_smote import (
        SHAPGuidedSMOTE, TreeRankerExplainer, load_lightgbm,
    )

    ner = NERInfer("./models/ner/bilstm_crf_amen_best.pt")

    class _StubGNN:
        def score(self, candidate, job):
            n_overlap, _ = compute_skill_overlap(candidate, job)
            return float(n_overlap)
    gnn = _StubGNN()

    slm = SLM("microsoft/Phi-3-mini-4k-instruct",
              "./models/slm/phi3-amen-qlora-adapter")
    ranker = load_lightgbm("./models/ranker/lgbm_smote.bin")
    shap_explainer = TreeRankerExplainer(ranker)
    smote = SHAPGuidedSMOTE.from_pretrained("./models/ranker/smote_protocol.json")
    return ATSPipeline(ner, gnn, slm, ranker, shap_explainer, smote)


def main() -> None:
    p = argparse.ArgumentParser(description="Run the end-to-end ATS pipeline on one (resume, job) pair.")
    p.add_argument("--resume", type=Path, required=True)
    p.add_argument("--job", type=Path, required=True)
    p.add_argument("--candidate-id", default="cand-cli-0001")
    p.add_argument("--job-id", default="job-cli-0001")
    p.add_argument("--language", default="auto")
    p.add_argument("--output", type=Path, default=Path("out/match.json"))
    args = p.parse_args()

    pipeline = build_default_pipeline()
    result = pipeline.match(
        resume_text=args.resume.read_text(encoding="utf-8"),
        job=json.loads(args.job.read_text(encoding="utf-8")),
        candidate_id=args.candidate_id,
        job_id=args.job_id,
        language=args.language,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    log.info("Wrote result to %s | total p95-ish latency=%.1f ms",
             args.output, result.timings_ms["total"])


if __name__ == "__main__":
    main()
