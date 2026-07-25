"""
Render THESIS_MAIN.md to a styled, print-ready HTML file (no external tooling
beyond python-markdown). Tables, code, and Amharic (Noto Serif Ethiopic if the
system has it, else a Fidel-capable fallback) all render. The output is
self-contained and can be printed to PDF from any browser, or converted
headlessly with Edge/Chrome `--print-to-pdf`.

Usage
-----
    python scripts/thesis/render_thesis_html.py \
        --in thesis/THESIS_MAIN.md --out thesis/THESIS_MAIN.html
"""

from __future__ import annotations

import argparse
from pathlib import Path

import markdown

CSS = """
@page { size: A4; margin: 22mm 20mm; }
:root { --ink:#1a1a1a; --muted:#555; --rule:#d9d9d9; --accent:#0e5f63; --code:#eef3f2; }
* { box-sizing: border-box; }
body {
  font-family: 'Palatino Linotype', Palatino, 'Book Antiqua', Georgia, serif;
  color: var(--ink); line-height: 1.5; font-size: 11.5pt;
  max-width: 820px; margin: 0 auto; padding: 32px 28px 64px;
  -webkit-text-size-adjust: 100%;
}
:lang(am), .am { font-family: 'Noto Serif Ethiopic', Nyala, 'Ebrima', serif; }
h1 { font-size: 22pt; line-height: 1.15; text-align: center; margin: 8px 0 4px;
     text-wrap: balance; }
h2 { font-size: 15pt; margin: 30px 0 8px; padding-top: 10px;
     border-top: 2px solid var(--accent); color: #10343a; page-break-after: avoid; }
h3 { font-size: 12.5pt; margin: 18px 0 6px; color: #23343a; page-break-after: avoid; }
h4 { font-size: 11.5pt; margin: 14px 0 4px; color: var(--muted); }
p { margin: 8px 0; }
strong { color: #111; }
a { color: var(--accent); text-decoration: none; }
code { background: var(--code); padding: 1px 5px; border-radius: 4px;
       font-family: 'Cascadia Code', Consolas, monospace; font-size: 0.86em; }
pre { background: var(--code); padding: 12px 14px; border-radius: 8px; overflow-x: auto;
      font-size: 0.82em; line-height: 1.45; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 0.92em;
        page-break-inside: avoid; }
th, td { border: 1px solid var(--rule); padding: 6px 10px; text-align: left;
         vertical-align: top; }
th { background: #f2f6f5; font-weight: 600; }
td:first-child, th:first-child { white-space: normal; }
hr { border: none; border-top: 1px solid var(--rule); margin: 22px 0; }
blockquote { border-left: 3px solid var(--accent); margin: 12px 0; padding: 2px 16px;
             color: var(--muted); }
h2, h3 { page-break-after: avoid; }
"""

HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{css}</style></head>
<body>
{body}
</body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path, default=Path("thesis/THESIS_MAIN.md"))
    ap.add_argument("--out", dest="out", type=Path, default=Path("thesis/THESIS_MAIN.html"))
    ap.add_argument("--title", default="A Hybrid Framework for Fair Bilingual Applicant Tracking in Ethiopia")
    args = ap.parse_args()

    text = args.src.read_text(encoding="utf-8")
    body = markdown.markdown(
        text, extensions=["tables", "fenced_code", "toc", "sane_lists"],
        output_format="html5")
    args.out.write_text(HTML.format(title=args.title, css=CSS, body=body),
                        encoding="utf-8")
    print(f"Wrote {args.out} ({args.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
