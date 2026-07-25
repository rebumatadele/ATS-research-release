"""
Classic IR baselines: TF-IDF cosine, BM25, and multilingual SBERT.

Each ranker maps (job_text, candidate_texts) -> candidate indices in
descending relevance. Text preprocessing is deliberately minimal and
identical across baselines so comparisons are about the models.
"""

from __future__ import annotations


def _tokenize(text: str) -> list[str]:
    return text.lower().split()


class TfidfRanker:
    def rank(self, job_text: str, candidate_texts: list[str]) -> list[int]:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        vec = TfidfVectorizer()
        mat = vec.fit_transform([job_text] + candidate_texts)
        sims = cosine_similarity(mat[0:1], mat[1:]).ravel()
        return sorted(range(len(candidate_texts)), key=lambda i: -sims[i])


class BM25Ranker:
    def rank(self, job_text: str, candidate_texts: list[str]) -> list[int]:
        from rank_bm25 import BM25Okapi
        bm25 = BM25Okapi([_tokenize(t) for t in candidate_texts])
        scores = bm25.get_scores(_tokenize(job_text))
        return sorted(range(len(candidate_texts)), key=lambda i: -scores[i])


class SbertRanker:
    """paraphrase-multilingual-mpnet — handles Amharic and English."""

    def __init__(self, model_name: str = "paraphrase-multilingual-mpnet-base-v2"):
        self._model_name = model_name
        self._model = None

    def _ensure(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self._model_name)
        return self._model

    def rank(self, job_text: str, candidate_texts: list[str]) -> list[int]:
        from sentence_transformers.util import cos_sim
        m = self._ensure()
        emb = m.encode([job_text] + candidate_texts, convert_to_tensor=True,
                       show_progress_bar=False)
        sims = cos_sim(emb[0:1], emb[1:]).squeeze(0).tolist()
        return sorted(range(len(candidate_texts)), key=lambda i: -sims[i])
