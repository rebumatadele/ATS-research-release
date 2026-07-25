"""
Parse-robustness probe: run the trained BiLSTM-CRF NER over REAL résumés
(Kaggle Resume corpus, English) and measure how much it actually extracts.

Motivation: the whole pipeline is trained and evaluated on synthetic,
template-shaped data. Matching is format-blind by design — but only if
parsing is robust on real, messy text. The NER already scores 0.999 on
synthetic vs 0.777 on real Amharic (ANEC); this quantifies the same
domain-shift for real English CVs, which no prior step has touched.

Runs on CPU (device='cpu') so it never contends with a training GPU.
Loads only the English FastText model (Kaggle corpus is English) to keep
RAM within a 16 GB budget shared with a running trainer.

Usage
-----
    python services/ai-pipeline/eval/parse_coverage_real.py \
        --checkpoint ./models/ner/bilstm_crf_amen_best.pt \
        --resumes ./Examples/Dataset/Resume/Resume.csv \
        --emb-en ./embeddings/cc.en.300.bin --n 200
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", type=Path, default=REPO / "models/ner/bilstm_crf_amen_best.pt")
    ap.add_argument("--resumes", type=Path, default=REPO / "Examples/Dataset/Resume/Resume.csv")
    ap.add_argument("--emb-en", type=Path, default=REPO / "embeddings/cc.en.300.bin")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--max-chars", type=int, default=4000, help="Cap résumé length for speed.")
    ap.add_argument("--out", type=Path, default=REPO / "reports/parse_coverage_real.json")
    ap.add_argument("--seed", type=int, default=1729)
    args = ap.parse_args()

    import pandas as pd
    import fasttext
    from ner.runtime import NERInfer

    print("Loading real résumés…", flush=True)
    df = pd.read_csv(args.resumes)
    df = df.sample(n=min(args.n, len(df)), random_state=args.seed)
    texts = [str(t)[: args.max_chars] for t in df["Resume_str"].tolist()]
    cats = df["Category"].tolist()

    print("Loading FastText (en) on CPU…", flush=True)
    ft_en = fasttext.load_model(str(args.emb_en))
    # Reuse the en model for both slots: this corpus is English-only, so the
    # 'am' model is never needed — avoids a second ~3 GB load.
    ner = NERInfer(args.checkpoint, ft_am=ft_en, ft_en=ft_en, device="cpu")

    print(f"Running NER over {len(texts)} real résumés (CPU)…", flush=True)
    ENTITY_TYPES = ["PER", "ORG", "LOC", "SKILL", "EDU", "JOB_TITLE", "CERT", "EXP_YEARS"]
    per_doc_counts = []
    docs_with_skill = 0
    docs_with_any = 0
    total_by_type: Counter = Counter()
    examples = []

    for i, (text, cat) in enumerate(zip(texts, cats)):
        ents = ner(text, language="en")
        by_type = Counter(e.label for e in ents)
        per_doc_counts.append(sum(by_type.values()))
        total_by_type.update(by_type)
        if by_type.get("SKILL", 0) > 0:
            docs_with_skill += 1
        if sum(by_type.values()) > 0:
            docs_with_any += 1
        if i < 5:  # keep a few worked examples for qualitative inspection
            examples.append({
                "category": cat,
                "text_head": text[:200],
                "n_entities": sum(by_type.values()),
                "by_type": dict(by_type),
                "skills": [e.text for e in ents if e.label == "SKILL"][:12],
                "orgs": [e.text for e in ents if e.label == "ORG"][:6],
                "titles": [e.text for e in ents if e.label == "JOB_TITLE"][:6],
            })
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(texts)}", flush=True)

    n = len(texts)
    per_doc_counts.sort()
    report = {
        "n_resumes": n,
        "source": "Kaggle Resume corpus (real English résumés)",
        "coverage": {
            "docs_with_any_entity_pct": round(100 * docs_with_any / n, 1),
            "docs_with_skill_pct": round(100 * docs_with_skill / n, 1),
            "mean_entities_per_doc": round(sum(per_doc_counts) / n, 1),
            "median_entities_per_doc": per_doc_counts[n // 2],
            "docs_with_zero_entities_pct": round(100 * (n - docs_with_any) / n, 1),
        },
        "entities_by_type": dict(total_by_type.most_common()),
        "examples": examples,
        "note": (
            "Reference point: on synthetic résumés the same model tags 6 entity "
            "types densely (SKILL/ORG/JOB_TITLE dominate). Large gaps here vs "
            "that density indicate template-driven domain shift on real CVs."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n===== PARSE COVERAGE ON REAL RÉSUMÉS =====")
    print(json.dumps(report["coverage"], indent=2))
    print("entities by type:", dict(total_by_type.most_common()))
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
