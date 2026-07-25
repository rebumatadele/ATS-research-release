# Changelog

All notable changes to this research repository are documented here, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Because this is a
thesis project rather than a released library, entries are grouped by date;
tags will be introduced at the demo milestone (`v1.0.0-demo`).

For fine-grained provenance (what ran, what was decided, what surprised), see
[`thesis/RESEARCH_LOG.md`](thesis/RESEARCH_LOG.md).

## [Unreleased]

### Added
- Live Talent Portal API (`services/resume-api/portal_api.py`) with a
  persistent transaction store, review-gated submissions, audit log, role
  checks, recruiter workflow, and graph projection; legacy Ollama/Neo4j demo
  remains isolated in `main.py`.
- Admin Control Center at `/admin`, live portal data layer, same-origin API
  proxy, contract tests, and verified portal screenshots in `reports/ui/`.
- `docs/PORTAL_OPERATIONS.md` with startup, safety, RBAC demo, and verification
  instructions.

### Changed
- The job portal no longer silently falls back to mock jobs/rankings. A backend
  outage is visible to the operator; Compose persists portal data and can run
  the portal/API pair without bringing up the legacy dependency stack.

### Safety
- Added an enforced manual-review gate for every real-CV submission. The UI
  surfaces the measured 13.3% real-CV parser coverage limitation, disables
  automated rejection, and records a reason for human status changes.

### In progress
- BiLSTM-CRF NER training (60 epochs) with per-source evaluation
  (synthetic dev vs held-out ANEC dev/test).
- QLoRA fine-tuning of Phi-3-mini queued behind the NER run
  (single 8 GB GPU).

### Pending decisions (advisor)
- D1: R-GCN scope vs timebox fallback.
- D2: HR-1k relevance-labeling strategy.
- D3: relabeling of previously reported (unverified) numbers.
- D4: linguist-validation protocol for the Amharic corpus.
- Dataset release license / embargo (planned CC-BY-SA-4.0).

## 2026-07-17 — Thesis reconciliation, QLoRA training, MLflow tracking

### Added
- `thesis/GROUND_TRUTH.md` — single source of measured truth; every results
  claim in the thesis is written against it.
- `scripts/thesis/render_thesis_html.py` — Markdown → print-ready HTML (Amharic
  Fidel support); produces a 28-page thesis PDF via Edge/Chrome headless.
- MLflow experiment-tracking service in `docker-compose.yml` (live dashboard at
  :5500); also runnable as a host process. QLoRA now logs to it.
- `qlora_finetune.py`: `--max-steps` (smoke test) and `--max-train-rows`
  (compute-budget subsample) flags; MLflow reporting.

### Changed
- `thesis/THESIS_MAIN.md` rewritten from a link-stub skeleton into a complete,
  self-contained document reconciled to measured reality: NER reported per
  source (0.999 synthetic / 0.777 frozen ANEC), O2/O4/O5 marked pending, O3 in
  progress. Real 6-service (+mlflow) stack and 8 GB RTX 5060 target.
- `objectives_and_methodology.md`, `dataset_documentation.md` reconciled (real
  split counts; human validation marked pending; template-not-GPT-4 generation).

### Fixed
- Removed the fabricated result set (F1 0.927, nDCG@10 0.881, ROUGE-L 0.612, DP
  gap 0.041, p95 2.72 s) and all dead `weekN/` links from the thesis.
- QLoRA crash on 8 GB (seq 1536/batch 2 → VRAM oversubscription → CUBLAS): fixed
  with seq 1024/batch 1/accum 16 (~1.9 s/example); full-corpus×3-epoch (~38 h)
  deferred to cloud, first adapter trained on an 8k×2 subsample.

## 2026-07-16 — GPU machine bring-up, evaluation harness, frozen benchmarks

