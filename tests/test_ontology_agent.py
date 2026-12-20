"""本体智能体测试：样例、配置脱敏、草案清洗合并与 API 写入（不调用真实模型）。"""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

_TEST_DIR = tempfile.mkdtemp(prefix="swm-ontology-agent-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-agent-test.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app.main import app
from app.services import ontology, ontology_agent


class OntologyAgentUnitTest(unittest.TestCase):
    def test_samples_cover_text_json_and_csv(self) -> None:
        samples = ontology_agent.samples()
        self.assertGreaterEqual(len(samples), 3)
        kinds = " ".join(item["kind"] for item in samples)
        self.assertIn("自然语言", kinds)
        self.assertIn("JSON", kinds)
        self.assertIn("CSV", kinds)
        for sample in samples:
            self.assertTrue(sample["id"] and sample["title"] and sample["hint"])
            self.assertGreater(len(sample["content"]), 100)

    def test_patch_entries_keep_key_out_of_files(self) -> None:
        cfg = {
            "base_url": "https://example.test/v1",
            "model": "demo-model",
            "api_key": "sk-super-secret-value",
        }
        serialized = json.dumps(ontology_agent._patch_entries(cfg), ensure_ascii=False)
        self.assertNotIn("sk-super-secret-value", serialized)
        self.assertIn("SWM_AGENT_API_KEY", serialized)
        self.assertIn("openai-completions", serialized)
        self.assertIn("demo-model", serialized)
        self.assertIn('"disabled": true', serialized)

    def test_merge_cleans_ids_resolves_refs_and_skips_duplicates(self) -> None:
        model = {
            "meta": {"name": "小样本"},
            "classes": [
                {"id": "Person", "label": "人", "comment": "", "parents": [], "equivalents": [], "disjoints": [], "restrictions": [], "annotations": []}
            ],
            "object_properties": [
                {"id": "knows", "label": "认识", "comment": "", "parents": [], "domain": ["Person"], "range": ["Person"], "inverse": "", "characteristics": [], "annotations": []}
            ],
            "data_properties": [],
            "individuals": [],
            "axioms": [],
        }
        proposal = {
            "summary": "补充组织和雇佣关系",
            "classes": [
                {"id": "Organization", "label": "组织", "comment": "有目标的协作群体", "parents": []},
                {"id": "Department", "label": "部门", "parents": ["组织"]},
                {"id": "Person", "label": "重复的人", "parents": []},
                {"id": "Bad Ghost", "label": "无效父类", "parents": ["不存在的类"]},
            ],
            "object_properties": [
                {"id": "employedBy", "label": "受雇于", "domain": ["Person"], "range": ["组织"]},
                {"id": "knows", "label": "重复关系", "domain": ["Person"], "range": ["Person"]},
            ],
            "data_properties": [
                {"id": "hasCode", "label": "编码", "domain": ["Organization"], "range": "text", "functional": True}
            ],
            "individuals": [
                {"id": "DemoOrg", "label": "示例组织", "types": ["组织"], "assertions": [{"property": "hasCode", "value": "ORG-001"}]}
            ],
        }
        added, skipped, summary = ontology_agent.merge_proposal(model, proposal)
        self.assertEqual(summary, "补充组织和雇佣关系")
        self.assertEqual([item["id"] for item in added["classes"]], ["Organization", "Department", "Bad_Ghost"])
        department = next(item for item in added["classes"] if item["id"] == "Department")
        self.assertEqual(department["parents"], ["Organization"])
        ghost = next(item for item in added["classes"] if item["id"] == "Bad_Ghost")
        self.assertEqual(ghost["parents"], [])
        self.assertEqual([item["id"] for item in added["object_properties"]], ["employedBy"])
        employed_by = added["object_properties"][0]
        self.assertEqual(employed_by["domain"], ["Person"])
        self.assertEqual(employed_by["range"], ["Organization"])
        data_property = added["data_properties"][0]
        self.assertEqual(data_property["domain"], ["Organization"])
        self.assertEqual(data_property["range"], "xsd:string")
        self.assertTrue(data_property["functional"])
        individual = added["individuals"][0]
        self.assertEqual(individual["types"], ["Organization"])
        self.assertEqual(individual["assertions"][0]["property"], "hasCode")
        self.assertEqual(individual["assertions"][0]["value_type"], "literal")
        reasons = {(item["id"], item["reason"]) for item in skipped}
        self.assertIn(("Person", "标识已存在"), reasons)
        self.assertIn(("knows", "标识已存在"), reasons)

        merged = copy.deepcopy(model)
        for key in ontology_agent.ENTITY_KEYS:
            merged[key].extend(added[key])
        normalized = ontology.normalize_model(merged)
        self.assertEqual(len(normalized["classes"]), 4)
        self.assertEqual(normalized["individuals"][0]["types"], ["Organization"])

    def test_proposal_without_ids_or_with_bad_structures_is_tolerated(self) -> None:
        added, skipped, _ = ontology_agent.merge_proposal(
            {"classes": [], "object_properties": [], "data_properties": [], "individuals": []},
            {"classes": [None, {"label": "无标识"}, {"id": "Valid", "label": "有效"}], "individuals": ["x"]},
        )
        self.assertEqual([item["id"] for item in added["classes"]], ["无标识", "Valid"])
        self.assertEqual(ontology_agent._counts(added)["total"], 2)
        self.assertGreaterEqual(len(skipped), 2)


class OntologyAgentApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def _fake_config(self, *, configured: bool = True) -> dict:
        return {
            "base_url": "https://example.test/v1",
            "model": "demo-model",
            "api_key": "sk-demo-secret" if configured else "",
            "configured": configured,
            "source": "dedicated" if configured else "none",
            "runtime": {"label": "DeepSeek Harness", "available": True, "mode": "electron-node"},
        }

    def test_public_config_and_samples_never_expose_raw_key(self) -> None:
        raw_key = "sk-ontology-agent-secret-9876"
        saved = self.client.put(
            "/api/ontology/agent/config",
            json={"base_url": "https://example.test/v1", "model": "demo-model", "api_key": raw_key},
        )
        self.assertEqual(saved.status_code, 200)
        body = saved.json()
        self.assertTrue(body["configured"])
        self.assertTrue(body["has_key"])
        self.assertEqual(body["model"], "demo-model")
        self.assertNotIn(raw_key, json.dumps(body))
        self.assertNotIn("api_key", body)
        self.assertIn("•", body["key_hint"])

        public = self.client.get("/api/ontology/agent/config")
        self.assertEqual(public.status_code, 200)
        self.assertNotIn(raw_key, public.text)
        self.assertEqual(public.json()["source"], "dedicated")

        samples = self.client.get("/api/ontology/agent/samples")
        self.assertEqual(samples.status_code, 200)
        self.assertEqual(len(samples.json()["samples"]), 3)
        self.assertEqual(samples.json()["input_max_chars"], ontology_agent.MAX_INSTRUCTION_CHARS)

        cleared = self.client.put("/api/ontology/agent/config", json={"clear_key": True, "api_key": ""})
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["has_key"])

        bad = self.client.put("/api/ontology/agent/config", json={"base_url": "not-a-url"})
        self.assertEqual(bad.status_code, 400)

    def test_insert_endpoint_applies_stubbed_dsh_json(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "智能体接口测试库", "prefix": "agentapi", "template": "blank"},
        )
        self.assertEqual(created.status_code, 200)
        ontology_id = created.json()["id"]
        proposal = {
            "summary": "新增实验室设备及资产编号",
            "classes": [
                {"id": "LaboratoryEquipment", "label": "实验室设备", "comment": "教学科研使用的设备。", "parents": []}
            ],
            "object_properties": [],
            "data_properties": [
                {"id": "assetCode", "label": "资产编号", "domain": ["LaboratoryEquipment"], "range": "xsd:string", "functional": True}
            ],
            "individuals": [],
        }
        fake_output = "```json\n" + json.dumps(proposal, ensure_ascii=False) + "\n```"
        try:
            with mock.patch.object(ontology_agent, "get_config", return_value=self._fake_config()), mock.patch.object(
                ontology_agent, "_run_dsh", return_value=fake_output
            ) as runner:
                response = self.client.post(
                    f"/api/ontology/agent/{ontology_id}/insert",
                    json={"instruction": "新增实验室设备，包含资产编号。"},
                )
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["counts"]["total"], 2)
            self.assertEqual(payload["added"]["classes"][0]["id"], "LaboratoryEquipment")
            self.assertEqual(payload["runtime"], "DeepSeek Harness")
            self.assertEqual(runner.call_count, 1)
            prompt = runner.call_args.args[0]
            self.assertIn("只输出一个合法的 JSON 对象", prompt)
            self.assertIn("新增实验室设备，包含资产编号。", prompt)

            detail = self.client.get(f"/api/ontology/{ontology_id}").json()
            self.assertEqual(detail["stats"]["classes"], 1)
            self.assertEqual(detail["stats"]["data_properties"], 1)
            self.assertEqual(detail["ontology"]["classes"][0]["id"], "LaboratoryEquipment")
            self.assertEqual(detail["ontology"]["data_properties"][0]["domain"], ["LaboratoryEquipment"])
            self.assertEqual(detail["warnings"], [])
        finally:
            self.client.delete(f"/api/ontology/{ontology_id}")

    def test_insert_requires_configured_key(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "未配置 Key 测试库", "prefix": "nokey", "template": "blank"},
        )
        ontology_id = created.json()["id"]
        try:
            with mock.patch.object(ontology_agent, "get_config", return_value=self._fake_config(configured=False)):
                response = self.client.post(
                    f"/api/ontology/agent/{ontology_id}/insert",
                    json={"instruction": "新增一个概念类。"},
                )
            self.assertEqual(response.status_code, 400)
            self.assertIn("API Key", response.json()["detail"])

            empty = self.client.post(
                f"/api/ontology/agent/{ontology_id}/insert",
                json={"instruction": "   "},
            )
            self.assertEqual(empty.status_code, 400)
        finally:
            self.client.delete(f"/api/ontology/{ontology_id}")

    def test_agent_error_is_reported_as_bad_gateway(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "智能体失败路径测试库", "prefix": "agentfail", "template": "blank"},
        )
        ontology_id = created.json()["id"]
        try:
            with mock.patch.object(ontology_agent, "get_config", return_value=self._fake_config()), mock.patch.object(
                ontology_agent, "_run_dsh", side_effect=ontology_agent.OntologyAgentError("模拟运行失败")
            ):
                response = self.client.post(
                    f"/api/ontology/agent/{ontology_id}/insert",
                    json={"instruction": "新增一个概念类。"},
                )
            self.assertEqual(response.status_code, 502)
            self.assertIn("模拟运行失败", response.json()["detail"])
            detail = self.client.get(f"/api/ontology/{ontology_id}").json()
            self.assertEqual(detail["stats"]["classes"], 0)
        finally:
            self.client.delete(f"/api/ontology/{ontology_id}")


if __name__ == "__main__":
    unittest.main()
