"""Evaluate skill extraction against public manual English-CV span annotations.

This is an external parser benchmark only. It is not bilingual evaluation,
candidate-job relevance, recruiter decision evidence, fairness evaluation, or
evidence that an ATS may reject an applicant automatically.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
from typing import Iterable
import zipfile


REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from ner.hybrid import ExtractedEntity, RuleBasedSkillExtractor, default_skill_terms  # noqa: E402


def span_counts(gold: set[tuple[int, int]], predicted: set[tuple[int, int]]) -> dict[str, int]:
    true_positive = len(gold & predicted)
    return {"tp": true_positive, "fp": len(predicted - gold), "fn": len(gold - predicted)}


def metrics(counts: dict[str, int]) -> dict[str, float]:
    precision = counts["tp"] / max(1, counts["tp"] + counts["fp"])
    recall = counts["tp"] / max(1, counts["tp"] + counts["fn"])
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(2 * precision * recall / max(1e-12, precision + recall), 4),
    }


def valid_gold_spans(text: str, annotations: Iterable[object]) -> tuple[set[tuple[int, int]], int]:
    spans: set[tuple[int, int]] = set()
    invalid = 0
    for annotation in annotations:
        try:
            start, end, label = annotation  # type: ignore[misc]
            start, end = int(start), int(end)
        except (TypeError, ValueError):
            invalid += 1
            continue
        if not str(label).upper().startswith("SKILL") or not (0 <= start < end <= len(text)) or not text[start:end].strip():
            invalid += 1
            continue
        spans.add((start, end))
    return spans, invalid


def load_records(archive: Path) -> list[tuple[str, list[object]]]:
    records: list[tuple[str, list[object]]] = []
    with zipfile.ZipFile(archive) as zipped:
        for name in sorted(item for item in zipped.namelist() if item.lower().endswith(".json")):
            raw = json.loads(zipped.read(name).decode("utf-8", errors="replace"))
            records.append((str(raw.get("text", "")), list(raw.get("annotations", []))))
    return records


def entities_to_spans(entities: Iterable[ExtractedEntity]) -> set[tuple[int, int]]:
    return {(entity.start, entity.end) for entity in entities if entity.label == "SKILL"}


def evaluate(records: list[tuple[str, list[object]]]) -> dict[str, object]:
    extractor = RuleBasedSkillExtractor(default_skill_terms())
    aggregate = Counter()
    docs_with_gold = docs_with_prediction = 0
    invalid_annotations = 0
    gold_spans_total = 0
    predicted_spans_total = 0
    for text, annotations in records:
        gold, invalid = valid_gold_spans(text, annotations)
        predicted = entities_to_spans(extractor(text))
        aggregate.update(span_counts(gold, predicted))
        invalid_annotations += invalid
        gold_spans_total += len(gold)
        predicted_spans_total += len(predicted)
        docs_with_gold += bool(gold)
        docs_with_prediction += bool(predicted)
    counts = {name: int(aggregate[name]) for name in ("tp", "fp", "fn")}
    return {
        "exact_span": {**counts, **metrics(counts)},
        "coverage": {
            "documents_with_valid_gold_skill_pct": round(100 * docs_with_gold / max(1, len(records)), 2),
            "documents_with_predicted_skill_pct": round(100 * docs_with_prediction / max(1, len(records)), 2),
            "mean_unique_gold_spans_per_document": round(gold_spans_total / max(1, len(records)), 2),
            "mean_predicted_spans_per_document": round(predicted_spans_total / max(1, len(records)), 2),
        },
        "annotation_qc": {"invalid_or_non_skill_annotations": invalid_annotations},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=REPO / "data" / "external" / "mehyaar" / "ResumesJsonAnnotated.zip")
    parser.add_argument("--n", type=int, default=0, help="Seeded sample size; 0 evaluates every record.")
    parser.add_argument("--seed", type=int, default=1729)
    parser.add_argument("--out", type=Path, default=REPO / "reports" / "mehyaar_skill_span_benchmark.json")
    args = parser.parse_args()
    records = load_records(args.archive)
    if args.n:
        random.Random(args.seed).shuffle(records)
        records = records[: min(args.n, len(records))]
    report = {
        "artifact_type": "public_manual_resume_skill_span_benchmark",
        "dataset": {
            "name": "Mehyaar/Annotated_NER_PDF_Resumes",
            "url": "https://huggingface.co/datasets/Mehyaar/Annotated_NER_PDF_Resumes",
            "language": "English",
            "provider_stated_license": "MIT",
            "provider_stated_annotation": "manual IT-skill spans over PDF-extracted CV text",
        },
        "n_documents": len(records),
        "sample_seed": args.seed if args.n else None,
        "method": {"name": "RuleBasedSkillExtractor", "version": "lexicon-v1", "terms": len(default_skill_terms())},
        "result": evaluate(records),
        "limitations": [
            "This evaluates English IT-skill exact character spans only.",
            "It does not evaluate Amharic CVs, education, experience, layout, candidate-job relevance, interview outcomes, or hiring fairness.",
            "Provider-stated manual annotation is accepted as external provenance; this project did not re-annotate the corpus.",
            "The evaluator uses exact offsets, so semantically equivalent but boundary-different spans count as errors.",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"n_documents": report["n_documents"], "exact_span": report["result"]["exact_span"]}, indent=2))


if __name__ == "__main__":
    main()
