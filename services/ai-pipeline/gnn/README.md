# GNN Module — Heterogeneous Graph & R-GCN

Represents the labour market as a heterogeneous multigraph with five node
types and five typed relations; an R-GCN encoder is trained on top for
candidate–job link prediction.

## Files

| File | Purpose |
|------|---------|
| `build_graph.py` | Builds NetworkX graph from résumés/jobs/labels, exports PyG tensors |
| `train_rgcn.py` | Native-PyTorch relational GCN link predictor; no PyG binary extension required |

## Schema

* Node types: `Candidate, Skill, Job, Company, Institution`
* Edge relations: `HAS_SKILL, REQUIRES_SKILL, WORKED_AT, EDUCATED_AT, MATCHED_TO`

## Build

```bash
python services/ai-pipeline/gnn/build_graph.py \
    --resumes ./data/synthetic --jobs ./data/jobs \
    --esco    ./esco/skill_embeddings.npy \
    --esco-idx ./esco/skill_idx.json \
    --matches ./data/recruiter_labels.jsonl \
    --out     ./artifacts/graph
```

## Status

`train_rgcn.py` is now a runnable R-GCN implementation. It learns from the
synthetic `score_pair` supervision only and reports results as a **synthetic
diagnostic**, never as recruiter-grounded quality. It deliberately excludes
identity fields and uses the actual train/dev/test résumé split.

```powershell
python services/ai-pipeline/gnn/train_rgcn.py --epochs 40 --device cuda
```

It writes `models/gnn/rgcn_synthetic.pt` and `reports/rgcn_synthetic_eval.json`.
The previous NetworkX/PyG export still requires ESCO embeddings and recruiter
labels. The live portal continues to use its transparent skill-coverage
baseline and manual-review gate until independent recruiter labels and real-CV
validation exist. Scope is governed by advisor decision D1; the final O2
target remains nDCG@10 ≥ 0.85 on HR-1k.
