"""Skill 管理与 Skill 驱动的产品设计工作区回归测试。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from urllib.parse import unquote

_TEST_DIR = tempfile.mkdtemp(prefix="swm-skills-studio-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-skills-studio.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app.main import app
from app.services import design_domains, design_studio, skills

try:
    from rdflib import Graph, Namespace
    from rdflib.namespace import OWL, RDF, RDFS

    RDFLIB_AVAILABLE = True
except Exception:  # noqa: BLE001  # pragma: no cover - 运行环境无 rdflib 时只做文本断言
    RDFLIB_AVAILABLE = False

STAGE_TITLES = ["领域", "用户设定", "宏观建模", "微观建模", "领域普适产品设计", "当前交付产品设计"]
DEMO = "ds-demo-credit"


class SkillsStudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def _new_preset_project(self, preset_id: str, name: str = "") -> dict:
        response = self.client.post("/api/skill-projects", json={"preset_id": preset_id, "name": name})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_01_builtin_skill_and_demo_are_seeded(self) -> None:
        listed = self.client.get("/api/skills").json()
        builtin_items = [item for item in listed["items"] if item["code"] == "product-design"]
        self.assertEqual(len(builtin_items), 1)
        builtin = builtin_items[0]
        self.assertTrue(builtin["is_builtin"])
        self.assertTrue(builtin["enabled"])
        self.assertEqual(builtin["stage_count"], 6)
        self.assertEqual(builtin["name"], "应用智能体产品设计")

        detail = self.client.get(f"/api/skills/{builtin['id']}").json()
        stages = detail["definition"]["stages"]
        self.assertEqual([stage["title"] for stage in stages], STAGE_TITLES)
        self.assertEqual(detail["definition"]["slug"], "product-design")
        self.assertIn("1216", detail["source"])
        for stage in stages:
            self.assertTrue(stage["objective"])
            self.assertTrue(stage["instructions"])
            self.assertTrue(stage["deliverables"])
            self.assertGreaterEqual(len(stage["sections"]), 4)
            keys = [section["key"] for section in stage["sections"]]
            self.assertEqual(len(keys), len(set(keys)))
        macro_fields = {section["key"]: section for section in stages[2]["sections"]}
        self.assertEqual(macro_fields["concepts"]["type"], "rows")
        self.assertTrue(macro_fields["concepts"]["required"])
        self.assertEqual([col["key"] for col in macro_fields["concepts"]["columns"]], ["name", "definition", "parent"])

        projects = self.client.get("/api/skill-projects").json()
        demo = next(item for item in projects["items"] if item["id"] == DEMO)
        self.assertTrue(demo["is_sample"])
        self.assertEqual(demo["progress"]["completed_stages"], 6)
        self.assertEqual(demo["progress"]["progress_percent"], 100)
        payload = self.client.get(f"/api/skill-projects/{DEMO}").json()
        self.assertEqual([stage["title"] for stage in payload["stages"]], STAGE_TITLES)
        self.assertTrue(payload["progress"]["complete"])
        self.assertEqual(payload["skill"]["code"], "product-design")
        self.assertEqual(payload["project"]["domain"], "对公信贷贷后风险管理")
        # 六个阶段均应有可修改的结构化内容
        for stage in payload["stages"]:
            self.assertTrue(stage["sections"])
            self.assertEqual(set(stage["values"].keys()), {section["key"] for section in stage["sections"]})

        presets = self.client.get("/api/skill-projects/domains").json()
        self.assertEqual(presets["total"], len(design_domains.DOMAIN_PRESETS))
        self.assertGreaterEqual(presets["total"], 3)
        for preset in presets["presets"]:
            self.assertNotIn("data", preset)
            self.assertTrue(preset["name"] and preset["tagline"] and preset["industry"])

    def test_02_domain_presets_cover_contract(self) -> None:
        """三份领域示例都必须满足六阶段字段契约，否则前端会展示空阶段或被校验拒绝。"""

        skill = skills.get_builtin_skill()
        for preset in design_domains.DOMAIN_PRESETS:
            normalized = design_studio.normalize_data(skill, preset["data"])
            for stage in skill["definition"]["stages"]:
                values = normalized[stage["key"]]
                state = design_studio.stage_state(stage, values)
                self.assertTrue(state["completed"], f"{preset['id']} / {stage['title']} 未满足必填契约")
            self.assertTrue(normalized["macro_modeling"]["concepts"])
            self.assertTrue(normalized["universal_product_design"]["capabilities"])
            self.assertTrue(normalized["delivery_product_design"]["selected_nodes"])

    def test_03_edit_each_stage_and_export_document_and_ttl(self) -> None:
        payload = self._new_preset_project("hospital-chronic", "心血管慢病管理设计测试")
        project_id = payload["project"]["id"]
        self.assertEqual(payload["progress"]["completed_stages"], 6)
        self.assertTrue(payload["project"]["is_sample"])
        original = payload["values"]

        # 逐个阶段修改一条内容并保存，确认写入后读取一致且进度仍会重算。
        edits = {
            "domain": ("goal", "训练用修改后的领域目标：让高危心血管慢病患者得到连续、可追踪的随访。"),
            "user_setting": ("pain_points", "修改后的痛点：出院后失访与异常指标响应延迟。"),
            "macro_modeling": ("organization_model", "修改后的组织模型：医生承担责任，护士执行随访，综合部门只做信息综合与督查。"),
            "micro_modeling": ("key_findings", "修改后的关键发现：优先从高危患者失访切入。"),
            "universal_product_design": ("closed_loop", "修改后的闭环：监测预警由系统辅助，处置与转诊由医生决定。"),
            "delivery_product_design": ("automation", "修改后的自动化边界：风险分层与提醒可自动，诊断、处方和转诊必须由医生人工确认。"),
        }
        for stage_key, (field, value) in edits.items():
            values = json.loads(json.dumps(payload["values"][stage_key]))
            values[field] = value
            response = self.client.put(f"/api/skill-projects/{project_id}/stages/{stage_key}", json={"values": values})
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertEqual(payload["values"][stage_key][field], value)
            self.assertEqual(payload["progress"]["completed_stages"], 6)
            self.assertFalse(payload["project"]["is_sample"])
        refreshed = self.client.get(f"/api/skill-projects/{project_id}").json()
        for stage_key, (field, value) in edits.items():
            self.assertEqual(refreshed["values"][stage_key][field], value)

        # 清空必填字段：阶段变为进行中，文档必须标注草稿，仍可导出。
        domain_values = dict(payload["values"]["domain"], goal="")
        response = self.client.put(f"/api/skill-projects/{project_id}/stages/domain", json={"values": domain_values})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        domain_stage = next(stage for stage in payload["stages"] if stage["key"] == "domain")
        self.assertEqual(domain_stage["state"]["state"], "in_progress")
        self.assertIn("goal", domain_stage["state"]["missing"])
        self.assertEqual(payload["progress"]["completed_stages"], 5)
        self.assertFalse(payload["progress"]["complete"])

        draft_doc = self.client.get(f"/api/skill-projects/{project_id}/export/document")
        self.assertEqual(draft_doc.status_code, 200)
        self.assertIn("text/markdown", draft_doc.headers["content-type"])
        self.assertIn("attachment", draft_doc.headers["content-disposition"])
        self.assertIn("产品设计文档.md", unquote(draft_doc.headers["content-disposition"]))
        self.assertIn("文档状态：草稿", draft_doc.text)
        self.assertIn("修改后的自动化边界", draft_doc.text)
        # 恢复领域目标，得到完整版文档
        domain_values["goal"] = original["domain"]["goal"]
        payload = self.client.put(f"/api/skill-projects/{project_id}/stages/domain", json={"values": domain_values}).json()
        self.assertTrue(payload["progress"]["complete"])
        final_doc = self.client.get(f"/api/skill-projects/{project_id}/export/document")
        for title in STAGE_TITLES:
            self.assertIn(title, final_doc.text)
        self.assertIn("文档状态：完整", final_doc.text)
        self.assertIn("修改后的自动化边界", final_doc.text)
        preview = self.client.get(f"/api/skill-projects/{project_id}/document").json()
        self.assertEqual(preview["markdown"], final_doc.text)

        ttl_response = self.client.get(f"/api/skill-projects/{project_id}/export/ontology.ttl")
        self.assertEqual(ttl_response.status_code, 200)
        self.assertIn("text/turtle", ttl_response.headers["content-type"])
        self.assertIn("领域模型.ttl", unquote(ttl_response.headers["content-disposition"]))
        ttl = ttl_response.text
        for needle in [
            "@prefix owl:",
            "@prefix dke:",
            "owl:Ontology",
            "dke:DesignProject",
            "dke:BusinessRule",
            "dke:ProductCapability",
            "dke:DeliveryNode",
            "dke:instantiates",
            "owl:ObjectProperty",
            "rdfs:subClassOf",
            "修改后的自动化边界",
        ]:
            self.assertIn(needle, ttl)
        preview_ttl = self.client.get(f"/api/skill-projects/{project_id}/ontology").json()
        self.assertEqual(preview_ttl["ttl"], ttl)
        if RDFLIB_AVAILABLE:
            graph = Graph()
            graph.parse(data=ttl, format="turtle")
            self.assertGreater(len(graph), 150)
            dke = Namespace("https://kingsware.com/swm/ontology/dke#")
            base = Namespace(f"https://kingsware.com/swm/ontology/design/{project_id}/")
            self.assertTrue((base.ontology, RDF.type, OWL.Ontology) in graph)
            self.assertTrue((base.thisProject, RDF.type, dke.DesignProject) in graph)
            self.assertGreater(len(list(graph.subjects(RDF.type, OWL.Class))), 5)
            self.assertGreater(len(list(graph.subjects(RDF.type, OWL.ObjectProperty))), 3)
            self.assertEqual(len(list(graph.subjects(RDF.type, dke.ProductCapability))), len(original["universal_product_design"]["capabilities"]))
            self.assertEqual(len(list(graph.subjects(RDF.type, dke.DeliveryNode))), len(original["delivery_product_design"]["selected_nodes"]))
            self.assertGreater(len(list(graph.subjects(RDF.type, dke.BusinessRule))), 0)
            labels = {str(label) for label in graph.objects(None, RDFS.label)}
            self.assertIn("心血管慢病患者", labels)
        self.client.delete(f"/api/skill-projects/{project_id}")
        self.assertEqual(self.client.get(f"/api/skill-projects/{project_id}").status_code, 404)

    def test_04_blank_project_drafts_validation_and_custom_skill(self) -> None:
        created = self.client.post("/api/skill-projects", json={"name": "从零开始的设计", "domain": "地方科创企业技术风险"})
        self.assertEqual(created.status_code, 201, created.text)
        payload = created.json()
        project_id = payload["project"]["id"]
        # 自定义领域名称已预填到“领域”阶段的第一个字段，因此整体字段完整度略大于 0，但尚无阶段完成。
        self.assertGreater(payload["progress"]["progress_percent"], 0)
        self.assertLess(payload["progress"]["progress_percent"], 100)
        self.assertEqual(payload["progress"]["completed_stages"], 0)
        self.assertEqual(payload["values"]["domain"]["domain_name"], "地方科创企业技术风险")
        self.assertEqual(payload["values"]["macro_modeling"]["concepts"], [])

        stage = payload["stages"][0]
        self.assertTrue(stage["state"]["missing"])
        partial = {"domain_name": "地方科创企业技术风险", "boundary": "仅覆盖贷后技术风险监测。", "goal": ""}
        response = self.client.put(f"/api/skill-projects/{project_id}/stages/domain", json={"values": partial})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["stages"][0]["state"]["state"], "in_progress")
        total_sections = sum(stage["state"]["total_sections"] for stage in data["stages"])
        filled_sections = sum(stage["state"]["filled_sections"] for stage in data["stages"])
        self.assertEqual(data["progress"]["progress_percent"], round(100 * filled_sections / total_sections))
        self.assertIn("goal", data["stages"][0]["state"]["missing"])

        # 非法类型 / 未知阶段 / 不存在项目
        bad = self.client.put(f"/api/skill-projects/{project_id}/stages/macro_modeling", json={"values": {"concepts": "不是数组"}})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(self.client.put(f"/api/skill-projects/{project_id}/stages/nope", json={"values": {}}).status_code, 404)
        self.assertEqual(self.client.get("/api/skill-projects/not-exist").status_code, 404)
        self.assertEqual(self.client.post("/api/skill-projects", json={"preset_id": "nope"}).status_code, 404)
        # 草稿也能导出文档与模型；空白模型依然可解析
        doc = self.client.get(f"/api/skill-projects/{project_id}/export/document")
        self.assertIn("文档状态：草稿", doc.text)
        ttl = self.client.get(f"/api/skill-projects/{project_id}/export/ontology.ttl")
        self.assertEqual(ttl.status_code, 200)
        if RDFLIB_AVAILABLE:
            Graph().parse(data=ttl.text, format="turtle")
        # 重命名
        renamed = self.client.patch(f"/api/skill-projects/{project_id}", json={"name": "科创技术风险设计"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["project"]["name"], "科创技术风险设计")

        # -------------------------- 自定义 Skill CRUD --------------------------
        response = self.client.post("/api/skills", json={"name": "访谈提纲生成", "code": "interview-outline", "description": "把一次业务访谈整理成结构化提纲。", "version": "0.1.0"})
        self.assertEqual(response.status_code, 201, response.text)
        custom = response.json()
        self.assertFalse(custom["is_builtin"])
        self.assertEqual(custom["stage_count"], 1)
        self.assertEqual(custom["definition"]["stages"][0]["key"], "start")
        skill_id = custom["id"]
        # 标识冲突
        duplicate_code = self.client.post("/api/skills", json={"name": "重复标识", "code": "interview-outline"})
        self.assertEqual(duplicate_code.status_code, 409)
        # 非法定义
        invalid = self.client.post("/api/skills", json={"name": "坏定义", "code": "bad-definition", "stages": [{"key": "a", "title": "阶段", "sections": []}]})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("至少需要一个字段", invalid.json()["detail"])
        # 修改：改名、版本、描述并添加一个阶段
        definition = custom["definition"]
        definition["stages"].append(
            {
                "key": "outline",
                "title": "提纲生成",
                "summary": "生成访谈提纲。",
                "objective": "输出可直接使用的提纲。",
                "instructions": ["围绕访谈目标列出问题。"],
                "deliverables": ["访谈提纲"],
                "sections": [
                    {"key": "topics", "label": "访谈主题", "type": "textarea", "required": True, "placeholder": "填写主题", "help": ""},
                    {"key": "questions", "label": "问题清单", "type": "rows", "required": False, "columns": [{"key": "question", "label": "问题", "placeholder": ""}], "min_rows": 0},
                ],
            }
        )
        updated = self.client.put(
            f"/api/skills/{skill_id}",
            json={"name": "深度访谈提纲", "version": "1.1.0", "description": "更新后的说明", "enabled": True, "definition": definition},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["stage_count"], 2)
        self.assertEqual(updated.json()["version"], "1.1.0")
        self.assertEqual(updated.json()["definition"]["stages"][1]["sections"][1]["type"], "rows")
        # 停用后不可用于新项目，启用后可以
        disabled = self.client.patch(f"/api/skills/{skill_id}", json={"enabled": False}).json()
        self.assertFalse(disabled["enabled"])
        blocked = self.client.post("/api/skill-projects", json={"skill_id": skill_id, "name": "被停用的技能"})
        self.assertEqual(blocked.status_code, 409)
        self.client.patch(f"/api/skills/{skill_id}", json={"enabled": True})
        custom_project = self.client.post("/api/skill-projects", json={"skill_id": skill_id, "name": "访谈设计"})
        self.assertEqual(custom_project.status_code, 201, custom_project.text)
        cp = custom_project.json()
        self.assertEqual(cp["skill"]["code"], "interview-outline")
        self.assertEqual(cp["progress"]["total_stages"], 2)
        self.assertEqual(cp["progress"]["completed_stages"], 0)
        cp_id = cp["project"]["id"]
        # 自定义 Skill 的阶段 1 保存
        saved = self.client.put(f"/api/skill-projects/{cp_id}/stages/start", json={"values": {"brief": "访谈业务专家，梳理慢病随访痛点。"}})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["progress"]["completed_stages"], 1)
        self.assertTrue(saved.json()["values"]["start"]["brief"])
        # 被使用的自定义 Skill 不能删除；副本可删除
        self.assertEqual(self.client.delete(f"/api/skills/{skill_id}").status_code, 409)
        copy = self.client.post(f"/api/skills/{skill_id}/duplicate")
        self.assertEqual(copy.status_code, 201, copy.text)
        copy_data = copy.json()
        self.assertFalse(copy_data["is_builtin"])
        self.assertNotEqual(copy_data["id"], skill_id)
        self.assertEqual(copy_data["code"], "interview-outline-copy")
        self.assertEqual(copy_data["stage_count"], 2)
        self.assertEqual(self.client.delete(f"/api/skills/{copy_data['id']}").status_code, 200)

        exported = self.client.get(f"/api/skills/{skill_id}/export")
        self.assertEqual(exported.status_code, 200)
        self.assertIn("attachment", exported.headers["content-disposition"])
        exported_json = exported.json()
        self.assertEqual(exported_json["skill"]["code"], "interview-outline")
        self.assertEqual(exported_json["skill"]["definition"]["stages"][1]["title"], "提纲生成")

        # 内置 Skill 受保护：不可停用、不可删除，但可复制
        builtin_id = next(
            item["id"]
            for item in self.client.get("/api/skills").json()["items"]
            if item["is_builtin"] and item["code"] == "product-design"
        )
        self.assertEqual(self.client.patch(f"/api/skills/{builtin_id}", json={"enabled": False}).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/skills/{builtin_id}").status_code, 409)
        builtin_copy = self.client.post(f"/api/skills/{builtin_id}/duplicate")
        self.assertEqual(builtin_copy.status_code, 201, builtin_copy.text)
        self.assertEqual(builtin_copy.json()["stage_count"], 6)
        self.assertFalse(builtin_copy.json()["is_builtin"])
        self.assertEqual(self.client.delete(f"/api/skills/{builtin_copy.json()['id']}").status_code, 200)

        # 清理自定义项目后可删除自定义 Skill
        self.assertEqual(self.client.delete(f"/api/skill-projects/{cp_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/skills/{skill_id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/skills/{skill_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/skill-projects/{project_id}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
