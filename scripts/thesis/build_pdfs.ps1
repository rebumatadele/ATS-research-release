<#
.SYNOPSIS
    Build PDF copies of every thesis Markdown file using pandoc.

.DESCRIPTION
    I produce two outputs:
      1. One PDF per Markdown file, mirroring the thesis/ folder layout
         under thesis/pdf/.
      2. (Optional, with -Combine) One master "thesis_full.pdf" that
         concatenates the front matter, the main thesis, every weekly
         report in chronological order, the bibliography, and the
         appendices, with a generated table of contents.

    The script is written for Windows PowerShell 5.1+ and PowerShell 7+
    and should also work on macOS / Linux pwsh.

.PARAMETER ThesisRoot
    Path to the thesis/ folder. Default: ".\thesis" relative to repo root.

.PARAMETER OutDir
    Where individual PDFs are written. Default: "$ThesisRoot\pdf".

.PARAMETER Combine
    When provided, also build the combined master PDF.

.PARAMETER Engine
    PDF engine for pandoc. Default: xelatex (best for Amharic / Fidel).
    Alternatives: wkhtmltopdf, weasyprint, lualatex.

.PARAMETER Cv
    CJK / Amharic-capable main font. Default: "Noto Serif Ethiopic".
    Set to a font installed on your system.

.PARAMETER MainFont
    Main Latin-script font. Default: "Times New Roman".

.EXAMPLE
    .\scripts\thesis\build_pdfs.ps1

.EXAMPLE
    .\scripts\thesis\build_pdfs.ps1 -Combine

.EXAMPLE
    .\scripts\thesis\build_pdfs.ps1 -Combine -Engine wkhtmltopdf

.NOTES
    Prerequisites:
      * pandoc 3.x:        winget install -e --id JohnMacFarlane.Pandoc
      * MiKTeX or TeXLive (for xelatex / lualatex):
                            winget install -e --id MiKTeX.MiKTeX
      * (Optional) wkhtmltopdf if you choose -Engine wkhtmltopdf.
      * Fonts that cover Latin + Ge'ez script (e.g. Noto Serif Ethiopic).

    On first run, MiKTeX may need to fetch packages; allow it to do so.
#>

[CmdletBinding()]
param(
    [string]$ThesisRoot,
    [string]$OutDir,
    [switch]$Combine,
    [string]$Engine = 'xelatex',
    [string]$AmharicFont = 'Noto Serif Ethiopic',
    [string]$MainFont = 'Times New Roman'
)

$ErrorActionPreference = 'Stop'

# Resolve the script's own directory robustly.
$selfDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$repoRoot = (Resolve-Path (Join-Path $selfDir '..\..')).Path
if (-not $ThesisRoot) { $ThesisRoot = Join-Path $repoRoot 'thesis' }
if (-not $OutDir) { $OutDir = Join-Path $ThesisRoot 'pdf' }

# ---------------------------------------------------------------------------
# Sanity checks
# ---------------------------------------------------------------------------

if (-not (Test-Path $ThesisRoot)) {
    throw "Thesis root not found: $ThesisRoot"
}

$pandoc = Get-Command pandoc -ErrorAction SilentlyContinue
if (-not $pandoc) {
    throw "pandoc is required but not on PATH. Install with: winget install -e --id JohnMacFarlane.Pandoc"
}

if ($Engine -eq 'xelatex' -or $Engine -eq 'lualatex') {
    $tex = Get-Command $Engine -ErrorAction SilentlyContinue
    if (-not $tex) {
        Write-Warning "$Engine not found on PATH. Install MiKTeX or TeX Live, or pass -Engine wkhtmltopdf."
    }
}

New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

function Get-PandocArgs {
    param(
        [Parameter(Mandatory)] [string]$Title
    )
    $common = @(
        '--from=markdown+yaml_metadata_block+pipe_tables+task_lists+raw_html+grid_tables',
        '--to=pdf',
        "--pdf-engine=$Engine",
        '--toc',
        '--toc-depth=3',
        '--standalone',
        '--number-sections=false',
        '-V', 'geometry:margin=2.5cm',
        '-V', 'papersize=a4',
        '-V', 'fontsize=11pt',
        '-V', 'linkcolor=blue',
        '-V', "title=$Title",
        '-V', "author=Rebuma Tadele Debebe",
        '-V', "subtitle=Master's Thesis"
    )
    if ($Engine -eq 'xelatex' -or $Engine -eq 'lualatex') {
        $common += @(
            '-V', "mainfont=$MainFont",
            '-V', "CJKmainfont=$AmharicFont",
            '-V', 'colorlinks=true'
        )
    }
    return $common
}

