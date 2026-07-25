<#
.SYNOPSIS
    Build PDFs from the thesis Markdown using only Microsoft Edge (no pandoc).

.DESCRIPTION
    I run this when pandoc / LaTeX cannot be installed (locked-down machine,
    air-gapped review machine, or in a hurry). It:

      1. Renders every Markdown file in `thesis/` into HTML using a small
         pure-PowerShell Markdown-to-HTML converter.
      2. Calls Microsoft Edge in headless mode to print each HTML file to PDF.
      3. (With -Combine) builds a single concatenated `thesis_full.html`
         and renders it to `thesis/pdf/thesis_full.pdf`.

    Microsoft Edge is preinstalled on every modern Windows machine, so this
    script has zero install dependencies.

    Output quality is good for review (preserves headings, tables, code,
    Amharic Fidel script). For final publication-grade output I still
    recommend `build_pdfs.ps1` with pandoc + xelatex.

.EXAMPLE
    .\scripts\thesis\build_pdfs_edge.ps1
.EXAMPLE
    .\scripts\thesis\build_pdfs_edge.ps1 -Combine
#>

[CmdletBinding()]
param(
    [string]$ThesisRoot,
    [string]$OutDir,
    [switch]$Combine,
    [string]$EdgePath
)

$ErrorActionPreference = 'Continue'

# Resolve the script's own directory robustly (works under -File, dot-source, ISE…)
$selfDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$repoRoot = (Resolve-Path (Join-Path $selfDir '..\..')).Path

if (-not $ThesisRoot) { $ThesisRoot = Join-Path $repoRoot 'thesis' }
if (-not (Test-Path $ThesisRoot)) {
    throw "Thesis root not found: $ThesisRoot"
}
if (-not $OutDir) { $OutDir = Join-Path $ThesisRoot 'pdf' }
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
Write-Host "Thesis root: $ThesisRoot" -ForegroundColor DarkGray
Write-Host "Output dir : $OutDir" -ForegroundColor DarkGray

# ---------------------------------------------------------------------------
# Find Microsoft Edge
# ---------------------------------------------------------------------------

if (-not $EdgePath) {
    $candidates = @(
        "$env:ProgramFiles (x86)\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { $EdgePath = $c; break }
    }
}
if (-not $EdgePath -or -not (Test-Path $EdgePath)) {
    throw "Microsoft Edge not found. Install Edge or pass -EdgePath."
}
Write-Host "Using Edge: $EdgePath" -ForegroundColor Cyan

# ---------------------------------------------------------------------------
# Minimal Markdown-to-HTML converter (pure PowerShell)
#   Supports: headings (#-####), paragraphs, fenced code, inline code,
#             pipe tables, hr, blockquote, lists (-, *, 1.), bold,
#             italic, links, images, hard line breaks. Good enough for
#             review-quality PDFs of my thesis.
# ---------------------------------------------------------------------------

