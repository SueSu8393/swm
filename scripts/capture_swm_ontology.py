"""截图并自检 /module/swm-ontology：侧栏本体库/实体浏览器 Tab、图搜索与节点/公理编辑器。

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
        page = browser.new_page(viewport={"width": 1722, "height": 996}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on("console", lambda msg: errors.append(f"console: {msg.text}") if msg.type == "error" else None)

        started = time.perf_counter()
        page.goto(f"{BASE}/module/swm-ontology", wait_until="networkidle")
        page.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        page.wait_for_timeout(900)
        elapsed = time.perf_counter() - started

        page.screenshot(path=str(OUT / "swm-studio.png"))
        page.locator("#graph-section").screenshot(path=str(OUT / "swm-graph.png"))
        page.locator(".studio-inspector").screenshot(path=str(OUT / "swm-inspector.png"))
        page.locator(".studio-side").screenshot(path=str(OUT / "swm-libraries.png"))

        stats = page.evaluate(
            """() => ({
              stats: [...document.querySelectorAll('[data-stat]')].map((node) => [node.dataset.stat, node.textContent]),
              currentLibrary: document.querySelector('#current-name')?.textContent,
              libraryCount: document.querySelector('#library-count')?.textContent,
              graphSummary: document.querySelector('#graph-summary')?.textContent,
              treeRows: document.querySelectorAll('#entity-tree .onto-node').length,
              editorTitle: document.querySelector('#editor-title')?.innerText,
              updated: document.querySelector('#current-updated')?.textContent,
              canvas: (() => { const c = document.querySelector('#onto-graph'); return c ? [c.width, c.height] : null; })(),
            })"""
        )
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        print(f"load seconds: {elapsed:.2f}")

        # 左侧 Tab 切到实体浏览器，搜索并选中「政府侧」；画布应获得焦点
        page.click('#side-tab-entities')
        page.wait_for_timeout(350)
        page.fill("#entity-search", "政府侧")
        page.wait_for_timeout(350)
        page.locator("#entity-tree .onto-node").first.click()
        page.wait_for_timeout(550)
        page.screenshot(path=str(OUT / "swm-studio-edit.png"))
        print(
            "editor title after tree selection:",
            page.locator("#editor-title").inner_text().replace("\n", " "),
            "| canvas focused:",
            page.evaluate("document.activeElement?.id") == "onto-graph",
        )

        # 清空搜索并确认概念类树恢复完整层级
        page.fill("#entity-search", "")
        page.wait_for_timeout(300)
        print("class rows:", page.locator("#entity-tree .onto-node").count())

        # 关系 / 对象属性 / 数据属性 / 个体标签页
        for tab in ("object_properties", "data_properties", "individuals", "classes"):
            page.locator(f'[data-entity-type="{tab}"]').click()
            page.wait_for_timeout(300)
            print(tab, "rows:", page.locator("#entity-tree .onto-node").count())

        page.click("#side-tab-libraries")
        page.wait_for_timeout(250)

        # 网络图节点搜索：输入即高亮，Enter 定位并把键盘焦点交给画布。
        page.fill("#graph-search", "政府侧")
        page.wait_for_timeout(350)
        page.screenshot(path=str(OUT / "swm-graph-search.png"))
        print("graph search hits:", page.locator("#graph-search-results .graph-result").count())
        page.press("#graph-search", "Enter")
        page.wait_for_timeout(500)
        print(
            "graph search locates:",
            page.locator("#editor-title").inner_text().replace("\n", " "),
            "| canvas focused:",
            page.evaluate("document.activeElement?.id") == "onto-graph",
        )

        # 公理编辑器：直接维护的公理 + 由实体字段推导的公理。
        page.click("#inspector-tab-axioms")
        page.wait_for_timeout(350)
        page.screenshot(path=str(OUT / "swm-axiom-editor.png"))
        print(
            "axiom editor:",
            page.locator(".axiom-card").count(),
            "asserted /",
            page.locator(".axiom-derived__row").count(),
            "derived rows shown",
        )
        page.click("#inspector-tab-entity")
        page.wait_for_timeout(250)

        # 打开 OWL 源码预览
        page.locator('[data-action="preview"]').first.click()
        page.wait_for_timeout(1800)
        code = page.locator("#preview-code").inner_text()
        print("owl preview chars:", len(code), "starts:", code[:40].replace("\n", " "))
        page.locator(".onto-modal__panel").screenshot(path=str(OUT / "swm-owl-preview.png"))
        page.locator(".onto-modal__foot [data-close-modal]").click()
        page.wait_for_timeout(200)

        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mobile.goto(f"{BASE}/module/swm-ontology", wait_until="networkidle")
        mobile.add_style_tag(
            content="*{animation-duration:0s!important;transition:none!important}"
            ".reveal{opacity:1!important;transform:none!important}"
        )
        mobile.wait_for_timeout(900)
        mobile.screenshot(path=str(OUT / "swm-mobile.png"), full_page=False)

        print("dedicated agent button retired:", page.locator('[data-action="open-agent"]').count() == 0)
        print("page errors:", errors[:10] if errors else "none")
        browser.close()


if __name__ == "__main__":
    main()
