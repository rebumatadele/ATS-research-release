"""Compare real-CV extraction coverage without turning it into a quality claim.

The report is a shadow-evaluation artifact.  Coverage means that an extractor
emitted at least one entity; it is not span precision, recall, parsing
correctness, ranking quality, or evidence for automated applicant decisions.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Iterable

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from ner.hybrid import (  # noqa: E402
    ExtractedEntity,
    GLiNERResumeExtractor,
    RuleBasedSkillExtractor,
    default_skill_terms,
    merge_entities,
    project_skill_terms,
)


def _project_terms() -> list:
    records = []
    for path in sorted((REPO / "data" / "jobs").glob("*.json")):
        job = json.loads(path.read_text(encoding="utf-8"))
        records.extend(job.get("required_skills", []))
    return default_skill_terms() + project_skill_terms(records)


def _summary(entities_by_document: Iterable[list[ExtractedEntity]]) -> dict:
    documents = list(entities_by_document)
    total = len(documents)
    counts = [len(entities) for entities in documents]
    by_type: Counter[str] = Counter(
        entity.label for entities in documents for entity in entities
    )
    if not total:
        return {"n_resumes": 0, "coverage": {}, "entities_by_type": {}}
    ordered = sorted(counts)
    docs_with_any = sum(bool(entities) for entities in documents)
    docs_with_skill = sum(any(entity.label == "SKILL" for entity in entities) for entities in documents)
    return {
        "n_resumes": total,
        "coverage": {
            "docs_with_any_entity_pct": round(100 * docs_with_any / total, 1),
            "docs_with_skill_pct": round(100 * docs_with_skill / total, 1),
            "mean_entities_per_doc": round(sum(counts) / total, 1),
            "median_entities_per_doc": ordered[total // 2],
            "docs_with_zero_entities_pct": round(100 * (total - docs_with_any) / total, 1),
        },
        "entities_by_type": dict(by_type.most_common()),
    }


def _convert_neural(raw_entities: Iterable[object]) -> list[ExtractedEntity]:
    return [
        ExtractedEntity(
            text=str(entity.text),
            label=str(entity.label),
            start=int(entity.start),
            end=int(entity.end),
            source="bilstm-crf",
        )
        for entity in raw_entities
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resumes", type=Path, default=REPO / "Examples/Dataset/Resume/Resume.csv")
    ap.add_argument("--checkpoint", type=Path, default=REPO / "models/ner/bilstm_crf_amen_best.pt")
    ap.add_argument("--emb-en", type=Path, default=REPO / "embeddings/cc.en.300.bin")
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--max-chars", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1729)
    ap.add_argument("--skip-gliner", action="store_true", help="Run only reproducible local extractors.")
    ap.add_argument("--gliner-model", default="urchade/gliner_multi-v2.1")
    ap.add_argument("--gliner-threshold", type=float, default=0.35)
    ap.add_argument("--gliner-device", default="cuda")
    ap.add_argument("--out", type=Path, default=REPO / "reports/parse_coverage_real_compare.json")
    args = ap.parse_args()

    import pandas as pd
    import fasttext
    from ner.runtime import NERInfer

    frame = pd.read_csv(args.resumes)
    frame = frame.sample(n=min(args.n, len(frame)), random_state=args.seed)
    texts = [str(text)[: args.max_chars] for text in frame["Resume_str"].tolist()]
    categories = [str(category) for category in frame["Category"].tolist()]

    print("Loading BiLSTM-CRF and English FastText on CPU...", flush=True)
    ft_en = fasttext.load_model(str(args.emb_en))
    ner = NERInfer(args.checkpoint, ft_am=ft_en, ft_en=ft_en, device="cpu")
    lexicon = RuleBasedSkillExtractor(_project_terms())

    gliner = None
    if not args.skip_gliner:
        print(f"Loading GLiNER shadow extractor on {args.gliner_device}...", flush=True)
        gliner = GLiNERResumeExtractor(
            model_name=args.gliner_model,
            threshold=args.gliner_threshold,
            device=args.gliner_device,
        )

    by_method: dict[str, list[list[ExtractedEntity]]] = {
        "bilstm_crf": [],
        "lexicon_v1": [],
        "hybrid_local": [],
    }
    if gliner is not None:
        by_method["gliner_multi_v2_1"] = []
        by_method["hybrid_with_gliner"] = []
    examples = []

    for index, (text, category) in enumerate(zip(texts, categories), start=1):
        neural = _convert_neural(ner(text, language="en"))
        lexical = lexicon(text)
        local_hybrid = merge_entities(neural, lexical)
        by_method["bilstm_crf"].append(neural)
        by_method["lexicon_v1"].append(lexical)
        by_method["hybrid_local"].append(local_hybrid)
        hybrid = local_hybrid
        if gliner is not None:
            zero_shot = list(gliner(text))
            hybrid = merge_entities(local_hybrid, zero_shot)
            by_method["gliner_multi_v2_1"].append(zero_shot)
            by_method["hybrid_with_gliner"].append(hybrid)
        if len(examples) < 5:
            examples.append({
                "category": category,
                "text_head": text[:200],
                "lexicon_skills": [entity.text for entity in lexical[:12]],
                "hybrid_entities": [
                    {"text": entity.text, "label": entity.label, "source": entity.source}
                    for entity in hybrid[:20]
                ],
            })
        if index % 10 == 0 or index == len(texts):
            print(f"  {index}/{len(texts)} CVs", flush=True)

    report = {
        "artifact_type": "real_cv_shadow_extraction_coverage",
        "source": "Kaggle Resume corpus (English real-CV text)",
        "n_resumes": len(texts),
        "sample_seed": args.seed,
        "max_chars_per_resume": args.max_chars,
        "methods": {name: _summary(documents) for name, documents in by_method.items()},
        "gliner": None if gliner is None else {
            "model": args.gliner_model,
            "threshold": args.gliner_threshold,
            "device": args.gliner_device,
            "role": "shadow evaluation only",
        },
        "examples": examples,
        "limitations": [
            "Coverage is not precision, recall, calibrated confidence, or candidate-ranking quality.",
            "The Kaggle corpus is English-only; it does not validate Amharic extraction.",
            "No extractor result may trigger automatic rejection; the Talent Portal retains manual review.",
            "GLiNER output is zero-shot and must be manually annotated before production use.",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n===== REAL-CV SHADOW COVERAGE =====")
    for name, result in report["methods"].items():
        print(name, result["coverage"])
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
