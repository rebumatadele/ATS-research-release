# Notebooks

Exploratory and analysis notebooks. **None have been executed yet** (0 cells
with output) — they are scaffolds pending their upstream artifacts, and the
referenced per-week reports were removed in the 2026-07-15 cleanup (see
`thesis/RESEARCH_LOG.md`). Canonical evaluation lives in
`services/ai-pipeline/eval/`, not here; these notebooks are for exploration
and figure prototyping only.

| Notebook | Description | Depends on |
|----------|-------------|------------|
| `feature_engineering.ipynb` | Builds the feature matrix consumed by the ranker | Trained NER + graph artifacts |
| `ner_training.ipynb` | Interactive NER training exploration (canonical trainer: `services/ai-pipeline/ner/train_bilstm_crf.py`) | Corpus + embeddings |
| `intermediate_metrics.ipynb` | Snapshot of every target metric | Phase 3 benchmark results |

## Run

```bash
pip install -r ../services/ai-pipeline/requirements.txt   # or the win-cu128 lock file
jupyter nbconvert --execute --to notebook --inplace feature_engineering.ipynb
```
