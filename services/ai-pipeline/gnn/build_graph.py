"""
Heterogeneous graph builder for the bilingual ATS.

I read the synthetic résumés and job postings and produce:
  (a) a `networkx.MultiDiGraph` for offline analysis, and
  (b) PyTorch-Geometric edge-index / node-feature tensors for R-GCN training.

Node types
----------
    Candidate, Skill, Job, Company, Institution

Edge types
----------
    Candidate -[HAS_SKILL]->     Skill
    Job       -[REQUIRES_SKILL]-> Skill
    Candidate -[WORKED_AT]->     Company
    Candidate -[EDUCATED_AT]->   Institution
    Candidate -[MATCHED_TO]->    Job   (recruiter labels; training supervision)
"""

from __future__ import annotations

import argparse
import json
import logging
import pickle
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
import torch

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

NODE_TYPES = ("Candidate", "Skill", "Job", "Company", "Institution")
EDGE_TYPES = (
    ("Candidate", "HAS_SKILL", "Skill"),
    ("Job", "REQUIRES_SKILL", "Skill"),
    ("Candidate", "WORKED_AT", "Company"),
    ("Candidate", "EDUCATED_AT", "Institution"),
    ("Candidate", "MATCHED_TO", "Job"),
)


# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build heterogeneous ATS graph.")
    p.add_argument("--resumes", type=Path, default=Path("./data/synthetic"))
    p.add_argument("--jobs", type=Path, default=Path("./data/jobs"))
    p.add_argument("--esco", type=Path, default=Path("./esco/skill_embeddings.npy"))
    p.add_argument("--esco-idx", type=Path, default=Path("./esco/skill_idx.json"))
    p.add_argument("--matches", type=Path, default=Path("./data/recruiter_labels.jsonl"))
    p.add_argument("--out", type=Path, default=Path("./artifacts/graph"))
    return p.parse_args()


# ---------------------------------------------------------------------------

def add_resume_node(g: nx.MultiDiGraph, r: dict) -> str:
    nid = f"C:{r['id']}"
    g.add_node(nid, type="Candidate", language=r["language"], category_id=r["category_id"])
    for s in r["skills"]:
        sid = f"S:{s['esco_id']}"
        g.add_node(sid, type="Skill", label_en=s["label_en"], label_am=s["label_am"])
        g.add_edge(nid, sid, key="HAS_SKILL", years=s["years"])
    for x in r["experience"]:
        cid = f"O:{x['company_en']}"
        g.add_node(cid, type="Company", label_en=x["company_en"])
        g.add_edge(nid, cid, key="WORKED_AT", title=x["title_en"])
    for e in r["education"]:
        iid = f"I:{e['institution_en']}"
        g.add_node(iid, type="Institution", label_en=e["institution_en"])
        g.add_edge(nid, iid, key="EDUCATED_AT", degree=e["degree"])
    return nid


def add_job_node(g: nx.MultiDiGraph, j: dict) -> str:
    nid = f"J:{j['id']}"
    g.add_node(nid, type="Job", title=j["title"], category_id=j.get("category_id", 0))
    for sk in j.get("required_skills", []):
        sid = f"S:{sk['esco_id']}"
        g.add_node(sid, type="Skill", label_en=sk.get("label_en", ""))
        g.add_edge(nid, sid, key="REQUIRES_SKILL",
                   importance=sk.get("importance", 1.0),
                   min_years=sk.get("min_years", 0))
    return nid


def add_match_edges(g: nx.MultiDiGraph, matches_path: Path) -> int:
    n = 0
    with matches_path.open(encoding="utf-8") as f:
        for line in f:
            m = json.loads(line)
            cand = f"C:{m['candidate_id']}"
            job = f"J:{m['job_id']}"
            if cand in g and job in g:
                g.add_edge(cand, job, key="MATCHED_TO",
                           score=m["score"], approved=m["approved"])
                n += 1
    return n


# ---------------------------------------------------------------------------

