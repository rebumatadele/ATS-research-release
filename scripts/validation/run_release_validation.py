"""Run the reproducible release-validation suite and write a JSON summary.

This runner is safe to start in the background. It does not retrain models or
alter benchmark sources. It runs the fixed semantic-signal diagnostic on the
available CUDA device, regenerates derived reports and figures, then validates
tests and application builds.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
OUT = ROOT / "reports" / "validation" / "release_validation.json"


def command(name: str, args: list[str], cwd: Path) -> dict:
    started = time.perf_counter()
    try:
        result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=1_200, check=False)
        state = "passed" if result.returncode == 0 else "failed"
        return {
            "name": name,
            "status": state,
            "returncode": result.returncode,
            "duration_seconds": round(time.perf_counter() - started, 2),
            "stdout_tail": result.stdout[-4_000:],
            "stderr_tail": result.stderr[-4_000:],
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "name": name,
            "status": "timed_out",
            "duration_seconds": round(time.perf_counter() - started, 2),
            "stdout_tail": (exc.stdout or "")[-4_000:],
            "stderr_tail": (exc.stderr or "")[-4_000:],
        }
    except FileNotFoundError as exc:
        return {"name": name, "status": "unavailable", "duration_seconds": round(time.perf_counter() - started, 2), "error": str(exc)}


def main() -> int:
    ai_tests = [
        "services/ai-pipeline/ner/test_hybrid.py",
        "services/ai-pipeline/eval/test_metrics.py",
        "services/ai-pipeline/eval/test_synthetic_rank_benchmark.py",
        "services/ai-pipeline/eval/test_real_cv_category_benchmark.py",
        "services/ai-pipeline/eval/test_mehyaar_skill_span_benchmark.py",
        "services/ai-pipeline/eval/test_careercorpus_annotation_audit.py",
        "services/ai-pipeline/gnn/test_train_rgcn.py",
        "services/ai-pipeline/eval/test_semantic_consistency_diagnostic.py",
    ]
    checks = [
        ("AI pipeline tests", [str(PYTHON), "-m", "pytest", *ai_tests, "-q"], ROOT),
        ("Public category benchmark", [str(PYTHON), "services/ai-pipeline/eval/real_cv_category_benchmark.py"], ROOT),
        ("Public manual CV skill-span benchmark", [str(PYTHON), "services/ai-pipeline/eval/mehyaar_skill_span_benchmark.py"], ROOT),
        ("Public dual-expert category-fit audit", [str(PYTHON), "services/ai-pipeline/eval/careercorpus_annotation_audit.py"], ROOT),
        ("Semantic signal diagnostic", [str(PYTHON), "services/ai-pipeline/eval/semantic_consistency_diagnostic.py", "--device", "cuda"], ROOT),
        ("QLoRA runtime smoke", [str(PYTHON), "scripts/validation/qlora_runtime_smoke.py"], ROOT),
        ("Measured figure generation", [str(PYTHON), "scripts/artifacts/generate_measured_figures.py"], ROOT),
        ("IMRaD manuscript build", [str(PYTHON), "scripts/manuscript/build_imrad_manuscript.py"], ROOT),
        ("Editable manuscript build", [str(PYTHON), "scripts/manuscript/build_imrad_docx.py"], ROOT),
        ("Complete thesis build", [str(PYTHON), "scripts/thesis/build_complete_thesis.py"], ROOT),
        ("Portal API tests", [str(PYTHON), "-m", "pytest", "services/resume-api/test_portal_api.py", "-q"], ROOT),
        ("Portal lint", ["npm.cmd", "run", "lint"], ROOT / "services" / "job-portal"),
        ("Portal production build", ["npm.cmd", "run", "build"], ROOT / "services" / "job-portal"),
        ("Docker Compose syntax", ["docker", "compose", "config", "-q"], ROOT),
    ]
    results = [command(name, args, cwd) for name, args, cwd in checks]
    summary = {
        "artifact_type": "release_validation",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "gpu_used": True,
        "derived_artifacts": [
            "reports/public_resume_category_benchmark.json",
            "reports/mehyaar_skill_span_benchmark.json",
            "reports/careercorpus_annotation_audit.json",
            "reports/semantic_consistency_synthetic.json",
            "reports/validation/qlora_runtime_smoke.json",
            "reports/figures_manifest.json",
            "thesis/pdf/Hybrid_Framework_Bilingual_ATS_Manuscript_Final.pdf",
            "thesis/docx/Hybrid_Framework_Bilingual_ATS_Manuscript_Final.docx",
            "thesis/pdf/Hybrid_Framework_Bilingual_ATS_Complete_Thesis_Final.pdf",
            "thesis/docx/Hybrid_Framework_Bilingual_ATS_Complete_Thesis_Final.docx",
        ],
        "checks": results,
        "overall_status": "passed" if all(item["status"] == "passed" for item in results) else "failed",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"overall_status": summary["overall_status"], "checks": [{"name": item["name"], "status": item["status"]} for item in results]}, indent=2))
    return 0 if summary["overall_status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
