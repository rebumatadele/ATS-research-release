"""BiLSTM-CRF Named-Entity Recognition module for bilingual (Amharic/English) resumes."""

from .runtime import NERInfer, Entity

__all__ = ["NERInfer", "Entity"]
