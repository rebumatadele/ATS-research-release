# Synthetic ranking diagnostic protocol

`scripts/dataset/freeze_benchmarks.py` writes a deterministic
`ranking_synth_200.jsonl`: 200 test resumes, each with 25 fixed jobs. The
runner evaluates identity-stripped TF-IDF and weighted exact-ESCO-skill
coverage against grades derived from the existing synthetic `score_pair`
function.

```powershell
.\.venv\Scripts\python.exe -m scripts.dataset.freeze_benchmarks --seed 1729
.\.venv\Scripts\python.exe services\ai-pipeline\eval\synthetic_rank_benchmark.py
```

This produces `reports/benchmark_synthetic_ranking.json` and
`reports/figures/synthetic_ranking_benchmark.png`, including nDCG/MAP/MRR,
bootstrap confidence intervals and language-stratified shortlist metrics.

## Interpretation boundary

These are implementation and synthetic-task diagnostics only. The same skill
vocabulary drives both the synthetic label rule and the skill baseline, so it
would be misleading to describe the result as independent evidence of hiring
quality. The thesis must report it separately from future recruiter-labelled,
real-CV ranking and fairness results.
