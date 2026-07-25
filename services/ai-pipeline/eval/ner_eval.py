"""
NER evaluation for O1: seqeval precision/recall/F1, overall and per tag,
optionally per language.

Inputs are BIO tag sequences (gold, predicted) — model-agnostic, so the
BiLSTM-CRF and any future transformer NER are scored identically.
"""

from __future__ import annotations

from seqeval.metrics import classification_report, f1_score, precision_score, recall_score


def evaluate_ner(golds: list[list[str]], preds: list[list[str]],
                 langs: list[str] | None = None) -> dict:
    """Returns {"overall": {p, r, f1}, "report": str, "per_language": {...}}.

    `langs[i]` (optional) assigns sentence i to a language bucket so Amharic
    performance is never hidden inside a mostly-English average.
    """
    if len(golds) != len(preds) or not golds:
        raise ValueError("evaluate_ner: aligned non-empty inputs required")
    out: dict = {
        "overall": {"precision": precision_score(golds, preds),
                    "recall": recall_score(golds, preds),
                    "f1": f1_score(golds, preds)},
        "report": classification_report(golds, preds, digits=3),
    }
    if langs is not None:
        if len(langs) != len(golds):
            raise ValueError("evaluate_ner: langs must align with sentences")
        buckets: dict[str, tuple[list, list]] = {}
        for g, p, lang in zip(golds, preds, langs):
            buckets.setdefault(lang, ([], []))
            buckets[lang][0].append(g)
            buckets[lang][1].append(p)
        out["per_language"] = {
            lang: {"precision": precision_score(g, p),
                   "recall": recall_score(g, p),
                   "f1": f1_score(g, p),
                   "n_sentences": len(g)}
            for lang, (g, p) in buckets.items()
        }
    return out
