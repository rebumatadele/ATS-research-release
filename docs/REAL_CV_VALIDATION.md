# Real-CV extraction validation protocol

## Current deployment stance

The trained bilingual BiLSTM-CRF is retained as the reproducible baseline. Its
first real-English-CV audit found skill entities in only 13.3% of 150 sampled
Kaggle CVs. That is a domain-shift warning, not a performance claim. The
Talent Portal therefore keeps every application in `review_required` state and
has no automatic rejection route.

`ner/hybrid.py` adds two *shadow* sources: an exact, auditable skill lexicon
and optional multilingual GLiNER zero-shot extraction. Their outputs retain
source provenance (`bilstm-crf`, `lexicon-v1`, or `gliner-multi-v2.1`) so an
annotator can inspect disagreement. They are not a replacement for annotated
Amharic or English CV evaluation.

Long CVs are split into overlapping 160-word chunks before GLiNER inference,
with spans rebased to the original document. This avoids silently accepting
the model's 384-token truncation warning; chunk overlap duplicates are merged
by span and source.

## Reproduce the coverage comparison

```powershell
.\.venv\Scripts\python.exe -m pip install -r services\ai-pipeline\requirements.real-cv.txt
.\.venv\Scripts\python.exe scripts\models\download_gliner_model.py
.\.venv\Scripts\python.exe services\ai-pipeline\eval\compare_real_cv_extractors.py `
  --resumes .\Examples\Dataset\Resume\Resume.csv `
  --emb-en .\embeddings\cc.en.300.bin `
  --n 150 --gliner-device cuda
```

The download script intentionally writes a repository-local snapshot under
`models/gliner/`. That avoids Hugging Face cache symlink failures on Windows
accounts without Developer Mode or elevated symlink rights.

The command writes `reports/parse_coverage_real_compare.json`. For a
dependency-free local comparison, append `--skip-gliner`.

## Evidence still required before deployment

1. Create a consented, representative bilingual evaluation set with character
   offsets for skills, titles, education, organizations, certifications and
   experience; double annotate a held-out subset and report adjudication.
2. Report per-language and per-CV-layout precision, recall and F1 with bootstrap
   confidence intervals. Coverage alone is never a quality metric.
3. Measure downstream ranking agreement against independent HR relevance labels,
   stratified by language and applicant group. Do not use the deterministic
   synthetic score as the only ground truth.
4. Keep human review and an appeal/correction path until the governance body has
   approved pre-specified quality, subgroup, privacy and security criteria.

## Safety invariant

Parser output may support recruiter triage and transparency, but it must not
silently reject a candidate. The portal API enforces this by writing
`review_required` applications and emitting a reasoned audit event for every
review status update.
