"""
Streamlit fairness dashboard for the bilingual ATS.

I expose six pages: Overview, Global SHAP, Per-instance, SMOTE protocol audit,
Drift monitor, and exportable Fairness Report Card (Mitchell et al., 2019).

Run:
    streamlit run -m services.ai-pipeline.fairness.dashboard -- `
        --features ./features/X_features.npz `
        --labels   ./features/y_labels.parquet `
        --ranker   ./models/ranker/lgbm_smote.bin `
        --protocol ./models/ranker/smote_protocol.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import streamlit as st
    import shap
    import lightgbm as lgb
    import scipy.sparse as sp
    import matplotlib.pyplot as plt
except Exception as exc:  # pragma: no cover
    print(f"[warn] heavy deps missing: {exc}", file=sys.stderr)
    st = None
    shap = None
    lgb = None


# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--features", type=Path, default=Path("./features/X_features.npz"))
    p.add_argument("--labels", type=Path, default=Path("./features/y_labels.parquet"))
    p.add_argument("--ranker", type=Path, default=Path("./models/ranker/lgbm_smote.bin"))
    p.add_argument("--protocol", type=Path, default=Path("./models/ranker/smote_protocol.json"))
    p.add_argument("--prepost", type=Path, default=Path("./models/ranker/fairness_pre_post.json"))
    p.add_argument("--feature-card", type=Path, default=Path("./features/feature_card.json"))
    return p.parse_args(sys.argv[1:])


@(st.cache_resource if st else lambda f: f)
def load_artifacts(args):
    X = sp.load_npz(args.features).toarray()
    y_df = pd.read_parquet(args.labels)
    y = y_df["category_id"].astype(int).values
    A = y_df["lang_amharic"].astype(int).values
    booster = lgb.Booster(model_file=str(args.ranker))
    protocol = json.loads(args.protocol.read_text())
    prepost = json.loads(args.prepost.read_text())
    feat_card = json.loads(args.feature_card.read_text())
    return X, y, A, booster, protocol, prepost, feat_card


def page_overview(prepost: dict) -> None:
    st.header("1 | Overall fairness metrics")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("DP gap (post)", f"{prepost['post']['dp_gap']:.3f}",
              delta=f"{prepost['post']['dp_gap'] - prepost['pre']['dp_gap']:+.3f}")
    c2.metric("EO gap (post)", f"{prepost['post']['eo_gap']:.3f}",
              delta=f"{prepost['post']['eo_gap'] - prepost['pre']['eo_gap']:+.3f}")
    c3.metric("Accuracy (post)", f"{prepost['post']['accuracy']:.3f}")
    c4.metric("nDCG@10 (post)", f"{prepost['post']['nDCG10']:.3f}")
    st.write("**Targets:** DP gap <= 0.05, nDCG@10 drop <= 2 pp.")


def page_shap_global(X, A, booster, feat_card):
    st.header("2 | Global SHAP importance, faceted by language")
    sample_idx = np.random.default_rng(1729).choice(X.shape[0], 1000, replace=False)
    explainer = shap.TreeExplainer(booster)
    sv = explainer.shap_values(X[sample_idx])
    if isinstance(sv, list):
        sv = sv[1]
    feat_names = (feat_card["numeric"]
                  + [f"sbert_{i}" for i in range(feat_card["sbert_dim"])]
                  + [f"esco_{i}" for i in range(feat_card["skill_pool_dim"])])
    feat_names += [f"tfidf_{i}" for i in range(X.shape[1] - len(feat_names))]
    A_sub = A[sample_idx]
    tab_en, tab_am = st.tabs(["English subgroup", "Amharic subgroup"])
    with tab_en:
        fig, _ = plt.subplots()
        shap.summary_plot(sv[A_sub == 0], X[sample_idx][A_sub == 0],
                          feature_names=feat_names, show=False, max_display=15)
        st.pyplot(fig); plt.close(fig)
    with tab_am:
        fig, _ = plt.subplots()
        shap.summary_plot(sv[A_sub == 1], X[sample_idx][A_sub == 1],
                          feature_names=feat_names, show=False, max_display=15)
        st.pyplot(fig); plt.close(fig)


def page_per_instance(X, y, A, booster):
    st.header("3 | Per-instance SHAP explanation")
    idx = st.number_input("Candidate row index", min_value=0,
                          max_value=int(X.shape[0]) - 1, value=0, step=1)
    row = X[idx]
    explainer = shap.TreeExplainer(booster)
    sv = explainer.shap_values(row.reshape(1, -1))
    if isinstance(sv, list):
        sv = sv[1]
    fig, _ = plt.subplots()
    expected = explainer.expected_value
    if isinstance(expected, list):
        expected = expected[1]
    shap.force_plot(expected, sv[0], row, matplotlib=True, show=False)
    st.pyplot(fig); plt.close(fig)
    st.write(f"True label: **{int(y[idx])}** | Protected: **{'Amharic' if A[idx] else 'English'}**")


def page_protocol(protocol: dict) -> None:
    st.header("4 | SMOTE protocol audit")
    st.write(f"Threshold tau = **{protocol['tau']}**, "
             f"flagged **{len(protocol['flagged_indices'])}** features.")
    df = pd.DataFrame({"feature": protocol["feature_names"],
                       "rho": [protocol["correlations"].get(f, 0.0)
                               for f in protocol["feature_names"]]})
    df["abs_rho"] = df["rho"].abs()
    df = df.sort_values("abs_rho", ascending=False).head(50)
    st.dataframe(df, height=400)


def page_card(prepost: dict, protocol: dict) -> None:
    st.header("5 | Export Fairness Report Card")
    card = {
        "model_name": "ATS-Bilingual / Phi-3-QLoRA + SHAP-SMOTE ranker",
        "version": "1.0.0",
        "trained_on": "Synthetic ATS-Bilingual-10k only; no recruiter labels collected",
        "fairness_pre": prepost["pre"],
        "fairness_post": prepost["post"],
        "smote_threshold": protocol["tau"],
        "flagged_features": len(protocol["flagged_indices"]),
        "intended_use": "Offline research audit of a proposed bilingual matching method; not an operational fairness claim.",
        "out_of_scope": ["Decisions without mandatory human review",
                         "Fairness conclusions without independent relevance labels",
                         "Highly regulated jurisdictions without local audit"],
        "responsible_party": "Rebuma Tadele Debebe",
        "license": "Apache-2.0",
        "release_date": "2026-05",
    }
    st.json(card)
    st.download_button("Download JSON", json.dumps(card, indent=2),
                       file_name="ats_fairness_card.json")


def main() -> None:
    if st is None:
        print("Install streamlit + shap + lightgbm to run this dashboard.")
        return
    args = parse_args()
    st.set_page_config(page_title="ATS Fairness Dashboard", layout="wide")
    st.title("ATS Fairness Dashboard")
    st.caption("Companion to my thesis evaluation chapter — Apache-2.0")
    X, y, A, booster, protocol, prepost, feat_card = load_artifacts(args)
    page = st.sidebar.radio("Section",
                            ["Overview", "Global SHAP", "Per-instance",
                             "SMOTE protocol", "Report card"])
    if page == "Overview":
        page_overview(prepost)
    elif page == "Global SHAP":
        page_shap_global(X, A, booster, feat_card)
    elif page == "Per-instance":
        page_per_instance(X, y, A, booster)
    elif page == "SMOTE protocol":
        page_protocol(protocol)
    else:
        page_card(prepost, protocol)


if __name__ == "__main__":
    main()
