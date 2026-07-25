"""
SHAP-guided SMOTE protocol for fairness mitigation.

I implement the protocol I describe in my thesis (Chapter on Fairness):
    1. Train a baseline gradient-boosted ranker on the full feature set.
    2. Compute TreeSHAP attributions for each (resume, job) pair.
    3. For each feature i, compute Pearson rho between SHAP_i and the
       protected attribute A (1 = Amharic).
    4. Pick the top-k features with |rho| > tau (default 0.30).
    5. Apply SMOTE only along those k axes within the minority subgroup
       (Amharic candidates), interpolating with k-NN of the same class.
    6. Re-train the ranker on the rebalanced dataset.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

@dataclass
class FairnessReport:
    dp_gap: float
    eo_gap: float
    accuracy: float
    nDCG10: float
    notes: str = ""


# ---------------------------------------------------------------------------
# Protocol class
# ---------------------------------------------------------------------------

@dataclass
class SHAPGuidedSMOTE:
    feature_names: list[str]
    flagged_indices: list[int] = field(default_factory=list)
    tau: float = 0.30
    correlations: dict[str, float] = field(default_factory=dict)

    @classmethod
    def fit(cls, X: np.ndarray, y: np.ndarray, A: np.ndarray, ranker,
            feature_names: list[str], tau: float = 0.30) -> "SHAPGuidedSMOTE":
        import shap
        log.info("Fitting baseline ranker for SHAP …")
        ranker.fit(X, y)
        log.info("Computing TreeSHAP …")
        explainer = shap.TreeExplainer(ranker)
        sv = explainer.shap_values(X)
        if isinstance(sv, list):
            sv = sv[1]
        log.info("Computing correlations with protected attribute …")
        rhos = np.array([np.corrcoef(sv[:, i], A)[0, 1] for i in range(X.shape[1])])
        flagged = np.where(np.abs(rhos) > tau)[0].tolist()
        log.info("Flagged %d / %d features (|rho| > %.2f)", len(flagged), X.shape[1], tau)
        return cls(feature_names=feature_names, flagged_indices=flagged, tau=tau,
                   correlations={feature_names[i]: float(rhos[i]) for i in range(X.shape[1])})

    def apply(self, X: np.ndarray, y: np.ndarray, A: np.ndarray,
              minority_value: int = 1, k: int = 5
              ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        from sklearn.neighbors import NearestNeighbors
        rng = np.random.default_rng(1729)

        minority_mask = (A == minority_value)
        n_min, n_maj = minority_mask.sum(), (~minority_mask).sum()
        n_to_create = n_maj - n_min
        if n_to_create <= 0:
            log.info("Already balanced; no SMOTE needed.")
            return X, y, A

        log.info("SMOTE: creating %d synthetic minority samples on %d flagged dims",
                 n_to_create, len(self.flagged_indices))

        Xm = X[minority_mask]
        ym = y[minority_mask]
        nbrs = NearestNeighbors(n_neighbors=k + 1).fit(Xm[:, self.flagged_indices])

        new_X = np.empty((n_to_create, X.shape[1]), dtype=X.dtype)
        new_y = np.empty(n_to_create, dtype=y.dtype)
        new_A = np.full(n_to_create, minority_value, dtype=A.dtype)

        for i in range(n_to_create):
            base_idx = rng.integers(n_min)
            base = Xm[base_idx]
            _, neigh = nbrs.kneighbors(base[self.flagged_indices].reshape(1, -1))
            partner_idx = rng.choice(neigh[0][1:])
            partner = Xm[partner_idx]
            alpha = rng.random()
            row = base.copy()
            for j in self.flagged_indices:
                row[j] = base[j] + alpha * (partner[j] - base[j])
            new_X[i] = row
            new_y[i] = ym[base_idx]

        return np.vstack([X, new_X]), np.concatenate([y, new_y]), np.concatenate([A, new_A])

    def audit_single(self, feats: np.ndarray, language: str) -> list[str]:
        flags: list[str] = []
        if language == "am" and len(self.flagged_indices) > 0:
            flags.append("amharic-flagged-feature-active")
        return flags

    def to_json(self) -> dict:
        return {"feature_names": self.feature_names,
                "flagged_indices": self.flagged_indices,
                "tau": self.tau, "correlations": self.correlations}

    @classmethod
    def from_pretrained(cls, path: str | Path) -> "SHAPGuidedSMOTE":
        d = json.loads(Path(path).read_text())
        return cls(**d)


# ---------------------------------------------------------------------------
# Tree explainer convenience
# ---------------------------------------------------------------------------

class TreeRankerExplainer:
    def __init__(self, ranker):
        import shap
        self._explainer = shap.TreeExplainer(ranker)

    def top_features(self, x: np.ndarray, k: int = 5) -> list[tuple[str, float]]:
        sv = self._explainer.shap_values(np.asarray(x).reshape(1, -1))
        if isinstance(sv, list):
            sv = sv[1]
        sv = sv[0]
        order = np.argsort(-np.abs(sv))[:k]
        return [(f"feat_{int(i)}", float(sv[i])) for i in order]


def load_lightgbm(model_path: str | Path):
    import lightgbm as lgb

    class _Wrapper:
        def __init__(self, booster):
            self._booster = booster

        def predict_proba(self, X):
            X = np.asarray(X)
            preds = self._booster.predict(X)
            if preds.ndim == 1:
                preds = np.column_stack([1 - preds, preds])
            return preds

    return _Wrapper(lgb.Booster(model_file=str(model_path)))


# ---------------------------------------------------------------------------
# Fairness metrics
# ---------------------------------------------------------------------------

def demographic_parity(y_pred: np.ndarray, A: np.ndarray) -> float:
    return float(abs(y_pred[A == 1].mean() - y_pred[A == 0].mean()))


def equal_opportunity(y_pred: np.ndarray, y_true: np.ndarray, A: np.ndarray) -> float:
    mask_a = (A == 1) & (y_true == 1)
    mask_b = (A == 0) & (y_true == 1)
    if mask_a.sum() == 0 or mask_b.sum() == 0:
        return float("nan")
    return float(abs(y_pred[mask_a].mean() - y_pred[mask_b].mean()))


def ndcg_at_k(y_true: np.ndarray, scores: np.ndarray, k: int = 10) -> float:
    order = np.argsort(-scores)
    top = y_true[order][:k]
    dcg = float(np.sum(top / np.log2(np.arange(2, len(top) + 2))))
    ideal = -np.sort(-y_true)[:k]
    idcg = float(np.sum(ideal / np.log2(np.arange(2, len(ideal) + 2))))
    return dcg / idcg if idcg else 0.0


def evaluate(ranker, X: np.ndarray, y: np.ndarray, A: np.ndarray) -> FairnessReport:
    proba = ranker.predict_proba(X)[:, 1]
    pred = (proba > 0.5).astype(int)
    return FairnessReport(
        dp_gap=demographic_parity(pred, A),
        eo_gap=equal_opportunity(pred, y, A),
        accuracy=float((pred == y).mean()),
        nDCG10=ndcg_at_k(y, proba, k=10),
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    import lightgbm as lgb
    import scipy.sparse as sp

    p = argparse.ArgumentParser(description="Run SHAP-guided SMOTE pipeline.")
    p.add_argument("--features", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--feature-card", type=Path, default=Path("./features/feature_card.json"))
    args = p.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)

    log.info("Loading feature matrix …")
    X = sp.load_npz(args.features).toarray()
    y_df = pd.read_parquet(args.labels)
    y = y_df["category_id"].astype(int).values
    A = y_df["lang_amharic"].astype(int).values

    feat_card = json.loads(args.feature_card.read_text())
    feat_names = (feat_card["numeric"]
                  + [f"sbert_{i}" for i in range(feat_card["sbert_dim"])]
                  + [f"esco_{i}" for i in range(feat_card["skill_pool_dim"])]
                  + [f"tfidf_{i}" for i in range(feat_card["tfidf_vocab_size"])])

    base_ranker = lgb.LGBMClassifier(n_estimators=400, learning_rate=0.05,
                                     max_depth=8, random_state=1729)
    pre = evaluate(base_ranker.fit(X, y), X, y, A)
    log.info("Pre-SMOTE: %s", pre)

    smote = SHAPGuidedSMOTE.fit(X, y, A, base_ranker, feature_names=feat_names, tau=0.30)
    X_aug, y_aug, _ = smote.apply(X, y, A)

    rebal_ranker = lgb.LGBMClassifier(n_estimators=400, learning_rate=0.05,
                                      max_depth=8, random_state=1729)
    rebal_ranker.fit(X_aug, y_aug)
    post = evaluate(rebal_ranker, X, y, A)
    log.info("Post-SMOTE: %s", post)

    rebal_ranker.booster_.save_model(str(args.output / "lgbm_smote.bin"))
    (args.output / "smote_protocol.json").write_text(json.dumps(smote.to_json(), indent=2))
    (args.output / "fairness_pre_post.json").write_text(json.dumps({
        "pre": pre.__dict__, "post": post.__dict__,
    }, indent=2))


if __name__ == "__main__":
    main()
