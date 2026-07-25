"""
Cross-platform PDF builder for the thesis.

I provide a Python alternative to `build_pdfs.ps1` that uses the same `pandoc`
backend but works on macOS / Linux / Windows.

Usage
-----
    python scripts/thesis/build_pdfs.py             # individual PDFs
    python scripts/thesis/build_pdfs.py --combine   # also build master PDF

The script gracefully falls back to `wkhtmltopdf` if `xelatex` is not
available, with a final fallback to `weasyprint` if neither is installed.

Prerequisites:
    pandoc 3.x; one of {xelatex (MiKTeX/TeXLive), wkhtmltopdf, weasyprint}.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

DEFAULT_ORDER = [
    "title_page.md",
    "approval_page.md",
    "abbreviations.md",
    "list_of_tables.md",
    "STATUS_UPDATE.md",
    "THESIS_MAIN.md",
    "work_schedule.md",
    "cost_breakdown.md",
    "week1_planning/README.md",
    "week1_planning/literature_review.md",
    "week1_planning/gap_analysis.md",
    "week1_planning/objectives_and_methodology.md",
    "week1_planning/ethics_form.md",
    "week2_data/README.md",
    "week2_data/dataset_documentation.md",
    "week2_data/feature_engineering_report.md",
    "week3_ner/README.md",
    "week3_ner/ner_training_report.md",
    "week3_ner/qlora_configuration.md",
    "week4_slm_gnn/README.md",
    "week4_slm_gnn/qlora_finetuning_report.md",
    "week4_slm_gnn/gnn_graph_report.md",
    "week4_slm_gnn/inference_report.md",
    "week5_integration/README.md",
    "week5_integration/pipeline_integration_report.md",
    "week5_integration/shap_smote_report.md",
    "week5_integration/intermediate_metrics_report.md",
    "week6_evaluation/README.md",
    "week6_evaluation/week6_consolidated_report.md",
    "week6_evaluation/benchmark_report.md",
    "week6_evaluation/ablation_studies.md",
    "week6_evaluation/fairness_dashboard_report.md",
    "week7_demo/README.md",
    "week7_demo/demo_plan.md",
    "week7_demo/user_guide.md",
    "week7_demo/acceptance_criteria.md",
    "week8_writing/README.md",
    "week8_writing/chapter_outline.md",
    "week8_writing/style_guide.md",
    "week8_writing/final_draft_checklist.md",
    "week9_final/README.md",
    "week9_final/proofreading_checklist.md",
    "week9_final/slides_outline.md",
    "week9_final/defence_qna.md",
    "week9_final/submission_package.md",
    "bibliography/references_ieee.md",
    "bibliography/licences.md",
]


# ---------------------------------------------------------------------------
# Engine selection
# ---------------------------------------------------------------------------

def detect_engine() -> str:
    """Return the first available PDF engine that pandoc can drive."""
    for cand in ("xelatex", "lualatex", "wkhtmltopdf", "weasyprint"):
        if shutil.which(cand):
            return cand
    raise RuntimeError(
        "No PDF engine found. Install one of: "
        "xelatex (MiKTeX / TeX Live), wkhtmltopdf, or weasyprint."
    )


def pandoc_args(engine: str, title: str, amharic_font: str, main_font: str) -> list[str]:
    args = [
        "--from=markdown+yaml_metadata_block+pipe_tables+task_lists+raw_html+grid_tables",
        "--to=pdf",
        f"--pdf-engine={engine}",
        "--toc",
        "--toc-depth=3",
        "--standalone",
        "-V", "geometry:margin=2.5cm",
        "-V", "papersize=a4",
        "-V", "fontsize=11pt",
        "-V", "linkcolor=blue",
        "-V", f"title={title}",
        "-V", "author=Rebuma Tadele Debebe",
        "-V", "subtitle=Master's Thesis",
    ]
    if engine in {"xelatex", "lualatex"}:
        args += [
            "-V", f"mainfont={main_font}",
            "-V", f"CJKmainfont={amharic_font}",
            "-V", "colorlinks=true",
        ]
    return args


def convert_one(md: Path, pdf: Path, *, engine: str, amharic_font: str, main_font: str) -> int:
    title = md.stem.replace("_", " ").title()
    pdf.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["pandoc", str(md), "-o", str(pdf)]
    cmd += pandoc_args(engine, title, amharic_font, main_font)
    log.info("Building %s", pdf)
    return subprocess.call(cmd)


def main() -> None:
    p = argparse.ArgumentParser(description="Build PDFs for the thesis package.")
    p.add_argument("--thesis-root", default=str(Path(__file__).resolve().parents[2] / "thesis"))
    p.add_argument("--out-dir", default=None)
    p.add_argument("--combine", action="store_true")
    p.add_argument("--engine", default=None,
                   help="Override engine (xelatex/lualatex/wkhtmltopdf/weasyprint).")
    p.add_argument("--amharic-font", default="Noto Serif Ethiopic")
    p.add_argument("--main-font", default="Times New Roman")
    args = p.parse_args()

    if shutil.which("pandoc") is None:
        sys.exit("pandoc not on PATH. Install it: https://pandoc.org/installing.html")

    thesis_root = Path(args.thesis_root)
    if not thesis_root.exists():
        sys.exit(f"Thesis root not found: {thesis_root}")

    out_dir = Path(args.out_dir) if args.out_dir else thesis_root / "pdf"
    out_dir.mkdir(parents=True, exist_ok=True)

    engine = args.engine or detect_engine()
    log.info("Using PDF engine: %s", engine)

    md_files = sorted({fp.resolve() for fp in thesis_root.rglob("*.md")
                       if "pdf" not in fp.parts})

    fail = 0
    for md in md_files:
        rel = md.relative_to(thesis_root).with_suffix(".pdf")
        pdf = out_dir / rel
        rc = convert_one(md, pdf, engine=engine,
                         amharic_font=args.amharic_font, main_font=args.main_font)
        if rc != 0:
            fail += 1
            log.warning("pandoc returned %d for %s", rc, md)

    if args.combine:
        log.info("Building combined master PDF")
        existing = []
        for rel in DEFAULT_ORDER:
            abs_p = thesis_root / rel
            if abs_p.exists():
                existing.append(str(abs_p))
            else:
                log.warning("Missing for combine: %s", rel)
        master = out_dir / "thesis_full.pdf"
        cmd = ["pandoc", *existing, "-o", str(master)]
        cmd += pandoc_args(
            engine,
            "A Hybrid Framework for Fair Bilingual Applicant Tracking System in Ethiopia",
            args.amharic_font, args.main_font,
        )
        rc = subprocess.call(cmd)
        if rc != 0:
            log.warning("pandoc returned %d for master combine", rc)
        else:
            log.info("Master PDF: %s", master)

    log.info("Done. %d failures.", fail)


if __name__ == "__main__":
    main()
