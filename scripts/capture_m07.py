"""Capture m07 page screenshots and exercise the feedback-control workbench.

Usage: python scripts/capture_m07.py [base_url] [out_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8006"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/assets")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        page.goto(f"{BASE}/module/m07", wait_until="networkidle")
        page.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        page.wait_for_timeout(600)

        page.screenshot(path=str(OUT / "m07-top.png"))
        for anchor in ("definition", "feedbacks", "loop", "deviation", "attribution", "workbench"):
            locator = page.locator(f"#{anchor}")
            locator.scroll_into_view_if_needed()
            page.wait_for_timeout(250)
            locator.screenshot(path=str(OUT / f"m07-{anchor}.png"))
        print("section screenshots done")

        # Case tab switch
        page.locator("#attribution").scroll_into_view_if_needed()
        page.locator('[data-case-tab="drive"]').click()
        page.wait_for_timeout(300)
        page.locator(".m07-case").screenshot(path=str(OUT / "m07-case-drive.png"))

        # Workbench: load all samples
        page.locator("#workbench").scroll_into_view_if_needed()
        page.get_by_role("button", name="一键载入示例结果").click()
        page.wait_for_selector(".m07-res__body", timeout=20000)
        page.wait_for_timeout(400)
        page.locator("#workbench").screenshot(path=str(OUT / "m07-workbench-stage1.png"))
        for stage, name in ((2, "attribution"), (3, "plan"), (4, "monitor")):
            page.locator(f'[data-step-to="{stage}"]').click()
            page.wait_for_timeout(350)
            page.locator("#workbench").screenshot(path=str(OUT / f"m07-workbench-{name}.png"))
        print("workbench screenshots done")

        # Calculator check
        page.locator("#deviation").scroll_into_view_if_needed()
        before = page.locator('[data-calc="agg"]').inner_text()
        page.locator('[data-calc="r2019"]').evaluate(
            "(el) => { el.value = 60; el.dispatchEvent(new Event('input', {bubbles:true})); }"
        )
        page.wait_for_timeout(200)
        after = page.locator('[data-calc="agg"]').inner_text()
        page.locator("#deviation").screenshot(path=str(OUT / "m07-deviation-live.png"))
        print("calculator", before, "->", after)

        # mobile view
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mobile.goto(f"{BASE}/module/m07", wait_until="networkidle")
        mobile.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        mobile.wait_for_timeout(500)
        mobile.screenshot(path=str(OUT / "m07-mobile.png"))
        print("mobile screenshot done")

        print("page errors:", errors[:10] if errors else "none")
        browser.close()


if __name__ == "__main__":
    main()
