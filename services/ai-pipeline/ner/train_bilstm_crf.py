"""
BiLSTM-CRF NER trainer for bilingual (Amharic / English) resumes.

I train a bilingual BiLSTM-CRF Named-Entity Recogniser on ANEC v2 augmented
with my 10 000 synthetic résumés. Target: token-level F1 >= 0.90.

Inputs
------
- data/raw/anec_v2/*.tsv                  (Amharic NER, Apache-2.0)
- data/synthetic/train/{en,am}/*.json     (my generator output)
- embeddings/cc.am.300.bin / cc.en.300.bin (FastText)

Outputs
-------
- models/ner/bilstm_crf_amen_best.pt       (best checkpoint)
- reports/ner_eval.json                    (full metrics)

Usage
-----
    python -m services.ai-pipeline.ner.train_bilstm_crf \
        --train-dir ./data/synthetic/train \
        --dev-dir   ./data/synthetic/dev \
        --anec      ./data/raw/anec_v2 \
        --emb-am    ./embeddings/cc.am.300.bin \
        --emb-en    ./embeddings/cc.en.300.bin \
        --output    ./models/ner/bilstm_crf_amen_best.pt
"""

from __future__ import annotations

import argparse
import json
import logging
import random
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from seqeval.metrics import classification_report, f1_score
from torch.utils.data import DataLoader, Dataset
from torchcrf import CRF

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

torch.manual_seed(1729)
np.random.seed(1729)
random.seed(1729)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


# ---------------------------------------------------------------------------
# Tag schema — BIO over 8 entity types, total 17 tags.
# ---------------------------------------------------------------------------

ENTITY_TYPES = ["PER", "ORG", "LOC", "SKILL", "EDU", "JOB_TITLE", "CERT", "EXP_YEARS"]
TAGS = ["O"] + [f"{p}-{e}" for p in ("B", "I") for e in ENTITY_TYPES]
TAG2ID = {t: i for i, t in enumerate(TAGS)}
ID2TAG = {i: t for t, i in TAG2ID.items()}


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

def load_synthetic(files: list[Path], max_len: int = 400) -> list[dict]:
    """Read generator JSONs into {tokens, tags, lang} examples."""
    examples = []
    for fp in files:
        ex = json.loads(Path(fp).read_text(encoding="utf-8"))
        tokens, tags = NERDataset._tokens_and_tags(ex)
        examples.append({"tokens": tokens[:max_len], "tags": tags[:max_len],
                         "lang": ex["language"]})
    return examples


# ANEC v2 uses full entity names; my schema uses the short forms.
ANEC_TAG_MAP = {"PERSON": "PER", "LOCATION": "LOC", "ORGANIZATION": "ORG"}


def load_anec(path: Path, max_len: int = 400) -> list[dict]:
    """Read ANEC v2 CoNLL file (token<TAB>tag, blank line between sentences)
    into {tokens, tags, lang='am'} examples, mapping tags to my schema."""
    examples, tokens, tags = [], [], []

    def flush() -> None:
        nonlocal tokens, tags
        if tokens:
            examples.append({"tokens": tokens[:max_len], "tags": tags[:max_len],
                             "lang": "am"})
        tokens, tags = [], []

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            flush()
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        token, tag = parts[0], parts[-1]
        if tag != "O":
            prefix, _, ent = tag.partition("-")
            tag = f"{prefix}-{ANEC_TAG_MAP.get(ent, ent)}"
        tokens.append(token)
        tags.append(tag if tag in TAG2ID else "O")
    flush()
    return examples


def build_vector_cache(examples: list[dict], emb_am: Path, emb_en: Path) -> tuple[dict, dict]:
    """Precompute FastText vectors for every corpus token, loading the two
    .bin models one at a time (both at once exceed 16 GB RAM) and freeing
    each after use. Also makes epochs O(dict lookup) instead of recomputing
    subword vectors every __getitem__."""
    import fasttext
    vocab: dict[str, set] = {"am": set(), "en": set()}
    for ex in examples:
        vocab[ex["lang"]].update(ex["tokens"])
    caches: dict[str, dict] = {}
    for lang, path in (("am", emb_am), ("en", emb_en)):
        log.info("Loading FastText %s model from %s…", lang, path)
        model = fasttext.load_model(str(path))
        caches[lang] = {t: model.get_word_vector(t) for t in vocab[lang]}
        log.info("Cached %d %s vectors", len(caches[lang]), lang)
        del model
    return caches["am"], caches["en"]


