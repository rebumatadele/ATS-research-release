"""Train a dependency-light relational GCN for synthetic ATS link prediction.

This replaces the former skill-overlap GNN stub with a real relational message
passing model. It intentionally uses no PyG extension: the Windows Blackwell
environment can run it with the project's existing PyTorch installation.

The generated supervision is the project's deterministic synthetic ``score_pair``
rule. Its results are therefore labelled ``synthetic diagnostic`` throughout;
they are not evidence of real recruiter agreement or deployment readiness.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import random
import sys

import torch
from torch import nn
import torch.nn.functional as F

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from eval.rank_eval import evaluate_ranking  # noqa: E402
from eval.stats import bootstrap_ci  # noqa: E402
from scripts.dataset.build_instruction_dataset import score_pair  # noqa: E402


NODE_CANDIDATE, NODE_SKILL, NODE_JOB = range(3)
REL_HAS_SKILL, REL_REQUIRES_SKILL, REL_SKILL_OF_CANDIDATE, REL_SKILL_OF_JOB = range(4)


@dataclass
class GraphData:
    node_type: torch.Tensor
    skill_index: torch.Tensor
    edge_src: torch.Tensor
    edge_dst: torch.Tensor
    edge_rel: torch.Tensor
    candidate_nodes: dict[str, int]
    job_nodes: dict[str, int]
    skill_count: int

    def to(self, device: torch.device) -> "GraphData":
        return GraphData(
            node_type=self.node_type.to(device),
            skill_index=self.skill_index.to(device),
            edge_src=self.edge_src.to(device),
            edge_dst=self.edge_dst.to(device),
            edge_rel=self.edge_rel.to(device),
            candidate_nodes=self.candidate_nodes,
            job_nodes=self.job_nodes,
            skill_count=self.skill_count,
        )


@dataclass
class PairSet:
    candidates: torch.Tensor
    jobs: torch.Tensor
    targets: torch.Tensor

    def to(self, device: torch.device) -> "PairSet":
        return PairSet(self.candidates.to(device), self.jobs.to(device), self.targets.to(device))


def _read_records(root: Path) -> dict[str, list[dict]]:
    return {
        split: [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((root / split).rglob("*.json"))
        ]
        for split in ("train", "dev", "test")
    }


def _read_jobs(root: Path) -> dict[str, dict]:
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(root.glob("*.json"))}


def build_graph(records_by_split: dict[str, list[dict]], jobs: dict[str, dict]) -> GraphData:
    """Build a directed heterogeneous graph with explicit inverse relations."""

    all_resumes = [resume for records in records_by_split.values() for resume in records]
    candidate_nodes = {resume["id"]: index for index, resume in enumerate(all_resumes)}
    next_node = len(candidate_nodes)
    skill_ids = sorted({
        skill["esco_id"]
        for resume in all_resumes for skill in resume["skills"]
    } | {
        skill["esco_id"]
        for job in jobs.values() for skill in job["required_skills"]
    })
    skill_nodes = {skill_id: next_node + index for index, skill_id in enumerate(skill_ids)}
    next_node += len(skill_nodes)
    job_nodes = {job_id: next_node + index for index, job_id in enumerate(sorted(jobs))}
    n_nodes = next_node + len(job_nodes)

    node_type = torch.full((n_nodes,), NODE_JOB, dtype=torch.long)
    node_type[:len(candidate_nodes)] = NODE_CANDIDATE
    node_type[len(candidate_nodes):len(candidate_nodes) + len(skill_nodes)] = NODE_SKILL
    skill_index = torch.zeros(n_nodes, dtype=torch.long)
    for index, node in enumerate(skill_nodes.values()):
        skill_index[node] = index

    src, dst, rel = [], [], []
    for resume in all_resumes:
        candidate = candidate_nodes[resume["id"]]
        for skill in resume["skills"]:
            target = skill_nodes[skill["esco_id"]]
            src.extend((candidate, target))
            dst.extend((target, candidate))
            rel.extend((REL_HAS_SKILL, REL_SKILL_OF_CANDIDATE))
    for job_id, job in jobs.items():
        source = job_nodes[job_id]
        for skill in job["required_skills"]:
            target = skill_nodes[skill["esco_id"]]
            src.extend((source, target))
            dst.extend((target, source))
            rel.extend((REL_REQUIRES_SKILL, REL_SKILL_OF_JOB))
    return GraphData(
        node_type=node_type,
        skill_index=skill_index,
        edge_src=torch.tensor(src, dtype=torch.long),
        edge_dst=torch.tensor(dst, dtype=torch.long),
        edge_rel=torch.tensor(rel, dtype=torch.long),
        candidate_nodes=candidate_nodes,
        job_nodes=job_nodes,
        skill_count=len(skill_nodes),
    )


def make_pair_set(
    resumes: list[dict], jobs: dict[str, dict], graph: GraphData, pairs_per_resume: int, seed: int,
) -> PairSet:
    """Generate fixed synthetic links; candidate identity never enters targets."""

    rng = random.Random(seed)
    job_values = list(jobs.values())
    jobs_by_category: dict[int, list[dict]] = {}
    for job in job_values:
        jobs_by_category.setdefault(job["category_id"], []).append(job)
    candidates, job_nodes, targets = [], [], []
    for resume in resumes:
        anchor_pool = jobs_by_category.get(resume["category_id"], job_values)
        selected = [rng.choice(anchor_pool)]
        while len(selected) < pairs_per_resume:
            selected.append(rng.choice(job_values))
        for job in selected:
            candidates.append(graph.candidate_nodes[resume["id"]])
            job_nodes.append(graph.job_nodes[job["id"]])
            targets.append(score_pair(resume, job)[0] / 100.0)
    return PairSet(
        candidates=torch.tensor(candidates, dtype=torch.long),
        jobs=torch.tensor(job_nodes, dtype=torch.long),
        targets=torch.tensor(targets, dtype=torch.float32),
    )


class RelationalGraphConv(nn.Module):
    """A mean-aggregating R-GCN layer implemented with native PyTorch ops."""

    def __init__(self, dim: int, n_relations: int) -> None:
        super().__init__()
        self.root = nn.Linear(dim, dim, bias=False)
        self.relation = nn.ModuleList(nn.Linear(dim, dim, bias=False) for _ in range(n_relations))
        self.bias = nn.Parameter(torch.zeros(dim))

    def forward(self, x: torch.Tensor, graph: GraphData) -> torch.Tensor:
        aggregate = torch.zeros_like(x)
        degree = torch.zeros(x.size(0), device=x.device, dtype=x.dtype)
        for relation_id, layer in enumerate(self.relation):
            edge_mask = graph.edge_rel == relation_id
            if not bool(edge_mask.any()):
                continue
            src = graph.edge_src[edge_mask]
            dst = graph.edge_dst[edge_mask]
            aggregate = aggregate.index_add(0, dst, layer(x[src]))
            degree = degree.index_add(0, dst, torch.ones_like(dst, dtype=x.dtype))
        return self.root(x) + aggregate / degree.clamp_min(1.0).unsqueeze(1) + self.bias


class RGCNLinkPredictor(nn.Module):
    def __init__(self, graph: GraphData, dim: int = 96, dropout: float = 0.10) -> None:
        super().__init__()
        self.type_embedding = nn.Embedding(3, dim)
        self.skill_embedding = nn.Embedding(graph.skill_count, dim)
        self.layers = nn.ModuleList([RelationalGraphConv(dim, 4), RelationalGraphConv(dim, 4)])
        self.norms = nn.ModuleList([nn.LayerNorm(dim), nn.LayerNorm(dim)])
        self.dropout = dropout
        self.decoder = nn.Sequential(
            nn.Linear(dim * 3, dim), nn.ReLU(), nn.Dropout(dropout), nn.Linear(dim, 1),
        )

    def encode(self, graph: GraphData) -> torch.Tensor:
        x = self.type_embedding(graph.node_type)
        skill_mask = graph.node_type == NODE_SKILL
        x = x + skill_mask.unsqueeze(1) * self.skill_embedding(graph.skill_index)
        for layer, norm in zip(self.layers, self.norms):
            x = F.dropout(F.relu(norm(layer(x, graph))), p=self.dropout, training=self.training)
        return x

    def score(self, embeddings: torch.Tensor, candidates: torch.Tensor, jobs: torch.Tensor) -> torch.Tensor:
        candidate, job = embeddings[candidates], embeddings[jobs]
        return torch.sigmoid(self.decoder(torch.cat((candidate, job, candidate * job), dim=1)).squeeze(1))


@torch.inference_mode()
def evaluate_mse(model: RGCNLinkPredictor, graph: GraphData, pairs: PairSet) -> float:
    model.eval()
    embeddings = model.encode(graph)
    return float(F.mse_loss(model.score(embeddings, pairs.candidates, pairs.jobs), pairs.targets))


@torch.inference_mode()
def ranking_report(model: RGCNLinkPredictor, graph: GraphData, queries: list[dict], resumes: dict[str, dict], jobs: dict[str, dict]) -> dict:
    model.eval()
    embeddings = model.encode(graph)
    runs = []
    for query in queries:
        resume = resumes[query["resume_id"]]
        job_ids = query["job_ids"]
        candidates = torch.full((len(job_ids),), graph.candidate_nodes[resume["id"]], device=embeddings.device)
        job_nodes = torch.tensor([graph.job_nodes[job_id] for job_id in job_ids], device=embeddings.device)
        scores = model.score(embeddings, candidates, job_nodes).tolist()
        raw_scores = [score_pair(resume, jobs[job_id])[0] for job_id in job_ids]
        grades = [3 if score >= 80 else 2 if score >= 60 else 1 if score >= 40 else 0 for score in raw_scores]
        order = sorted(range(len(job_ids)), key=lambda index: (-scores[index], job_ids[index]))
        runs.append([grades[index] for index in order])
    metrics = evaluate_ranking(runs)
    return {
        "ranking": {key: value for key, value in metrics.items() if key != "per_query"},
        "ndcg10_bootstrap_ci": asdict(bootstrap_ci(metrics["per_query"]["ndcg@10"])),
        "n_queries": len(queries),
    }


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def set_seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resumes", type=Path, default=REPO / "data/synthetic")
    ap.add_argument("--jobs", type=Path, default=REPO / "data/jobs")
    ap.add_argument("--queries", type=Path, default=REPO / "data/benchmarks/ranking_synth_200.jsonl")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--pairs-per-resume", type=int, default=5)
    ap.add_argument("--dim", type=int, default=96)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=1729)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--out", type=Path, default=REPO / "models/gnn/rgcn_synthetic.pt")
    ap.add_argument("--report", type=Path, default=REPO / "reports/rgcn_synthetic_eval.json")
    args = ap.parse_args()

    set_seed(args.seed)
    device = torch.device(args.device)
    records = _read_records(args.resumes)
    jobs = _read_jobs(args.jobs)
    all_resumes = {resume["id"]: resume for split in records.values() for resume in split}
    graph = build_graph(records, jobs).to(device)
    train = make_pair_set(records["train"], jobs, graph, args.pairs_per_resume, args.seed).to(device)
    dev = make_pair_set(records["dev"], jobs, graph, args.pairs_per_resume, args.seed + 1).to(device)
    model = RGCNLinkPredictor(graph, dim=args.dim).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    best = {"epoch": 0, "dev_mse": float("inf"), "state": None}
    for epoch in range(1, args.epochs + 1):
        model.train()
        optimizer.zero_grad(set_to_none=True)
        embeddings = model.encode(graph)
        loss = F.mse_loss(model.score(embeddings, train.candidates, train.jobs), train.targets)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        dev_mse = evaluate_mse(model, graph, dev)
        if dev_mse < best["dev_mse"]:
            best = {"epoch": epoch, "dev_mse": dev_mse, "state": {key: value.detach().cpu() for key, value in model.state_dict().items()}}
        if epoch == 1 or epoch % 5 == 0 or epoch == args.epochs:
            print(f"epoch={epoch} train_mse={float(loss):.5f} dev_mse={dev_mse:.5f} best={best['dev_mse']:.5f}", flush=True)
    model.load_state_dict(best["state"])
    report = ranking_report(model, graph, _read_jsonl(args.queries), all_resumes, jobs)
    report.update({
        "artifact_type": "rgcn_synthetic_rule_label_diagnostic",
        "best_epoch": best["epoch"],
        "dev_mse": best["dev_mse"],
        "training_pairs": len(train.targets),
        "device": str(device),
        "seed": args.seed,
        "limitations": [
            "Training and evaluation labels are deterministic synthetic score_pair outputs, not recruiter labels.",
            "The model has not been evaluated on real CV parsing outputs or diverse Amharic CVs.",
            "This does not establish production ranking quality, fairness, or automated-decision suitability.",
        ],
    })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": best["state"], "config": vars(args), "graph": {"n_nodes": int(graph.node_type.numel()), "n_edges": int(graph.edge_src.numel())}}, args.out)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved checkpoint to {args.out}")


if __name__ == "__main__":
    main()
