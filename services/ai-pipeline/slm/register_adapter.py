"""
Register the trained QLoRA adapter into the MLflow Model Registry so it appears
under the "Models" tab, and upload its weights as artifacts of the training run.

The HuggingFace↔MLflow callback logs metrics and params but neither uploads the
adapter nor registers a model. This script closes that gap after training:
  1. finds the most recent run in the given experiment,
  2. logs the adapter directory as artifacts of that run,
  3. registers it as a named model version (visible in the Models tab).

Usage
-----
    python services/ai-pipeline/slm/register_adapter.py \
        --adapter ./models/slm/phi3-amen-qlora-adapter \
        --experiment ats-qlora \
        --name phi3-amen-qlora-adapter \
        --tracking-uri http://127.0.0.1:5500
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import mlflow
from mlflow.tracking import MlflowClient


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", type=Path, default=Path("./models/slm/phi3-amen-qlora-adapter"))
    ap.add_argument("--experiment", default="ats-qlora")
    ap.add_argument("--name", default="phi3-amen-qlora-adapter")
    ap.add_argument("--tracking-uri", default="http://127.0.0.1:5500")
    ap.add_argument("--run-id", default=None,
                    help="Target run id; defaults to the latest run in the experiment.")
    args = ap.parse_args()

    # Guard: only register a COMPLETE adapter. A PEFT save produces an
    # adapter_config.json plus a weights file; an empty output dir (created by
    # the Trainer at init, or left over from a crashed run) must be rejected.
    if not args.adapter.exists():
        raise SystemExit(f"Adapter not found: {args.adapter} — has training finished?")
    has_config = (args.adapter / "adapter_config.json").exists()
    has_weights = any((args.adapter / w).exists()
                      for w in ("adapter_model.safetensors", "adapter_model.bin"))
    if not (has_config and has_weights):
        raise SystemExit(
            f"Adapter at {args.adapter} is incomplete (config={has_config}, "
            f"weights={has_weights}) — training has not saved the adapter yet. "
            "Refusing to register an empty/partial model.")

    mlflow.set_tracking_uri(args.tracking_uri)
    client = MlflowClient(args.tracking_uri)

    run_id = args.run_id
    if run_id is None:
        exp = client.get_experiment_by_name(args.experiment)
        if exp is None:
            raise SystemExit(f"Experiment not found: {args.experiment}")
        runs = client.search_runs(exp.experiment_id, order_by=["attributes.start_time DESC"],
                                  max_results=1)
        if not runs:
            raise SystemExit("No runs in experiment.")
        run_id = runs[0].info.run_id

    # Never touch a still-running run. All operations below use the CLIENT API
    # (log_artifacts / log_metric on a run_id), which does NOT change run
    # lifecycle — unlike the fluent mlflow.start_run/end_run, which would end it.
    status = client.get_run(run_id).info.status
    if status == "RUNNING":
        raise SystemExit(
            f"Run {run_id} is still RUNNING — refusing to register mid-training. "
            "Wait for training to finish, then re-run this script.")
    print(f"Target run: {run_id} (status {status})")

    # 1–2. Upload the adapter weights + any eval metrics as run artifacts.
    client.log_artifacts(run_id, str(args.adapter), artifact_path="adapter")
    metrics_file = args.adapter / "eval_metrics.json"
    if metrics_file.exists():
        final = json.loads(metrics_file.read_text(encoding="utf-8"))
        for k, v in final.items():
            if isinstance(v, (int, float)):
                client.log_metric(run_id, f"final_{k}", float(v))
    print("Logged adapter artifacts (+ final metrics) to the run.")

    # 3. Register a model version → shows up in the Models tab.
    model_uri = f"runs:/{run_id}/adapter"
    mv = mlflow.register_model(model_uri, args.name)
    client.set_model_version_tag(args.name, mv.version, "base_model",
                                 "microsoft/Phi-3-mini-4k-instruct")
    client.set_model_version_tag(args.name, mv.version, "method", "QLoRA NF4 r16")
    print(f"Registered '{args.name}' version {mv.version} — now visible under Models.")


if __name__ == "__main__":
    main()
