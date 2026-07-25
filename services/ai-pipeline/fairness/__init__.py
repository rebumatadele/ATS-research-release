"""Fairness module: SHAP attribution + SHAP-guided SMOTE rebalancing."""

from .shap_smote import SHAPGuidedSMOTE, TreeRankerExplainer

__all__ = ["SHAPGuidedSMOTE", "TreeRankerExplainer"]
