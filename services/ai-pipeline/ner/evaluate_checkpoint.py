"""
Evaluate a trained BiLSTM-CRF checkpoint on the per-source dev sets and the
frozen ANEC test slice, writing reports/ner_eval.json.

Split out of train_bilstm_crf.py so the final report can be (re)produced from
a saved checkpoint without retraining — e.g. after an interrupted run, or to
re-verify a published artifact.

Usage
-----
    python services/ai-pipeline/ner/evaluate_checkpoint.py \
        --checkpoint ./models/ner/bilstm_crf_amen_best.pt \
        --train-log  ./logs/ner_train_full.log
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from train_bilstm_crf import (BiLSTMCRF, NERDataset, TAGS, build_vector_cache,
                              collate, evaluate, load_anec, load_synthetic, log)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def parse_history(log_path: Path) -> list[dict]:
    """Recover the epoch history from the training log (the in-memory history
    dies with an interrupted process; the log is the durable record)."""
    pat = re.compile(
        r"Epoch (\d+) \| train_loss=([\d.]+) \| synthetic_f1=([\d.]+) \| "
        r"anec_f1=([\d.]+) \| combined_f1=([\d.]+)")
    out = []
    if log_path and log_path.exists():
        for m in pat.finditer(log_path.read_text(encoding="utf-8", errors="replace")):
            out.append({"epoch": int(m.group(1)), "train_loss": float(m.group(2)),
                        "synthetic": float(m.group(3)), "anec": float(m.group(4)),
                        "combined": float(m.group(5))})
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate a saved NER checkpoint.")
    p.add_argument("--checkpoint", type=Path, default=Path("./models/ner/bilstm_crf_amen_best.pt"))
    p.add_argument("--train-dir", type=Path, default=Path("./data/synthetic/train"))
    p.add_argument("--dev-dir", type=Path, default=Path("./data/synthetic/dev"))
    p.add_argument("--anec", type=Path, default=Path("./data/raw/anec_v2/amharic_ner_corpus.txt"))
    p.add_argument("--emb-am", type=Path, default=Path("./embeddings/cc.am.300.bin"))
    p.add_argument("--emb-en", type=Path, default=Path("./embeddings/cc.en.300.bin"))
    p.add_argument("--train-log", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("./reports/ner_eval.json"))
    p.add_argument("--batch", type=int, default=32)
    args = p.parse_args()

    dev_examples = load_synthetic(sorted(args.dev_dir.rglob("*.json")))

    anec_examples = load_anec(args.anec)
    import random
    random.Random(1729).shuffle(anec_examples)     # same split as the trainer
    n = len(anec_examples)
    anec_dev = anec_examples[int(0.8 * n): int(0.9 * n)]
    anec_test = anec_examples[int(0.9 * n):]
    log.info("ANEC: %d dev / %d test (frozen)", len(anec_dev), len(anec_test))

    vec_am, vec_en = build_vector_cache(dev_examples + anec_dev + anec_test,
                                        args.emb_am, args.emb_en)

    ckpt = torch.load(args.checkpoint, map_location=DEVICE, weights_only=False)
    model = BiLSTMCRF(n_tags=len(TAGS)).to(DEVICE)
    model.load_state_dict(ckpt["model"])
    log.info("Loaded checkpoint from epoch %s (combined dev F1 %.4f at save time)",
             ckpt.get("epoch"), ckpt.get("dev_f1", float("nan")))

    report: dict = {"checkpoint": str(args.checkpoint),
                    "best_epoch": ckpt.get("epoch"),
                    "best_combined_dev_f1": float(ckpt.get("dev_f1", float("nan"))),
                    "history": parse_history(args.train_log) if args.train_log else [],
                    "reports": {}}
    suites = {
        "synthetic_dev": dev_examples,
        "anec_dev": anec_dev,
        "anec_test_frozen": anec_test,
    }
    for name, examples in suites.items():
        loader = DataLoader(NERDataset(examples, vec_am, vec_en),
                            batch_size=args.batch, shuffle=False, collate_fn=collate)
        f1, txt = evaluate(model, loader)
        report["reports"][name] = {"f1": f1, "n": len(examples),
                                   "classification_report": txt}
        log.info("%s: F1=%.4f (n=%d)\n%s", name, f1, len(examples), txt)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    log.info("Wrote %s", args.out)


if __name__ == "__main__":
    main()
