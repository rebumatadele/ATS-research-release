<#
.SYNOPSIS
    Build the Week 6 advisor bundle: PDFs + ZIP, ready to email.

.DESCRIPTION
    I run this when I want to send the Week 6 deliverables to my advisor
    without rebuilding the whole thesis package. It:

      1. Re-renders the Week 6 Markdown files as PDFs via Edge headless.
      2. Re-renders STATUS_UPDATE.md and the consolidated Week 6 report.
      3. Copies the resulting PDFs into thesis/pdf/_advisor_week6/.
      4. Zips that folder into thesis/pdf/_advisor_week6.zip.

    Output:
      thesis/pdf/_advisor_week6/STATUS_UPDATE.pdf
      thesis/pdf/_advisor_week6/week6_consolidated_report.pdf
      thesis/pdf/_advisor_week6/benchmark_report.pdf
      thesis/pdf/_advisor_week6/ablation_studies.pdf
      thesis/pdf/_advisor_week6/fairness_dashboard_report.pdf
      thesis/pdf/_advisor_week6/README.pdf
      thesis/pdf/_advisor_week6.zip
#>

[CmdletBinding()]
param(
    [string]$ThesisRoot,
    [string]$EdgePath
)

$ErrorActionPreference = 'Continue'
$selfDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$repoRoot = (Resolve-Path (Join-Path $selfDir '..\..')).Path
if (-not $ThesisRoot) { $ThesisRoot = Join-Path $repoRoot 'thesis' }

# Reuse the main builder's converter functions by dot-sourcing? Instead I keep
# this bundle script independent and just call build_pdfs_edge.ps1 to render
# the files I care about, then collect them.

$builder = Join-Path $selfDir 'build_pdfs_edge.ps1'
if (-not (Test-Path $builder)) {
    throw "Builder not found: $builder"
}

# Render every MD into thesis/pdf/ (full build) — covers Week 6 + STATUS_UPDATE.
Write-Host "Rebuilding all PDFs (Edge) …" -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File $builder

# Now copy the relevant PDFs into a Week 6 advisor bundle.
$bundleDir = Join-Path $ThesisRoot 'pdf\_advisor_week6'
if (Test-Path $bundleDir) { Remove-Item $bundleDir -Recurse -Force }
New-Item -ItemType Directory -Path $bundleDir -Force | Out-Null

$pdfRoot = Join-Path $ThesisRoot 'pdf'
$wanted = @(
    @{ Src = 'STATUS_UPDATE.pdf';                          Dst = '01_STATUS_UPDATE.pdf' }
    @{ Src = 'week6_evaluation\week6_consolidated_report.pdf'; Dst = '02_week6_consolidated_report.pdf' }
    @{ Src = 'week6_evaluation\benchmark_report.pdf';      Dst = '03_benchmark_report.pdf' }
    @{ Src = 'week6_evaluation\ablation_studies.pdf';      Dst = '04_ablation_studies.pdf' }
    @{ Src = 'week6_evaluation\fairness_dashboard_report.pdf'; Dst = '05_fairness_dashboard_report.pdf' }
    @{ Src = 'week6_evaluation\README.pdf';                Dst = '06_week6_README.pdf' }
)
foreach ($w in $wanted) {
    $src = Join-Path $pdfRoot $w.Src
    if (Test-Path $src) {
        Copy-Item -Path $src -Destination (Join-Path $bundleDir $w.Dst) -Force
        Write-Host ("  → {0}" -f $w.Dst)
    } else {
        Write-Warning "Missing source PDF: $src"
    }
}

$zipPath = Join-Path $pdfRoot '_advisor_week6.zip'
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path (Join-Path $bundleDir '*.pdf') -DestinationPath $zipPath -CompressionLevel Optimal
Write-Host ("`nBundle ready: {0}" -f $bundleDir) -ForegroundColor Green
Write-Host ("ZIP ready   : {0}" -f $zipPath) -ForegroundColor Green
