"""Run a de-identified GPU inference check for the saved Phi-3 QLoRA adapter.

This is deliberately a runtime-compatibility test, not an explanation-quality
benchmark. It writes no résumé text, identity data, or model-generated score
to the result artifact.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "ai-pipeline"))

from slm.inference import SLM, adapter_embedding_size  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="microsoft/Phi-3-mini-4k-instruct")
    parser.add_argument("--adapter", type=Path, default=ROOT / "models" / "slm" / "phi3-amen-qlora-adapter")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "validation" / "qlora_runtime_smoke.json")
    parser.add_argument("--max-new-tokens", type=int, default=72)
    parser.add_argument(
        "--author-verified",
        action="store_true",
        help="Record manual verification of the saved-adapter output by the first author.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    started = time.perf_counter()
    candidate = {"id": "smoke-candidate", "language": "en", "skills": [{"label": "python"}, {"label": "sql"}, {"label": "cloud computing"}]}
    job = {
        "id": "smoke-job",
        "title": "Backend Engineer",
        "required_skills": [
            {"label": "Python", "importance": 0.9, "min_years": 2},
            {"label": "SQL", "importance": 0.8, "min_years": 2},
            {"label": "Linux administration", "importance": 0.7, "min_years": 1},
        ],
    }
    report: dict[str, object] = {
        "artifact_type": "qlora_runtime_smoke",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_model": args.base,
        "adapter_path": str(args.adapter),
        "adapter_embedding_rows": adapter_embedding_size(args.adapter),
        "input_policy": "de-identified candidate ID, language, skill labels, and minimised job only",
        "decision_use": "none; explanation-only runtime compatibility check",
        "validation_claim": "saved-adapter loading and bounded explanation generation",
    }
    try:
        slm = SLM(args.base, args.adapter)
        result = slm.explain(candidate, job, language="en", graph_score=0.0, max_new=args.max_new_tokens)
        explanation = str(result.get("explanation") or result.get("explanation_en") or result.get("raw") or "").strip()
        explanation_lower = explanation.casefold()
        returned_missing = {
            str(value).casefold()
            for value in result.get("missing_skills", [])
        } if isinstance(result.get("missing_skills"), list) else set()
        score = result.get("score")
        functional_checks = {
            "non_empty_explanation": bool(explanation),
            "schema_valid": "parse_error" not in result,
            "score_numeric_and_bounded": (
                isinstance(score, (int, float))
                and not isinstance(score, bool)
                and 0 <= float(score) <= 100
            ),
            "matched_skills_identified": all(
                skill in explanation_lower for skill in ("python", "sql")
            ),
            "missing_skill_identified": (
                "linux administration" in explanation_lower
                or "linux administration" in returned_missing
            ),
        }
        report.update(
            {
                "status": "passed" if all(functional_checks.values()) else "failed",
                "response_fields": sorted(result),
                "functional_checks": functional_checks,
                "explanation_preview": explanation[:240],
                "duration_seconds": round(time.perf_counter() - started, 2),
            }
        )
        if args.author_verified:
            report["author_verification"] = {
                "status": "confirmed",
                "role": "first author",
                "scope": "manual verification of generated saved-adapter output against the structured test input",
                "independent_blinded_review": False,
            }
    except Exception as exc:  # noqa: BLE001 - a release smoke must serialize its diagnostic
        report.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}", "duration_seconds": round(time.perf_counter() - started, 2)})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("status", "duration_seconds", "adapter_embedding_rows")}, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
