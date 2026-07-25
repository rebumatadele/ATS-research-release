# Dataset Scripts

Data generation and acquisition for the bilingual ATS thesis. Everything is
seeded (default **1729**) and regenerates deterministically — see
[`docs/REPRODUCING.md`](../../docs/REPRODUCING.md) for the full ordered
pipeline.

| File | Purpose |
|------|---------|
| `generate_synthetic_resumes.py` | ATS-Bilingual-10k: 10,000 bilingual résumés (80/20 EN/AM), BIO-tagged, anti-leakage templates + noise. Stats: [`CORPUS_STATS.md`](CORPUS_STATS.md) |
| `download_external.py` | ANEC corpus (Apache-2.0, 6,540 sentences) + FastText `cc.am.300` / `cc.en.300` embeddings |
| `build_instruction_dataset.py` | 500 job postings (same ISCO/ESCO banks as the résumé generator) + 24,000/200 bilingual ChatML instruction rows for QLoRA; identity fields stripped from candidate JSON |
| `freeze_benchmarks.py` | Frozen benchmark sets (`data/benchmarks/`) with committed SHA-256 `MANIFEST.json` |

## Run (in dependency order)

```bash
python -m scripts.dataset.generate_synthetic_resumes --n 10000 --am-fraction 0.20 --output ./data/synthetic --seed 1729
python -m scripts.dataset.download_external
python -m scripts.dataset.build_instruction_dataset
python -m scripts.dataset.freeze_benchmarks --seed 1729
```

## Documentation

The full datasheet (Gebru et al., 2021) for the synthetic corpus lives at
[`thesis/dataset_documentation.md`](../../thesis/dataset_documentation.md).
