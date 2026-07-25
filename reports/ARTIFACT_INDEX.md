# Artifact library

This index separates measured evidence from work that remains experimental or
unvalidated. It is the hand-off point for the thesis and IEEE manuscript.

## Reproducible checks

| Check | Command | Current result |
|---|---|---|
| AI-pipeline tests | `python -m pytest services/ai-pipeline/ner/test_hybrid.py services/ai-pipeline/eval/test_metrics.py services/ai-pipeline/eval/test_synthetic_rank_benchmark.py services/ai-pipeline/eval/test_real_cv_category_benchmark.py services/ai-pipeline/eval/test_mehyaar_skill_span_benchmark.py services/ai-pipeline/eval/test_careercorpus_annotation_audit.py services/ai-pipeline/gnn/test_train_rgcn.py services/ai-pipeline/eval/test_semantic_consistency_diagnostic.py -q` | 31 passed in the current focused rerun |
| Portal API contracts | `python -m pytest services/resume-api/test_portal_api.py -q` | 6 passed; includes tenant-bound JWT access and QLoRA non-interference |
| QLoRA GPU runtime smoke | `python scripts/validation/qlora_runtime_smoke.py --author-verified` | passed; adapter state (32,075 embedding rows) loads on GPU, returns schema-valid output, passes five controlled factual checks, and has manual first-author verification |
| Portal lint/build | `npm.cmd run lint && npm.cmd run build` in `services/job-portal` | passed |
| Compose syntax | `docker compose config -q` | passed |

## Measured model artifacts

- `ner_eval.json`: synthetic dev F1 0.9986, ANEC dev F1 0.7875, frozen ANEC
  test F1 0.7769. Use the ANEC result for external-domain claims.
- `parse_coverage_real.json`: 150 real English CVs; only 13.3% contained a
  detected skill. This supports the enforced manual-review gate.
- `parse_coverage_real_compare.json`: same 150 fixed CVs, evaluated with a
  provenance-preserving hybrid of lexicon and GLiNER extraction. Full hybrid
  skill-emission coverage is 96.7%,
  but this is coverage—not extraction accuracy or automated-decision evidence.
- `qlora_eval_metrics.json`: synthetic instruction dev loss 0.0420 at step
  1,000. It is not a human quality or independent-reference metric.
- `qlora_adapter_config.json`: Phi-3-mini QLoRA configuration (`r=16`,
  `alpha=32`).
- `validation/qlora_runtime_smoke.json`: measured saved-adapter GPU verification.
  The 32.66-second cold-start run returned the required schema and passed all
  five checks for non-empty output, bounded score, matched skills, and missing
  skill identification. Manual verification by the first author is
  recorded separately from independent or blinded review.
- `benchmark_synthetic_ranking.json`: 200 frozen synthetic ranking queries.
  TF-IDF nDCG@10 0.6675; rule-aligned skill coverage 0.8895. Labels are generated
  by the project rule scorer, so these are diagnostics only.
- `rgcn_synthetic_eval.json`: 40-epoch native-PyTorch R-GCN diagnostic, nDCG@10
  0.6167 (95% bootstrap CI [0.5877, 0.6473]); it does not beat TF-IDF here.
- `semantic_consistency_synthetic.json`: CUDA-run, 5,000-pair comparison of
  structural skill alignment, TF-IDF, and multilingual Sentence-BERT. nDCG@10
  is 0.8895, 0.6528, and 0.6752 respectively; it measures synthetic signal
  agreement only, not real-CV layout, readability, or human semantic quality.
- `public_resume_category_benchmark.json`: fixed public-resume **category**
  benchmark; 2,481 exact-text-deduplicated English CVs, 497 held out, accuracy
  0.6700 and macro-F1 0.6073 over 24 occupational categories in the original
  dataset. This is not
  a recruiter relevance, shortlisting, interview, hire, fairness, or CV-parser
  accuracy result; see `docs/PUBLIC_LABEL_BENCHMARK.md`.

- `mehyaar_skill_span_benchmark.json`: public English IT-skill span benchmark
  over 5,029 CVs documented as manually annotated. The compact
  67-term lexicon obtains exact-span precision 0.5895, recall 0.0119, and
  F1 0.0233. This is an external parser result only; it is not Amharic CV,
  relevance, fairness, or hiring-outcome evidence.
- `careercorpus_annotation_audit.json`: audit of 302 public English resumes
  with two expert resume-to-assigned-category-fit scores. Primary macro-by-domain
  Pearson agreement is 0.5858 and macro MAE is 0.1064. The non-primary pooled
  correlation is retained for transparency; it is not candidate-job relevance.

## Generated figures

Run `python scripts/artifacts/generate_measured_figures.py` to regenerate:

- `figures/ner_source_f1.png`
- `figures/hybrid_framework_process.png`
- `figures/ner_anec_entity_f1.png`
- `figures/ner_training_curve.png`
- `figures/qlora_loss_curve.png`
- `figures/real_cv_parser_coverage.png`
- `figures/real_cv_hybrid_coverage.png`
- `figures/synthetic_ranking_benchmark.png`
- `figures/synthetic_ranking_comparison.png`
- `figures/synthetic_language_fairness_diagnostic.png`
- `figures/synthetic_semantic_consistency_comparison.png`
- `figures/synthetic_signal_correlation.png`
- `figures/public_resume_category_per_class_f1.png`
- `figures/public_resume_category_confusion_matrix.png`
- `figures/public_manual_skill_span_benchmark.png`
- `figures/public_dual_expert_category_fit_agreement.png`

`figures_manifest.json` names the precise source files and caveats.

## Live product evidence

- `ui/talent-portal-jobs.png`: public live jobs view.
- `ui/recruiter-ranking-evidence.png`: review-gated ranking evidence.
- `ui/admin-control-center.png`: Admin Control Center, audit and graph view.
- `../docs/PRODUCTION_RELEASE.md`: launch gate, QLoRA operating contract,
  and separation of service data from future research data.
- `../thesis/pdf/Hybrid_Framework_Bilingual_ATS_Manuscript_Final.pdf`: proposal-aligned,
  programmatically built IMRaD review manuscript with measured figures and tables.
- `../thesis/docx/Hybrid_Framework_Bilingual_ATS_Manuscript_Final.docx`: editable
  journal-submission companion built from the same Markdown, report JSON, and figures.
- `../thesis/pdf/Hybrid_Framework_Bilingual_ATS_Complete_Thesis_Final.pdf`: complete
  evidence-bound thesis, generated from `thesis/THESIS_MAIN.md` with the full
  benchmark figure library, objective-to-evidence matrix, reproducibility record,
  and decision-support ethics boundary.
- `../thesis/docx/Hybrid_Framework_Bilingual_ATS_Complete_Thesis_Final.docx`: editable
  formal thesis companion with the proposal-based cover, approval page, and academic
  running header/footer. Both final editable deliverables pass the repository
  accessibility audit with zero findings.

## Not yet reportable as final research findings

- Human-labelled real-CV ranking performance and fairness; synthetic diagnostics
  do not substitute for this evidence.
- Independent explanation-quality evaluation (EXP-200 references).
- Human-labelled ranking and fairness evaluation; current R-GCN result is a
  synthetic negative diagnostic and the live path remains transparent skill overlap.
- Real-CV parsing performance after retraining on diverse, consented CVs.
- Real-CV PDF/DOCX structural-layout and bilingual readability correlation with
  human semantic-consistency annotations (the current signal diagnostic is not this study).
- Human-labelled candidate–job relevance, shortlist, interview, hire, and
  fairness outcomes; the public Kaggle category field does not provide them.
