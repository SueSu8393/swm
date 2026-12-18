"""截图并自检 /module/swm-ontology：OWL 挂载、语义网络与实体编辑器。

用法: python scripts/capture_swm_ontology.py [base_url] [out_dir]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8006"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "data/_shots")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on("console", lambda msg: errors.append(f"console: {msg.text}") if msg.type == "error" else None)

        started = time.perf_counter()
        page.goto(f"{BASE}/module/swm-ontology", wait_until="networkidle")
        page.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        page.wait_for_timeout(800)
        elapsed = time.perf_counter() - started

        page.screenshot(path=str(OUT / "swm-top.png"))
        page.locator("#mount-section").screenshot(path=str(OUT / "swm-mount.png"))
        page.locator("#graph-section").screenshot(path=str(OUT / "swm-graph.png"))
        page.locator(".onto-workspace").screenshot(path=str(OUT / "swm-workspace.png"))

        stats = page.evaluate(
            """() => ({
              stats: [...document.querySelectorAll('[data-stat]')].map((node) => [node.dataset.stat, node.textContent]),
              graphSummary: document.querySelector('#graph-summary')?.textContent,
              treeRows: document.querySelectorAll('#entity-tree .onto-node').length,
              axiomTotal: document.querySelector('#axiom-total')?.textContent,
              selectText: document.querySelector('#ontology-select')?.selectedOptions?.[0]?.textContent,
              updated: document.querySelector('#hero-updated')?.textContent,
              canvas: (() => { const c = document.querySelector('#onto-graph'); return c ? [c.width, c.height] : null; })(),
            })"""
        )
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        print(f"load seconds: {elapsed:.2f}")

        # 在实体浏览器里搜索并选中「政府侧」
        page.fill("#entity-search", "政府侧")
        page.wait_for_timeout(350)
        page.locator("#entity-tree .onto-node").first.click()
        page.wait_for_timeout(350)
        page.locator(".onto-workspace").screenshot(path=str(OUT / "swm-workspace-edit.png"))
        print("editor title:", page.locator("#editor-title").inner_text())

        # 展开层级
        page.fill("#entity-search", "")
        page.wait_for_timeout(300)
        page.locator("#entity-tree .onto-node").first.click()
        page.wait_for_timeout(300)
        page.locator(".onto-workspace").screenshot(path=str(OUT / "swm-workspace-root.png"))

        # 关系 / 函数 / 个体标签页
        for tab in ("object_properties", "data_properties", "individuals"):
            page.locator(f'[data-entity-type="{tab}"]').click()
            page.wait_for_timeout(250)
            print(tab, "rows:", page.locator("#entity-tree .onto-node").count())
        page.locator('[data-entity-type="classes"]').click()
        page.wait_for_timeout(200)

        # 公理面板筛选
        page.fill("#axiom-filter", "swmInd")
        page.wait_for_timeout(250)
        print("axioms filtered:", page.locator("#axiom-total").inner_text())
        page.fill("#axiom-filter", "")
        page.wait_for_timeout(200)

        # 打开 OWL 预览
        page.locator('[data-action="preview"]').click()
        page.wait_for_timeout(2500)
        code = page.locator("#preview-code").inner_text()
        print("owl preview chars:", len(code), "starts:", code[:40].replace("\n", " "))
        page.locator("#onto-modal").screenshot(path=str(OUT / "swm-owl-preview.png"))
        page.locator('[data-close-modal]').first.click()
        page.wait_for_timeout(200)

        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mobile.goto(f"{BASE}/module/swm-ontology", wait_until="networkidle")
        mobile.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        mobile.wait_for_timeout(700)
        mobile.screenshot(path=str(OUT / "swm-mobile.png"), full_page=False)
        mobile.locator("#mount-section").screenshot(path=str(OUT / "swm-mount-mobile.png"))

        print("page errors:", errors[:10] if errors else "none")
        browser.close()


if __name__ == "__main__":
    main()
