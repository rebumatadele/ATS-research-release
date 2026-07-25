# Public résumé category benchmark

## Purpose

This benchmark supplies an external **text-category** check using the local
copy of Kaggle's Resume Dataset. It is intentionally separate from the Talent
Portal ranking pipeline. It does not measure applicant–job relevance,
shortlisting, interview selection, hiring, job performance, extraction span
accuracy, or group fairness.

The public source is [Kaggle Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset), which states a CC0 licence and describes the
`Category` column as the job category associated with a résumé. The available
dataset metadata does not document independent human annotation or
adjudication. This repository therefore calls it a **dataset-provided label**,
not a verified recruiter or human ground-truth label.

## Reproducible protocol

1. Read `Examples/Dataset/Resume/Resume.csv`.
2. Retain `Resume_str` and `Category`; remove empty rows.
3. Collapse whitespace and remove exact duplicate résumé texts before any
   train/test split. This prevents a verbatim document appearing on both sides.
4. Make a stratified 80/20 hold-out split with seed 1729.
5. Train a transparent TF-IDF word unigram/bigram plus multinomial logistic
   regression baseline.
6. Report held-out accuracy, macro-F1, weighted-F1, per-category F1, support,
   and a row-normalised confusion matrix.

Run it with:

```powershell
.\.venv\Scripts\python.exe services\ai-pipeline\eval\real_cv_category_benchmark.py
.\.venv\Scripts\python.exe scripts\artifacts\generate_measured_figures.py
```

## Current measured result

The current fixed protocol uses 2,481 non-empty, exact-text-deduplicated CVs
over 24 categories (1,984 train; 497 held out). It obtains 0.6700 accuracy,
0.6073 macro-F1, and 0.6492 weighted-F1. These values are stored in
`reports/public_resume_category_benchmark.json`; the generator produces the
per-class and confusion-matrix figures under `reports/figures/`.

Low-support classes are deliberately retained. BPO (four held-out texts) and
AUTOMOBILE (seven) score F1=0.00, so the overall accuracy must not be used as
a claim of uniform category performance.

## What would make a hiring-relevant benchmark

The next stage needs consented, representative Amharic–English CVs; annotated
entity spans with double annotation and adjudication; and independently judged,
anonymised candidate–job relevance labels. Only then can extraction precision
and recall, ranking metrics, calibration, and subgroup outcomes be reported as
recruitment-relevant evidence.
