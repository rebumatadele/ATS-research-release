# NER Module — BiLSTM-CRF for Bilingual Résumés

A BiLSTM-CRF Named-Entity Recogniser for Amharic / English résumés. The
architecture follows Lample et al. (2016) with FastText word embeddings and a
character-level CNN. Tag schema covers eight entity types (`PER`, `ORG`,
`LOC`, `SKILL`, `EDU`, `JOB_TITLE`, `CERT`, `EXP_YEARS`) in BIO format.

## Files

| File | Purpose |
|------|---------|
| `train_bilstm_crf.py` | Trains on the synthetic corpus + ANEC (seeded 80/10/10 split; ANEC test slice frozen) |
| `runtime.py` | Inference helper exposing `NERInfer(text, language) -> list[Entity]` |

## Train

```bash
# run by file path — the ai-pipeline directory name cannot be a module path
python services/ai-pipeline/ner/train_bilstm_crf.py \
    --train-dir ./data/synthetic/train \
    --dev-dir   ./data/synthetic/dev \
    --anec      ./data/raw/anec_v2/amharic_ner_corpus.txt \
    --emb-am    ./embeddings/cc.am.300.bin \
    --emb-en    ./embeddings/cc.en.300.bin \
    --output    ./models/ner/bilstm_crf_amen_best.pt \
    --epochs 60
```

Outputs the best checkpoint (selected on **combined** dev F1) and
`reports/ner_eval.json` with per-source results.

## Evaluation protocol — read before quoting numbers

Dev F1 is reported **per source** and the distinction matters:

- `synthetic` dev shares narrative templates with the training data and is
  systematically inflated (≈0.996 after one epoch);
- `anec` dev is held-out real Amharic news text — the honest
  generalization signal;
- the frozen ANEC test slice is evaluated once, by the final report only.

## Inference (programmatic)

```python
# from a script with services/ai-pipeline on sys.path (see conftest.py)
from ner.runtime import NERInfer

ner = NERInfer("./models/ner/bilstm_crf_amen_best.pt")
entities = ner("ሀና ተስፋዬ … የሶፍትዌር መሐንዲስ", language="am")
for e in entities:
    print(e.label, e.text)
```

## Status

Training in progress on the target hardware — measured results land in
`reports/ner_eval.json` and the research log when the run completes.
(An earlier version of this file reported F1 = 0.927 as achieved; that number
predated any training run and was a design target. See the integrity note in
`thesis/RESEARCH_LOG.md`.)
