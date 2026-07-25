"""Reproducible public-label benchmark on the Kaggle Resume Dataset.

The Kaggle corpus supplies an application-category column.  This module tests
whether a simple text classifier can recover that *dataset-provided* category
on a fixed held-out split.  It is deliberately not an applicant-ranking,
shortlisting, hiring-quality, fairness, or entity-extraction benchmark.

Run:
    .\\.venv\\Scripts\\python.exe services\\ai-pipeline\\eval\\real_cv_category_benchmark.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


REPO = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = REPO / "Examples" / "Dataset" / "Resume" / "Resume.csv"
DEFAULT_OUT = REPO / "reports" / "public_resume_category_benchmark.json"
SEED = 1729


def normalise_text(value: object) -> str:
    """Normalise whitespace for deterministic duplicate detection and modelling."""

    return re.sub(r"\s+", " ", str(value)).strip()


def prepare_records(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Validate schema, remove empty rows, then remove exact text duplicates.

    Exact-text de-duplication happens before the split.  It prevents a verbatim
    CV from appearing on both sides of the public-label benchmark and inflating
    the result.  This does not remove near duplicates or shared templates.
    """

    required = {"Resume_str", "Category"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")
    prepared = frame.loc[:, ["Resume_str", "Category"]].copy()
    rows_input = len(prepared)
    prepared = prepared.dropna(subset=["Resume_str", "Category"])
    prepared["text"] = prepared["Resume_str"].map(normalise_text)
    prepared["label"] = prepared["Category"].astype(str).str.strip()
    prepared = prepared.loc[(prepared["text"] != "") & (prepared["label"] != "")]
    rows_after_empty_drop = len(prepared)
    prepared["text_sha256"] = prepared["text"].map(
        lambda text: hashlib.sha256(text.encode("utf-8")).hexdigest()
    )
    prepared = prepared.drop_duplicates(subset=["text_sha256"], keep="first")
    prepared = prepared.loc[:, ["text", "label", "text_sha256"]].reset_index(drop=True)
    class_counts = prepared["label"].value_counts()
    unsupported = class_counts[class_counts < 2]
    if not unsupported.empty:
        raise ValueError(
            "Each class needs at least two samples for a stratified split; "
            f"unsupported classes: {unsupported.to_dict()}"
        )
    return prepared, {
        "rows_input": rows_input,
        "rows_after_empty_drop": rows_after_empty_drop,
        "exact_duplicate_rows_removed": rows_after_empty_drop - len(prepared),
        "rows_used": len(prepared),
        "n_categories": int(prepared["label"].nunique()),
    }


def _classifier() -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",
                    ngram_range=(1, 2),
                    min_df=2,
                    max_df=0.98,
                    max_features=60_000,
                    sublinear_tf=True,
                ),
            ),
            (
                "logreg",
                LogisticRegression(
                    C=4.0,
                    max_iter=2_500,
                    random_state=SEED,
                    solver="lbfgs",
                ),
            ),
        ]
    )


def evaluate_records(records: pd.DataFrame, test_size: float = 0.20) -> dict:
    """Fit the preregistered baseline and return serialisable held-out metrics."""

    train, test = train_test_split(
        records,
        test_size=test_size,
        random_state=SEED,
        stratify=records["label"],
    )
    model = _classifier()
    model.fit(train["text"], train["label"])
    predictions = model.predict(test["text"])
    labels = sorted(records["label"].unique().tolist())
    report = classification_report(
        test["label"],
        predictions,
        labels=labels,
        output_dict=True,
        zero_division=0,
    )
    per_class = {
        label: {
            key: float(report[label][key])
            for key in ("precision", "recall", "f1-score", "support")
        }
        for label in labels
    }
    return {
        "protocol": {
            "split": "stratified 80/20 hold-out",
            "seed": SEED,
            "test_size": test_size,
            "text_normalisation": "collapse whitespace; exact-text de-duplication before split",
            "model": "word TF-IDF (1-2 grams, min_df=2, max_features=60000) + multinomial logistic regression (C=4.0)",
        },
        "split": {"train_rows": len(train), "test_rows": len(test)},
        "metrics": {
            "accuracy": float(accuracy_score(test["label"], predictions)),
            "macro_f1": float(f1_score(test["label"], predictions, average="macro", zero_division=0)),
            "weighted_f1": float(f1_score(test["label"], predictions, average="weighted", zero_division=0)),
        },
        "labels": labels,
        "per_class": per_class,
        "confusion_matrix": confusion_matrix(test["label"], predictions, labels=labels).tolist(),
        "test_label_support": {label: int((test["label"] == label).sum()) for label in labels},
    }


def build_report(dataset: Path, test_size: float = 0.20) -> dict:
    frame = pd.read_csv(dataset)
    records, preparation = prepare_records(frame)
    report = evaluate_records(records, test_size=test_size)
    report.update(
        {
            "artifact_type": "public_dataset_category_classification_benchmark",
            "dataset": {
                "name": "Kaggle Resume Dataset (snehaanbhawal/resume-dataset)",
                "url": "https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset",
                "local_path": str(dataset.relative_to(REPO)).replace("\\", "/"),
                "provider_stated_license": "CC0: Public Domain",
                "provider_description": "Resume examples scraped from livecareer.com; Category is the job category associated with the resume.",
                "label_provenance": "dataset-provided category field; the available dataset metadata does not document independent human annotation or adjudication",
            },
            "preparation": preparation,
            "scope": "External text-category benchmark only.",
            "limitations": [
                "The Category field is not a recruiter relevance, shortlist, interview, hire, or job-performance label.",
                "Dataset-provided categories are not independently verified human annotations in this project.",
                "The corpus is English-only and contains public résumé examples/templates; it does not establish Amharic or deployment performance.",
                "This standalone classifier is a transparent external-data baseline, not the portal's applicant-ranking model.",
            ],
        }
    )
    return report


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--test-size", type=float, default=0.20)
    args = parser.parse_args(argv)
    if not 0 < args.test_size < 0.5:
        raise ValueError("--test-size must be between 0 and 0.5")
    report = build_report(args.dataset, test_size=args.test_size)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"metrics": report["metrics"], "split": report["split"], "out": str(args.out)}, indent=2))


if __name__ == "__main__":
    main()
