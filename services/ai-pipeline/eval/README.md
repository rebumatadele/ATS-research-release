# Evaluation Harness

Every number in the thesis regenerates from this package. All metrics take
plain Python lists — no model objects — so the framework's components and
every baseline are scored by identical code paths.

| Module | Metrics | Thesis objective |
|--------|---------|------------------|
| `ner_eval.py` | seqeval P/R/F1, per-tag report, per-language buckets | O1 |
| `rank_eval.py` | nDCG@{1,5,10} (graded gains), MAP, MRR; per-query lists retained | O2 |
| `expl_eval.py` | ROUGE-L, BERTScore (multilingual BERT) | O3 |
| `fairness_eval.py` | Demographic-parity gap, equalized-odds gap, per-group nDCG | O4 |
| `latency_eval.py` | p50/p95 per stage + end-to-end, optional GPU energy (pynvml) | O5 |
| `stats.py` | Seeded percentile bootstrap CI (n=1000), one-sided paired bootstrap, Bonferroni (α=0.01) | all |
| `baselines/classic.py` | TF-IDF cosine, BM25, multilingual SBERT — one `rank()` interface | O2 |

## Design rules

- **Per-example outputs are always retained** (`per_query`, `per_example`)
  so `stats.py` can bootstrap over them.
- **Determinism:** every resampling routine takes a seed (default 1729);
  the same inputs always produce the same intervals.
- **Per-group honesty:** NER results bucket by language and ranking results
  by group, so Amharic performance is never hidden inside a mostly-English
  average.

## Tests

```bash
python -m pytest services/ai-pipeline/eval/test_metrics.py -q
```

17 hand-computed known-answer tests (expected values derived in comments).
A failure here means the metric math broke — not a model.

## Planned additions (Phase 3)

- `baselines/` zero-shot LLM adapters (Gemma via Ollama, GPT-4 via API).
- `run.py` suite runner: `python -m eval.run --suite all --out results/`
  regenerating the thesis result tables from frozen benchmark sets.
