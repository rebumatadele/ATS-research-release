# Thesis Build Scripts

I keep the thesis-build automation here.

| File | Purpose |
|------|---------|
| `build_pdfs.ps1` | Windows PowerShell PDF builder using pandoc + LaTeX (publication quality) |
| `build_pdfs.py` | Cross-platform Python builder (macOS / Linux / Windows) using pandoc |
| `build_pdfs_edge.ps1` | **Zero-dependency** fallback that uses Microsoft Edge — works on a fresh Windows machine without installing anything |
| `setup_tools.ps1` | Installs pandoc + MiKTeX + helpers via `winget` (one-time setup) |
| `package_submission.ps1` | Reserved — packages the final ZIP for submission (Day 60) |

## Recommended workflow

* **Quick review for the advisor (no installs):** run `build_pdfs_edge.ps1`. Edge is preinstalled on every modern Windows machine, so this works out-of-the-box.
* **Publication-quality output:** run `setup_tools.ps1` once, then `build_pdfs.ps1 -Combine`.

## Prerequisites

* **pandoc 3.x** — Markdown → PDF engine.
  * Windows: `winget install -e --id JohnMacFarlane.Pandoc`
  * macOS: `brew install pandoc`
  * Linux: `sudo apt install pandoc`
* **A LaTeX engine that handles Ge'ez script** — recommended `xelatex` from MiKTeX (Windows) or TeX Live (macOS / Linux).
  * Windows: `winget install -e --id MiKTeX.MiKTeX`
* **Fonts that cover Amharic Fidel + Latin** — install **Noto Serif Ethiopic** and **Noto Sans Ethiopic** for free coverage.

## Quickest path (no install)

```powershell
.\scripts\thesis\build_pdfs_edge.ps1 -Combine
```

This converts every Markdown file under `thesis/` to a PDF using a small built-in Markdown→HTML converter and Microsoft Edge's headless print engine. The output sits in `thesis/pdf/`.

## Build the per-file PDFs (pandoc + LaTeX)

```powershell
.\scripts\thesis\build_pdfs.ps1
```

```bash
python scripts/thesis/build_pdfs.py
```

Both produce one PDF per Markdown file under `thesis/pdf/`, mirroring the source layout. I send those individual PDFs to my advisor folder by folder for review.

## Build the combined master PDF

```powershell
.\scripts\thesis\build_pdfs.ps1 -Combine
```

```bash
python scripts/thesis/build_pdfs.py --combine
```

This stitches the front matter, the main thesis, every weekly report, the bibliography, and the appendices into a single `thesis/pdf/thesis_full.pdf`.

## Override the engine or fonts

```powershell
.\scripts\thesis\build_pdfs.ps1 -Combine -Engine wkhtmltopdf -AmharicFont 'Abyssinica SIL'
```

```bash
python scripts/thesis/build_pdfs.py --combine --engine xelatex --amharic-font 'Abyssinica SIL'
```

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `pandoc: not found` | pandoc not on PATH | Install pandoc and reopen the terminal. |
| Empty boxes for Amharic | Selected font does not cover Ge'ez | Install Noto Serif Ethiopic and pass `-AmharicFont 'Noto Serif Ethiopic'`. |
| `xelatex` errors about missing packages | First MiKTeX run | Allow MiKTeX to fetch packages (it will prompt). |
| Master PDF missing TOC | pandoc < 3 | Upgrade pandoc to 3.x. |
| `wkhtmltopdf` produces poor table layout | Known wkhtmltopdf limitation | Use `xelatex` instead. |
