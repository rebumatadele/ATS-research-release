"""Inference helper for the QLoRA fine-tuned SLM (Phi-3-mini + Amharic adapter).

I expose a single `SLM.explain(...)` method that returns a JSON dict containing
`score`, `explanation_en`, `explanation_am`, and `missing_skills`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)


def adapter_embedding_size(adapter: str | Path) -> int | None:
    """Read a saved adapter embedding shape without materialising the tensor."""

    try:
        from safetensors import safe_open

        with safe_open(str(Path(adapter) / "adapter_model.safetensors"), framework="pt", device="cpu") as handle:
            for key in ("base_model.model.model.embed_tokens.weight", "base_model.model.lm_head.weight"):
                if key in handle.keys():
                    return int(handle.get_slice(key).get_shape()[0])
    except (FileNotFoundError, ImportError, OSError):
        return None
    return None


class SLM:
    """Quantised Phi-3-mini-4k-instruct + my Amharic LoRA adapter."""

    def __init__(
        self,
        base: str,
        adapter: str | Path,
        device_map: str | dict[str, int | str] | None = None,
    ) -> None:
        # The fine-tuning run saved resized embedding / LM-head rows in the
        # adapter. Load that tokenizer first, then inspect the adapter's saved
        # shape and resize the fresh base model before PEFT loads its state.
        # The base model's padded vocab dimension is larger than `len(tok)`,
        # so the adapter tensor—not tokenizer length alone—is authoritative.
        self.tok = AutoTokenizer.from_pretrained(str(adapter), trust_remote_code=True)
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                 bnb_4bit_use_double_quant=True,
                                 bnb_4bit_compute_dtype=torch.bfloat16)
        # On the validated single-GPU system, ``device_map="auto"`` can
        # unnecessarily reserve CPU/disk offload and make a model that fits in
        # VRAM fail during quantised loading. Pinning the complete model to the
        # available CUDA device keeps the saved-adapter runtime reproducible.
        if device_map is None:
            device_map = {"": 0} if torch.cuda.is_available() else "cpu"
        log.info("Loading base model %s …", base)
        m = AutoModelForCausalLM.from_pretrained(base, quantization_config=bnb,
                                                 device_map=device_map,
                                                 trust_remote_code=True,
                                                 torch_dtype=torch.bfloat16)
        adapter_vocab = adapter_embedding_size(adapter)
        expected_vocab = max(len(self.tok), adapter_vocab or 0)
        if m.get_input_embeddings().num_embeddings != expected_vocab:
            log.info(
                "Resizing base token embeddings from %d to %d for the adapter state",
                m.get_input_embeddings().num_embeddings,
                expected_vocab,
            )
            m.resize_token_embeddings(expected_vocab, mean_resizing=True)
        log.info("Loading adapter from %s …", adapter)
        self.model = PeftModel.from_pretrained(m, str(adapter)).eval()

    @torch.inference_mode()
    def explain(self, candidate: dict, job: dict, *,
                language: str = "en", graph_score: float = 0.5,
                max_new: int = 256) -> dict:
        prompt = (
            f"<|user|>\nYou are a fair, bilingual recruiting assistant. "
            f"Given the candidate JSON and job JSON, return JSON with: "
            f"score (0-100), explanation in {language}, missing_skills (<=3). "
            f"Take the graph prior into account: graph_score={graph_score:.3f}.\n\n"
            f"<candidate_json>\n{json.dumps(candidate, ensure_ascii=False)}\n</candidate_json>\n"
            f"<job_json>\n{json.dumps(job, ensure_ascii=False)}\n</job_json>\n<|assistant|>\n"
        )
        device = next(self.model.parameters()).device
        ids = self.tok(prompt, return_tensors="pt").to(device)
        # Phi-3's pinned remote-code implementation predates Transformers'
        # DynamicCache API. Caching is not required for the bounded
        # explanation-only path and disabling it keeps inference compatible
        # across the validated Windows CUDA environment.
        out = self.model.generate(**ids, max_new_tokens=max_new,
                                  temperature=0.3, do_sample=True,
                                  pad_token_id=self.tok.eos_token_id,
                                  use_cache=False)
        text = self.tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
        try:
            return json.loads(text)
        except Exception:  # graceful fall-back when the model produces non-JSON.
            return {"raw": text, "parse_error": True}