### Added
- `services/ai-pipeline/eval/`: the evaluation harness — nDCG@k / MAP / MRR,
  seeded bootstrap CIs + paired bootstrap + Bonferroni, demographic-parity and
  equalized-odds gaps, per-group nDCG, ROUGE-L + multilingual BERTScore,
  latency p50/p95 + optional GPU energy, seqeval wrapper with per-language
  buckets, TF-IDF / BM25 / multilingual-SBERT baselines, and 17 hand-computed
  known-answer tests. Before this, nothing in the repository could compute a
  ranking, fairness, or significance number.
- `scripts/dataset/build_instruction_dataset.py` (T0.5): 500 seeded job
  postings (same ISCO/ESCO banks as the résumé generator) + 24,000 train /
  200 dev bilingual ChatML instruction rows with rule-based match targets.
  Candidate JSON passed to the SLM deliberately strips identity fields.
- `scripts/dataset/download_external.py` (T0.4): reproducible fetch of ANEC
  (author's repo, Apache-2.0, 6,540 sentences) and FastText cc.am/cc.en 300-d
  vectors.
- `scripts/dataset/freeze_benchmarks.py` (T0.7): frozen NER test sets
  (synthetic 1,000 + ANEC 654), LATENCY-1k / FAIR-1k / EXP-200 pair sets, and
  a committed SHA-256 `MANIFEST.json` so benchmark drift fails loudly.
- `services/ai-pipeline/requirements.win-cu128.lock.txt` (T0.1): verified
  environment freeze for Windows + Blackwell GPUs (RTX 50xx).

### Changed
- `ner/train_bilstm_crf.py`: `--anec` is now implemented (documented but
  absent before) with PERSON/LOCATION/ORGANIZATION→PER/LOC/ORG mapping and a
  seeded 80/10/10 split; evaluation is per-source (template-inflated synthetic
  dev vs real-text ANEC dev) with checkpoint selection on combined F1 and a
  full `reports/ner_eval.json`; FastText models are loaded sequentially into a
  vocab→vector cache instead of co-residing in RAM.

### Fixed
- `pytorch-crf==1.1.0` was a phantom pin (PyPI maximum is 0.7.2).
- The reference `torch==2.3.1` pin cannot drive Blackwell (sm_120) GPUs —
  documented and superseded by the cu128 lock file on such machines.
- Corpus determinism verified cross-platform: identical split counts, 183,614
  BIO tags, and 0 broken spans on both machines from seed 1729.

## 2026-07-15 — Repository cleanup, generator upgrade, first corpus

### Added
- Anti-leakage synthetic-résumé generator upgrade (T0.2): 12 role-conditioned
  narrative templates per language, curated Ethiopian identity banks
  (Fidel + Latin), character-level noise that never touches tagged entity
  fields, EN↔AM code-switching of job titles, varied section headers.
- ATS-Bilingual-10k corpus generated (T0.3, seed 1729): 10,000 documents,
  20.7% Amharic, 183,614 BIO tags, statistics in
  `scripts/dataset/CORPUS_STATS.md` (corpus itself regenerates; not committed).
- `thesis/RESEARCH_LOG.md`: dated provenance journal.

### Changed
- Repository reduced to research core: 156 files removed (enterprise infra,
  placeholder frontends, product docs); `docker-compose.yml` trimmed from 21
  services to 6.

### Fixed
- Generator crash: `Faker("am_ET")` raises `AttributeError` (no such locale) —
  the committed generator could never have produced an Amharic résumé;
  dependency removed in favor of curated identity banks.

### Security
- Real credentials had been committed in `.env` (public repo). `.gitignore`
  added and the file untracked. **The old passwords remain in git history and
  must be rotated before any deployment.**

## 2026-07-14 and earlier — Initial thesis scaffold

- Thesis narrative (`thesis/`), ~1,530 LOC pipeline scaffold
  (`services/ai-pipeline/`), Docker service stack, Kaggle Resume corpus
  examples, IEEE bibliography, ethics form.
