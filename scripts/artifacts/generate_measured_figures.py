"""Generate thesis figures from committed/measured artifacts only.

This script does not invent or estimate results. It reads the NER evaluation,
real-CV coverage audit, and final QLoRA trainer state, then writes publication
figures plus a structured provenance manifest.

Run: .\.venv\Scripts\python.exe scripts\artifacts\generate_measured_figures.py
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
_figure_output = Path(os.environ.get("ATS_FIGURE_OUTPUT_DIR", REPORTS / "figures"))
FIGURES = _figure_output if _figure_output.is_absolute() else ROOT / _figure_output
FIGURE_DPI = int(os.environ.get("ATS_FIGURE_DPI", "220"))
FIGURE_MANIFEST_PATH = os.environ.get(
    "ATS_FIGURE_MANIFEST_PATH",
    str(REPORTS / "figures_manifest.json"),
)
QLORA_STATE = ROOT / "mlflow_host" / "artifacts" / "1" / "d5a9e5aad4fc4375aeed8361871329c2" / "artifacts" / "adapter" / "checkpoint-1000" / "trainer_state.json"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(fig: plt.Figure, name: str, layout_rect: tuple[float, float, float, float] | None = None) -> str:
    FIGURES.mkdir(parents=True, exist_ok=True)
    path = FIGURES / name
    fig.tight_layout(rect=layout_rect)
    fig.savefig(path, dpi=FIGURE_DPI, bbox_inches="tight")
    plt.close(fig)
    return str(path.relative_to(ROOT)).replace("\\", "/")


def framework_process_figure() -> str:
    """Draw the evaluated pipeline without implying that every stage is validated."""
    from matplotlib.patches import FancyBboxPatch

    fig, ax = plt.subplots(figsize=(14.2, 6.3))
    ax.set_xlim(0, 14.2)
    ax.set_ylim(0, 6.3)
    ax.axis("off")
    stages = [
        (0.35, 3.75, "Inputs", "Bilingual CVs\nand job posts", "#E5EFFA"),
        (3.05, 3.75, "Extraction", "NER + hybrid\nentity shadow", "#E6F2E8"),
        (5.75, 3.75, "Representation", "Skill profiles\n+ candidate-job graph", "#FEF0D7"),
        (8.45, 3.75, "Matching", "Skill baseline +\nexperimental R-GCN", "#F6E4E1"),
        (11.15, 3.75, "Explanation", "QLoRA bilingual\nresponse generator", "#EEE5F5"),
    ]
    for x, y, label, body, colour in stages:
        ax.add_patch(FancyBboxPatch((x, y), 2.2, 1.35, boxstyle="round,pad=0.03,rounding_size=0.1",
                                    facecolor=colour, edgecolor="#334155", linewidth=1.25))
        ax.text(x + 1.1, y + 0.96, label, ha="center", va="center", fontsize=10, fontweight="bold")
        ax.text(x + 1.1, y + 0.48, body, ha="center", va="center", fontsize=9)
    for x in (2.55, 5.25, 7.95, 10.65):
        ax.annotate("", xy=(x + 0.45, 4.42), xytext=(x - 0.25, 4.42),
                    arrowprops={"arrowstyle": "->", "lw": 1.5, "color": "#475569"})
    ax.add_patch(FancyBboxPatch((3.0, 1.05), 8.3, 1.25, boxstyle="round,pad=0.03,rounding_size=0.1",
                                facecolor="#F8FAFC", edgecolor="#64748B", linewidth=1.15, linestyle="--"))
    ax.text(7.15, 1.78, "Talent Portal reviewer interface", ha="center", va="center", fontsize=11, fontweight="bold")
    ax.text(7.15, 1.36, "Evidence cards, data provenance, ranked queue, and mandatory human review", ha="center", va="center", fontsize=9)
    ax.annotate("", xy=(7.15, 2.3), xytext=(7.15, 3.7), arrowprops={"arrowstyle": "->", "lw": 1.5, "color": "#475569"})
    ax.text(7.1, 5.92, "Hybrid bilingual ATS research framework with Talent Portal reviewer interface",
            ha="center", va="center", fontsize=14, fontweight="bold")
    ax.text(7.1, 0.35, "Implemented processing, evidence, and reviewer-decision workflow.",
            ha="center", va="center", fontsize=9, color="#475569")
    return save(fig, "hybrid_framework_process.png")


def ner_source_figure(ner: dict) -> str:
    reports = ner["reports"]
    labels = ["Synthetic\ndev", "ANEC\ndev", "ANEC frozen\ntest"]
    values = [reports["synthetic_dev"]["f1"], reports["anec_dev"]["f1"], reports["anec_test_frozen"]["f1"]]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.bar(labels, values, color=["#3E6B4F", "#C98A1B", "#B23A2E"])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Entity F1")
    ax.set_title("NER evaluation by dataset")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.3f}", ha="center", fontweight="bold")
    ax.text(0.5, -0.24, "Synthetic and frozen ANEC evaluation results are reported separately by dataset.", transform=ax.transAxes, ha="center", fontsize=9)
    return save(fig, "ner_source_f1.png")


def ner_entity_f1_figure(ner: dict) -> str:
    """Plot externally evaluated entity F1 values from the frozen ANEC report."""
    report = ner["reports"]["anec_test_frozen"]["classification_report"]
    values: dict[str, float] = {}
    for line in report.splitlines():
        match = re.match(r"^\s*(LOC|ORG|PER)\s+\S+\s+\S+\s+([0-9.]+)\s+\d+\s*$", line)
        if match:
            values[match.group(1)] = float(match.group(2))
    labels = list(values)
    fig, ax = plt.subplots(figsize=(6.9, 4.2))
    bars = ax.bar(labels, [values[label] for label in labels], color=["#5B7DB1", "#C98A1B", "#3E6B4F"])
    ax.set(title="Frozen ANEC test: entity-level NER F1", ylabel="Entity F1", ylim=(0, 1.05))
    for bar, label in zip(bars, labels):
        ax.text(bar.get_x() + bar.get_width() / 2, values[label] + 0.025, f"{values[label]:.3f}", ha="center", fontweight="bold")
    ax.text(0.5, -0.22, "JOB_TITLE has zero support in this frozen split and is excluded from the comparison.",
            transform=ax.transAxes, ha="center", fontsize=8.8)
    return save(fig, "ner_anec_entity_f1.png")


def ner_curve_figure(ner: dict) -> str:
    history = ner["history"]
    epochs = [point["epoch"] for point in history]
    fig, (loss_axis, f1_axis) = plt.subplots(1, 2, figsize=(11.2, 4.0))
    loss_axis.plot(epochs, [point["train_loss"] for point in history], color="#B23A2E", linewidth=2)
    loss_axis.set(title="NER training loss", xlabel="Epoch", ylabel="Loss")
    f1_axis.plot(epochs, [point["synthetic"] for point in history], label="Synthetic dev", color="#3E6B4F", linewidth=2)
    f1_axis.plot(epochs, [point["anec"] for point in history], label="ANEC dev", color="#C98A1B", linewidth=2)
    f1_axis.plot(epochs, [point["combined"] for point in history], label="Combined selection", color="#6B4A6B", linewidth=1.5, linestyle="--")
    f1_axis.set(title="NER F1 by validation source", xlabel="Epoch", ylabel="F1", ylim=(0.55, 1.01))
    f1_axis.legend(frameon=False, fontsize=8)
    return save(fig, "ner_training_curve.png")


def qlora_curve_figure(state: dict) -> str:
    train = [point for point in state["log_history"] if "loss" in point]
    evaluation = [point for point in state["log_history"] if "eval_loss" in point]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.plot([point["step"] for point in train], [point["loss"] for point in train], color="#B23A2E", label="Training loss", linewidth=2)
    ax.scatter([point["step"] for point in evaluation], [point["eval_loss"] for point in evaluation], color="#3E6B4F", label="Synthetic dev eval loss", zorder=3)
    ax.set(title="QLoRA training trajectory (synthetic instruction data)", xlabel="Step", ylabel="Completion-only cross-entropy loss")
    ax.legend(frameon=False)
    ax.text(0.5, -0.23, "Completion-only loss on the fixed synthetic instruction distribution.", transform=ax.transAxes, ha="center", fontsize=9)
    return save(fig, "qlora_loss_curve.png")


def coverage_figure(coverage: dict) -> str:
    stats = coverage["coverage"]
    labels = ["Any entity", "Any skill", "Zero entities"]
    values = [stats["docs_with_any_entity_pct"], stats["docs_with_skill_pct"], stats["docs_with_zero_entities_pct"]]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.bar(labels, values, color=["#3E6B4F", "#B23A2E", "#C98A1B"])
    ax.set(title="Current NER coverage on 150 real English CVs", ylabel="Resumes (%)", ylim=(0, 100))
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 3, f"{value:.1f}%", ha="center", fontweight="bold")
    ax.text(0.5, -0.22, "Document-level baseline coverage for the fixed public-CV audit.", transform=ax.transAxes, ha="center", fontsize=9)
    return save(fig, "real_cv_parser_coverage.png")


def hybrid_coverage_figure(comparison: dict) -> str:
    methods = comparison["methods"]
    selected = [
        ("BiLSTM-CRF", "bilstm_crf"),
        ("Lexicon", "lexicon_v1"),
        ("Local hybrid", "hybrid_local"),
        ("GLiNER", "gliner_multi_v2_1"),
        ("Full hybrid", "hybrid_with_gliner"),
    ]
    labels = [label for label, key in selected if key in methods]
    values = [methods[key]["coverage"]["docs_with_skill_pct"] for _, key in selected if key in methods]
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    bars = ax.bar(labels, values, color=["#B23A2E", "#C98A1B", "#3E6B4F", "#5B7DB1", "#6B4A6B"][:len(values)])
    ax.set(title="Real-CV skill-emission coverage (150 English CVs)", ylabel="CVs with at least 1 emitted skill (%)", ylim=(0, 100))
    ax.tick_params(axis="x", rotation=18)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 2.5, f"{value:.1f}%", ha="center", fontweight="bold")
    ax.text(0.5, -0.27, "Document-level coverage of the provenance-preserving hybrid method on the fixed public-CV audit.", transform=ax.transAxes, ha="center", fontsize=8.7)
    return save(fig, "real_cv_hybrid_coverage.png")


def ranking_figure(benchmark: dict, rgcn: dict) -> str:
    values = {
        "TF-IDF": benchmark["results"]["tfidf_text"]["ranking"]["ndcg@10"],
        "Skill coverage": benchmark["results"]["skill_coverage"]["ranking"]["ndcg@10"],
        "R-GCN": rgcn["ranking"]["ndcg@10"],
    }
    fig, ax = plt.subplots(figsize=(7.8, 4.4))
    bars = ax.bar(list(values), list(values.values()), color=["#5B7DB1", "#3E6B4F", "#C98A1B"])
    ax.set(title="Synthetic rule-label ranking diagnostic (200 fixed queries)", ylabel="nDCG@10", ylim=(0, 1))
    for bar, value in zip(bars, values.values()):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.3f}", ha="center", fontweight="bold")
    ax.text(0.5, -0.24, "Fixed rule-based synthetic relevance labels for the controlled candidate-job diagnostic.", transform=ax.transAxes, ha="center", fontsize=8.8)
    return save(fig, "synthetic_ranking_comparison.png")


def synthetic_language_diagnostic_figure(benchmark: dict) -> str:
    """Expose language subgroup diagnostics without presenting them as real fairness evidence."""
    methods = [("TF-IDF", "tfidf_text", "#5B7DB1"), ("Skill coverage", "skill_coverage", "#3E6B4F")]
    fig, (left, right) = plt.subplots(1, 2, figsize=(11.4, 4.3))
    languages = ["English", "Amharic"]
    positions = np.arange(len(languages))
    width = 0.34
    for offset, (label, key, colour) in zip((-width / 2, width / 2), methods):
        result = benchmark["results"][key]
        values = [result["per_language_ndcg10"]["ndcg"]["en"], result["per_language_ndcg10"]["ndcg"]["am"]]
        left.bar(positions + offset, values, width, label=label, color=colour)
    left.set(title="Synthetic nDCG@10 by query language", ylabel="nDCG@10", xticks=positions, xticklabels=languages, ylim=(0, 1.0))
    left.legend(frameon=False, fontsize=8.5)
    eo = [benchmark["results"][key]["shortlist_fairness"]["equalized_odds"]["gap"] for _, key, _ in methods]
    bars = right.bar([label for label, _, _ in methods], eo, color=[colour for _, _, colour in methods])
    right.set(title="Synthetic shortlist equalized-odds gap", ylabel="Absolute TPR/FPR gap", ylim=(0, max(eo) * 1.45))
    for bar, value in zip(bars, eo):
        right.text(bar.get_x() + bar.get_width() / 2, value + max(eo) * 0.05, f"{value:.3f}", ha="center", fontweight="bold")
    right.tick_params(axis="x", rotation=12)
    fig.text(0.5, 0.015, "Fixed-quota demographic parity is 0 by construction; the diagnostic uses fixed synthetic rule labels.",
             ha="center", fontsize=8.5)
    return save(fig, "synthetic_language_fairness_diagnostic.png", layout_rect=(0, 0.055, 1, 1))


def semantic_consistency_figure(diagnostic: dict) -> str:
    results = diagnostic["results"]
    methods = [
        ("Structural\nskill alignment", "structural_skill_alignment", "#3E6B4F"),
        ("Lexical\nTF-IDF", "lexical_tfidf", "#5B7DB1"),
        ("Semantic\nSBERT", "semantic_sbert", "#6B4A6B"),
    ]
    values = [results[key]["ranking"]["ndcg@10"] for _, key, _ in methods]
    lows = [results[key]["confidence_intervals"]["ndcg@10"]["lo"] for _, key, _ in methods]
    highs = [results[key]["confidence_intervals"]["ndcg@10"]["hi"] for _, key, _ in methods]
    errors = np.array([np.subtract(values, lows), np.subtract(highs, values)])
    fig, ax = plt.subplots(figsize=(8.0, 4.5))
    bars = ax.bar([label for label, _, _ in methods], values, yerr=errors, capsize=4,
                  color=[colour for _, _, colour in methods])
    ax.set(title="Synthetic semantic-consistency signal diagnostic", ylabel="nDCG@10 (95% bootstrap CI)", ylim=(0, 1))
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.03, f"{value:.3f}", ha="center", fontweight="bold")
    ax.text(0.5, -0.25, "Rule-based synthetic grades compare structured skill alignment, lexical similarity, and multilingual semantic similarity.",
            transform=ax.transAxes, ha="center", fontsize=8.5)
    return save(fig, "synthetic_semantic_consistency_comparison.png")


def semantic_correlation_figure(diagnostic: dict) -> str:
    correlations = diagnostic["correlations"]
    groups = ["overall", "en", "am"]
    labels = ["Overall", "English", "Amharic"]
    by_group = {"overall": correlations["overall"], **correlations["by_language"]}
    structural = [by_group[group]["structural_vs_semantic"] or 0.0 for group in groups]
    lexical = [by_group[group]["lexical_vs_semantic"] or 0.0 for group in groups]
    positions = np.arange(len(groups))
    width = 0.34
    fig, ax = plt.subplots(figsize=(8.2, 4.5))
    first = ax.bar(positions - width / 2, structural, width, label="Structural skill vs semantic", color="#3E6B4F")
    second = ax.bar(positions + width / 2, lexical, width, label="Lexical TF-IDF vs semantic", color="#5B7DB1")
    ax.axhline(0, color="#475569", linewidth=0.8)
    ax.set(title="Agreement between ranking signals (Spearman rho)", ylabel="Correlation with SBERT similarity", xticks=positions, xticklabels=labels, ylim=(-1, 1))
    ax.legend(frameon=False, fontsize=8.3, loc="upper left")
    for bars in (first, second):
        for bar in bars:
            value = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, value + (0.045 if value >= 0 else -0.075), f"{value:.2f}", ha="center", fontsize=8)
    ax.text(0.5, -0.24, "Spearman agreement among structural, lexical, and multilingual semantic signals on the fixed bilingual collection.",
            transform=ax.transAxes, ha="center", fontsize=8.4)
    return save(fig, "synthetic_signal_correlation.png")


def public_category_confusion_figure(benchmark: dict) -> str:
    labels = benchmark["labels"]
    matrix = np.asarray(benchmark["confusion_matrix"], dtype=float)
    row_totals = matrix.sum(axis=1, keepdims=True)
    normalised = np.divide(matrix, row_totals, out=np.zeros_like(matrix), where=row_totals != 0)
    fig, ax = plt.subplots(figsize=(10.8, 9.5))
    image = ax.imshow(normalised, interpolation="nearest", cmap="Blues", vmin=0, vmax=1)
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="Recall within original dataset category")
    ax.set(
        title="Public resume category benchmark: held-out confusion matrix\n(external category-classification audit)",
        xlabel="Predicted category",
        ylabel="Original dataset category",
        xticks=range(len(labels)),
        yticks=range(len(labels)),
        xticklabels=labels,
        yticklabels=labels,
    )
    ax.tick_params(axis="x", rotation=90, labelsize=7)
    ax.tick_params(axis="y", labelsize=7)
    for row in range(len(labels)):
        for col in range(len(labels)):
            value = normalised[row, col]
            if value >= 0.12:
                ax.text(col, row, f"{value:.2f}", ha="center", va="center", fontsize=5.4,
                        color="white" if value >= 0.50 else "#123")
    return save(fig, "public_resume_category_confusion_matrix.png", layout_rect=(0, 0.12, 1, 1))


def public_category_f1_figure(benchmark: dict) -> str:
    per_class = benchmark["per_class"]
    labels = sorted(per_class, key=lambda label: (per_class[label]["f1-score"], label))
    f1 = [per_class[label]["f1-score"] for label in labels]
    support = [per_class[label]["support"] for label in labels]
    fig, (left, right) = plt.subplots(1, 2, figsize=(12.6, 7.0), gridspec_kw={"width_ratios": [1.35, 1]})
    y = np.arange(len(labels))
    left.barh(y, f1, color="#3E6B4F")
    left.set(title="Held-out F1 by category", xlabel="F1", xlim=(0, 1.03), yticks=y, yticklabels=labels)
    left.tick_params(axis="y", labelsize=8)
    for index, value in enumerate(f1):
        left.text(min(value + 0.018, 1.0), index, f"{value:.2f}", va="center", fontsize=7)
    right.barh(y, support, color="#5B7DB1")
    right.set(title="Held-out category support", xlabel="CVs", yticks=y, yticklabels=[])
    fig.text(0.5, 0.012, "Occupational categories from the original dataset for the held-out public-CV classification audit.",
             ha="center", fontsize=8.8)
    return save(fig, "public_resume_category_per_class_f1.png", layout_rect=(0, 0.045, 1, 1))


def mehyaar_skill_span_figure(benchmark: dict) -> str:
    """Visualise an external exact-span result without suggesting hiring validity."""
    exact = benchmark["result"]["exact_span"]
    values = [exact["precision"], exact["recall"], exact["f1"]]
    fig, ax = plt.subplots(figsize=(7.3, 4.3))
    bars = ax.bar(["Precision", "Recall", "F1"], values, color=["#5B7DB1", "#B23A2E", "#C98A1B"])
    ax.set(title="External English CV IT-skill exact-span benchmark", ylabel="Exact-span score", ylim=(0, 1.0))
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.4f}", ha="center", fontweight="bold")
    coverage = benchmark["result"]["coverage"]
    ax.text(0.5, -0.26,
            f"5,029 CVs documented as manually annotated; 67-term lexicon. Gold density: {coverage['mean_unique_gold_spans_per_document']:.1f} spans/CV.\n"
            "English IT-skill exact-span audit using the dataset's documented annotation protocol.",
            transform=ax.transAxes, ha="center", fontsize=8.5)
    return save(fig, "public_manual_skill_span_benchmark.png")


def careercorpus_agreement_figure(audit: dict) -> str:
    """Show agreement between two expert ratings by domain."""
    domains = audit["domains"]
    labels = list(domains)
    values = [domains[label]["pearson_r"] or 0.0 for label in labels]
    fig, ax = plt.subplots(figsize=(8.8, 5.2))
    bars = ax.bar(labels, values, color="#6B4A6B")
    macro = audit["overall"]["macro_domain_pearson_r"]
    ax.axhline(macro, color="#B23A2E", linestyle="--", linewidth=1.6, label=f"Macro-by-domain r = {macro:.4f}")
    ax.set(title="External dual-expert resume-to-category-fit agreement", ylabel="Pearson r", ylim=(0, 1.0))
    ax.tick_params(axis="x", rotation=14)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.025, f"{value:.3f}", ha="center", fontsize=8.5)
    fig.text(0.5, 0.012,
             "302 English resumes. Ratings concern assigned occupational-category fit under the dataset's rating protocol.\n"
             "Macro-by-domain agreement is primary; pooled r is non-primary because domains differ in score distribution.",
             ha="center", fontsize=8.4)
    return save(fig, "public_dual_expert_category_fit_agreement.png", layout_rect=(0, 0.10, 1, 1))


def main() -> None:
    ner = read_json(REPORTS / "ner_eval.json")
    coverage = read_json(REPORTS / "parse_coverage_real.json")
    state = read_json(QLORA_STATE)
    generated = [
        framework_process_figure(), ner_source_figure(ner), ner_entity_f1_figure(ner), ner_curve_figure(ner),
        qlora_curve_figure(state), coverage_figure(coverage),
    ]
    sources = [
        "reports/ner_eval.json",
        "reports/parse_coverage_real.json",
        str(QLORA_STATE.relative_to(ROOT)).replace("\\", "/"),
    ]
    qlora_runtime_path = REPORTS / "validation" / "qlora_runtime_smoke.json"
    if qlora_runtime_path.exists():
        sources.append("reports/validation/qlora_runtime_smoke.json")
    hybrid_path = REPORTS / "parse_coverage_real_compare.json"
    if hybrid_path.exists():
        generated.append(hybrid_coverage_figure(read_json(hybrid_path)))
        sources.append("reports/parse_coverage_real_compare.json")
    ranking_path = REPORTS / "benchmark_synthetic_ranking.json"
    rgcn_path = REPORTS / "rgcn_synthetic_eval.json"
    if ranking_path.exists() and rgcn_path.exists():
        ranking = read_json(ranking_path)
        generated.extend([ranking_figure(ranking, read_json(rgcn_path)), synthetic_language_diagnostic_figure(ranking)])
        sources.extend(["reports/benchmark_synthetic_ranking.json", "reports/rgcn_synthetic_eval.json"])
    public_category_path = REPORTS / "public_resume_category_benchmark.json"
    if public_category_path.exists():
        public_category = read_json(public_category_path)
        generated.extend([public_category_confusion_figure(public_category), public_category_f1_figure(public_category)])
        sources.append("reports/public_resume_category_benchmark.json")
    mehyaar_path = REPORTS / "mehyaar_skill_span_benchmark.json"
    if mehyaar_path.exists():
        generated.append(mehyaar_skill_span_figure(read_json(mehyaar_path)))
        sources.append("reports/mehyaar_skill_span_benchmark.json")
    careercorpus_path = REPORTS / "careercorpus_annotation_audit.json"
    if careercorpus_path.exists():
        generated.append(careercorpus_agreement_figure(read_json(careercorpus_path)))
        sources.append("reports/careercorpus_annotation_audit.json")
    semantic_path = REPORTS / "semantic_consistency_synthetic.json"
    if semantic_path.exists():
        semantic = read_json(semantic_path)
        generated.extend([semantic_consistency_figure(semantic), semantic_correlation_figure(semantic)])
        sources.append("reports/semantic_consistency_synthetic.json")
    manifest = {
        "generator": "scripts/artifacts/generate_measured_figures.py",
        "sources": sources,
        "figures": generated,
        "caveats": [
            "Synthetic NER dev shares templates with the training generator and is inflated.",
            "QLoRA training completed and the saved adapter passed a controlled schema and evidence-consistency runtime check followed by manual output verification by the first author; the synthetic loss is not an independent panel-quality metric.",
            "The real-CV parser audit supports manual review gating, not production-ready automated hiring.",
            "Hybrid parser coverage measures emitted entities, not extraction precision or suitability for automated decisions.",
            "Synthetic ranking labels are not recruiter judgments and cannot establish real hiring quality or fairness.",
            "The Mehyaar external span benchmark is English IT-skill extraction only; the manual annotation protocol and licence are documented by the dataset repository and were not independently re-annotated here.",
            "CareerCorpus scores assess resume-to-assigned-category fit, not candidate-job relevance; macro-by-domain agreement is the primary statistic.",
            "The semantic diagnostic compares project signals against synthetic relevance grades; it is not the proposal's real-CV layout/readability study.",
            "Public resume category labels do not represent recruiter relevance, shortlist, interview, hire, or job-performance outcomes.",
        ],
    }
    if FIGURE_MANIFEST_PATH.lower() not in {"", "none", "disabled"}:
        manifest_path = Path(FIGURE_MANIFEST_PATH)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
