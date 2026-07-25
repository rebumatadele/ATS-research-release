# A Hybrid Framework for Fair Bilingual Applicant Tracking System in Ethiopia

This repository is the public research release for the bilingual applicant-tracking framework developed by Rebuma Tadele Debebe and Melak Mesfin Ayenew at Addis Ababa Science and Technology University.

It contains the source code, experiment configurations, automated tests, derived metric artefacts, and programmatically generated figures used to evaluate the framework. The operational system separates bilingual evidence extraction, ESCO-linked representation, candidate-job ranking, evidence-constrained explanation, and mandatory human review.

## Public-release scope

This is a clean research archive created from the private development repository. It intentionally excludes:

- raw curriculum-vitae documents and redistributed third-party datasets;
- candidate or applicant records;
- credentials and local environment files;
- MLflow databases, caches, and workstation-specific logs;
- duplicate training checkpoints and optimiser state;
- journal correspondence and private submission files.

Public datasets must be obtained from their original repositories under their respective licences. Dataset provenance and evaluation boundaries are documented in [`docs/PUBLIC_HUMAN_ANNOTATED_DATA.md`](docs/PUBLIC_HUMAN_ANNOTATED_DATA.md), [`docs/PUBLIC_LABEL_BENCHMARK.md`](docs/PUBLIC_LABEL_BENCHMARK.md), and [`docs/REPRODUCING.md`](docs/REPRODUCING.md).

## Principal measured results

| Component | Evaluation | Result |
|---|---|---:|
| Named-entity recognition | Frozen human-annotated ANEC test | F1 0.7769 |
| Named-entity recognition | Synthetic CV development | F1 0.9986 |
| Public English CV extraction | Primary sequence-model skill-emission coverage, 150 CVs | 13.3% |
| Public English CV extraction | Provenance-preserving hybrid coverage, 150 CVs | 96.7% |
| Public English IT-skill extraction | Mehyaar exact-span lexicon evaluation | F1 0.0233 |
| Candidate-job ranking | Transparent skill coverage, 200 synthetic queries | nDCG@10 0.8895 |
| Candidate-job ranking | TF-IDF, same controlled query collection | nDCG@10 0.6675 |
| Candidate-job ranking | R-GCN, same controlled query collection | nDCG@10 0.6167 |
| Public CV category audit | 497 held-out English CVs | Macro F1 0.6073 |
| QLoRA | Final synthetic development loss | 0.0420 |
| QLoRA runtime verification | Controlled schema and evidence checks | 5/5 passed |

The units and limitations of these results are deliberately kept separate. Synthetic ranking grades are not recruiter judgements, document coverage is not span accuracy, and the language-group diagnostic is not a real-world discrimination estimate.

## Repository map

| Path | Contents |
|---|---|
| `services/ai-pipeline/` | NER, hybrid extraction, ranking, R-GCN, semantic and QLoRA code |
| `services/resume-api/` | Review-gated API, tenant boundaries and audit contracts |
| `services/job-portal/` | Applicant and reviewer interfaces |
| `scripts/` | Dataset, evaluation, validation and figure-generation workflows |
| `reports/` | Structured metrics, figures and validation summaries |
| `docs/` | Reproduction, dataset and evaluation documentation |
| `data/benchmarks/MANIFEST.json` | Frozen benchmark checksums |

## Reproduction

Create an isolated Python environment, install the requirements used by the relevant service, and follow [`docs/REPRODUCING.md`](docs/REPRODUCING.md). The focused validation suite is:

```powershell
python -m pytest `
  services/ai-pipeline/ner/test_hybrid.py `
  services/ai-pipeline/eval/test_metrics.py `
  services/ai-pipeline/eval/test_synthetic_rank_benchmark.py `
  services/ai-pipeline/eval/test_real_cv_category_benchmark.py `
  services/ai-pipeline/eval/test_mehyaar_skill_span_benchmark.py `
  services/ai-pipeline/eval/test_careercorpus_annotation_audit.py `
  services/ai-pipeline/gnn/test_train_rgcn.py `
  services/ai-pipeline/eval/test_semantic_consistency_diagnostic.py `
  services/resume-api/test_portal_api.py -q
```

The validated release passed 37 tests. Figures are regenerated from structured JSON results with:

```powershell
python scripts/artifacts/generate_measured_figures.py
```

## QLoRA adapter

The final adapter is distributed as a separate GitHub release asset so that large model weights do not enter normal Git history:

[`Phi3_Amharic_QLoRA_Adapter_v1.0.0.zip`](https://github.com/rebumatadele/ATS-research-release/releases/download/v1.0.0/Phi3_Amharic_QLoRA_Adapter_v1.0.0.zip)

See [`MODEL_CARD.md`](MODEL_CARD.md) and [`MODEL_ARTIFACT.json`](MODEL_ARTIFACT.json) for configuration, intended use, validation scope, and integrity information. The base model is not redistributed.

## Responsible use

This software is research decision support. It must not automatically reject, shortlist, or hire an applicant. Extracted evidence can be incomplete or incorrect, ranking experiments include synthetic supervision, and every consequential decision requires authorised human review.

## Citation and licence

Citation metadata are provided in [`CITATION.cff`](CITATION.cff). Project source code is released under Apache-2.0. Third-party datasets and models retain their original licences and must be downloaded from their original sources.