function Convert-One {
    param(
        [Parameter(Mandatory)] [string]$MdPath,
        [Parameter(Mandatory)] [string]$PdfPath
    )
    $title = (Get-Item $MdPath).BaseName -replace '_', ' '
    $title = (Get-Culture).TextInfo.ToTitleCase($title)
    $args = Get-PandocArgs -Title $title
    Write-Host ("→ {0}  →  {1}" -f $MdPath, $PdfPath)
    & pandoc $MdPath -o $PdfPath @args
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "pandoc returned $LASTEXITCODE for $MdPath"
    }
}

# ---------------------------------------------------------------------------
# 1. Build one PDF per Markdown file
# ---------------------------------------------------------------------------

$mdFiles = Get-ChildItem -Path $ThesisRoot -Filter '*.md' -Recurse -File |
    Where-Object { $_.FullName -notmatch '\\pdf\\' }

Write-Host "`n=== Building $($mdFiles.Count) individual PDFs ===`n" -ForegroundColor Cyan

foreach ($md in $mdFiles) {
    $rel = $md.FullName.Substring($ThesisRoot.Length).TrimStart('\','/')
    $pdfRel = [System.IO.Path]::ChangeExtension($rel, '.pdf')
    $pdfPath = Join-Path $OutDir $pdfRel
    $pdfDir = Split-Path $pdfPath -Parent
    if (-not (Test-Path $pdfDir)) {
        New-Item -ItemType Directory -Path $pdfDir -Force | Out-Null
    }
    try {
        Convert-One -MdPath $md.FullName -PdfPath $pdfPath
    }
    catch {
        Write-Warning "Failed: $($md.FullName) -> $_"
    }
}

# ---------------------------------------------------------------------------
# 2. (Optional) Build the combined master PDF
# ---------------------------------------------------------------------------

if ($Combine) {
    Write-Host "`n=== Building combined master PDF ===`n" -ForegroundColor Cyan

    $order = @(
        'title_page.md',
        'approval_page.md',
        'abbreviations.md',
        'list_of_tables.md',
        'STATUS_UPDATE.md',
        'THESIS_MAIN.md',
        'work_schedule.md',
        'cost_breakdown.md',
        'week1_planning\README.md',
        'week1_planning\literature_review.md',
        'week1_planning\gap_analysis.md',
        'week1_planning\objectives_and_methodology.md',
        'week1_planning\ethics_form.md',
        'week2_data\README.md',
        'week2_data\dataset_documentation.md',
        'week2_data\feature_engineering_report.md',
        'week3_ner\README.md',
        'week3_ner\ner_training_report.md',
        'week3_ner\qlora_configuration.md',
        'week4_slm_gnn\README.md',
        'week4_slm_gnn\qlora_finetuning_report.md',
        'week4_slm_gnn\gnn_graph_report.md',
        'week4_slm_gnn\inference_report.md',
        'week5_integration\README.md',
        'week5_integration\pipeline_integration_report.md',
        'week5_integration\shap_smote_report.md',
        'week5_integration\intermediate_metrics_report.md',
        'week6_evaluation\README.md',
        'week6_evaluation\week6_consolidated_report.md',
        'week6_evaluation\benchmark_report.md',
        'week6_evaluation\ablation_studies.md',
        'week6_evaluation\fairness_dashboard_report.md',
        'week7_demo\README.md',
        'week7_demo\demo_plan.md',
        'week7_demo\user_guide.md',
        'week7_demo\acceptance_criteria.md',
        'week8_writing\README.md',
        'week8_writing\chapter_outline.md',
        'week8_writing\style_guide.md',
        'week8_writing\final_draft_checklist.md',
        'week9_final\README.md',
        'week9_final\proofreading_checklist.md',
        'week9_final\slides_outline.md',
        'week9_final\defence_qna.md',
        'week9_final\submission_package.md',
        'bibliography\references_ieee.md',
        'bibliography\licences.md'
    )

    $existing = @()
    foreach ($p in $order) {
        $abs = Join-Path $ThesisRoot $p
        if (Test-Path $abs) {
            $existing += $abs
        } else {
            Write-Warning "Missing for combine: $p"
        }
    }

    $masterPdf = Join-Path $OutDir 'thesis_full.pdf'
    $args = Get-PandocArgs -Title 'A Hybrid Framework for Fair Bilingual Applicant Tracking System in Ethiopia'
    Write-Host ("→ master: {0}" -f $masterPdf)
    & pandoc $existing -o $masterPdf @args
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "pandoc returned $LASTEXITCODE for master combine"
    }
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

$pdfCount = (Get-ChildItem -Path $OutDir -Filter '*.pdf' -Recurse -File).Count
Write-Host "`n=== Done. Generated $pdfCount PDF(s) under $OutDir ===" -ForegroundColor Green
if ($Combine) {
    Write-Host "Master PDF: $(Join-Path $OutDir 'thesis_full.pdf')" -ForegroundColor Green
}
