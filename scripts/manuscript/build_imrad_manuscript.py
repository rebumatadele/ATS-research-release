"""Build the IMRaD manuscript PDF.

The Markdown source is the editable manuscript. Tables read the current JSON
reports, which avoids manually copying measured values into the final PDF.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[2]
MANUSCRIPT = ROOT / "thesis" / "IEEE_IMRAD_MANUSCRIPT.md"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
OUTPUT = Path(os.environ.get(
    "MANUSCRIPT_PDF_OUTPUT",
    ROOT / "thesis" / "pdf" / "Hybrid_Framework_Bilingual_ATS_Manuscript_Final.pdf",
))

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT = RIGHT = 0.68 * inch
TOP = 0.68 * inch
BOTTOM = 0.60 * inch


def read_json(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def markup(value: str) -> str:
    value = escape(value.strip())
    value = re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", value)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", value)


def make_styles() -> dict[str, ParagraphStyle]:
    sample = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", parent=sample["Title"], fontName="Helvetica-Bold", fontSize=19,
                                leading=23, alignment=TA_CENTER, textColor=colors.HexColor("#12243A"), spaceAfter=10),
        "author": ParagraphStyle("author", parent=sample["BodyText"], fontName="Helvetica", fontSize=10,
                                 leading=13, alignment=TA_CENTER, spaceAfter=3),
        "meta": ParagraphStyle("meta", parent=sample["BodyText"], fontName="Helvetica", fontSize=8.3,
                               leading=10.5, alignment=TA_CENTER, textColor=colors.HexColor("#4B6073")),
        "abstract_head": ParagraphStyle("abstract_head", parent=sample["Heading2"], fontName="Helvetica-Bold",
                                         fontSize=10.2, leading=12.5, spaceAfter=4),
        "abstract": ParagraphStyle("abstract", parent=sample["BodyText"], fontName="Times-Roman", fontSize=9.6,
                                    leading=12.8, alignment=TA_JUSTIFY),
        "h1": ParagraphStyle("h1", parent=sample["Heading1"], fontName="Helvetica-Bold", fontSize=12.5,
                             leading=15.4, spaceBefore=12, spaceAfter=5, textColor=colors.HexColor("#12243A"), keepWithNext=True),
        "h2": ParagraphStyle("h2", parent=sample["Heading2"], fontName="Helvetica-Bold", fontSize=10.4,
                             leading=12.8, spaceBefore=9, spaceAfter=4, textColor=colors.HexColor("#163A5F"), keepWithNext=True),
        "body": ParagraphStyle("body", parent=sample["BodyText"], fontName="Times-Roman", fontSize=9.6,
                               leading=12.8, alignment=TA_JUSTIFY, spaceAfter=6),
        "bullet": ParagraphStyle("bullet", parent=sample["BodyText"], fontName="Times-Roman", fontSize=9.6,
                                 leading=12.6, leftIndent=12, firstLineIndent=-8, alignment=TA_JUSTIFY, spaceAfter=4),
        "caption": ParagraphStyle("caption", parent=sample["BodyText"], fontName="Helvetica-Oblique", fontSize=8.6,
                                  leading=10.8, textColor=colors.HexColor("#3F4A59")),
        "table": ParagraphStyle("table", parent=sample["BodyText"], fontName="Helvetica", fontSize=7.25, leading=8.8),
        "table_head": ParagraphStyle("table_head", parent=sample["BodyText"], fontName="Helvetica-Bold", fontSize=7.3,
                                      leading=8.8, textColor=colors.white),
        "notice": ParagraphStyle("notice", parent=sample["BodyText"], fontName="Helvetica", fontSize=9,
                                  leading=11.8, alignment=TA_JUSTIFY, textColor=colors.HexColor("#243B53")),
    }


def table(rows: list[list[str]], widths: list[float], st: dict[str, ParagraphStyle]) -> Table:
    cells = [
        [Paragraph(markup(cell), st["table_head"] if row_number == 0 else st["table"]) for cell in row]
        for row_number, row in enumerate(rows)
    ]
    result = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163A5F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BAC5D1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F9")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return result


def measured_tables(st: dict[str, ParagraphStyle], width: float) -> dict[str, Table]:
    ner = read_json("ner_eval.json")
    coverage = read_json("parse_coverage_real_compare.json")
    public = read_json("public_resume_category_benchmark.json")
    mehyaar = read_json("mehyaar_skill_span_benchmark.json")
    career = read_json("careercorpus_annotation_audit.json")
    ranking = read_json("benchmark_synthetic_ranking.json")
    rgcn = read_json("rgcn_synthetic_eval.json")
    qlora = read_json("qlora_eval_metrics.json")
    semantic = read_json("semantic_consistency_synthetic.json")
    wide = [width * portion for portion in (0.18, 0.16, 0.22, 0.44)]
    three = [width * portion for portion in (0.42, 0.20, 0.38)]
    return {
        "data_provenance": table([
            ["Source", "Rows / split", "Label or measure", "Permitted inference"],
            ["ATS-Bilingual-10k", "10,000 synthetic CVs", "Generator BIO tags and rule scores", "Controlled training/diagnostic only"],
            ["ANEC", "654 frozen test sentences", "Human-annotated Amharic entities", "External NER-domain F1 only"],
            ["Kaggle Resume", "150 fixed English CVs", "Skill-emission coverage", "Parser format/domain audit only"],
            ["Kaggle Resume", f"{public['preparation']['rows_used']:,} de-duplicated; {public['split']['test_rows']} test", "Dataset-provided Category", "Public category-classification audit"],
            ["Mehyaar CV spans", f"{mehyaar['n_documents']:,} English CVs", "Provider-stated manual IT-skill spans", "Exact-span parser audit only"],
            ["CareerCorpus", f"{career['n_resumes']} English CVs", "Two expert category-fit scores", "Source-expert agreement audit"],
            ["RANKING-SYNTH-200", "200 queries × 25 jobs", "Project rule-score grades", "Controlled ranking diagnostic"],
        ], wide, st),
        "extraction_results": table([
            ["Evaluation", "Measured result", "Interpretation"],
            ["Synthetic résumé test", f"F1 = {ner['reports']['synthetic_dev']['f1']:.4f}", "Template-aligned synthetic evaluation"],
            ["ANEC frozen test", f"F1 = {ner['reports']['anec_test_frozen']['f1']:.4f}", "External human-annotated Amharic NER"],
            ["Real CVs: BiLSTM–CRF", f"{coverage['methods']['bilstm_crf']['coverage']['docs_with_skill_pct']:.1f}% with a skill", "Document-level coverage audit"],
            ["Real CVs: full shadow hybrid", f"{coverage['methods']['hybrid_with_gliner']['coverage']['docs_with_skill_pct']:.1f}% with a skill", "Source-attributed coverage audit"],
            ["Mehyaar lexicon audit", f"P {mehyaar['result']['exact_span']['precision']:.4f}; R {mehyaar['result']['exact_span']['recall']:.4f}; F1 {mehyaar['result']['exact_span']['f1']:.4f}", "English IT skill spans only"],
        ], three, st),
        "ranking_results": table([
            ["Method", "nDCG@10", "95% confidence interval / source"],
            ["TF-IDF text", f"{ranking['results']['tfidf_text']['ranking']['ndcg@10']:.4f}", "[0.6463, 0.6895]; synthetic rule labels"],
            ["Exact skill coverage", f"{ranking['results']['skill_coverage']['ranking']['ndcg@10']:.4f}", "[0.8774, 0.9009]; generator-vocabulary aligned"],
            ["R-GCN", f"{rgcn['ranking']['ndcg@10']:.4f}", f"[{rgcn['ndcg10_bootstrap_ci']['lo']:.4f}, {rgcn['ndcg10_bootstrap_ci']['hi']:.4f}]; relational benchmark"],
        ], three, st),
        "semantic_results": table([
            ["Signal", "nDCG@10 / rho", "Measured diagnostic / source"],
            ["Structural skill alignment", f"{semantic['results']['structural_skill_alignment']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Lexical TF-IDF", f"{semantic['results']['lexical_tfidf']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Multilingual SBERT", f"{semantic['results']['semantic_sbert']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Structural vs semantic", f"rho = {semantic['correlations']['overall']['structural_vs_semantic']:.4f}", "5,000 candidate-job pairs; descriptive agreement"],
            ["Lexical vs semantic", f"rho = {semantic['correlations']['overall']['lexical_vs_semantic']:.4f}", "5,000 candidate-job pairs; descriptive agreement"],
        ], three, st),
        "operational_results": table([
            ["Check", "Result", "Scope"],
            ["Public category baseline", f"Accuracy {public['metrics']['accuracy']:.4f}; macro-F1 {public['metrics']['macro_f1']:.4f}", "497 held-out public texts"],
            ["CareerCorpus agreement", f"Macro-by-domain r {career['overall']['macro_domain_pearson_r']:.4f}; MAE {career['overall']['macro_domain_mae']:.4f}", "302 English CVs; occupational-category fit"],
            ["QLoRA synthetic dev", f"Loss {qlora['eval_loss']:.4f} at epoch {qlora['epoch']:.1f}", "Completion-only optimisation trajectory"],
            ["AI pipeline tests", "31 passed", "Known-answer, extraction, ranking, R-GCN, semantic, and public-data checks"],
            ["Portal API tests", "6 passed", "Review gate, tenant scope, and audit contracts"],
            ["Frontend / compose", "lint, build, config passed", "Build and configuration validation"],
        ], three, st),
    }


def parse_source() -> tuple[str, list[str], str, str, list[tuple[str, object]]]:
    lines = MANUSCRIPT.read_text(encoding="utf-8").splitlines()
    title = lines[0][2:].strip()
    author, abstract, blocks, paragraph = [], [], [], []
    keywords = ""
    mode = "meta"

    def flush() -> None:
        nonlocal paragraph
        if paragraph:
            blocks.append(("paragraph", " ".join(item.strip() for item in paragraph)))
            paragraph = []

    for raw in lines[1:]:
        line = raw.strip()
        if line == "## Abstract":
            mode = "abstract"
        elif line.startswith("## "):
            flush(); mode = "body"; blocks.append(("h1", line[3:]))
        elif line.startswith("### "):
            flush(); mode = "body"; blocks.append(("h2", line[4:]))
        elif match := re.fullmatch(r"<!-- FULL_TABLE: ([a-z_]+) -->", line):
            flush(); blocks.append(("table", match.group(1)))
        elif match := re.fullmatch(r"<!-- FULL_FIGURE: ([^|]+) \| (.+) -->", line):
            flush(); blocks.append(("figure", (match.group(1).strip(), match.group(2).strip())))
        elif not line:
            flush()
        elif mode == "meta":
            author.append(line)
        elif mode == "abstract":
            if line.startswith("**Keywords"):
                keywords = line; mode = "body"
            else:
                abstract.append(line)
        elif line.startswith("- "):
            flush(); blocks.append(("bullet", line[2:]))
        else:
            paragraph.append(line)
    flush()
    return title, author, " ".join(abstract), keywords, blocks


def chrome(canvas, doc) -> None:  # noqa: ANN001
    if canvas.getPageNumber() == 1:
        return
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#9DB1C5")); canvas.setLineWidth(0.4)
    canvas.line(LEFT, PAGE_HEIGHT - 0.44 * inch, PAGE_WIDTH - RIGHT, PAGE_HEIGHT - 0.44 * inch)
    canvas.setFont("Helvetica", 7.5); canvas.setFillColor(colors.HexColor("#40566E"))
    canvas.drawString(LEFT, PAGE_HEIGHT - 0.32 * inch, "HYBRID BILINGUAL ATS FRAMEWORK  |  MANUSCRIPT FOR SUBMISSION")
    canvas.drawRightString(PAGE_WIDTH - RIGHT, 0.34 * inch, f"Page {canvas.getPageNumber()}")
    canvas.line(LEFT, 0.47 * inch, PAGE_WIDTH - RIGHT, 0.47 * inch)
    canvas.restoreState()


def build() -> Path:
    st = make_styles()
    title, author, abstract, keywords, blocks = parse_source()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    full_width = PAGE_WIDTH - LEFT - RIGHT
    full = Frame(LEFT, BOTTOM, full_width, PAGE_HEIGHT - TOP - BOTTOM, id="full")
    doc = BaseDocTemplate(str(OUTPUT), pagesize=A4, title=title, author="Rebuma Tadele Debebe")
    doc.addPageTemplates([PageTemplate(id="full", frames=[full], onPage=chrome)])
    tables = measured_tables(st, full_width)
    table_captions = {
        "data_provenance": "Table 1. Data sources, evaluation units, and evidence scope.",
        "extraction_results": "Table 2. Bilingual extraction and external CV audit results.",
        "ranking_results": "Table 3. Candidate-job ranking comparison on fixed synthetic queries.",
        "semantic_results": "Table 4. Structural, lexical, and semantic signal diagnostic.",
        "operational_results": "Table 5. Software and operational validation results.",
    }
    story = [Spacer(1, 0.38 * inch), Paragraph("JOURNAL MANUSCRIPT FOR SUBMISSION", st["meta"]), Spacer(1, 0.1 * inch), Paragraph(markup(title), st["title"])]
    for line in author:
        story.append(Paragraph(markup(line), st["author"] if line.startswith("**") else st["meta"]))
    story.extend([Spacer(1, 0.16 * inch), Paragraph("Abstract", st["abstract_head"])])
    abstract_box = Table([[Paragraph(markup(abstract), st["abstract"])]], colWidths=[full_width])
    abstract_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EEF3F7")), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#B7C7D6")),
        ("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 11), ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    notice = Table([[Paragraph("<b>Intended use.</b> The framework supports human recruiter judgement. Model outputs are accompanied by supporting evidence, and human reviewers make every rejection and shortlisting decision.", st["notice"])]], colWidths=[full_width])
    notice.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF5DF")), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8A24A")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([abstract_box, Spacer(1, 0.1 * inch), Paragraph(markup(keywords), st["body"]), Spacer(1, 0.1 * inch), notice, PageBreak()])

    for index, (kind, payload) in enumerate(blocks):
        if kind == "h1":
            story.append(Paragraph(markup(str(payload)), st["h1"]))
        elif kind == "h2": story.append(Paragraph(markup(str(payload)), st["h2"]))
        elif kind == "paragraph": story.append(Paragraph(markup(str(payload)), st["body"]))
        elif kind == "bullet": story.append(Paragraph("• " + markup(str(payload)), st["bullet"]))
        elif kind == "table":
            key = str(payload)
            story.extend([
                Paragraph(table_captions[key], st["caption"]),
                Spacer(1, 0.05 * inch),
                tables[key],
                Spacer(1, 0.08 * inch),
                Paragraph("Metrics are reported with their corresponding dataset and evaluation setting.", st["caption"]),
                Spacer(1, 0.16 * inch),
            ])
        elif kind == "figure":
            filename, caption = payload  # type: ignore[misc]
            path = FIGURES / filename
            if not path.exists(): raise FileNotFoundError(f"Missing figure: {path}")
            graphic = Image(str(path))
            # Keep each figure and caption together while letting it follow the
            # related discussion on the same continuous single-column flow.
            scale = min(full_width / graphic.imageWidth, 3.25 * inch / graphic.imageHeight)
            graphic.drawWidth, graphic.drawHeight = graphic.imageWidth * scale, graphic.imageHeight * scale
            story.extend([KeepTogether([graphic, Spacer(1, 0.06 * inch), Paragraph(markup(caption), st["caption"])]), Spacer(1, 0.18 * inch)])
    doc.build(story)
    print(f"Wrote {OUTPUT}")
    return OUTPUT


if __name__ == "__main__":
    build()
