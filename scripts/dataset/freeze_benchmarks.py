"""
Freeze the benchmark test sets (T0.7) into data/benchmarks/ with a SHA-256
manifest, so every Phase 3 number is computed against immutable inputs.

Frozen sets
-----------
- ner_synthetic_test.jsonl : all 1,000 synthetic test resumes (id + tokens/tags)
- ner_anec_test.jsonl      : the same 654-sentence ANEC test slice the trainer
                             holds out (identical seed + split fractions)
- pairs_latency_1k.jsonl   : 1,000 seeded (resume_id, job_id) pairs for O5
- pairs_fair_1k.jsonl      : 1,000 seeded pairs with group = resume language for O4
- pairs_exp_200.jsonl      : 200 seeded pairs reserved for EXP-200 (GPT-4
                             reference explanations added later — pairs frozen now)
- MANIFEST.json            : SHA-256 of every file above

Everything regenerates byte-identically from --seed; the manifest turns any
accidental drift into a loud failure.

Usage
-----
    python -m scripts.dataset.freeze_benchmarks --seed 1729
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import logging
import random
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_trainer_module():
    """Import the NER trainer for its ANEC loader + tokenizer (the hyphen in
    services/ai-pipeline blocks normal package import)."""
    path = REPO_ROOT / "services" / "ai-pipeline" / "ner" / "train_bilstm_crf.py"
    spec = importlib.util.spec_from_file_location("ats_ner_trainer", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ats_ner_trainer"] = mod
    spec.loader.exec_module(mod)
    return mod


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log.info("Wrote %5d rows -> %s", len(rows), path)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> None:
    p = argparse.ArgumentParser(description="Freeze benchmark test sets.")
    p.add_argument("--resumes", type=Path, default=REPO_ROOT / "data" / "synthetic")
    p.add_argument("--jobs", type=Path, default=REPO_ROOT / "data" / "jobs")
    p.add_argument("--anec", type=Path,
                   default=REPO_ROOT / "data" / "raw" / "anec_v2" / "amharic_ner_corpus.txt")
    p.add_argument("--out", type=Path, default=REPO_ROOT / "data" / "benchmarks")
    p.add_argument("--seed", type=int, default=1729)
    args = p.parse_args()

    trainer = _load_trainer_module()

    # --- NER test sets -----------------------------------------------------
    synth_rows = []
    resume_meta: dict[str, dict] = {}
    for fp in sorted((args.resumes / "test").rglob("*.json")):
        ex = json.loads(fp.read_text(encoding="utf-8"))
        tokens, tags = trainer.NERDataset._tokens_and_tags(ex)
        synth_rows.append({"id": ex["id"], "language": ex["language"],
                           "tokens": tokens, "tags": tags})
        resume_meta[ex["id"]] = {
            "language": ex["language"],
            "category_id": ex["category_id"],
        }
    write_jsonl(args.out / "ner_synthetic_test.jsonl", synth_rows)

    anec = trainer.load_anec(args.anec)
    random.Random(args.seed).shuffle(anec)          # same shuffle as the trainer
    n = len(anec)
    anec_test = anec[int(0.9 * n):]
    write_jsonl(args.out / "ner_anec_test.jsonl",
                [{"id": f"anec-test-{i:04d}", "language": "am",
                  "tokens": ex["tokens"], "tags": ex["tags"]}
                 for i, ex in enumerate(anec_test)])

    # --- Matching pair sets ------------------------------------------------
    resume_ids = [r["id"] for r in synth_rows]
    resume_lang = {r["id"]: r["language"] for r in synth_rows}
    job_ids = sorted(fp.stem for fp in args.jobs.glob("*.json"))
    if not job_ids:
        raise SystemExit("No jobs found — run scripts.dataset.build_instruction_dataset first.")

    rng = random.Random(args.seed)

    def sample_pairs(count: int, tag: str) -> list[dict]:
        return [{"pair_id": f"{tag}-{i:04d}",
                 "resume_id": (rid := rng.choice(resume_ids)),
                 "job_id": rng.choice(job_ids),
                 "group": resume_lang[rid]}
                for i in range(count)]

    write_jsonl(args.out / "pairs_latency_1k.jsonl", sample_pairs(1000, "lat"))
    write_jsonl(args.out / "pairs_fair_1k.jsonl", sample_pairs(1000, "fair"))
    write_jsonl(args.out / "pairs_exp_200.jsonl", sample_pairs(200, "exp"))

    # Fixed multi-document queries for ranker diagnostics. These carry no
    # labels: the explicit synthetic rule-label protocol is applied by the
    # benchmark runner and reported as a limitation, rather than hidden here.
    jobs_by_category: dict[int, list[str]] = {}
    for job_id in job_ids:
        job = json.loads((args.jobs / f"{job_id}.json").read_text(encoding="utf-8"))
        jobs_by_category.setdefault(job["category_id"], []).append(job_id)
    rank_rows = []
    rank_candidates = rng.sample(resume_ids, k=min(200, len(resume_ids)))
    for i, rid in enumerate(rank_candidates):
        same_category = jobs_by_category.get(resume_meta[rid]["category_id"], job_ids)
        anchor = rng.choice(same_category)
        distractor_pool = [job_id for job_id in job_ids if job_id != anchor]
        job_list = [anchor] + rng.sample(distractor_pool, k=min(24, len(distractor_pool)))
        rng.shuffle(job_list)
        rank_rows.append({
            "query_id": f"rank-{i:04d}",
            "resume_id": rid,
            "group": resume_meta[rid]["language"],
            "job_ids": job_list,
        })
    write_jsonl(args.out / "ranking_synth_200.jsonl", rank_rows)

    # --- Manifest ----------------------------------------------------------
    files = sorted(f for f in args.out.glob("*.jsonl"))
    manifest = {
        "seed": args.seed,
        "generated_by": "scripts/dataset/freeze_benchmarks.py",
        "files": {f.name: {"sha256": sha256(f), "bytes": f.stat().st_size}
                  for f in files},
    }
    (args.out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2),
                                            encoding="utf-8")
    log.info("Manifest written: %s", args.out / "MANIFEST.json")
    for name, meta in manifest["files"].items():
        log.info("  %s  %s", meta["sha256"][:16], name)


if __name__ == "__main__":
    main()
