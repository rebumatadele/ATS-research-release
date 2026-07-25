# Fairness Module — SHAP Attribution & SHAP-Guided SMOTE

The thesis's novel contribution: SHAP attributions identify which features
mediate disparate impact between Amharic and English candidates, and SMOTE
rebalances only along those features inside the minority subgroup.

## Files

| File | Purpose |
|------|---------|
| `shap_smote.py` | `SHAPGuidedSMOTE` class + CLI; trains the rebalanced LightGBM ranker |
| `dashboard.py`  | Streamlit dashboard with five pages (Overview, Global SHAP, Per-instance, Protocol, Report card) |

## Run the protocol

```bash
python services/ai-pipeline/fairness/shap_smote.py \
    --features ./features/X_features.npz \
    --labels   ./features/y_labels.parquet \
    --output   ./models/ranker
```

## Launch the dashboard

```bash
streamlit run services/ai-pipeline/fairness/dashboard.py -- \
    --features ./features/X_features.npz \
    --labels   ./features/y_labels.parquet \
    --ranker   ./models/ranker/lgbm_smote.bin \
    --protocol ./models/ranker/smote_protocol.json
```

## Evaluation

Fairness metrics (demographic-parity gap, equalized-odds gap, per-group
nDCG) are computed by `eval/fairness_eval.py` on the frozen FAIR-1k pair set
(`data/benchmarks/pairs_fair_1k.jsonl`).

## Status

Implementation exists but has never been run on real features — the feature
matrix and labels it consumes are produced by the (not yet trained) ranker
stage. Design target (O4): demographic-parity gap ≤ 0.05. No measured result
exists yet.
