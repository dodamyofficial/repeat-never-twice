#!/usr/bin/env python3
"""Render docs/presentation.html to docs/Repeat-Never-Twice-Presentation.pdf (16:9)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "docs" / "presentation.html"
PDF = ROOT / "docs" / "Repeat-Never-Twice-Presentation.pdf"
EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-linux64/chrome-headless-shell"


def main() -> None:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 720})
        pg.goto(HTML.as_uri(), wait_until="load")
        pg.wait_for_timeout(400)
        pg.pdf(path=str(PDF), width="13.333in", height="7.5in",
               print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        b.close()
    print("wrote", PDF, PDF.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
