"""SCG-70: turn docs/HANDOFF.md into docs/HANDOFF.pdf for the LMS.

Needs:  pip install markdown   and Google Chrome or Microsoft Edge.
Run:    python scripts/make_handoff_pdf.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "HANDOFF.md"
TARGET = ROOT / "docs" / "HANDOFF.pdf"

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "google-chrome", "chromium", "chromium-browser", "msedge",
]

CSS = """
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45;
       color: #192B46; margin: 0; }
h1 { font-size: 20pt; border-bottom: 3px solid #306BEA; padding-bottom: 4px; }
h2 { font-size: 13.5pt; color: #306BEA; margin-top: 18px; }
h3 { font-size: 11.5pt; }
code { background: #F2F5F8; padding: 1px 4px; border-radius: 3px; font-size: 9.5pt; }
li { margin: 2px 0; }
.footer { margin-top: 24px; color: #78869A; font-size: 8.5pt; }
"""


def find_browser():
    for b in BROWSERS:
        if Path(b).exists() or shutil.which(b):
            return b
    sys.exit("No Chrome or Edge found. Open the HTML in a browser and print it to PDF instead.")


def main():
    body = markdown.markdown(SOURCE.read_text(encoding="utf-8"), extensions=["tables"])
    html = (f"<!doctype html><html><head><meta charset='utf-8'><title>SmartCash handoff</title>"
            f"<style>@page {{ margin: 18mm 16mm; }} {CSS}</style></head><body>{body}"
            f"<p class='footer'>SmartCash · Group 11 · CADT · generated from docs/HANDOFF.md</p>"
            f"</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "handoff.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([find_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={TARGET}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
    print(f"Wrote {TARGET.relative_to(ROOT)} ({TARGET.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
