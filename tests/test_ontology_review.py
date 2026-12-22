"""doc-review-loop × SWM 本体建模审阅闭环回归测试。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
import uuid
import copy
from pathlib import Path
from unittest import mock

_TEST_DIR = tempfile.mkdtemp(prefix="swm-ontology-review-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-ontology-review.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app.main import app
from app.services import global_agent, ontology, ontology_agent, ontology_review


def fake_config(*, configured: bool = True) -> dict:
    return {
        "base_url": "https://example.test/v1",
        "model": "demo-review-model",
        "api_key": "sk-demo-secret-123456789" if configured else "",
        "configured": configured,
        "source": "dedicated" if configured else "none",
        "runtime": {"label": "DeepSeek Harness", "available": True, "mode": "electron-node"},
    }


class OntologyReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()
        created = cls.client.post(
            "/api/ontology/create",
            json={
                "name": "Skill 审阅回归本体",
                "iri": "https://ontology.kingsware.cn/review-test/base",
                "prefix": "reviewtest",
                "template": "blank",
            },
        )
        cls.base_id = created.json()["id"]
        # 不依赖内置库此刻是否仍存在：直接把只读默认快照写到自建测试库中。
        model = copy.deepcopy(ontology.default_ontology())
        model["meta"].update(
            {
                "name": "Skill 审阅回归本体",
                "iri": "https://ontology.kingsware.cn/review-test/base",
                "prefix": "reviewtest",
            }
        )
        saved = cls.client.put(f"/api/ontology/{cls.base_id}", json={"ontology": model})
        if saved.status_code != 200:  # pragma: no cover - 让夹具错误更可读
            raise AssertionError(saved.text)
        cls.created_results: set[str] = set()

    @classmethod
    def tearDownClass(cls) -> None:
        for oid in [cls.base_id, *getattr(cls, "created_results", set())]:
            try:
                cls.client.delete(f"/api/ontology/{oid}")
            except Exception:  # pragma: no cover - 清理尽力而为
                pass
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def _start(self) -> dict:
        response = self.client.post("/api/ontology/review/sessions", json={"ontology_id": self.base_id})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_01_skill_is_bundled_builtin_and_page_is_visible(self) -> None:
        listed = self.client.get("/api/skills").json()
        skill = next((item for item in listed["items"] if item["code"] == "doc-review-loop"), None)
        self.assertIsNotNone(skill)
        self.assertTrue(skill["is_builtin"])
        self.assertTrue(skill["enabled"])
        self.assertEqual(skill["stage_count"], 4)
        self.assertIn("doc-review-loop", skill["name"])
        detail = self.client.get(f"/api/skills/{skill['id']}").json()
        self.assertEqual(
            [stage["key"] for stage in detail["definition"]["stages"]],
            ["render", "annotate", "revise", "deliver"],
        )
        self.assertIn("check_coverage.py", detail["description"])
        # 原始 Skill 文件随项目内嵌，离线环境仍可审阅与运行原版门禁。
        for name in [
            "SKILL.md",
            "references/revision-rubric.md",
            "references/annotation-schema.md",
            "scripts/check_coverage.py",
            "assets/review_template.html",
        ]:
            self.assertTrue((Path(ontology_review.SKILL_DIR) / name).is_file(), name)

        page = self.client.get("/module/swm-ontology")
        self.assertEqual(page.status_code, 200)
        for marker in [
            "doc-review-loop",
            "建模审阅模板",
            "id=\"drl-overlay\"",
            "ontology-skill.css",
            "ontology-skill.js",
        ]:
            self.assertIn(marker, page.text)
        # 新加的 Skill 已收进右下角公共智能体：页面上不再有第二个顶部入口或独立弹窗按钮。
        for removed in ["id=\"drl-banner\"", "id=\"drl-open\"", "用 Skill 审阅并提升", "aria-modal=\"true\" aria-labelledby=\"drl-title\""]:
            self.assertNotIn(removed, page.text)
        self.assertIn("window.SwmOntologySkill", (Path(ontology_review.BASE_DIR) / "app/static/js/ontology-skill.js").read_text(encoding="utf-8"))

    def test_02_status_baseline_and_diagnostic_are_real(self) -> None:
        status = self.client.get("/api/ontology/review/status", params={"ontology_id": self.base_id})
        self.assertEqual(status.status_code, 200, status.text)
        data = status.json()
        self.assertTrue(data["skill"]["active"])
        self.assertEqual(data["skill"]["stages"][0]["key"], "render")
        self.assertTrue(all(data["skill"]["bundled"].values()))
        self.assertEqual(data["health"]["score"], 88)
        self.assertEqual(data["health"]["grade"], "良好")
        self.assertEqual(len(data["health"]["dimensions"]), 5)
        self.assertEqual(sum(item["max"] for item in data["health"]["dimensions"]), 100)
        self.assertEqual(data["health"]["metrics"]["missing_inverses"], 10)
        self.assertEqual(len(data["guarantees"]), 4)
        self.assertEqual(self.client.get("/api/ontology/review/status", params={"ontology_id": "no-such-lib"}).status_code, 404)

        session = self._start()
        self.assertEqual(session["status"], "draft")
        self.assertEqual(session["revision_no"], 1)
        self.assertGreaterEqual(len(session["blocks"]), 24)
        text = "\n".join(block["text"] for block in session["blocks"])
        for needle in ["社会底图", "任务范式", "信息表达", "对象属性", "数据属性", "个体实例", "公理"]:
            self.assertIn(needle, text)
        # 预检只给出有结构依据的逆属性补全建议，并明确指向全部 10 个受影响关系。
        self.assertEqual(len(session["annotations"]), 1)
        annotation = session["annotations"][0]
        self.assertEqual(annotation["rule"], "missing_inverse")
        self.assertEqual(annotation["origin"], "skill")
        self.assertEqual(len(annotation["affected"]), 10)
        self.assertIn("hasSubject", annotation["affected"])
        self.assertIn("双向互指", annotation["requirement"])
        # 原始库快照不被 start 或读取改写。
        self.assertEqual(len(ontology.get_ontology(self.base_id)["ontology"]["object_properties"]), 12)

    def test_03_annotation_add_edit_delete_with_triple_location(self) -> None:
        session = self._start()
        sid = session["id"]
        block = next(item for item in session["blocks"] if item["kind"] == "pillar")
        quote = block["text"][:14]
        created = self.client.post(
            f"/api/ontology/review/sessions/{sid}/annotations",
            json={"type": "question", "block": block["id"], "quote": quote, "requirement": "请用一句话说明这一分支的边界。"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        data = created.json()
        self.assertEqual(len(data["annotations"]), 2)
        mine = data["annotations"][-1]
        self.assertEqual(mine["origin"], "modeler")
        self.assertEqual(mine["quote"], quote)
        self.assertEqual(mine["type"], "question")
        # 原文对不上：服务端拒绝，绝不猜测定位。
        missing = self.client.post(
            f"/api/ontology/review/sessions/{sid}/annotations",
            json={"type": "revise", "block": block["id"], "quote": "完全不在建模稿里的句子", "requirement": "改成别的"},
        )
        self.assertEqual(missing.status_code, 400)
        self.assertIn("定位失败", missing.json()["detail"])
        self.assertEqual(
            self.client.post(f"/api/ontology/review/sessions/{sid}/annotations", json={"type": "delete", "block": "__ALL__", "requirement": "x"}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(f"/api/ontology/review/sessions/{sid}/annotations", json={"type": "revise", "block": "__ALL__", "requirement": "   "}).status_code,
            422,
        )
        updated = self.client.patch(
            f"/api/ontology/review/sessions/{sid}/annotations/{mine['id']}",
            json={"type": "issue", "requirement": "这一分支的定义边界需要更清楚。"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["annotations"][-1]["type"], "issue")
        self.assertIn("边界", updated.json()["annotations"][-1]["requirement"])
        removed = self.client.delete(f"/api/ontology/review/sessions/{sid}/annotations/{mine['id']}")
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(len(removed.json()["annotations"]), 1)
        whole = self.client.post(
            f"/api/ontology/review/sessions/{sid}/annotations",
            json={"type": "revise", "block": "__ALL__", "requirement": "统一全稿术语与定义口径，只做一致性检查。"},
        )
        self.assertEqual(whole.status_code, 201)
        self.assertEqual(whole.json()["annotations"][-1]["block"], "__ALL__")
        self.assertEqual(whole.json()["annotations"][-1]["quote"], "整篇审阅稿")
        self.assertEqual(self.client.get("/api/ontology/review/sessions/no-such-session").status_code, 404)

    def test_04_rule_fallback_passes_double_check_and_never_overwrites_source(self) -> None:
        session = self._start()
        sid = session["id"]
        before = ontology.get_ontology(self.base_id)
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=False)):
            response = self.client.post(f"/api/ontology/review/sessions/{sid}/revise")
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["status"], "delivered", result.get("error"))
        self.assertEqual(result["engine"], "rule-fallback")
        self.assertEqual(result["health_before"]["score"], 88)
        self.assertEqual(result["health_after"]["score"], 93)
        self.assertEqual(result["delta"], 5)
        self.assertEqual(result["ledger"][0]["status"], "done")
        self.assertTrue(result["ledger"][0]["operations_summary"])
        for key in ["mechanical", "native_gate", "facts", "format", "consistency", "scope"]:
            self.assertEqual(result["checks"][key]["status"], "pass", f"{key}: {result['checks'][key]}")
        self.assertIn("退出码 0", result["checks"]["native_gate"]["detail"])
        self.assertIn("PASS", result["checks"]["native_gate"]["detail"])
        self.assertNotIn("base", result)
        self.assertNotIn("revised", result)
        self.assertEqual(result["comparison"]["counts"]["added"], 10)
        self.assertEqual(result["comparison"]["counts"]["modified"], 10)
        result_id = result["result_ontology_id"]
        self.assertTrue(result_id)
        self.created_results.add(result_id)
        self.assertNotEqual(result_id, self.base_id)

        # 原件只读：属性数仍 12；交付副本干净且通过 20 个对象的双向/域值互换核验。
        self.assertEqual(len(ontology.get_ontology(self.base_id)["ontology"]["object_properties"]), 12)
        self.assertEqual(before["stats"], ontology.get_ontology(self.base_id)["stats"])
        revised = ontology.get_ontology(result_id)
        self.assertIsNotNone(revised)
        self.assertIn(f"Skill 修订 v{result['revision_no']}", revised["ontology"]["meta"]["name"])
        self.assertEqual(len(revised["ontology"]["object_properties"]), 22)
        self.assertEqual(revised["warnings"], [])
        props = {item["id"]: item for item in revised["ontology"]["object_properties"]}
        for prop in revised["ontology"]["object_properties"]:
            inverse = props[prop["inverse"]]
            self.assertEqual(inverse["inverse"], prop["id"])
            self.assertEqual(set(inverse["domain"]), set(prop["range"]))
            self.assertEqual(set(inverse["range"]), set(prop["domain"]))
        # 交付后冻结，重复调用幂等，不重复创建副本。
        count_before = len(self.client.get("/api/ontology/list").json()["items"])
        again = self.client.post(f"/api/ontology/review/sessions/{sid}/revise").json()
        self.assertEqual(again["result_ontology_id"], result_id)
        self.assertEqual(len(self.client.get("/api/ontology/list").json()["items"]), count_before)
        self.assertEqual(
            self.client.delete(f"/api/ontology/review/sessions/{sid}/annotations/{result['annotations'][0]['id']}").status_code,
            409,
        )
        status = self.client.get("/api/ontology/review/status", params={"ontology_id": self.base_id}).json()
        self.assertEqual(status["latest"]["status"], "delivered")
        self.assertEqual(status["delivered"]["delta"], 5)
        # 打开修订副本后，ribbon 读到的是修订后 93 分基线，同时保留该次交付记录。
        result_status = self.client.get("/api/ontology/review/status", params={"ontology_id": result_id}).json()
        self.assertEqual(result_status["health"]["score"], 93)
        self.assertEqual(result_status["health"]["grade"], "卓越")
        self.assertEqual(result_status["delivered"]["score_before"], 88)
        self.assertEqual(len(result_status["health"]["dimensions"]), 5)

    def test_05_model_revision_rework_then_pass_is_ledgered(self) -> None:
        session = self._start()
        sid = session["id"]
        proposal = ontology_review._fallback_inverse_proposal(ontology_review.get_session(sid))
        self.assertIsNotNone(proposal)
        incomplete = copy.deepcopy(proposal)
        # 模型声称完成，却漏掉最后一个对象的逆属性：服务端确定性验收必须退回返工。
        incomplete["items"][0]["operations"] = incomplete["items"][0]["operations"][:-2]
        replies = ["这不是 JSON", json.dumps(incomplete, ensure_ascii=False), json.dumps(proposal, ensure_ascii=False)]
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            ontology_agent, "_run_dsh", side_effect=replies
        ) as run:
            response = self.client.post(f"/api/ontology/review/sessions/{sid}/revise")
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["status"], "delivered", result.get("error"))
        self.assertEqual(result["engine"], "model")
        # 第一轮非法 JSON、第二轮“声称完成但漏项”→ 两次自动返工；第三轮通过。
        self.assertEqual(result["rework_count"], 2)
        self.assertEqual([item["status"] for item in result["attempts"]], ["rework", "rework", "pass"])
        self.assertEqual(run.call_count, 3)
        first_prompt, second_prompt, third_prompt = (call.args[0] for call in run.call_args_list)
        self.assertIn("doc-review-loop", first_prompt)
        self.assertIn("批注是唯一修改授权", first_prompt)
        self.assertIn("上一轮返工反馈", second_prompt)
        self.assertIn("确定性校验不通过", third_prompt)
        self.assertIn("check_coverage.py", third_prompt)
        self.assertTrue(all(value["status"] == "pass" for value in result["checks"].values()))
        if result["result_ontology_id"]:
            self.created_results.add(result["result_ontology_id"])

    def test_06_missing_model_or_failed_rework_never_fakes_delivery(self) -> None:
        # 建一个只有个别无标签概念类的自建库：不是逆属性规则可兜底的范围。
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "审阅失败路径测试", "iri": "https://ontology.kingsware.cn/review-test/fail", "prefix": "reviewfail", "template": "blank"},
        )
        fail_id = created.json()["id"]
        self.created_results.add(fail_id)
        saved = self.client.put(
            f"/api/ontology/{fail_id}",
            json={
                "ontology": {
                    "meta": {"name": "审阅失败路径测试", "iri": "https://ontology.kingsware.cn/review-test/fail", "prefix": "reviewfail", "version": "0.1.0"},
                    "classes": [
                        {"id": "Person", "label": "人员", "comment": "依法享有权利并承担义务的自然人。"},
                        {"id": "Organization", "label": "组织", "comment": "为实现共同目标而组成的实体。"},
                    ],
                    "object_properties": [],
                    "data_properties": [],
                    "individuals": [],
                    "axioms": [],
                }
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        session = self.client.post("/api/ontology/review/sessions", json={"ontology_id": fail_id}).json()
        self.assertTrue(any(item["rule"] == "missing_relation" for item in session["annotations"]) is False)
        # 无批注时拒绝运行。
        empty = session["id"]
        for item in list(session["annotations"]):
            self.client.delete(f"/api/ontology/review/sessions/{empty}/annotations/{item['id']}")
        refused = self.client.post(f"/api/ontology/review/sessions/{empty}/revise")
        self.assertEqual(refused.status_code, 400)
        self.assertIn("还没有批注", refused.json()["detail"])
        # 模型连续 3 轮返回不可用内容：不交付、不建副本，保留返工记录与原库。
        # 对零批注的快速拒绝不调用模型；补一条用户批注后再验证返工门禁。
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            ontology_agent, "_run_dsh", return_value="not a proposal"
        ) as run:
            added = self.client.post(
                f"/api/ontology/review/sessions/{empty}/annotations",
                json={"type": "add", "block": "__ALL__", "requirement": "请为这个模型补充一套对象关系与数据属性。"},
            )
            self.assertEqual(added.status_code, 201, added.text)
            failed = self.client.post(f"/api/ontology/review/sessions/{session['id']}/revise")
        self.assertEqual(failed.status_code, 200, failed.text)
        data = failed.json()
        self.assertEqual(data["status"], "rework_failed")
        self.assertEqual(data["result_ontology_id"], "")
        self.assertEqual(len(data["attempts"]), 3)
        self.assertEqual(run.call_count, 3)
        self.assertTrue(data["error"])
        names = [item["name"] for item in self.client.get("/api/ontology/list").json()["items"]]
        self.assertFalse(any("审阅失败路径测试" in name and "Skill 修订" in name for name in names))
        self.assertEqual(len(ontology.get_ontology(fail_id)["ontology"]["classes"]), 2)

    def test_07_global_agent_uses_and_shows_active_skill(self) -> None:
        meta = self.client.get("/api/agent/meta", params={"path": "/module/swm-ontology"}).json()
        skill = meta["module"].get("skill")
        self.assertIsNotNone(skill)
        self.assertEqual(skill["code"], "doc-review-loop")
        self.assertTrue(skill["active"])
        self.assertIn("四段", meta["module"]["welcome"] + "".join(skill["stages"]))
        self.assertTrue(any("doc-review-loop" in item for item in meta["module"]["presets"]))
        self.assertIn("doc-review-loop", meta["module"]["welcome"])
        who = f"review-visitor-{uuid.uuid4().hex}"
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=False)):
            reply = self.client.post(
                "/api/agent/chat",
                json={"visitor_id": who, "path": "/module/swm-ontology", "message": "如何用 doc-review-loop 审阅并提升当前本体？"},
            )
            self.assertEqual(reply.status_code, 200, reply.text)
            data = reply.json()
            self.assertEqual(data["mode"], "guide")
            self.assertEqual(data["skill"]["code"], "doc-review-loop")
            for needle in ["doc-review-loop", "只读快照", "批注", "唯一修改授权", "返工", "原库"]:
                self.assertIn(needle, data["reply"])
            history = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/swm-ontology"}).json()
            stored = history["messages"][-1]
            self.assertEqual(stored["metadata"]["skill"]["code"], "doc-review-loop")

            # 其他模块不显示/不注入该 Skill。
            other = self.client.get("/api/agent/meta", params={"path": "/module/design"}).json()
            self.assertNotIn("skill", other["module"])
            meta_skills = self.client.get("/api/agent/meta", params={"path": "/module/skills"}).json()
            self.assertIn("doc-review-loop", meta_skills["module"]["welcome"])

    def test_08_model_prompt_injects_playbook_and_returns_skill_metadata(self) -> None:
        who = f"review-visitor-{uuid.uuid4().hex}"
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=True)), mock.patch.object(
            ontology_agent, "_run_dsh", return_value="doc-review-loop：按四段闭环，先渲染建模审阅稿，再逐条批注。"
        ) as run:
            response = self.client.post(
                "/api/agent/chat",
                json={"visitor_id": who, "path": "/module/swm-ontology", "message": "请检查社会世界模型的建模质量"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["mode"], "model")
        self.assertEqual(data["skill"]["display_name"], "doc-review-loop")
        self.assertIn("doc-review-loop", data["reply"])
        prompt = run.call_args.args[0]
        for needle in ["已启用的 Skill", "机械核", "facts / format / consistency / scope", "最多 3 轮", "融合进这个公共智能体", "同一个对话框", "不能声称自己已经写库"]:
            self.assertIn(needle, prompt)
        self.assertNotIn("template", data)
        self.assertNotIn("api_key", json.dumps(data, ensure_ascii=False))

    def test_10_public_agent_is_the_single_qa_entry_and_returns_review_template(self) -> None:
        who = f"review-visitor-{uuid.uuid4().hex}"
        # 独立的自建副本，避免受前面单元测试留下的待确认轮次影响。
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "公共智能体问答回归本体", "iri": "https://ontology.kingsware.cn/review-test/agent-qa", "prefix": "reviewagentqa", "template": "blank"},
        )
        qa_id = created.json()["id"]
        model = copy.deepcopy(ontology.default_ontology())
        model["meta"].update({"name": "公共智能体问答回归本体", "iri": "https://ontology.kingsware.cn/review-test/agent-qa", "prefix": "reviewagentqa"})
        self.assertEqual(self.client.put(f"/api/ontology/{qa_id}", json={"ontology": model}).status_code, 200)
        self.base_id = qa_id
        # 1) 同一公共智能体的自然语言动作：开始审阅 → 返回与原来一致的建模审阅模板。
        started = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "用 doc-review-loop 审阅当前本体"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        data = started.json()
        self.assertEqual(data["mode"], "skill")
        self.assertEqual(data["skill"]["code"], "doc-review-loop")
        self.assertEqual(data["template"]["kind"], "doc-review-loop")
        draft = data["template"]["session"]
        self.assertEqual(draft["status"], "draft")
        self.assertEqual(draft["ontology_id"], self.base_id)
        self.assertEqual(len(draft["blocks"]), 26)
        self.assertEqual(draft["health_before"]["score"], 88)
        self.assertEqual(len(draft["annotations"]), 1)
        self.assertIn("doc-review-loop", data["reply"])
        self.assertIn("88/100", data["reply"])
        self.assertIn("开始修订", data["reply"])
        history = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/swm-ontology"}).json()
        stored = history["messages"][-1]
        self.assertEqual(stored["metadata"]["mode"], "skill")
        self.assertEqual(stored["metadata"]["template"]["session"]["id"], draft["id"])
        self.assertNotIn("base", draft)

        # 继续在同一对话里加批注（定位到第 4 段）→ 模板实时回显“我的批注”。
        added = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "补充批注：第4段，请说明社会底图的四全维度边界。"},
        ).json()
        self.assertEqual(added["mode"], "skill")
        updated = added["template"]["session"]
        self.assertEqual(updated["id"], draft["id"])
        self.assertEqual(len(updated["annotations"]), 2)
        mine = updated["annotations"][-1]
        self.assertEqual(mine["origin"], "modeler")
        self.assertEqual(mine["block"], "b4")
        self.assertIn("四全维度", mine["requirement"])
        self.assertIn("四全维度", added["reply"])

        # 同一对话问“当前建模就绪度”→ 用模板展示，不另开界面。
        inspected = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "当前本体的建模就绪度如何？"},
        ).json()
        self.assertEqual(inspected["mode"], "skill")
        self.assertIn("88/100", inspected["reply"])
        self.assertEqual(inspected["template"]["session"]["status"], "draft")

        # 自然语言移除自己的批注 #2 → 只剩可执行的逆属性补全规则批注。
        removed = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "移除批注 #2"},
        ).json()
        self.assertEqual(removed["mode"], "skill")
        self.assertEqual([item["id"] for item in removed["template"]["session"]["annotations"]], [1])
        self.assertIn("还剩 1 条", removed["reply"])

        # 2) 同一对话框说“开始逐条修订并双检”→ 真实运行引擎，回答仍是同一个模板的已交付态。
        with mock.patch.object(ontology_agent, "get_config", return_value=fake_config(configured=False)):
            delivered = self.client.post(
                "/api/agent/chat",
                json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "开始逐条修订并双检"},
            )
        self.assertEqual(delivered.status_code, 200, delivered.text)
        final = delivered.json()
        self.assertEqual(final["mode"], "skill")
        session = final["template"]["session"]
        self.assertEqual(session["status"], "delivered", session.get("error"))
        self.assertEqual(session["health_before"]["score"], 88)
        self.assertEqual(session["health_after"]["score"], 93)
        self.assertEqual(session["delta"], 5)
        self.assertTrue(session["result_ontology_id"])
        self.created_results.add(session["result_ontology_id"])
        self.assertTrue(all(value["status"] == "pass" for value in session["checks"].values()))
        self.assertIn("93", final["reply"])
        self.assertIn("+5", final["reply"])
        self.assertIn("原库保持不变", final["reply"])
        # 刷新/重新打开公共智能体时，历史会回填服务端最新终态而不是旧的 draft。
        hist2 = self.client.get("/api/agent/history", params={"visitor_id": who, "path": "/module/swm-ontology"}).json()
        refreshed = hist2["messages"][-1]["metadata"]["template"]["session"]
        self.assertEqual(refreshed["status"], "delivered")
        self.assertEqual(refreshed["result_ontology_id"], session["result_ontology_id"])
        self.assertIn("88 → 93（+5）", hist2["messages"][-1]["content"])
        # SSE 的 done 事件同样携带模板，前端才能在同一面板内展开回答。
        stream = self.client.post(
            "/api/agent/chat/stream",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "当前本体的建模就绪度如何？"},
        )
        self.assertEqual(stream.status_code, 200)
        events = [json.loads(line[5:].strip()) for line in stream.text.splitlines() if line.startswith("data:")]
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["template"]["session"]["status"], "delivered")
        self.assertIn("修订前 88 → 修订后 93（+5）", events[-1]["reply"])
        self.assertNotIn("None", events[-1]["reply"])
        # 已交付后再要求修订不会重复生成副本。
        again = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "开始修订"},
        ).json()
        self.assertIn("没有重复执行", again["reply"])
        self.assertIn("88 → 93，+5", again["reply"])
        self.assertEqual(again["template"]["session"]["result_ontology_id"], session["result_ontology_id"])
        # “重新审阅”在同一对话开启独立下一轮，不复用旧批注。
        next_round = self.client.post(
            "/api/agent/chat",
            json={"visitor_id": who, "path": "/module/swm-ontology", "ontology_id": self.base_id, "message": "重新审阅当前本体"},
        ).json()
        self.assertEqual(next_round["mode"], "skill")
        self.assertEqual(next_round["template"]["session"]["status"], "draft")
        self.assertNotEqual(next_round["template"]["session"]["id"], session["id"])
        self.assertEqual(next_round["template"]["session"]["revision_no"], session["revision_no"] + 1)
        self.assertTrue(all(item["origin"] == "skill" for item in next_round["template"]["session"]["annotations"]))

    def test_09_unit_guard_rejects_out_of_scope_or_incomplete_mutations(self) -> None:
        status = self.client.get("/api/ontology/review/status", params={"ontology_id": self.base_id}).json()
        self.assertEqual(status["health"]["score"], 88)
        # 直接构造一个已冻结快照，验证越权字段 / 不完整逆属性不会进入最终候选。
        session = ontology_review.get_session(self._start()["id"])
        annotations = session["annotations"]
        proposal = {
            "summary": "试图在补逆属性时顺手改概念类标签（越权）",
            "items": [
                {
                    "annotation_id": annotations[0]["id"],
                    "status": "done",
                    "note": "越权操作必须被整条回滚",
                    "operations": [
                        {"op": "set_fields", "kind": "classes", "id": "swmC1_2", "fields": {"label": "被越权改名的任务范式"}},
                    ],
                }
            ],
        }
        candidate, ledger, checks, _diff = ontology_review._apply_proposal(session, annotations, proposal)
        self.assertEqual(ledger[0]["status"], "blocked")
        self.assertIn("回滚", ledger[0]["note"])
        self.assertEqual(candidate, session["base"])
        self.assertTrue(all(value["status"] == "pass" for value in checks.values()))
        # 漏记一条批注属于机械检失败，不能交付。
        broken = {"items": []}
        with self.assertRaises(ValueError):
            ontology_review._apply_proposal(session, annotations, broken)

    def test_11_closing_agent_panel_exits_embedded_skill_view(self) -> None:
        """收起面板必须退出 is-skill-rich，否则右下角 SWM 智能体悬浮入口会一直隐藏。"""
        root = Path(ontology_review.BASE_DIR)
        script = (root / "app/static/js/global-agent.js").read_text(encoding="utf-8")
        css = (root / "app/static/css/ontology-skill.css").read_text(encoding="utf-8")
        self.assertIn(".ga-root.is-skill-rich .ga-orb", css)
        close = script[script.index("function closePanel()") : script.index("function togglePanel()")]
        self.assertIn("window.SwmOntologySkill?.hideFromAgent?.();", close)
        restore = script[script.index("function restoreAgentTemplate()") : script.index("function scrollBottom()")]
        self.assertIn("if (!state.root.classList.contains('is-open')) return false;", restore)


if __name__ == "__main__":
    unittest.main()
