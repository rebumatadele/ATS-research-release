<#
.SYNOPSIS
    Install pandoc + MiKTeX + recommended fonts for the thesis PDF build.

.DESCRIPTION
    I run this once on a fresh Windows machine. It uses winget to install:
      * pandoc 3.x
      * MiKTeX (for xelatex)
    It also installs Noto Serif Ethiopic via winget if available.

    The script is idempotent — running it again will skip already-installed
    tools and update the rest.

    Run from an elevated PowerShell window (right-click → Run as Administrator)
    so winget can place binaries in C:\ProgramFiles.

.EXAMPLE
    .\scripts\thesis\setup_tools.ps1
#>

[CmdletBinding()]
param()

$ErrorActionPreference = 'Continue'

function Test-Cmd {
    param([string]$Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Install-Pkg {
    param(
        [Parameter(Mandatory)] [string]$Id,
        [string]$DisplayName
    )
    $name = if ($DisplayName) { $DisplayName } else { $Id }
    Write-Host "→ Installing $name ($Id) …" -ForegroundColor Cyan
    winget install -e --id $Id --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "winget returned $LASTEXITCODE for $name"
    }
}

if (-not (Test-Cmd 'winget')) {
    throw "winget is required but missing. Update Windows or install App Installer from the Microsoft Store."
}

Write-Host "=== Setting up thesis-build tools ===" -ForegroundColor Green

if (Test-Cmd 'pandoc') {
    Write-Host "✓ pandoc already installed: $(pandoc --version | Select-Object -First 1)"
} else {
    Install-Pkg -Id 'JohnMacFarlane.Pandoc' -DisplayName 'pandoc'
}

if (Test-Cmd 'xelatex') {
    Write-Host "✓ xelatex already installed."
} else {
    Install-Pkg -Id 'MiKTeX.MiKTeX' -DisplayName 'MiKTeX'
}

# Optional: wkhtmltopdf is an HTML-based fallback engine.
if (-not (Test-Cmd 'wkhtmltopdf')) {
    Write-Host "→ Installing wkhtmltopdf (optional fallback engine) …" -ForegroundColor Cyan
    winget install -e --id wkhtmltopdf.wkhtmltox `
        --accept-source-agreements --accept-package-agreements 2>$null
}

# Fonts — no winget package for Noto Serif Ethiopic; advise manual install.
Write-Host "`nFont notice:" -ForegroundColor Yellow
Write-Host "  Install **Noto Serif Ethiopic** for high-quality Amharic rendering:"
Write-Host "    https://fonts.google.com/noto/specimen/Noto+Serif+Ethiopic"
Write-Host "  Download → unzip → right-click each .ttf → Install."

Write-Host "`n=== Setup complete ===" -ForegroundColor Green
Write-Host "Verify:"
Write-Host "  pandoc --version"
Write-Host "  xelatex --version"
Write-Host ""
Write-Host "Then run:  .\scripts\thesis\build_pdfs.ps1 -Combine"