class NERDataset(Dataset):
    """Wraps {tokens, tags, lang} examples and returns
    (word_emb, char_ids, tag_ids, mask) tensors via the vector cache."""

    def __init__(self, examples: list[dict], vec_am: dict, vec_en: dict):
        self.examples = examples
        self.vec_am, self.vec_en = vec_am, vec_en

    @staticmethod
    def _tokens_and_tags(ex: dict) -> tuple[list[str], list[str]]:
        text, offsets = ex["plaintext"], ex["bio_tags"]
        tokens, spans, i = [], [], 0
        while i < len(text):
            if text[i].isspace():
                i += 1
                continue
            j = i
            while j < len(text) and not text[j].isspace():
                j += 1
            tokens.append(text[i:j])
            spans.append((i, j))
            i = j
        tags = ["O"] * len(tokens)
        for s, e, lab in offsets:
            inside = False
            for k, (a, b) in enumerate(spans):
                if a >= e:
                    break
                if b <= s:
                    continue
                tags[k] = ("I-" if inside else "B-") + lab
                inside = True
        return tokens, tags

    def __len__(self) -> int:
        return len(self.examples)

    def __getitem__(self, idx: int) -> dict:
        ex = self.examples[idx]
        vec = self.vec_am if ex["lang"] == "am" else self.vec_en
        word_emb = np.stack([vec[t] for t in ex["tokens"]])
        return {
            "word_emb": torch.tensor(word_emb, dtype=torch.float32),
            "char_ids": self._char_ids(ex["tokens"]),
            "tag_ids": torch.tensor([TAG2ID[t] for t in ex["tags"]], dtype=torch.long),
            "length": len(ex["tokens"]),
        }

    @staticmethod
    def _char_ids(tokens: list[str], max_chars: int = 20) -> torch.Tensor:
        out = []
        for t in tokens:
            ids = [min(2999, ord(c) % 3000) for c in t[:max_chars]]
            ids += [0] * (max_chars - len(ids))
            out.append(ids)
        return torch.tensor(out, dtype=torch.long)


