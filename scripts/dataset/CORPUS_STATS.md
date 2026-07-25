# ATS-Bilingual-10k — Corpus Statistics

Generated with seed 1729, 10000 documents. Regenerate: `python -m scripts.dataset.generate_synthetic_resumes --n 10000 --am-fraction 0.20 --output ./data/synthetic --seed 1729` (~76 s, no GPU needed).

| Split/Lang | Count |
|---|---:|
| dev/am | 219 |
| dev/en | 781 |
| test/am | 199 |
| test/en | 801 |
| train/am | 1655 |
| train/en | 6345 |

**Total BIO tags:** 183614  ·  **Distinct narrative openings:** 2139

| Entity | Count |
|---|---:|
| SKILL | 49473 |
| ORG | 48150 |
| JOB_TITLE | 45961 |
| CERT | 20030 |
| PER | 10000 |
| EDU | 10000 |
