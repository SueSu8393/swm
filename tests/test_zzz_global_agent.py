"""SWM 全局智能体：模块上下文、分模块持久记忆、SSE、模型模式与阶段起草。

文件名放在最后，沿用既有测试套件“第一个测试模块独占临时数据库”的约定；
否则本模块先触发本体服务缓存，会让后续 test_ontology 在重建的空库上误判。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
import uuid
from unittest import mock

_TEST_DIR = tempfile.mkdtemp(prefix="swm-global-agent-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-global-agent.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app.main import app
from app.services import global_agent


def fake_config(*, configured: bool = False) -> dict:
    return {
        "base_url": "https://example.test/v1",
        "model": "demo-chat-model",
        "api_key": "sk-demo-secret-123456789" if configured else "",
        "configured": configured,
        "source": "dedicated" if configured else "none",
        "runtime": {"label": "DeepSeek Harness", "available": True, "mode": "electron-node"},
    }


def visitor() -> str:
    return f"visitor-{uuid.uuid4().hex}"


class GlobalAgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def test_01_markup_is_global_and_pages_remain_healthy(self) -> None:
        pages = ["/", "/module/design", "/module/skills", "/module/swm-ontology", "/module/m01", "/dke"]
        for path in pages:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                for marker in ["global-agent.css", "global-agent.js", "data-global-agent", 'id="ga-orb"', 'id="ga-panel"', "SWM 智能体"]:
                    self.assertIn(marker, response.text)
        self.assertEqual(self.client.get("/skills", follow_redirects=False).headers["location"], "/module/skills")
        skills_page = self.client.get("/module/skills")
        self.assertIn("技能管理", skills_page.text)
        self.assertIn("skills.js", skills_page.text)
        self.assertIn("skills.css", skills_page.text)
        design_page = self.client.get("/module/design")
        self.assertIn("design-studio.js", design_page.text)
        self.assertIn("design-studio.css", design_page.text)
        # 旧工作台的知识海报、漏斗与评审区块不再出现在页面
        for removed in ["五步是路径，六条是底线", "CONVERGENCE CHAIN", "dw-project-dialog", "查看工程准绳", "评审发布"]:
            self.assertNotIn(removed, design_page.text)

    def test_02_metadata_is_module_specific(self) -> None:
        design = self.client.get("/api/agent/meta", params={"path": "/module/design"}).json()
        self.assertEqual(design["module"]["key"], "design")
        self.assertEqual(design["module"]["title"], "设计")
        self.assertIn("设计", design["module"]["welcome"])
        self.assertIn("当前项目", design["module"]["welcome"])
        self.assertEqual(len(design["module"]["presets"]), 3)
        self.assertTrue(any("导出" in item for item in design["module"]["presets"]))

        ontology = self.client.get("/api/agent/meta", params={"path": "/module/swm-ontology"}).json()
        self.assertEqual(ontology["module"]["key"], "swm-ontology")
        self.assertEqual(ontology["module"]["title"], "SWM 本体")
        self.assertIn("本体库", ontology["module"]["welcome"])
        self.assertNotEqual(ontology["module"]["welcome"], design["module"]["welcome"])
        self.assertTrue(any("本体" in item for item in ontology["module"]["presets"]))

        skill_meta = self.client.get("/api/agent/meta", params={"path": "/module/skills"}).json()
        self.assertEqual(skill_meta["module"]["key"], "skills")
        self.assertEqual(skill_meta["module"]["title"], "技能管理")
        self.assertIn("Skill", skill_meta["module"]["welcome"])
        self.assertTrue(any("产品设计 Skill" in item for item in skill_meta["module"]["presets"]))

        m01 = self.client.get("/api/agent/meta", params={"path": "/module/m01"}).json()
        self.assertEqual(m01["module"]["key"], "m01")
        self.assertIn("形式化搜集", m01["module"]["title"])
        self.assertNotEqual(m01["module"]["welcome"], design["module"]["welcome"])

        home = self.client.get("/api/agent/meta", params={"path": "/"}).json()
        self.assertEqual(home["module"]["key"], "home")
        self.assertEqual(home["module"]["title"], "首页")

        # 未知路径安全回退，不会用路径访问文件
        fallback = self.client.get("/api/agent/meta", params={"path": "/../../etc/passwd"}).json()
        self.assertIn("module", fallback)

    def test_03_guide_mode_remembers_per_module_and_isolated(self) -> None:
        who = visitor()
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=False)):
            meta = self.client.get("/api/agent/meta", params={"path": "/module/design"}).json()
            self.assertEqual(meta["mode"], "guide")
            self.assertFalse(meta["model"]["configured"])

            first = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/design", "message": "当前项目进展如何？下一步补什么？"})
            self.assertEqual(first.status_code, 200, first.text)
            data = first.json()
            self.assertEqual(data["mode"], "guide")
            self.assertEqual(data["model"], "本地导览")
            self.assertEqual(data["module"]["key"], "design")
            self.assertIn("当前项目", data["reply"])
            self.assertIn("整体进度", data["reply"])

            export_reply = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/design", "message": "怎么导出设计文档和 OWL/TTL？"}).json()
            self.assertIn("导出文档", export_reply["reply"])
            self.assertIn("/export/document", export_reply["reply"])
            self.assertIn("/export/ontology.ttl", export_reply["reply"])
            # 上一步的 \\n 必须是真正换行而不是字面反斜杠
            self.assertNotIn("\\n", export_reply["reply"])

            design_history = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()
            self.assertEqual(design_history["module"]["key"], "design")
            self.assertEqual(len(design_history["messages"]), 4)
            self.assertEqual([item["role"] for item in design_history["messages"]], ["user", "assistant", "user", "assistant"])
            self.assertEqual(design_history["messages"][0]["content"], "当前项目进展如何？下一步补什么？")
            self.assertEqual(design_history["messages"][1]["metadata"]["mode"], "guide")

            # 切换到其他模块：同一访客的记忆为空，不串入设计模块内容
            self.assertEqual(self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/m01"}).json()["messages"], [])
            ontology_reply = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/swm-ontology", "message": "当前有哪些本体库？"})
            self.assertEqual(ontology_reply.status_code, 200)
            self.assertEqual(ontology_reply.json()["module"]["key"], "swm-ontology")
            self.assertIn("本体库", ontology_reply.json()["reply"])
            self.assertNotIn("当前项目", ontology_reply.json()["reply"])
            self.assertEqual(len(self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/swm-ontology"}).json()["messages"]), 2)

            # 返回设计模块：之前两轮完整保留
            again = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()
            self.assertEqual(len(again["messages"]), 4)
            self.assertEqual(again["messages"][2]["content"], "怎么导出设计文档和 OWL/TTL？")
            # 其他访客看不到这段记忆
            other = visitor()
            self.assertEqual(self.client.get("/api/agent/history", params={"visitor_id": other, "path": "/module/design"}).json()["messages"], [])

            # 只清空当前模块，不影响其他模块
            cleared = self.client.delete("/api/agent/history", params={"visitor_id": who, "path": "/module/design"})
            self.assertEqual(cleared.status_code, 200)
            self.assertEqual(self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()["messages"], [])
            self.assertEqual(len(self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/swm-ontology"}).json()["messages"]), 2)

            skill_reply = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/skills", "message": "什么是 Skill？"}).json()
            self.assertIn("可复用", skill_reply["reply"])
            self.assertEqual(skill_reply["module"]["key"], "skills")

    def test_04_chat_validation_and_sse_stream(self) -> None:
        self.assertEqual(self.client.post("/api/agent/chat", json={"visitor_id": "visitor-valid-001", "path": "/", "message": ""}).status_code, 422)
        self.assertEqual(self.client.post("/api/agent/chat", json={"visitor_id": "bad visitor!!", "path": "/", "message": "你好"}).status_code, 400)
        who = visitor()
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config()):
            response = self.client.post("/api/agent/chat/stream", json={"visitor_id": who, "path": "/module/design", "message": "六阶段怎么理解？"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("text/event-stream", response.headers["content-type"])
            events = []
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    events.append(json.loads(line[5:].strip()))
            self.assertGreaterEqual(len(events), 3)
            self.assertEqual(events[0]["type"], "stage")
            self.assertTrue(all(event["type"] == "delta" for event in events[1:-1]))
            self.assertEqual(events[-1]["type"], "done")
            self.assertEqual("".join(event["delta"] for event in events[1:-1]), events[-1]["reply"])
            self.assertIn("领域", events[-1]["reply"])
            self.assertEqual(events[-1]["mode"], "guide")
            stored = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()["messages"]
            self.assertEqual(len(stored), 2)
            self.assertEqual(stored[1]["content"], events[-1]["reply"])

    def test_05_model_mode_uses_module_context_and_previous_turns(self) -> None:
        who = visitor()
        cfg = fake_config(configured=True)
        replies = ["第一轮回答：设计项目的目标是形成可评审的交付物。", "第二轮回答：已参考上一轮内容。", "其他模块回答：形式化搜集负责整编材料。"]
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=cfg), mock.patch.object(
            global_agent.ontology_agent, "_run_dsh", side_effect=replies
        ) as run:
            first = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/design", "message": "第一轮问题：设计目标是什么？"})
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(first.json()["mode"], "model")
            self.assertEqual(first.json()["reply"], replies[0])
            prompt1 = run.call_args_list[0].args[0]
            self.assertIn("用户当前进入的模块是：设计", prompt1)
            self.assertIn("第一轮问题：设计目标是什么？", prompt1)
            self.assertIn("对公信贷", prompt1)  # 服务端实时注入当前示例项目上下文

            second = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/design", "message": "第二轮问题：请接着上一轮回答。"})
            self.assertEqual(second.status_code, 200, second.text)
            prompt2 = run.call_args_list[1].args[0]
            self.assertIn("第一轮问题：设计目标是什么？", prompt2)
            self.assertIn(replies[0], prompt2)
            self.assertIn("第二轮问题：请接着上一轮回答。", prompt2)

            # 进入其他模块时，提示词中不包含设计模块历史
            other = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/m01", "message": "这个模块做什么？"})
            self.assertEqual(other.status_code, 200, other.text)
            prompt3 = run.call_args_list[2].args[0]
            self.assertIn("形式化搜集", prompt3)
            self.assertNotIn(replies[0], prompt3)
            self.assertNotIn("第二轮问题", prompt3)

            history = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()["messages"]
            self.assertEqual([item["role"] for item in history], ["user", "assistant", "user", "assistant"])
            self.assertEqual(history[3]["metadata"]["mode"], "model")
            self.assertEqual(history[3]["metadata"]["model"], "demo-chat-model")

    def test_06_config_is_masked_and_runtime_errors_are_readable(self) -> None:
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=True)):
            config = self.client.get("/api/agent/config")
            self.assertEqual(config.status_code, 200)
            data = config.json()
            self.assertNotIn("api_key", data)
            self.assertTrue(data["configured"])
            self.assertTrue(data["has_key"])
            self.assertNotIn("sk-demo-secret-123456789", json.dumps(data))
            self.assertIn("•", data["key_hint"])
            self.assertEqual(data["runtime"]["label"], "DeepSeek Harness")
        # 保存配置错误映射为可读 400
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config()):
            bad = self.client.put("/api/agent/config", json={"base_url": "ftp://bad", "model": "x"})
            self.assertEqual(bad.status_code, 400)
        # 运行时失败不写入伪造回答
        who = visitor()
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            global_agent.ontology_agent, "_run_dsh", side_effect=global_agent.ontology_agent.OntologyAgentError("模型服务暂时不可用")
        ):
            failed = self.client.post("/api/agent/chat", json={"visitor_id": who, "path": "/module/design", "message": "测试失败"})
            self.assertEqual(failed.status_code, 502)
            self.assertIn("模型服务暂时不可用", failed.json()["detail"])
            self.assertEqual(self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/design"}).json()["messages"], [])

    def test_07_design_stage_draft_is_suggestion_only(self) -> None:
        before = self.client.get("/api/skill-projects/ds-demo-credit").json()
        proposal = {
            "values": {
                "domain_name": "智能体建议的领域名称",
                "industry": "J6620 货币银行服务",
                "target_org": "城市商业银行",
                "user_group": "同领域用户群",
                "boundary": "仅覆盖贷后风险监测。",
                "goal": "更早发现风险信号。",
            },
            "note": "已根据当前项目生成领域阶段建议。",
        }
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            global_agent.ontology_agent, "_run_dsh", return_value=json.dumps(proposal, ensure_ascii=False)
        ) as run:
            response = self.client.post("/api/skill-projects/ds-demo-credit/stages/domain/draft", json={"instruction": "更聚焦贷后管理"})
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            self.assertEqual(data["values"]["domain_name"], "智能体建议的领域名称")
            self.assertEqual(data["note"], "已根据当前项目生成领域阶段建议。")
            self.assertEqual(data["stage_key"], "domain")
            self.assertEqual(data["model"], "demo-chat-model")
            prompt = run.call_args_list[0].args[0]
            self.assertIn("更聚焦贷后管理", prompt)
            self.assertIn("对公信贷", prompt)
            self.assertIn('"values"', prompt)
        after = self.client.get("/api/skill-projects/ds-demo-credit").json()
        self.assertEqual(after["values"]["domain"]["domain_name"], before["values"]["domain"]["domain_name"])
        self.assertEqual(after["project"]["updated_at"], before["project"]["updated_at"])

        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            global_agent.ontology_agent, "_run_dsh", return_value="这不是 JSON"
        ):
            bad = self.client.post("/api/skill-projects/ds-demo-credit/stages/domain/draft", json={})
            self.assertEqual(bad.status_code, 502)
            self.assertIn("智能体起草失败", bad.json()["detail"])
        with mock.patch.object(global_agent.ontology_agent, "get_config", return_value=fake_config(configured=False)):
            unconfigured = self.client.post("/api/skill-projects/ds-demo-credit/stages/domain/draft", json={})
            self.assertEqual(unconfigured.status_code, 400)
            self.assertIn("API Key", unconfigured.json()["detail"])
        self.assertEqual(self.client.post("/api/skill-projects/not-exist/stages/domain/draft", json={}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
