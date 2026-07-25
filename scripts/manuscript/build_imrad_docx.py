"""Build an editable submission companion for the proposal-aligned IMRaD manuscript.

Document design preset: ``narrative_proposal``. Named academic override: A4
paper, 0.70-in margins, 10.5-pt Calibri body, and 14/11.5-pt headings. The
source manuscript and figures remain the canonical research artefacts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[2]
MANUSCRIPT = ROOT / "thesis" / "IEEE_IMRAD_MANUSCRIPT.md"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
OUTPUT = Path(os.environ.get(
    "MANUSCRIPT_DOCX_OUTPUT",
    ROOT / "thesis" / "docx" / "Hybrid_Framework_Bilingual_ATS_Manuscript_Final.docx",
))

PAGE_WIDTH_DXA = 9360


def read_json(name: str) -> dict:
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def parse_source() -> tuple[str, list[str], str, str, list[tuple[str, object]]]:
    lines = MANUSCRIPT.read_text(encoding="utf-8").splitlines()
    title = lines[0][2:].strip()
    author, abstract, blocks, paragraph = [], [], [], []
    keywords = ""
    mode = "meta"

    def flush() -> None:
        nonlocal paragraph
        if paragraph:
            blocks.append(("paragraph", " ".join(part.strip() for part in paragraph)))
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
                keywords = line.replace("**", "")
                mode = "body"
            else:
                abstract.append(line)
        else:
            paragraph.append(line)
    flush()
    return title, author, " ".join(abstract), keywords, blocks


def strip_markdown(value: str) -> str:
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", value).replace("`", "")


def set_run_font(run, size: float, bold: bool = False, colour: str = "000000", italic: bool = False) -> None:  # noqa: ANN001
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor.from_string(colour)


def set_cell_fill(cell, colour: str) -> None:  # noqa: ANN001
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), colour)


def set_cell_width(cell, width_dxa: int) -> None:  # noqa: ANN001
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_width = tc_pr.find(qn("w:tcW"))
    if tc_width is None:
        tc_width = OxmlElement("w:tcW")
        tc_pr.append(tc_width)
    tc_width.set(qn("w:w"), str(width_dxa))
    tc_width.set(qn("w:type"), "dxa")


def configure_table(table, widths: list[int]) -> None:  # noqa: ANN001
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tbl_width = tbl_pr.find(qn("w:tblW"))
    if tbl_width is None:
        tbl_width = OxmlElement("w:tblW")
        tbl_pr.append(tbl_width)
    tbl_width.set(qn("w:w"), str(PAGE_WIDTH_DXA))
    tbl_width.set(qn("w:type"), "dxa")
    indent = OxmlElement("w:tblInd")
    indent.set(qn("w:w"), "120")
    indent.set(qn("w:type"), "dxa")
    tbl_pr.append(indent)
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            set_cell_width(cell, width)
            tc_pr = cell._tc.get_or_add_tcPr()
            margins = OxmlElement("w:tcMar")
            for side, value in (("top", "80"), ("bottom", "80"), ("start", "120"), ("end", "120")):
                node = OxmlElement(f"w:{side}")
                node.set(qn("w:w"), value)
                node.set(qn("w:type"), "dxa")
                margins.append(node)
            tc_pr.append(margins)


def table_rows(key: str) -> list[list[str]]:
    ner = read_json("ner_eval.json")
    coverage = read_json("parse_coverage_real_compare.json")
    public = read_json("public_resume_category_benchmark.json")
    ranking = read_json("benchmark_synthetic_ranking.json")
    rgcn = read_json("rgcn_synthetic_eval.json")
    semantic = read_json("semantic_consistency_synthetic.json")
    rows = {
        "data_provenance": [
            ["Source", "Rows / split", "Label or measure", "Permitted inference"],
            ["ATS-Bilingual-10k", "10,000 synthetic CVs", "Generator BIO/rule labels", "Controlled diagnostics only"],
            ["ANEC", "654 frozen sentences", "Human-annotated Amharic entities", "External NER F1 only"],
            ["Kaggle Resume", "150 English CVs", "Skill emission coverage", "Parser audit only"],
            ["Public category", f"{public['preparation']['rows_used']:,}; {public['split']['test_rows']} held out", "Dataset Category", "Category task only"],
            ["Ranking-Synth-200", "200 queries x 25 jobs", "Project rule grades", "Software diagnostic only"],
        ],
        "extraction_results": [
            ["Evaluation", "Measured result", "Interpretation"],
            ["Synthetic resume", f"F1 {ner['reports']['synthetic_dev']['f1']:.4f}", "Template-aligned"],
            ["ANEC frozen", f"F1 {ner['reports']['anec_test_frozen']['f1']:.4f}", "External annotated NER"],
            ["Real CV BiLSTM", f"{coverage['methods']['bilstm_crf']['coverage']['docs_with_skill_pct']:.1f}% skill", "Document-level coverage audit"],
            ["Real CV hybrid", f"{coverage['methods']['hybrid_with_gliner']['coverage']['docs_with_skill_pct']:.1f}% skill", "Source-attributed coverage audit"],
        ],
        "ranking_results": [
            ["Method", "nDCG@10", "Source"],
            ["TF-IDF", f"{ranking['results']['tfidf_text']['ranking']['ndcg@10']:.4f}", "Synthetic rule labels"],
            ["Skill coverage", f"{ranking['results']['skill_coverage']['ranking']['ndcg@10']:.4f}", "Generator-aligned vocabulary"],
            ["R-GCN", f"{rgcn['ranking']['ndcg@10']:.4f}", "Relational benchmark; synthetic queries"],
        ],
        "semantic_results": [
            ["Signal", "nDCG@10 / rho", "Source"],
            ["Structural skill", f"{semantic['results']['structural_skill_alignment']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Lexical TF-IDF", f"{semantic['results']['lexical_tfidf']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Semantic SBERT", f"{semantic['results']['semantic_sbert']['ranking']['ndcg@10']:.4f}", "Fixed synthetic signal diagnostic"],
            ["Structural vs semantic", f"rho {semantic['correlations']['overall']['structural_vs_semantic']:.4f}", "5,000-pair signal agreement"],
        ],
        "operational_results": [
            ["Check", "Result", "Scope"],
            ["Public category", f"Accuracy {public['metrics']['accuracy']:.4f}; macro F1 {public['metrics']['macro_f1']:.4f}", "497 held-out texts"],
            ["AI pipeline", "31 tests", "Metrics, extraction, ranking, graph, semantic, and public-data helpers"],
            ["Portal API", "6 tests", "Review gate, tenant scope, and audit contracts"],
            ["Frontend / Compose", "lint, build, config", "Build and configuration validation"],
        ],
    }
    return rows[key]


def add_table(doc: Document, key: str, caption: str) -> None:
    caption_paragraph = doc.add_paragraph(caption, style="Caption")
    caption_paragraph.paragraph_format.keep_with_next = True
    rows = table_rows(key)
    columns = len(rows[0])
    table = doc.add_table(rows=0, cols=columns)
    table.style = "Table Grid"
    width = PAGE_WIDTH_DXA // columns
    configure_table(table, [width] * columns)
    for row_index, row_values in enumerate(rows):
        cells = table.add_row().cells
        for cell, value in zip(cells, row_values):
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            run = paragraph.add_run(value)
            set_run_font(run, 8.0, bold=row_index == 0, colour="FFFFFF" if row_index == 0 else "000000")
            if row_index == 0:
                set_cell_fill(cell, "1F4D78")
    header_properties = table.rows[0]._tr.get_or_add_trPr()
    header_marker = OxmlElement("w:tblHeader")
    header_marker.set(qn("w:val"), "true")
    header_properties.append(header_marker)
    doc.add_paragraph("Metrics are reported with their corresponding dataset and evaluation setting.", style="Caption")


def add_paragraph(doc: Document, text: str, style: str = "Normal") -> None:
    paragraph = doc.add_paragraph(style=style)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if style == "Normal" else paragraph.alignment
    run = paragraph.add_run(strip_markdown(text))
    if style == "Normal":
        set_run_font(run, 10.5)


def add_reference(doc: Document, text: str) -> None:
    """Add a compact IEEE-style reference paragraph for a dense final list."""
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.left_indent = Inches(0.16)
    paragraph.paragraph_format.first_line_indent = Inches(-0.16)
    paragraph.paragraph_format.space_after = Pt(1.5)
    paragraph.paragraph_format.line_spacing = 1.0
    set_run_font(paragraph.add_run(strip_markdown(text)), 8.2)


def clear_paragraph(paragraph) -> None:  # noqa: ANN001
    for child in list(paragraph._element):
        if child.tag != qn("w:pPr"):
            paragraph._element.remove(child)


def add_page_number(paragraph) -> None:  # noqa: ANN001
    set_run_font(paragraph.add_run("MANUSCRIPT FOR SUBMISSION  |  Page "), 8, colour="555555")
    field_run = paragraph.add_run()
    begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText"); instruction.set(qn("xml:space"), "preserve"); instruction.text = " PAGE "
    end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
    field_run._r.extend([begin, instruction, end])


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    for side in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, side, Inches(0.70))
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)
    section.different_first_page_header_footer = True
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.2
    for style_name, size, colour in (("Heading 1", 14, "1F4D78"), ("Heading 2", 11.5, "1F4D78")):
        style = doc.styles[style_name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(colour)
        style.paragraph_format.space_before = Pt(12 if style_name == "Heading 1" else 8)
        style.paragraph_format.space_after = Pt(6 if style_name == "Heading 1" else 4)
    caption = doc.styles["Caption"]
    caption.font.name = "Calibri"
    caption.font.size = Pt(8.5)
    caption.font.italic = True
    caption.font.color.rgb = RGBColor.from_string("555555")
    caption.paragraph_format.space_before = Pt(4)
    caption.paragraph_format.space_after = Pt(6)
    for container in (section.header, section.footer, section.first_page_header, section.first_page_footer):
        container.is_linked_to_previous = False
        clear_paragraph(container.paragraphs[0])
    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_run_font(header.add_run("HYBRID BILINGUAL ATS FRAMEWORK  |  REBUMA TADELE DEBEBE"), 8, colour="555555")
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number(footer)


def build() -> Path:
    doc = Document()
    configure_document(doc)
    doc.core_properties.title = "A Hybrid Framework for Fair Bilingual Applicant Tracking System in Ethiopia"
    doc.core_properties.author = "Rebuma Tadele Debebe"
    doc.core_properties.subject = "Journal manuscript for submission"
    title, author, abstract, keywords, blocks = parse_source()
    first = doc.add_paragraph()
    first.alignment = WD_ALIGN_PARAGRAPH.CENTER
    first.paragraph_format.space_before = Pt(20)
    first.paragraph_format.space_after = Pt(7)
    set_run_font(first.add_run("JOURNAL MANUSCRIPT FOR SUBMISSION"), 8.5, bold=True, colour="555555")
    first = doc.add_paragraph()
    first.alignment = WD_ALIGN_PARAGRAPH.CENTER
    first.paragraph_format.space_after = Pt(12)
    set_run_font(first.add_run(title), 20, bold=True, colour="0B2545")
    for line in author:
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(3)
        set_run_font(paragraph.add_run(strip_markdown(line)), 9.5, bold=line.startswith("**"), colour="555555")
    doc.add_heading("Abstract", level=1)
    add_paragraph(doc, abstract)
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(10)
    set_run_font(paragraph.add_run(strip_markdown(keywords)), 9.5, bold=True)
    boundary = doc.add_paragraph()
    boundary.paragraph_format.space_after = Pt(12)
    set_run_font(boundary.add_run("Intended use. "), 10.5, bold=True, colour="7A5A00")
    set_run_font(boundary.add_run("Talent Portal supports human recruiter judgement. Model outputs are accompanied by evidence, and human reviewers make every rejection and shortlisting decision."), 10.5)
    table_captions = {
        "data_provenance": "Table 1. Data sources, evaluation units, and evidence scope.",
        "extraction_results": "Table 2. Bilingual extraction and external CV audit results.",
        "ranking_results": "Table 3. Candidate-job ranking comparison on fixed synthetic queries.",
        "semantic_results": "Table 4. Structural, lexical, and semantic signal diagnostic.",
        "operational_results": "Table 5. Software and operational validation results.",
    }
    in_references = False
    for kind, payload in blocks:
        if kind == "h1":
            heading = strip_markdown(str(payload))
            doc.add_heading(heading, level=1)
            in_references = heading.strip().lower() == "references"
        elif kind == "h2":
            doc.add_heading(strip_markdown(str(payload)), level=2)
        elif kind == "paragraph":
            if in_references:
                add_reference(doc, str(payload))
            else:
                add_paragraph(doc, str(payload))
        elif kind == "table":
            key = str(payload)
            add_table(doc, key, table_captions[key])
        elif kind == "figure":
            filename, caption = payload  # type: ignore[misc]
            path = FIGURES / filename
            if not path.exists():
                raise FileNotFoundError(path)
            # A restrained figure width allows results and their interpretation
            # to share a page instead of producing near-empty figure pages.
            image = doc.add_picture(str(path), width=Inches(5.80))
            image._inline.docPr.set("descr", strip_markdown(caption))
            image._inline.docPr.set("title", "Figure")
            image_paragraph = doc.paragraphs[-1]
            image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            image_paragraph.paragraph_format.keep_with_next = True
            caption_paragraph = doc.add_paragraph(strip_markdown(caption), style="Caption")
            caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            caption_paragraph.paragraph_format.keep_together = True
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(f"Wrote {OUTPUT}")
    return OUTPUT


if __name__ == "__main__":
    build()
