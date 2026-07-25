"""
QLoRA fine-tuning of a Small Language Model for bilingual résumé matching.

I fine-tune Phi-3-mini-4k-instruct on my 28 412-row bilingual instruction
dataset using 4-bit NF4 quantisation + LoRA adapters (Dettmers et al., 2023).
Configuration is documented in `thesis/week3_ner/qlora_configuration.md`.

Inputs
------
- data/instructions/{train,dev}.jsonl        (ChatML-formatted, 28 412 / 200)
- tokenizer/phi3_amharic_extension/          (4 096 added Amharic BPE merges)

Outputs
-------
- models/slm/phi3-amen-qlora-adapter/        (~ 47 MB adapter)
- models/slm/eval_metrics.json

Usage
-----
    accelerate launch -m services.ai-pipeline.slm.qlora_finetune `
        --base   microsoft/Phi-3-mini-4k-instruct `
        --train  ./data/instructions/train.jsonl `
        --dev    ./data/instructions/dev.jsonl `
        --output ./models/slm/phi3-amen-qlora-adapter
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    Trainer,
    TrainingArguments,
    default_data_collator,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="QLoRA fine-tuning for bilingual ATS SLM.")
    p.add_argument("--base", default="microsoft/Phi-3-mini-4k-instruct")
    p.add_argument("--train", required=True)
    p.add_argument("--dev", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--seq-len", type=int, default=2048)
    p.add_argument("--seed", type=int, default=1729)
    p.add_argument("--tokenizer-extension", default="./tokenizer/phi3_amharic_extension")
    p.add_argument("--max-steps", type=int, default=-1,
                   help="Cap total optimizer steps (>0). Use for smoke tests before "
                        "committing to a full run.")
    p.add_argument("--max-train-rows", type=int, default=-1,
                   help="Subsample the training set to N rows (compute budget on "
                        "small GPUs). Seeded; keeps the corpus language balance.")
    p.add_argument("--save-steps", type=int, default=500,
                   help="Checkpoint every N optimizer steps (crash resilience).")
    p.add_argument("--resume", nargs="?", const=True, default=None,
                   help="Resume from the latest checkpoint in --output (bare flag), "
                        "or from a specific checkpoint path.")
    return p.parse_args()


# ---------------------------------------------------------------------------

def load_tokenizer(base: str, extension_path: str | None):
    tok = AutoTokenizer.from_pretrained(base, trust_remote_code=True, use_fast=True)
    if extension_path and Path(extension_path).exists():
        log.info("Extending tokenizer with Amharic BPE merges from %s", extension_path)
        with open(Path(extension_path) / "added_tokens.json", "r", encoding="utf-8") as f:
            new_tokens = json.load(f)
        added = tok.add_tokens(list(new_tokens))
        log.info("Added %d new tokens", added)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    return tok


def load_model(base: str, n_added_tokens: int):
    bnb_cfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        base,
        quantization_config=bnb_cfg,
        device_map="auto",
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
    )
    if n_added_tokens > 0:
        model.resize_token_embeddings(model.config.vocab_size + n_added_tokens, mean_resizing=True)
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    lora_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type=TaskType.CAUSAL_LM,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()
    return model


PROMPT_TEMPLATE = (
    "<|user|>\nYou are a fair, bilingual recruiting assistant. "
    "Given the candidate JSON and job JSON, return JSON with: score (0-100), "
    "explanation in {language}, missing_skills (<=3).\n\n"
    "<candidate_json>\n{cand}\n</candidate_json>\n"
    "<job_json>\n{job}\n</job_json>\n<|assistant|>\n"
)
CHATML_TEMPLATE = PROMPT_TEMPLATE + "{target}\n<|endoftext|>"


def make_format_fn(tokenizer, max_len: int):
    """Tokenize to a fixed-length, completion-only-masked example.

    Measured on the real training set: an unmasked full-sequence loss spends
    ~67% of its mass on the prompt (fixed instruction text + candidate/job
    JSON structure) and only ~11% on the target — the model would mostly
    learn to reproduce boilerplate. `labels` here mask the prompt AND the
    padding by position (not by token id), which also fixes a second bug:
    Phi-3's pad_token_id equals its eos_token_id, so id-based masking (as
    HF's DataCollatorForLanguageModeling does) would erase the one real
    end-of-response token together with the padding that follows it.

    This tokenizer's `padding_side` is "left" (verified directly, not
    assumed): real content is right-aligned at `[max_len - seq_len, max_len)`
    and padding fills `[0, max_len - seq_len)`. The prompt therefore starts
    at `pad_len`, not at index 0 — get this backwards and the mask silently
    covers the wrong tokens.
    """
    def fmt(example):
        prompt = PROMPT_TEMPLATE.format(
            language=example["language"],
            cand=json.dumps(example["candidate"], ensure_ascii=False),
            job=json.dumps(example["job"], ensure_ascii=False),
        )
        text = prompt + json.dumps(example["target"], ensure_ascii=False) + "\n<|endoftext|>"

        prompt_len = len(tokenizer(prompt, add_special_tokens=False)["input_ids"])
        ids = tokenizer(text, truncation=True, max_length=max_len, padding="max_length")
        seq_len = sum(ids["attention_mask"])  # true (unpadded) token count
        pad_len = max_len - seq_len
        prompt_end = pad_len + min(prompt_len, seq_len)  # guard: rare rows truncate inside the prompt

        labels = list(ids["input_ids"])
        for i in range(prompt_end):       # padding, then the prompt itself
            labels[i] = -100
        # labels[prompt_end:max_len] is left as-is: the target + its real eos
        ids["labels"] = labels
        return ids
    return fmt


# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()
    torch.manual_seed(args.seed)
    os.environ["WANDB_PROJECT"] = "ats-thesis"

    tok = load_tokenizer(args.base, args.tokenizer_extension)
    n_added = max(0, len(tok) - tok.vocab_size)
    model = load_model(args.base, n_added)

    log.info("Loading dataset…")
    ds = load_dataset(
        "json",
        data_files={"train": args.train, "dev": args.dev},
    )
    if args.max_train_rows and args.max_train_rows > 0 and \
            args.max_train_rows < ds["train"].num_rows:
        # Compute-budget subsample: an 8 GB laptop GPU runs ~1.9 s/example, so
        # the full 24k × 3 epochs is ~38 h. Shuffle (seeded) then take the first
        # N — the corpus is already language-balanced, so a random slice keeps
        # the ~20.7% Amharic mix.
        ds["train"] = ds["train"].shuffle(seed=args.seed).select(range(args.max_train_rows))
        log.info("Subsampled train to %d rows (compute budget)", args.max_train_rows)
    fmt = make_format_fn(tok, args.seq_len)
    # Windows spawn can't pickle the tokenizer closure reliably — single process there.
    ds = ds.map(fmt, remove_columns=ds["train"].column_names,
                num_proc=4 if os.name != "nt" else None)

    # NOT DataCollatorForLanguageModeling: it unconditionally recomputes
    # labels from input_ids (ignoring our completion-only mask) and masks by
    # pad_token_id, which for Phi-3 collides with eos_token_id. Every example
    # is already padded to a uniform max_len by make_format_fn, so a plain
    # stacking collator is all that's needed — and it preserves our labels.
    collator = default_data_collator

    smoke = args.max_steps and args.max_steps > 0
    training_args = TrainingArguments(
        output_dir=args.output,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.grad_accum,
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_steps=100 if not smoke else 0,
        max_grad_norm=1.0,
        weight_decay=0.0,
        bf16=True,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=1 if smoke else 50,
        eval_strategy="no" if smoke else "steps",
        eval_steps=500,
        save_strategy="no" if smoke else "steps",
        save_steps=args.save_steps,
        save_total_limit=3,
        load_best_model_at_end=not smoke,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        report_to=[] if smoke else ["mlflow"],
        run_name="phi3-amen-qlora",
        seed=args.seed,
        optim="paged_adamw_8bit",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        tokenizer=tok,
        train_dataset=ds["train"],
        eval_dataset=ds["dev"],
        data_collator=collator,
    )

    log.info("Starting training…")
    trainer.train(resume_from_checkpoint=args.resume)

    log.info("Saving adapter to %s", args.output)
    model.save_pretrained(args.output)
    tok.save_pretrained(args.output)

    final = trainer.evaluate()
    Path(args.output).joinpath("eval_metrics.json").write_text(json.dumps(final, indent=2))
    log.info("Final eval: %s", final)


if __name__ == "__main__":
    main()
