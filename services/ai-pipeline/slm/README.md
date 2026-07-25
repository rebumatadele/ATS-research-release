# SLM Module — QLoRA Fine-tuned Phi-3-mini

Fine-tunes Phi-3-mini-4k-instruct (3.8 B parameters) with **QLoRA**
(4-bit NF4 + LoRA r=16) on the bilingual instruction set built by
`scripts/dataset/build_instruction_dataset.py` (24,000 train / 200 dev rows),
so the model produces calibrated scores and Amharic / English explanations on
a single consumer GPU.

## Files

| File | Purpose |
|------|---------|
| `qlora_finetune.py` | Training entry point (Hugging Face Trainer + PEFT + bitsandbytes) |
| `inference.py` | `SLM.explain(candidate, job, language, graph_score)` runtime |

## Configuration

Key choices (in `qlora_finetune.py`): `r=16`, `α=32`, `dropout=0.05`, all
seven projections targeted, paged AdamW 8-bit, cosine schedule, NF4 double
quantization, bf16 compute.

## Train

```bash
# 8 GB GPU settings — seq-len 1536 covers the longest row (max 1,402 tokens)
python services/ai-pipeline/slm/qlora_finetune.py \
    --base   microsoft/Phi-3-mini-4k-instruct \
    --train  ./data/instructions/train.jsonl \
    --dev    ./data/instructions/dev.jsonl \
    --output ./models/slm/phi3-amen-qlora-adapter \
    --seq-len 1536 --batch 2 --grad-accum 16
```

## Inference

```python
# from a script with services/ai-pipeline on sys.path (see conftest.py)
from slm.inference import SLM

slm = SLM("microsoft/Phi-3-mini-4k-instruct",
          "./models/slm/phi3-amen-qlora-adapter")
out = slm.explain(candidate_json, job_json, language="am", graph_score=0.78)
```

## Status

Not yet trained — queued behind the NER run on the shared GPU. Design target
(O3): ROUGE-L ≥ 0.60 against GPT-4 reference explanations on the frozen
EXP-200 pair set (`data/benchmarks/pairs_exp_200.jsonl`). Measured results
will land in `models/slm/eval_metrics.json` and the research log.