function ConvertTo-Html {
    param(
        [Parameter(Mandatory=$false)] [AllowEmptyString()] [string]$MarkdownText = '',
        [Parameter(Mandatory)] [string]$Title
    )

    if (-not $MarkdownText) { $MarkdownText = '' }
    $lines = $MarkdownText -split "`r?`n"
    $sb = New-Object System.Text.StringBuilder
    $inCode = $false
    $codeLang = ''
    $inTable = $false
    $tableHeader = $null
    $listStack = @()  # entries: '@{Type='ul'|'ol'; Indent=int}

    function Encode([string]$s) {
        return ($s -replace '&', '&amp;' -replace '<', '&lt;' -replace '>', '&gt;')
    }

    function Inline([string]$s) {
        # Encode angle brackets first, but preserve already-balanced HTML in code.
        $t = Encode $s
        # Inline code first.
        $t = [regex]::Replace($t, '`([^`]+)`', '<code>$1</code>')
        # Bold then italic.
        $t = [regex]::Replace($t, '\*\*([^\*]+)\*\*', '<strong>$1</strong>')
        $t = [regex]::Replace($t, '\*([^\*]+)\*', '<em>$1</em>')
        $t = [regex]::Replace($t, '__([^_]+)__', '<strong>$1</strong>')
        $t = [regex]::Replace($t, '_([^_]+)_', '<em>$1</em>')
        # Links and images.
        $t = [regex]::Replace($t, '!\[([^\]]*)\]\(([^)]+)\)', '<img alt="$1" src="$2"/>')
        $t = [regex]::Replace($t, '\[([^\]]+)\]\(([^)]+)\)', '<a href="$2">$1</a>')
        return $t
    }

    function CloseLists() {
        for ($i = $script:listStack.Count - 1; $i -ge 0; $i--) {
            $tag = $script:listStack[$i].Type
            [void]$script:sb.AppendLine("</li></$tag>")
        }
        $script:listStack = @()
    }

    foreach ($raw in $lines) {
        $line = $raw

        # Fenced code blocks
        if ($line -match '^\s*```(.*)$') {
            if ($inCode) {
                [void]$sb.AppendLine('</code></pre>')
                $inCode = $false
            } else {
                CloseLists
                $codeLang = $Matches[1].Trim()
                [void]$sb.AppendLine("<pre class=""language-$codeLang""><code>")
                $inCode = $true
            }
            continue
        }
        if ($inCode) {
            [void]$sb.AppendLine((Encode $line))
            continue
        }

        # Pipe tables (very simple: lines beginning and ending with |)
        if ($line -match '^\s*\|.*\|\s*$') {
            $cells = ($line.Trim().Trim('|') -split '\|') | ForEach-Object { $_.Trim() }
            if (-not $inTable) {
                CloseLists
                [void]$sb.AppendLine('<table>')
                $tableHeader = $cells
                [void]$sb.AppendLine('<thead><tr>')
                foreach ($c in $cells) { [void]$sb.AppendLine("  <th>$(Inline $c)</th>") }
                [void]$sb.AppendLine('</tr></thead><tbody>')
                $inTable = 'header-pending'
                continue
            }
            if ($inTable -eq 'header-pending') {
                # Skip the |---|---| separator line
                if ($line -match '^\s*\|[\s:\-\|]+\|\s*$') { $inTable = $true; continue }
            }
            [void]$sb.AppendLine('<tr>')
            foreach ($c in $cells) { [void]$sb.AppendLine("  <td>$(Inline $c)</td>") }
            [void]$sb.AppendLine('</tr>')
            continue
        } elseif ($inTable) {
            [void]$sb.AppendLine('</tbody></table>')
            $inTable = $false
        }

        # Headings
        if ($line -match '^(#{1,6})\s+(.*)$') {
            CloseLists
            $level = $Matches[1].Length
            $text = Inline ($Matches[2].Trim())
            [void]$sb.AppendLine("<h$level>$text</h$level>")
            continue
        }

        # Horizontal rule
        if ($line -match '^\s*---\s*$') {
            CloseLists
            [void]$sb.AppendLine('<hr/>')
            continue
        }

        # Blockquote
        if ($line -match '^\s*>\s?(.*)$') {
            CloseLists
            $text = Inline $Matches[1]
            [void]$sb.AppendLine("<blockquote>$text</blockquote>")
            continue
        }

        # Unordered list item
        if ($line -match '^(\s*)[-*]\s+(.+)$') {
            $text = Inline $Matches[2]
            if ($listStack.Count -eq 0 -or $listStack[-1].Type -ne 'ul') {
                CloseLists
                [void]$sb.AppendLine('<ul>')
                $listStack += @{ Type = 'ul' }
            } else {
                [void]$sb.AppendLine('</li>')
            }
            [void]$sb.AppendLine("<li>$text")
            continue
        }

        # Ordered list item
        if ($line -match '^(\s*)\d+\.\s+(.+)$') {
            $text = Inline $Matches[2]
            if ($listStack.Count -eq 0 -or $listStack[-1].Type -ne 'ol') {
                CloseLists
                [void]$sb.AppendLine('<ol>')
                $listStack += @{ Type = 'ol' }
            } else {
                [void]$sb.AppendLine('</li>')
            }
            [void]$sb.AppendLine("<li>$text")
            continue
        }

        # Blank line ⇒ paragraph break
        if ([string]::IsNullOrWhiteSpace($line)) {
            CloseLists
            [void]$sb.AppendLine('')
            continue
        }

        # Default paragraph
        CloseLists
        [void]$sb.AppendLine("<p>$(Inline $line)</p>")
    }

    if ($inCode) { [void]$sb.AppendLine('</code></pre>') }
    if ($inTable) { [void]$sb.AppendLine('</tbody></table>') }
    CloseLists

    $body = $sb.ToString()
    $css = @'
<style>
@page { size: A4; margin: 2cm 2.5cm; }
body { font-family: "Times New Roman", serif; line-height: 1.5; color: #111; }
h1 { font-size: 24pt; border-bottom: 2px solid #333; padding-bottom: 4px; margin-top: 1em; }
h2 { font-size: 18pt; margin-top: 1em; }
h3 { font-size: 14pt; }
h4, h5, h6 { font-size: 12pt; }
p { font-size: 11pt; text-align: justify; }
code { font-family: Consolas, "Courier New", monospace; background: #f3f3f3; padding: 0 0.2em; border-radius: 3px; }
pre { background: #f7f7f7; border: 1px solid #ddd; padding: 0.6em 0.8em; overflow-x: auto; font-size: 10pt; line-height: 1.35; }
pre code { background: none; padding: 0; }
blockquote { border-left: 3px solid #888; margin: 0.6em 0; padding: 0 0.8em; color: #444; font-style: italic; }
table { border-collapse: collapse; margin: 0.6em 0; width: 100%; font-size: 10pt; }
th, td { border: 1px solid #ccc; padding: 4px 8px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; }
hr { border: none; border-top: 1px solid #aaa; margin: 1.5em 0; }
a { color: #1a5fb4; }
:lang(am), [lang=am] { font-family: "Noto Serif Ethiopic", "Abyssinica SIL", serif; }
.page-break { page-break-after: always; }
</style>
'@
    $titleEnc = Encode $Title
    return @"
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>$titleEnc</title>$css</head><body>
$body
</body></html>
"@
}

function Invoke-EdgePrint {
    param(
        [Parameter(Mandatory)] [string]$HtmlPath,
        [Parameter(Mandatory)] [string]$PdfPath
    )
    $url = "file:///" + ($HtmlPath -replace '\\', '/' -replace ' ', '%20')
    $userDataDir = Join-Path $env:TEMP ("edge-print-" + [guid]::NewGuid().Guid.Substring(0,8))
    # Edge writes harmless warnings to stderr; we capture stderr to a temp file
    # so PowerShell's $ErrorActionPreference='Stop' does not trip on it.
    $errFile = Join-Path $env:TEMP ("edge-stderr-" + [guid]::NewGuid().Guid.Substring(0,8) + ".log")
    try {
        & $EdgePath --headless --disable-gpu --no-sandbox --no-pdf-header-footer `
            "--user-data-dir=$userDataDir" `
            "--print-to-pdf=$PdfPath" `
            $url 2> $errFile | Out-Null
    } finally {
        Remove-Item $errFile -ErrorAction SilentlyContinue
        Remove-Item $userDataDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Render-OneToPdf {
    param(
        [Parameter(Mandatory)] [string]$MdPath,
        [Parameter(Mandatory)] [string]$PdfPath
    )
    $title = (Get-Item $MdPath).BaseName -replace '_', ' '
    $title = (Get-Culture).TextInfo.ToTitleCase($title)
    $md = Get-Content -Path $MdPath -Raw -Encoding UTF8
    if (-not $md) { $md = '' }
    $html = ConvertTo-Html -MarkdownText $md -Title $title

    New-Item -ItemType Directory -Path (Split-Path $PdfPath) -Force | Out-Null
    $tmpHtml = [System.IO.Path]::ChangeExtension($PdfPath, '.html')
    [System.IO.File]::WriteAllText($tmpHtml, $html, [System.Text.Encoding]::UTF8)

    Invoke-EdgePrint -HtmlPath $tmpHtml -PdfPath $PdfPath
    Remove-Item $tmpHtml -ErrorAction SilentlyContinue
    if (-not (Test-Path $PdfPath)) {
        throw "Edge produced no PDF for $MdPath"
    }
}

# ---------------------------------------------------------------------------
# Per-file PDFs
# ---------------------------------------------------------------------------

$mdFiles = Get-ChildItem -Path $ThesisRoot -Filter '*.md' -Recurse -File |
    Where-Object { $_.FullName -notmatch '\\pdf\\' }

Write-Host "`n=== Building $($mdFiles.Count) individual PDFs (Edge) ===`n" -ForegroundColor Cyan

foreach ($md in $mdFiles) {
    $rel = $md.FullName.Substring($ThesisRoot.Length).TrimStart('\','/')
    $pdfRel = [System.IO.Path]::ChangeExtension($rel, '.pdf')
    $pdfPath = Join-Path $OutDir $pdfRel
    Write-Host ("→ {0}" -f $pdfRel)
    try {
        Render-OneToPdf -MdPath $md.FullName -PdfPath $pdfPath
    } catch {
        Write-Warning "Failed: $($md.FullName) -> $_"
    }
}

# ---------------------------------------------------------------------------
# Master combined PDF
# ---------------------------------------------------------------------------

if ($Combine) {
    Write-Host "`n=== Building combined master PDF (Edge) ===`n" -ForegroundColor Cyan
    $order = @(
        'title_page.md','approval_page.md','abbreviations.md','list_of_tables.md',
        'STATUS_UPDATE.md',
        'THESIS_MAIN.md','work_schedule.md','cost_breakdown.md',
        'week1_planning\README.md','week1_planning\literature_review.md',
        'week1_planning\gap_analysis.md','week1_planning\objectives_and_methodology.md',
        'week1_planning\ethics_form.md',
        'week2_data\README.md','week2_data\dataset_documentation.md',
        'week2_data\feature_engineering_report.md',
        'week3_ner\README.md','week3_ner\ner_training_report.md',
        'week3_ner\qlora_configuration.md',
        'week4_slm_gnn\README.md','week4_slm_gnn\qlora_finetuning_report.md',
        'week4_slm_gnn\gnn_graph_report.md','week4_slm_gnn\inference_report.md',
        'week5_integration\README.md','week5_integration\pipeline_integration_report.md',
        'week5_integration\shap_smote_report.md','week5_integration\intermediate_metrics_report.md',
        'week6_evaluation\README.md','week6_evaluation\week6_consolidated_report.md',
        'week6_evaluation\benchmark_report.md',
        'week6_evaluation\ablation_studies.md','week6_evaluation\fairness_dashboard_report.md',
        'week7_demo\README.md','week7_demo\demo_plan.md',
        'week7_demo\user_guide.md','week7_demo\acceptance_criteria.md',
        'week8_writing\README.md','week8_writing\chapter_outline.md',
        'week8_writing\style_guide.md','week8_writing\final_draft_checklist.md',
        'week9_final\README.md','week9_final\proofreading_checklist.md',
        'week9_final\slides_outline.md','week9_final\defence_qna.md',
        'week9_final\submission_package.md',
        'bibliography\references_ieee.md','bibliography\licences.md'
    )

    $combined = New-Object System.Text.StringBuilder
    foreach ($rel in $order) {
        $abs = Join-Path $ThesisRoot $rel
        if (-not (Test-Path $abs)) {
            Write-Warning "Missing for combine: $rel"; continue
        }
        $content = Get-Content -Path $abs -Raw -Encoding UTF8
        if ($combined.Length -gt 0) { [void]$combined.AppendLine("`n`n---`n`n") }
        [void]$combined.AppendLine($content)
    }

    $masterHtml = ConvertTo-Html -MarkdownText ($combined.ToString()) `
        -Title 'A Hybrid Framework for Fair Bilingual Applicant Tracking System in Ethiopia'
    $masterHtmlPath = Join-Path $OutDir 'thesis_full.html'
    $masterPdfPath  = Join-Path $OutDir 'thesis_full.pdf'
    [System.IO.File]::WriteAllText($masterHtmlPath, $masterHtml, [System.Text.Encoding]::UTF8)

    Invoke-EdgePrint -HtmlPath $masterHtmlPath -PdfPath $masterPdfPath
    Remove-Item $masterHtmlPath -ErrorAction SilentlyContinue
    if (Test-Path $masterPdfPath) {
        Write-Host "Master PDF: $masterPdfPath" -ForegroundColor Green
    } else {
        Write-Warning "Master PDF was not generated."
    }
}

$pdfCount = (Get-ChildItem -Path $OutDir -Filter '*.pdf' -Recurse -File).Count
Write-Host "`n=== Done. Generated $pdfCount PDF(s) under $OutDir ===" -ForegroundColor Green
