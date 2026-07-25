from __future__ import annotations

import sys
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "services" / "ai-pipeline"))

from gnn.train_rgcn import GraphData, RGCNLinkPredictor


def test_rgcn_scores_a_tiny_heterogeneous_graph() -> None:
    graph = GraphData(
        node_type=torch.tensor([0, 1, 2]),
        skill_index=torch.tensor([0, 0, 0]),
        edge_src=torch.tensor([0, 1, 2, 1]),
        edge_dst=torch.tensor([1, 0, 1, 2]),
        edge_rel=torch.tensor([0, 2, 1, 3]),
        candidate_nodes={"candidate": 0},
        job_nodes={"job": 2},
        skill_count=1,
    )
    model = RGCNLinkPredictor(graph, dim=8, dropout=0.0)
    embeddings = model.encode(graph)
    score = model.score(embeddings, torch.tensor([0]), torch.tensor([2]))
    assert embeddings.shape == (3, 8)
    assert score.shape == (1,)
    assert 0.0 <= float(score.item()) <= 1.0