def build_graph(args: argparse.Namespace) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()

    n_res = 0
    for split in ("train", "dev", "test"):
        for lang in ("en", "am"):
            for fp in (args.resumes / split / lang).glob("*.json"):
                add_resume_node(g, json.loads(fp.read_text(encoding="utf-8")))
                n_res += 1
    log.info("Added %d résumé nodes", n_res)

    n_job = 0
    for fp in args.jobs.glob("*.json"):
        add_job_node(g, json.loads(fp.read_text(encoding="utf-8")))
        n_job += 1
    log.info("Added %d job nodes", n_job)

    n_match = add_match_edges(g, args.matches)
    log.info("Added %d MATCHED_TO edges", n_match)

    by_type = Counter(d["type"] for _, d in g.nodes(data=True))
    by_rel = Counter(k for *_, k in g.edges(keys=True))
    log.info("Nodes by type: %s", dict(by_type))
    log.info("Edges by relation: %s", dict(by_rel))
    log.info("Total: %d nodes / %d edges", g.number_of_nodes(), g.number_of_edges())
    return g


# ---------------------------------------------------------------------------

def export_pyg(g: nx.MultiDiGraph, out_dir: Path,
               esco_emb: np.ndarray, esco_idx: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    nodes_by_type: dict[str, list[str]] = defaultdict(list)
    for nid, d in g.nodes(data=True):
        nodes_by_type[d["type"]].append(nid)

    local_idx = {t: {nid: i for i, nid in enumerate(ids)}
                 for t, ids in nodes_by_type.items()}

    feats: dict[str, torch.Tensor] = {}
    for t in NODE_TYPES:
        if t == "Skill":
            arr = []
            for nid in nodes_by_type[t]:
                eid = nid[2:]
                arr.append(esco_emb[esco_idx[eid]] if eid in esco_idx else np.zeros(256))
            feats[t] = torch.tensor(np.stack(arr), dtype=torch.float32)
        else:
            feats[t] = torch.zeros(len(nodes_by_type[t]), 256)
    log.info("Built node features: %s", {k: tuple(v.shape) for k, v in feats.items()})

    edge_index: dict[tuple[str, str, str], torch.Tensor] = {}
    for src_t, rel, dst_t in EDGE_TYPES:
        rows = []
        for u, v, k in g.edges(keys=True):
            if k != rel:
                continue
            if g.nodes[u]["type"] != src_t or g.nodes[v]["type"] != dst_t:
                continue
            rows.append((local_idx[src_t][u], local_idx[dst_t][v]))
        ei = torch.tensor(rows, dtype=torch.long).t().contiguous() if rows \
            else torch.empty(2, 0, dtype=torch.long)
        edge_index[(src_t, rel, dst_t)] = ei
    log.info("Built edge index: %s", {k: tuple(v.shape) for k, v in edge_index.items()})

    torch.save(feats, out_dir / "node_features.pt")
    torch.save(edge_index, out_dir / "edge_index.pt")
    (out_dir / "schema.json").write_text(json.dumps({
        "node_types": list(NODE_TYPES),
        "edge_types": [list(t) for t in EDGE_TYPES],
        "n_nodes": {t: len(nodes_by_type[t]) for t in NODE_TYPES},
        "n_edges": {f"{a}-{r}-{b}": int(edge_index[(a, r, b)].shape[1])
                    for a, r, b in EDGE_TYPES},
    }, indent=2))


# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    g = build_graph(args)

    log.info("Saving NetworkX pickle to %s", args.out / "networkx_graph.pkl")
    with (args.out / "networkx_graph.pkl").open("wb") as f:
        pickle.dump(g, f, protocol=pickle.HIGHEST_PROTOCOL)

    esco_emb = np.load(args.esco)
    esco_idx = json.loads(Path(args.esco_idx).read_text())
    export_pyg(g, args.out, esco_emb, esco_idx)
    log.info("Done.")


if __name__ == "__main__":
    main()
