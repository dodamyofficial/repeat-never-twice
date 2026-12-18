#!/usr/bin/env python3
"""Capture 1920x1080 screenshots of the live dashboard for the demo video."""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "video" / "captures"
URL = "https://repeat-never-twice.dodamy-official.workers.dev/"
EXE = "/workspace/.cache/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-linux64/chrome-headless-shell"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        pg.goto(URL, wait_until="networkidle")
        pg.wait_for_timeout(900)

        # 1. hero
        pg.evaluate("window.scrollTo(0, 0)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "site_hero.png"))

        # 2. overview KPIs + headline
        pg.evaluate("document.querySelector('#overview').scrollIntoView()")
        pg.wait_for_timeout(400)
        pg.evaluate("window.scrollBy(0, -70)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "site_kpis.png"))

        # 3. benchmark
        pg.evaluate("document.querySelector('#benchmark').scrollIntoView()")
        pg.wait_for_timeout(400)
        pg.evaluate("window.scrollBy(0, -70)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "site_bench.png"))

        # 4. repeat trace T-030 (with memory)
        pg.locator('#ticket-table tbody tr[data-id="T-030"]').click()
        pg.wait_for_timeout(900)
        pg.evaluate("document.querySelector('#trace-panel').scrollIntoView()")
        pg.wait_for_timeout(300)
        pg.evaluate("window.scrollBy(0, -64)")
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "site_trace_memory.png"))

        # 5. baseline tab
        pg.locator('#trace-panel .tab[data-tab="baseline"]').click()
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / "site_trace_baseline.png"))

        # 6. seed ticket T-002 → first-time trace
        pg.locator('#ticket-table tbody tr[data-id="T-002"]').click()
        pg.wait_for_timeout(900)
        pg.evaluate("document.querySelector('#trace-panel').scrollIntoView()")
        pg.wait_for_timeout(300)
        pg.evaluate("window.scrollBy(0, -64)")
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "site_trace_first.png"))

        # 7. approval gate
        pg.evaluate("document.querySelector('#approval').scrollIntoView()")
        pg.wait_for_timeout(400)
        pg.evaluate("window.scrollBy(0, -70)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "site_approval.png"))

        # 8. meko panel
        pg.evaluate("document.querySelector('#meko').scrollIntoView()")
        pg.wait_for_timeout(400)
        pg.evaluate("window.scrollBy(0, -70)")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "site_meko.png"))

        b.close()
    print("captured to", OUT)


if __name__ == "__main__":
    main()
