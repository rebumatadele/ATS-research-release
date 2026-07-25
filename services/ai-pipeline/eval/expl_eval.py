"""
Explanation quality for O3: ROUGE-L and BERTScore against reference
explanations (EXP-200 = GPT-4-written references, per methodology).

BERTScore uses a multilingual backbone so Amharic references score
meaningfully; both metrics return per-example lists for stats.py.
"""

from __future__ import annotations

from rouge_score import rouge_scorer

_BERT_MODEL = "bert-base-multilingual-cased"


def rouge_l(candidates: list[str], references: list[str]) -> dict:
    """Per-example and mean ROUGE-L F1."""
    if len(candidates) != len(references) or not candidates:
        raise ValueError("rouge_l: aligned non-empty inputs required")
    scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=False)
    per = [scorer.score(ref, cand)["rougeL"].fmeasure
           for cand, ref in zip(candidates, references)]
    return {"mean": sum(per) / len(per), "per_example": per}


def bertscore(candidates: list[str], references: list[str],
              batch_size: int = 16) -> dict:
    """Per-example and mean BERTScore F1 (multilingual BERT)."""
    if len(candidates) != len(references) or not candidates:
        raise ValueError("bertscore: aligned non-empty inputs required")
    import bert_score
    _, _, f1 = bert_score.score(candidates, references, model_type=_BERT_MODEL,
                                batch_size=batch_size, verbose=False)
    per = [float(x) for x in f1]
    return {"mean": sum(per) / len(per), "per_example": per,
            "model": _BERT_MODEL}
