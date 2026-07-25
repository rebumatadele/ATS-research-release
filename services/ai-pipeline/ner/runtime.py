"""Runtime helpers for BiLSTM-CRF NER inference.

I expose a small `NERInfer` class used by the end-to-end pipeline. The class
loads the checkpoint produced by `train_bilstm_crf.py` and offers a single
`__call__(text, language) -> list[Entity]` method.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .train_bilstm_crf import BiLSTMCRF, ID2TAG, NERDataset, TAG2ID, TAGS


@dataclass
class Entity:
    text: str
    label: str
    start: int
    end: int


class NERInfer:
    """Thin wrapper around a trained BiLSTM-CRF checkpoint."""

    def __init__(self, ckpt_path: Path | str, ft_am=None, ft_en=None,
                 device: Optional[str] = None) -> None:
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        # weights_only=False: our own checkpoints store a numpy scalar (dev_f1),
        # which torch>=2.6 rejects under the safe default.
        ckpt = torch.load(ckpt_path, map_location=self.device, weights_only=False)
        self.model = BiLSTMCRF(n_tags=len(TAGS)).to(self.device)
        self.model.load_state_dict(ckpt["model"])
        self.model.eval()
        self.ft_am, self.ft_en = ft_am, ft_en

    # ---------- helpers ---------------------------------------------------

    def _ensure_fasttext(self) -> None:
        if self.ft_am is None or self.ft_en is None:
            import fasttext
            if self.ft_am is None:
                self.ft_am = fasttext.load_model("./embeddings/cc.am.300.bin")
            if self.ft_en is None:
                self.ft_en = fasttext.load_model("./embeddings/cc.en.300.bin")

    @staticmethod
    def _tokenize(text: str) -> tuple[list[str], list[tuple[int, int]]]:
        toks, spans, i = [], [], 0
        while i < len(text):
            if text[i].isspace():
                i += 1
                continue
            j = i
            while j < len(text) and not text[j].isspace():
                j += 1
            toks.append(text[i:j])
            spans.append((i, j))
            i = j
        return toks, spans

    @staticmethod
    def _tags_to_entities(text: str, tokens: list[str],
                          spans: list[tuple[int, int]], tags: list[str]) -> list[Entity]:
        ents: list[Entity] = []
        cur_label: Optional[str] = None
        cur_start: Optional[int] = None
        cur_end = 0
        for tok, (s, e), tag in zip(tokens, spans, tags):
            if tag == "O":
                if cur_label is not None:
                    ents.append(Entity(text[cur_start:cur_end], cur_label,
                                       cur_start, cur_end))
                    cur_label = None
                continue
            prefix, label = tag.split("-", 1)
            if prefix == "B" or label != cur_label:
                if cur_label is not None:
                    ents.append(Entity(text[cur_start:cur_end], cur_label,
                                       cur_start, cur_end))
                cur_label, cur_start, cur_end = label, s, e
            else:
                cur_end = e
        if cur_label is not None:
            ents.append(Entity(text[cur_start:cur_end], cur_label, cur_start, cur_end))
        return ents

    # ---------- public ----------------------------------------------------

    @torch.inference_mode()
    def __call__(self, text: str, language: str = "en") -> list[Entity]:
        self._ensure_fasttext()
        tokens, spans = self._tokenize(text)
        if not tokens:
            return []
        ft = self.ft_am if language == "am" else self.ft_en
        word_emb = torch.tensor(np.stack([ft.get_word_vector(t) for t in tokens]),
                                dtype=torch.float32).unsqueeze(0).to(self.device)
        char_ids = NERDataset._char_ids(tokens).unsqueeze(0).to(self.device)
        mask = torch.ones(1, len(tokens), dtype=torch.bool, device=self.device)
        pred = self.model.predict(word_emb, char_ids, mask)[0]
        tags = [ID2TAG[t] for t in pred]
        return self._tags_to_entities(text, tokens, spans, tags)
