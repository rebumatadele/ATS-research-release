# Public human-annotated data: permitted use and evidence boundaries

This project uses public sources only where the released task, licence, and
annotation provenance match the evaluation being reported. A public human label
is not automatically equivalent to a bilingual Ethiopian CV label or a
recruiter decision. The table below is the binding interpretation for the
manuscript and product documentation.

| Source | Released task and provenance | Current reproducible use | It does **not** establish |
|---|---|---|---|
| [Mehyaar Annotated NER PDF Resumes](https://huggingface.co/datasets/Mehyaar/Annotated_NER_PDF_Resumes) | Provider states that 5,029 English PDF-extracted IT CVs have manual skill spans; provider states MIT licence. | External exact-character-span benchmark for the 67-term project lexicon. | Amharic CV extraction, education/experience extraction, candidate-job relevance, fairness, or an automated decision threshold. |
| [CareerCorpus](https://data.mendeley.com/datasets/wzzwn37gmd/1) | 302 English resumes with two expert continuous ratings of resume-to-assigned-occupational-category fit; CC-BY-4.0. | Source agreement audit, stratified by occupational domain. | Resume-to-specific-job relevance, shortlist/interview/hire outcome, recruiter decision quality, or language-group fairness. |
| [ANEC](https://arxiv.org/abs/2207.00785) | Human-annotated Amharic named entities in news text. | Frozen external Amharic NER test. | CV-domain entity extraction or CV-skill extraction. |
| Kaggle Resume Dataset | Dataset-provided English resume categories; the metadata available in this project does not document human annotation or adjudication. | Public category-classification diagnostic. | Human ground truth of any kind, recruiter relevance, or parser accuracy. |
| Djinni recruitment profiles | Public anonymised English candidate profiles and job text, but no verified candidate-job outcomes in the CV table. | Potential future unlabelled robustness corpus, after licence/schema re-check. | Ranking labels, acceptance outcomes, or fairness ground truth. |

## Exclusions

- The DataTurks Kaggle resume-entity data is not included because its annotation
  and redistribution terms were not verified for this release.
- `netsol/resume-score-details` is not used as human validation because its card
  describes GPT-4o-generated assessments.
- Synthetic/project-generated labels are never relabelled as human evidence.

## Current public benchmark commands

The raw public data are deliberately ignored by Git. Download them into the
local cache, then create only the compact committed reports and derived figures:

```powershell
.\.venv\Scripts\python.exe scripts\dataset\download_public_human_annotated.py --source all
.\.venv\Scripts\python.exe services\ai-pipeline\eval\mehyaar_skill_span_benchmark.py
.\.venv\Scripts\python.exe services\ai-pipeline\eval\careercorpus_annotation_audit.py
.\.venv\Scripts\python.exe scripts\artifacts\generate_measured_figures.py
```

The Mehyaar report uses micro exact-offset precision, recall, and F1. Its gold
spans are unusually dense, and exact-boundary scoring counts a boundary mismatch
as an error. CareerCorpus reports macro-by-domain Pearson agreement as primary;
its pooled correlation is retained only as a non-primary diagnostic because
between-domain score variation can inflate it.

## Evidence still unavailable

No located public source replaces the following research requirements:

1. adjudicated bilingual Amharic-English CV entity spans covering actual layouts;
2. independently collected recruiter ratings of anonymised candidate-job pairs;
3. independent bilingual explanation references or HR usefulness ratings;
4. outcome-linked language-group fairness evidence; and
5. human layout/readability and semantic-consistency labels.

The Talent Portal remains review-gated. These benchmarks support research and
parser triage evaluation only; they do not authorise automatic rejection,
shortlisting, or hiring.
