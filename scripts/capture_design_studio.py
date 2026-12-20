"""端到端验收并截图：Skill 设计工作区、技能管理与全局智能体真实模型。

用法：python scripts/capture_design_studio.py [base_url] [out_dir]
依赖：playwright（msedge channel）；仅用于开发验收，不进入线上运行依赖。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import Page, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8006"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "data/_shots")
DOWNLOADS = Path("data/_e2e_downloads")

STAGE_KEYS = ["domain", "user_setting", "macro_modeling", "micro_modeling", "universal_product_design", "delivery_product_design"]
STAGE_TITLES = ["领域", "用户设定", "宏观建模", "微观建模", "领域普适产品设计", "当前交付产品设计"]


def wait_ready(page: Page) -> None:
    page.wait_for_function("() => !document.querySelector('#ds-workspace').hidden", timeout=15000)
    page.add_style_tag(content="*{animation-duration:0s!important;transition:none!important}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    # 清理上一次中断留下的界面验收自定义 Skill（只处理脚本自己创建的标识前缀）。
    try:
        with urllib.request.urlopen(f"{BASE}/api/skills", timeout=10) as response:
            for item in json.load(response).get("items", []):
                if not item.get("is_builtin") and str(item.get("code", "")).startswith("ui-check-skill"):
                    request = urllib.request.Request(f"{BASE}/api/skills/{item['id']}", method="DELETE")
                    urllib.request.urlopen(request, timeout=10).read()
    except Exception as exc:  # noqa: BLE001  # pragma: no cover - 清理失败由后续断言暴露
        print(f"preflight cleanup warning: {exc}")
    errors: list[str] = []
    report: dict = {"base": BASE, "screens": [], "checks": {}}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1500, "height": 1020}, device_scale_factor=1, accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(25000)
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on("console", lambda msg: errors.append(f"console[{msg.type}]: {msg.text}") if msg.type == "error" else None)
        page.on("dialog", lambda dialog: dialog.accept())

        def shot(name: str, full_page: bool = False) -> None:
            target = OUT / name
            page.screenshot(path=str(target), full_page=full_page)
            report["screens"].append(name)

        # ------------------------------------------------------------------
        # 1. 设计工作区：初始示例、六阶段、领域选择、编辑、自动保存与导出
        # ------------------------------------------------------------------
        page.goto(f"{BASE}/module/design", wait_until="networkidle")
        wait_ready(page)
        assert page.locator("#ds-steps .ds-step").count() == 6
        titles = page.locator("#ds-steps .ds-step__title").all_inner_texts()
        assert titles == STAGE_TITLES, titles
        assert page.locator("#ds-project-title").inner_text().strip() == "对公信贷贷后风险监测（示例）"
        assert "100%" in page.locator("#ds-progress-percent").inner_text()
        assert "$" not in page.locator("#ds-stage-form").inner_text()
        shot("skill-design-overview.png")
        report["checks"]["design_initial"] = {
            "project": page.locator("#ds-project-title").inner_text().strip(),
            "steps": titles,
            "progress": page.locator("#ds-progress-percent").inner_text().strip(),
        }

        # 选择一个内置领域，创建临时项目（验证从领域开始的完整入口）
        page.click("#ds-new-project")
        page.wait_for_selector("#ds-new-dialog[open]")
        page.wait_for_selector("#ds-domain-cards .ds-domain-card")
        assert page.locator("#ds-domain-cards .ds-domain-card").count() >= 3
        shot("skill-design-domain-dialog.png")
        page.click('#ds-domain-cards [data-preset-id="hospital-chronic"]')
        page.wait_for_function("() => document.querySelector('#ds-project-title').textContent.includes('医院心血管慢病全程管理')", timeout=12000)
        page.wait_for_function("() => !document.querySelector('#ds-workspace').hidden")
        assert page.locator("#ds-steps .ds-step.is-completed").count() == 6
        temp_project_id = page.locator("#ds-project-select").input_value()
        report["checks"]["created_project_id"] = temp_project_id

        # 等待项目创建后可能尚未结束的静默刷新
        page.wait_for_timeout(350)
        page.wait_for_selector('#ds-stage-form [data-key="goal"]')
        goal = page.locator('#ds-stage-form [data-key="goal"]')
        original_goal = goal.input_value()
        marker = "【界面端到端验证】"
        goal.fill(original_goal + "\n" + marker + "本段用于确认阶段修改能保存并进入导出。")
        page.wait_for_function("() => document.querySelector('#ds-save-state').dataset.state === 'saved'", timeout=15000)
        page.reload(wait_until="networkidle")
        wait_ready(page)
        page.wait_for_selector('#ds-stage-form [data-key="goal"]')
        assert marker in page.locator('#ds-stage-form [data-key="goal"]').input_value()
        report["checks"]["autosave_and_reload"] = True
        # 示例项目一经人工修改，示例标记应取消
        domain_meta = page.locator("#ds-project-domain").inner_text()
        assert "示例草案，可修改" not in domain_meta, domain_meta

        # 逐阶段切换并检查可编辑字段
        form_counts = {}
        for key, title in zip(STAGE_KEYS, STAGE_TITLES):
            page.click(f'.ds-step[data-stage-key="{key}"]')
            page.wait_for_function("(title) => document.querySelector('#ds-stage-title').textContent === title", arg=title)
            page.wait_for_selector(f'#ds-stage-form[data-stage="{key}"]')
            if key == "macro_modeling":
                shot("skill-design-macro-modeling.png")
            if key == "delivery_product_design":
                shot("skill-design-delivery.png")
            form_counts[key] = {
                "text": page.locator("#ds-stage-form input[data-key]").count() + page.locator("#ds-stage-form textarea[data-key]").count(),
                "rows_fields": page.locator("#ds-stage-form .ds-rows").count(),
                "rows": page.locator("#ds-stage-form .ds-rows tbody tr").count(),
            }
            assert form_counts[key]["text"] + form_counts[key]["rows_fields"] > 0
        report["checks"]["stage_fields"] = form_counts

        # 修改表格单元格并确认保存状态
        page.click('.ds-step[data-stage-key="macro_modeling"]')
        page.wait_for_function("() => document.querySelector('#ds-stage-title').textContent === '宏观建模'")
        first_concept = page.locator('#ds-stage-form .ds-rows[data-rows-key="concepts"] tbody tr').first.locator('input[data-col="definition"]')
        previous_definition = first_concept.input_value()
        first_concept.fill(previous_definition + "（已核对）")
        page.wait_for_function("() => document.querySelector('#ds-save-state').dataset.state === 'saved'", timeout=15000)
        page.wait_for_timeout(200)
        saved_payload = page.evaluate("async (id) => (await (await fetch('/api/skill-projects/' + id)).json())", temp_project_id)
        assert saved_payload["values"]["macro_modeling"]["concepts"][0]["definition"].endswith("（已核对）")
        assert marker in saved_payload["values"]["domain"]["goal"]
        report["checks"]["row_edit_and_save"] = True

        # 在线预览：文档与 TTL
        page.click("#ds-preview-doc")
        page.wait_for_selector("#ds-preview-dialog[open]")
        page.wait_for_selector("#ds-preview-code:not([hidden])")
        doc_preview = page.locator("#ds-preview-code").inner_text()
        for title in STAGE_TITLES:
            assert title in doc_preview, title
        assert marker in doc_preview
        assert "文档状态：完整" in doc_preview
        shot("skill-design-preview-doc.png")
        page.click("#ds-preview-tab-ttl")
        page.wait_for_function("() => document.querySelector('#ds-preview-code').textContent.includes('owl:Ontology')")
        ttl_preview = page.locator("#ds-preview-code").inner_text()
        assert "@prefix dke:" in ttl_preview and "dke:ProductCapability" in ttl_preview
        shot("skill-design-preview-ttl.png")
        page.locator('#ds-preview-dialog [data-ds-close="ds-preview-dialog"]').first.click()
        page.wait_for_function("() => !document.querySelector('#ds-preview-dialog').open")

        # 真实下载 .md 与 .ttl，并用 rdflib 独立解析下载的 TTL
        with page.expect_download() as info:
            page.click("#ds-export-doc")
        download = info.value
        doc_name = unquote(download.suggested_filename)
        assert doc_name.endswith(".md"), doc_name
        doc_path = DOWNLOADS / doc_name
        download.save_as(str(doc_path))
        doc_text = doc_path.read_text(encoding="utf-8")
        assert marker in doc_text and "（已核对）" in doc_text and "文档状态：完整" in doc_text
        with page.expect_download() as info:
            page.click("#ds-export-ttl")
        download = info.value
        ttl_name = unquote(download.suggested_filename)
        assert ttl_name.endswith(".ttl"), ttl_name
        ttl_path = DOWNLOADS / ttl_name
        download.save_as(str(ttl_path))
        ttl_text = ttl_path.read_text(encoding="utf-8")
        assert "（已核对）" in ttl_text and "dke:instantiates" in ttl_text
        try:
            from rdflib import Graph

            graph = Graph()
            graph.parse(data=ttl_text, format="turtle")
            report["checks"]["ttl_triples"] = len(graph)
            assert len(graph) > 150
        except ImportError:  # pragma: no cover
            report["checks"]["ttl_triples"] = "rdflib not installed"
        report["checks"]["downloads"] = {"document": doc_name, "ttl": ttl_name}

        # 删除界面验证用临时项目，恢复演示数据
        page.click("#ds-delete-project")
        page.wait_for_function("() => document.querySelector('#ds-project-title').textContent === '对公信贷贷后风险监测（示例）'", timeout=12000)
        assert page.locator(f'#ds-project-select option[value="{temp_project_id}"]').count() == 0
        report["checks"]["temp_project_cleaned"] = True

        # ------------------------------------------------------------------
        # 2. 技能管理：列表、详情、新建、编辑、启停、复制、删除
        # ------------------------------------------------------------------
        page.goto(f"{BASE}/module/skills", wait_until="networkidle")
        page.wait_for_function("() => !document.querySelector('#sk-layout').hidden")
        page.wait_for_selector("#sk-detail .sk-hero h2")
        assert "应用智能体产品设计" in page.locator("#sk-detail .sk-hero h2").inner_text()
        assert page.locator("#sk-detail .sk-stage").count() == 6
        stage_titles = page.locator("#sk-detail .sk-stage .sk-stage__title").all_inner_texts()
        for title in STAGE_TITLES:
            assert any(title in value for value in stage_titles), title
        shot("skill-manager.png", full_page=True)
        page.locator("#sk-detail .sk-stage summary").nth(2).click()
        page.wait_for_selector("#sk-detail .sk-stage[open]")
        assert "核心概念" in page.locator("#sk-detail .sk-stage[open]").inner_text()
        shot("skill-manager-detail.png", full_page=True)

        page.click("#sk-new")
        page.wait_for_selector("#sk-editor-dialog[open]")
        page.fill("#sk-name", "界面验证 Skill")
        page.fill("#sk-code", "ui-check-skill")
        page.fill("#sk-version", "0.1.0")
        page.fill("#sk-description", "由端到端验收脚本创建的可复用流程示例。")
        page.click("#sk-save")
        page.wait_for_function("() => !document.querySelector('#sk-editor-dialog').open", timeout=12000)
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent === '界面验证 Skill'", timeout=12000)
        assert "自定义 Skill" in page.locator("#sk-detail .sk-hero__badges").inner_text()

        # 编辑名称
        page.click('#sk-detail [data-action="edit"]')
        page.wait_for_selector("#sk-editor-dialog[open]")
        # 编辑时先验证 JSON 格式化按钮
        page.click("#sk-format-json")
        assert "格式正确" in page.locator("#sk-json-status").inner_text()
        page.fill("#sk-name", "界面验证 Skill（已编辑）")
        page.click("#sk-save")
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent === '界面验证 Skill（已编辑）'", timeout=12000)
        # 停用 / 启用
        page.click('#sk-detail [data-action="toggle"]')
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero__badges').textContent.includes('已停用')", timeout=12000)
        page.click('#sk-detail [data-action="toggle"]')
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero__badges').textContent.includes('已启用')", timeout=12000)
        # 复制 → 删除副本 → 删除原自定义 Skill
        page.click('#sk-detail [data-action="duplicate"]')
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent.includes('（副本）')", timeout=12000)
        copy_name = page.locator("#sk-detail .sk-hero h2").inner_text()
        page.click('#sk-detail [data-action="delete"]')
        # 删除副本后列表回到内置 Skill；再选中原自定义 Skill 并删除
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent === '应用智能体产品设计'", timeout=12000)
        page.locator("#sk-list .sk-item", has_text="界面验证 Skill").click()
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent === '界面验证 Skill（已编辑）'", timeout=12000)
        page.click('#sk-detail [data-action="delete"]')
        page.wait_for_function("() => document.querySelector('#sk-detail .sk-hero h2')?.textContent === '应用智能体产品设计'", timeout=12000)
        assert page.locator("#sk-list", has_text="界面验证 Skill").count() == 0
        skills_now = page.evaluate("async () => (await (await fetch('/api/skills')).json()).items.map(x => x.code)")
        assert "ui-check-skill" not in skills_now and "ui-check-skill-copy" not in skills_now
        report["checks"]["skill_crud"] = {"created": "ui-check-skill", "copy_name": copy_name, "cleaned": True, "remaining_codes": skills_now}

        # ------------------------------------------------------------------
        # 3. 全局智能体：真实模型、分模块欢迎语、切换收起与返回恢复记忆
        # ------------------------------------------------------------------
        page.goto(f"{BASE}/module/design", wait_until="networkidle")
        wait_ready(page)
        page.wait_for_function("() => document.querySelector('#ga-sub').textContent.includes('设计')", timeout=15000)
        assert not page.locator("#ga-root.is-open").count()
        page.locator("#ga-orb").click(force=True)
        page.wait_for_function("() => document.querySelector('#ga-root').classList.contains('is-open')")
        page.wait_for_function("() => document.querySelectorAll('#ga-messages .ga-msg').length === 1 && !document.querySelector('#ga-messages .ga-typing')", timeout=15000)
        page.wait_for_timeout(350)
        welcome_design = page.locator("#ga-messages .ga-bubble").inner_text()
        assert "设计" in welcome_design and "当前项目" in welcome_design, welcome_design
        mode_text = page.locator("#ga-mode").inner_text()
        assert mode_text == "模型就绪", mode_text
        page.click("#ga-settings-toggle")
        page.wait_for_function("() => document.querySelector('#ga-config-state').textContent !== '读取中…'", timeout=10000)
        assert page.locator("#ga-base-url").input_value().startswith("http")
        assert len(page.locator("#ga-model").input_value()) > 0
        assert page.locator("#ga-api-key").input_value() == ""
        key_placeholder = page.locator("#ga-api-key").get_attribute("placeholder") or ""
        assert "•" in key_placeholder and len(key_placeholder) < 30, "API Key 只应以掩码提示出现"
        shot("global-agent-design-welcome.png")
        page.click("#ga-settings-toggle")
        page.wait_for_function("() => document.querySelector('#ga-settings').hidden")

        question = "当前项目进展如何？下一步补什么？请简短回答。"
        page.fill("#ga-input", question)
        page.click("#ga-send")
        # 模型调用可能需要数秒到数十秒；等待 pending 结束且出现助手回答
        page.wait_for_function(
            "() => document.querySelectorAll('#ga-messages .ga-msg').length >= 2 && !document.querySelector('#ga-messages .ga-typing') && document.querySelector('#ga-send') && !document.querySelector('#ga-input').disabled",
            timeout=210000,
        )
        page.wait_for_timeout(350)
        assert page.locator("#ga-messages .ga-msg.is-error").count() == 0, page.locator("#ga-messages").inner_text()
        answer_design = page.locator("#ga-messages .ga-msg.is-assistant .ga-bubble").last.inner_text()
        assert len(answer_design) > 30
        assert "对公信贷" in answer_design or "100%" in answer_design or "6" in answer_design
        assert page.locator("#ga-messages .ga-msg.is-user .ga-bubble").last.inner_text().strip() == question
        shot("global-agent-design-answer.png")
        report["checks"]["agent_design"] = {"question": question, "answer_excerpt": answer_design[:160], "settings_masked": True}

        # 切换模块：面板自动收起，进入技能管理后只显示本模块欢迎语
        page.click('a.site-nav__link[href="/module/skills"]')
        page.wait_for_url("**/module/skills")
        page.wait_for_function("() => !document.querySelector('#sk-layout').hidden")
        assert not page.locator("#ga-root.is-open").count()
        assert page.locator("#ga-panel").get_attribute("aria-hidden") == "true"
        page.wait_for_function("() => document.querySelector('#ga-sub').textContent.includes('技能管理')", timeout=15000)
        page.locator("#ga-orb").click(force=True)
        page.wait_for_function("() => document.querySelector('#ga-root').classList.contains('is-open')")
        page.wait_for_function("() => document.querySelectorAll('#ga-messages .ga-msg').length === 1 && !document.querySelector('#ga-messages .ga-typing') && document.querySelector('#ga-messages .ga-bubble')?.textContent.includes('技能管理')", timeout=15000)
        page.wait_for_timeout(350)
        welcome_skills = page.locator("#ga-messages .ga-bubble").inner_text()
        assert "技能" in welcome_skills or "Skill" in welcome_skills, welcome_skills
        assert "对公信贷" not in welcome_skills and question not in welcome_skills
        page.wait_for_timeout(450)
        shot("global-agent-skills.png")
        report["checks"]["agent_skills_welcome"] = welcome_skills[:100]

        # 进入已有本体智能体的模块：全局入口仍可用，但欢迎内容不同
        page.goto(f"{BASE}/module/swm-ontology", wait_until="networkidle")
        page.wait_for_function("() => document.querySelector('#ga-sub').textContent.includes('SWM 本体')", timeout=15000)
        assert not page.locator("#ga-root.is-open").count()
        page.locator("#ga-orb").click(force=True)
        page.wait_for_function("() => document.querySelector('#ga-root').classList.contains('is-open')")
        page.wait_for_function("() => document.querySelectorAll('#ga-messages .ga-msg').length === 1 && !document.querySelector('#ga-messages .ga-typing') && document.querySelector('#ga-messages .ga-bubble')?.textContent.includes('本体库')", timeout=15000)
        page.wait_for_timeout(350)
        welcome_ontology = page.locator("#ga-messages .ga-bubble").inner_text()
        assert "本体库" in welcome_ontology
        assert question not in welcome_ontology
        page.wait_for_timeout(450)
        shot("global-agent-ontology.png")
        # 页面原有的本体智能体入口仍保留
        assert "本体智能体" in page.locator(".studio-topbar, header").first.inner_text() or "本体智能体" in page.content()

        # 返回设计模块：面板默认收起，重新打开后恢复之前的真实问答
        page.goto(f"{BASE}/module/design", wait_until="networkidle")
        wait_ready(page)
        assert not page.locator("#ga-root.is-open").count()
        page.wait_for_function("() => document.querySelector('#ga-sub').textContent.includes('设计')", timeout=15000)
        page.locator("#ga-orb").click(force=True)
        page.wait_for_function("() => document.querySelector('#ga-root').classList.contains('is-open')")
        page.wait_for_function("() => Array.from(document.querySelectorAll('#ga-messages .ga-msg.is-user .ga-bubble')).some(n => n.textContent.includes('当前项目进展如何'))", timeout=15000)
        page.wait_for_timeout(350)
        restored_answer = page.locator("#ga-messages .ga-msg.is-assistant .ga-bubble").last.inner_text()
        assert "对公信贷" in restored_answer or "100%" in restored_answer or "6" in restored_answer
        assert page.locator("#ga-messages .ga-msg.is-error").count() == 0
        shot("global-agent-design-restored.png")
        report["checks"]["agent_memory_restored"] = True
        report["checks"]["agent_module_welcomes_distinct"] = len({welcome_design, welcome_skills, welcome_ontology}) == 3

        # ------------------------------------------------------------------
        # 4. 移动端响应式：设计页、技能管理
        # ------------------------------------------------------------------
        mobile = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mp = mobile.new_page()
        mp_errors: list[str] = []
        mp.on("pageerror", lambda exc: mp_errors.append(str(exc)))
        mp.on("console", lambda msg: mp_errors.append(msg.text) if msg.type == "error" else None)
        mp.goto(f"{BASE}/module/design", wait_until="networkidle")
        mp.wait_for_function("() => !document.querySelector('#ds-workspace').hidden", timeout=15000)
        mp.wait_for_timeout(350)
        overflow_design = mp.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert overflow_design <= 1, overflow_design
        mp.screenshot(path=str(OUT / "skill-design-mobile.png"))
        report["screens"].append("skill-design-mobile.png")
        mp.goto(f"{BASE}/module/skills", wait_until="networkidle")
        mp.wait_for_function("() => !document.querySelector('#sk-layout').hidden", timeout=15000)
        mp.wait_for_selector("#sk-detail .sk-hero h2")
        overflow_skills = mp.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert overflow_skills <= 1, overflow_skills
        mp.screenshot(path=str(OUT / "skill-manager-mobile.png"), full_page=False)
        report["screens"].append("skill-manager-mobile.png")
        # 移动端全局智能体面板打开
        mp.locator("#ga-orb").click(force=True)
        mp.wait_for_function("() => document.querySelector('#ga-root').classList.contains('is-open')")
        mp.wait_for_timeout(300)
        panel_box = mp.locator("#ga-panel").bounding_box()
        assert panel_box and panel_box["x"] >= 0 and panel_box["x"] + panel_box["width"] <= 390
        mp.screenshot(path=str(OUT / "global-agent-mobile.png"))
        report["screens"].append("global-agent-mobile.png")
        report["checks"]["mobile_overflow_px"] = {"design": overflow_design, "skills": overflow_skills}
        errors.extend(f"mobile: {item}" for item in mp_errors)
        mobile.close()

        report["errors"] = errors
        browser.close()
    (OUT / "skill-e2e-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": not errors, "screens": len(report["screens"]), "errors": errors, "checks": report["checks"]}, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    started = time.perf_counter()
    main()
    print(f"done in {time.perf_counter() - started:.1f}s")
