"""Audit the m07 page: layout overflow, console errors, working links, API round-trip."""

from __future__ import annotations

import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8006"


def audit(page, label: str) -> None:
    metrics = page.evaluate(
        """() => ({
            scrollWidth: document.documentElement.scrollWidth,
            clientWidth: document.documentElement.clientWidth,
            bodyHeight: document.body.scrollHeight,
            images: Array.from(document.images).filter((img) => !img.complete || img.naturalWidth === 0).length,
            h1: Array.from(document.querySelectorAll('h1')).map((n) => n.textContent.trim()),
            anchors: Array.from(document.querySelectorAll('a[href^="/module/"]')).length,
        })"""
    )
    print(label, metrics)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on("console", lambda msg: errors.append(f"console: {msg.text}") if msg.type == "error" else None)

        page.goto(f"{BASE}/module/m07", wait_until="networkidle")
        page.wait_for_timeout(800)
        audit(page, "desktop")

        page.locator("#workbench").scroll_into_view_if_needed()
        page.get_by_role("button", name="一键载入示例结果").click()
        page.wait_for_selector(".m07-res__body", timeout=20000)
        page.wait_for_timeout(300)
        for stage in (2, 3, 4):
            page.locator(f'[data-step-to="{stage}"]').click()
            page.wait_for_timeout(250)
            count = page.locator(".m07-res__body").count()
            print(f"stage {stage} rendered:", count)
        audit(page, "after-samples")

        # report download works (no crash) — click and check toast
        with page.expect_download() as download:
            page.get_by_role("button", name="导出闭环报告 .md").click()
        report_path = "docs/assets/m07-report-sample.md"
        download.value.save_as(report_path)
        print("report downloaded:", report_path)

        page.goto(f"{BASE}/module/m07", wait_until="networkidle")
        page.add_style_tag(
            content=".reveal{opacity:1!important;transform:none!important}*{animation-duration:0s!important}"
        )
        page.wait_for_timeout(600)
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path="docs/assets/m07-full.png", full_page=True)

        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.goto(f"{BASE}/module/m07", wait_until="networkidle")
        mobile.add_style_tag(
            content=".reveal{opacity:1!important;transform:none!important}*{animation-duration:0s!important}"
        )
        mobile.wait_for_timeout(500)
        audit(mobile, "mobile")

        print("errors:", errors[:10] if errors else "none")
        browser.close()


if __name__ == "__main__":
    main()