def collate(batch: list[dict]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    maxlen = max(b["length"] for b in batch)
    bs = len(batch)
    word_emb = torch.zeros(bs, maxlen, 300)
    char_ids = torch.zeros(bs, maxlen, 20, dtype=torch.long)
    tag_ids = torch.zeros(bs, maxlen, dtype=torch.long)
    mask = torch.zeros(bs, maxlen, dtype=torch.bool)
    for i, b in enumerate(batch):
        L = b["length"]
        word_emb[i, :L] = b["word_emb"]
        char_ids[i, :L] = b["char_ids"]
        tag_ids[i, :L] = b["tag_ids"]
        mask[i, :L] = True
    return word_emb, char_ids, tag_ids, mask


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class CharCNN(nn.Module):
    def __init__(self, emb_dim: int = 64, n_filters: int = 64):
        super().__init__()
        self.emb = nn.Embedding(3000, emb_dim, padding_idx=0)
        self.conv = nn.Conv1d(emb_dim, n_filters, kernel_size=3, padding=1)
        self.relu = nn.ReLU()

    def forward(self, char_ids: torch.Tensor) -> torch.Tensor:
        bs, seq, ch = char_ids.shape
        e = self.emb(char_ids).view(bs * seq, ch, -1).transpose(1, 2)
        h = self.relu(self.conv(e)).max(dim=-1).values
        return h.view(bs, seq, -1)


class BiLSTMCRF(nn.Module):
    def __init__(self, n_tags: int, hidden: int = 256, dropout: float = 0.5):
        super().__init__()
        self.charcnn = CharCNN()
        self.lstm = nn.LSTM(300 + 64, hidden, num_layers=2, bidirectional=True,
                            batch_first=True, dropout=dropout)
        self.dropout = nn.Dropout(dropout)
        self.proj = nn.Linear(hidden * 2, n_tags)
        self.crf = CRF(n_tags, batch_first=True)

    def emit(self, word_emb: torch.Tensor, char_ids: torch.Tensor) -> torch.Tensor:
        h_char = self.charcnn(char_ids)
        x = torch.cat([word_emb, h_char], dim=-1)
        h, _ = self.lstm(x)
        h = self.dropout(h)
        return self.proj(h)

    def loss(self, word_emb, char_ids, tags, mask):
        return -self.crf(self.emit(word_emb, char_ids), tags, mask=mask, reduction="mean")

    def predict(self, word_emb, char_ids, mask):
        return self.crf.decode(self.emit(word_emb, char_ids), mask=mask)


# ---------------------------------------------------------------------------
# Training & evaluation loops
# ---------------------------------------------------------------------------

def collect_preds(model: BiLSTMCRF, loader: DataLoader) -> tuple[list[list[str]], list[list[str]]]:
    model.eval()
    golds: list[list[str]] = []
    preds: list[list[str]] = []
    with torch.no_grad():
        for word_emb, char_ids, tags, mask in loader:
            word_emb, char_ids, mask = (t.to(DEVICE) for t in (word_emb, char_ids, mask))
            pred = model.predict(word_emb, char_ids, mask)
            for i, p in enumerate(pred):
                L = mask[i].sum().item()
                golds.append([ID2TAG[t.item()] for t in tags[i, :L]])
                preds.append([ID2TAG[t] for t in p])
    return golds, preds


def evaluate(model: BiLSTMCRF, loader: DataLoader) -> tuple[float, str]:
    golds, preds = collect_preds(model, loader)
    return f1_score(golds, preds), classification_report(golds, preds, digits=3)


def evaluate_multi(model: BiLSTMCRF, loaders: dict[str, DataLoader]) -> dict[str, float]:
    """Per-source F1 plus 'combined' over the union — template-heavy synthetic
    dev must never mask real-text (ANEC) performance."""
    all_golds: list[list[str]] = []
    all_preds: list[list[str]] = []
    out: dict[str, float] = {}
    for name, loader in loaders.items():
        golds, preds = collect_preds(model, loader)
        out[name] = f1_score(golds, preds) if golds else 0.0
        all_golds += golds
        all_preds += preds
    out["combined"] = f1_score(all_golds, all_preds) if all_golds else 0.0
    return out


def train(model: BiLSTMCRF, train_loader: DataLoader, dev_loaders: dict[str, DataLoader],
          epochs: int, lr: float, save_to: Path) -> tuple[list[dict], float]:
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    best_f1, history = 0.0, []
    for ep in range(1, epochs + 1):
        model.train()
        train_loss = 0.0
        for word_emb, char_ids, tags, mask in train_loader:
            word_emb, char_ids, tags, mask = (t.to(DEVICE) for t in (word_emb, char_ids, tags, mask))
            opt.zero_grad()
            loss = model.loss(word_emb, char_ids, tags, mask)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            train_loss += loss.item()
        sched.step()
        f1s = evaluate_multi(model, dev_loaders)
        history.append({"epoch": ep, "train_loss": train_loss / len(train_loader), **f1s})
        if f1s["combined"] > best_f1:
            best_f1 = f1s["combined"]
            save_to.parent.mkdir(parents=True, exist_ok=True)
            torch.save({"model": model.state_dict(), "epoch": ep, "dev_f1": f1s["combined"],
                        "per_source": f1s}, save_to)
        log.info("Epoch %02d | train_loss=%.4f | %s | best=%.4f",
                 ep, train_loss / len(train_loader),
                 " | ".join(f"{k}_f1={v:.4f}" for k, v in f1s.items()), best_f1)
    return history, best_f1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    p = argparse.ArgumentParser(description="Train BiLSTM-CRF NER for bilingual résumés.")
    p.add_argument("--train-dir", type=Path, required=True)
    p.add_argument("--dev-dir", type=Path, required=True)
    p.add_argument("--anec", type=Path, default=None,
                   help="ANEC v2 CoNLL file; sentences are added to training (lang=am)")
    p.add_argument("--emb-am", type=Path, required=True)
    p.add_argument("--emb-en", type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("./models/ner/bilstm_crf_amen_best.pt"))
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--batch", type=int, default=32)
    p.add_argument("--lr", type=float, default=1e-3)
    args = p.parse_args()

    train_files = sorted(args.train_dir.rglob("*.json"))
    dev_files = sorted(args.dev_dir.rglob("*.json"))
    log.info("Train files: %d | Dev files: %d", len(train_files), len(dev_files))

    train_examples = load_synthetic(train_files)
    dev_examples = load_synthetic(dev_files)
    anec_dev: list[dict] = []
    anec_test: list[dict] = []
    if args.anec:
        anec_examples = load_anec(args.anec)
        # 80/10/10 split, seeded — ANEC dev is the real-text generalization
        # check; ANEC test is frozen for Phase 3 benchmarks.
        random.Random(1729).shuffle(anec_examples)
        n = len(anec_examples)
        anec_train = anec_examples[: int(0.8 * n)]
        anec_dev = anec_examples[int(0.8 * n): int(0.9 * n)]
        anec_test = anec_examples[int(0.9 * n):]
        log.info("ANEC split: %d train / %d dev / %d test (frozen)",
                 len(anec_train), len(anec_dev), len(anec_test))
        train_examples += anec_train

    vec_am, vec_en = build_vector_cache(
        train_examples + dev_examples + anec_dev + anec_test,
        args.emb_am, args.emb_en)

    train_ds = NERDataset(train_examples, vec_am, vec_en)
    train_loader = DataLoader(train_ds, batch_size=args.batch, shuffle=True, collate_fn=collate)

    dev_loaders = {"synthetic": DataLoader(NERDataset(dev_examples, vec_am, vec_en),
                                           batch_size=args.batch, shuffle=False, collate_fn=collate)}
    if anec_dev:
        dev_loaders["anec"] = DataLoader(NERDataset(anec_dev, vec_am, vec_en),
                                         batch_size=args.batch, shuffle=False, collate_fn=collate)

    model = BiLSTMCRF(n_tags=len(TAGS)).to(DEVICE)
    log.info("Trainable params: %d", sum(p.numel() for p in model.parameters() if p.requires_grad))

    history, best_f1 = train(model, train_loader, dev_loaders,
                             epochs=args.epochs, lr=args.lr, save_to=args.output)
    log.info("Best combined dev F1: %.4f — saved to %s", best_f1, args.output)

    # Reload best checkpoint and write the full evaluation report.
    ckpt = torch.load(args.output, map_location=DEVICE)
    model.load_state_dict(ckpt["model"])
    report: dict = {"best_epoch": ckpt["epoch"], "best_combined_dev_f1": ckpt["dev_f1"],
                    "history": history, "reports": {}}
    for name, loader in dev_loaders.items():
        f1, txt = evaluate(model, loader)
        report["reports"][name] = {"f1": f1, "classification_report": txt}
        log.info("Best checkpoint on %s dev:\n%s", name, txt)
    if anec_test:
        test_loader = DataLoader(NERDataset(anec_test, vec_am, vec_en),
                                 batch_size=args.batch, shuffle=False, collate_fn=collate)
        f1, txt = evaluate(model, test_loader)
        report["reports"]["anec_test"] = {"f1": f1, "classification_report": txt}
        log.info("Best checkpoint on ANEC TEST (frozen): F1=%.4f\n%s", f1, txt)
    out = Path("./reports/ner_eval.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    log.info("Wrote %s", out)


if __name__ == "__main__":
    main()
