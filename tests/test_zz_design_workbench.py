"""产品设计工作台回归测试：指南目录、底稿校验、矩阵标定、评审闸门与不可变版本。

运行：
    python -m pytest tests/test_zz_design_workbench.py -q
    python -m pytest tests -q
"""

from __future__ import annotations

import os
import tempfile
import unittest

if "SWM_DB_PATH" not in os.environ:
    os.environ["SWM_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="swm-design-test-"), "swm-design-test.db")
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services import design_catalog, design_seed

DEMO = "demo-bank-credit"


class DesignWorkbenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()
        cls.demo = cls.client.get(f"/api/design/projects/{DEMO}").json()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)

    # -- helpers ---------------------------------------------------------
    def _new_project(self, name: str = "回归测试项目") -> str:
        response = self.client.post(
            "/api/design/projects",
            json={"name": name, "org_name": "演示测试组织", "industry": "J6620 货币银行服务", "domain": "测试领域", "task": "验证设计工作台"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["stats"], {"total": 50, "done": 0, "in_progress": 0, "pending": 0, "completion": 0} | {"pending": 50})
        return payload["project"]["id"]

    def _save(self, project_id: str, code: str, content: dict, *, done: bool):
        return self.client.put(
            f"/api/design/projects/{project_id}/deliverables/{code}",
            json={"content": content, "mark_done": done},
        )

    # -- tests -----------------------------------------------------------
    def test_01_page_assets_catalog_and_demo_seed(self) -> None:
        page = self.client.get("/module/design")
        self.assertEqual(page.status_code, 200)
        # 页面已由“知识海报 + 50 项重工作台”改为 Skill 驱动的简洁六阶段工作区；
        # 原有 /api/design 工作台接口仍保留，下面的回归继续覆盖它们。
        for text in [
            "产品设计",
            "应用智能体产品设计 Skill",
            "领域",
            "用户设定",
            "宏观建模",
            "微观建模",
            "领域普适产品设计",
            "当前交付产品设计",
            "导出文档",
            "导出 TTL",
            "ds-stage-form",
            "ds-new-dialog",
            "data-global-agent",
        ]:
            self.assertIn(text, page.text)
        for removed in ["五步是路径，六条是底线", "CONVERGENCE CHAIN", "dw-project-dialog", "查看工程准绳", "评审发布"]:
            self.assertNotIn(removed, page.text)
        self.assertEqual(self.client.get("/static/css/design-studio.css").status_code, 200)
        self.assertEqual(self.client.get("/static/js/design-studio.js").status_code, 200)
        # 旧版资产保留但不再由 /module/design 加载，确保原工作台接口的回归不因文件移除而失败。
        self.assertEqual(self.client.get("/static/css/design.css").status_code, 200)
        self.assertEqual(self.client.get("/static/js/design.js").status_code, 200)

        catalog = self.client.get("/api/design/catalog").json()
        self.assertEqual(len(catalog["items"]), 50)
        self.assertEqual(len(catalog["phases"]), 5)
        self.assertEqual([sum(1 for item in catalog["items"] if item["phase"] == pid) for pid in range(1, 6)], [3, 16, 2, 10, 19])
        codes = [item["code"] for item in catalog["items"]]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertIn("5.7.5", codes)
        self.assertNotIn("2.1", codes)  # 通用社会世界模型是预置底座，不立工作项
        self.assertEqual(len(catalog["behaviors"]), 5)
        self.assertEqual(len(catalog["task_modules"]), 3)
        self.assertIn("高风险且暂无风控配套", catalog["exclusions"])
        fixed = {item["code"]: {b["id"]: b for b in item["schema"]} for item in catalog["items"]}
        self.assertEqual(len(fixed["4.2.2"]["scenarios"]["initial_rows"]), 10)
        self.assertEqual(len(fixed["4.2.3"]["supports"]["initial_rows"]), 4)

        demo = self.demo
        self.assertTrue(demo["project"]["is_sample"])
        self.assertEqual(demo["stats"], {"total": 50, "done": 46, "in_progress": 1, "pending": 3, "completion": 93})
        self.assertEqual(demo["matrix"]["candidate_count"], 17)
        self.assertEqual(demo["matrix"]["selected_count"], 10)
        self.assertEqual(len(demo["matrix"]["recommended_ids"]), 10)
        self.assertTrue(demo["matrix"]["coverage"]["complete"])
        self.assertEqual(demo["matrix"]["coverage"]["behaviors"], design_catalog.BEHAVIOR_TYPES)
        self.assertTrue(demo["governance"]["internal"]["signed"] is False)
        self.assertEqual(demo["governance"]["internal"]["open"], 1)
        self.assertEqual(demo["governance"]["open_issues"], 3)
        self.assertTrue(demo["governance"]["editable"])
        self.assertEqual([gate["status"] for gate in demo["governance"]["gates"]], ["done", "active", "pending", "pending", "pending"])
        # 演示样例全部为虚构，不伪装真实统计
        self.assertIn("演示", demo["project"]["org_name"])
        self.assertIn("虚构", demo["project"]["description"])
        self.assertIn("虚构", design_seed.SAMPLE_CONTENTS["1.3"]["methodology"]["boundary_note"])

    def test_02_work_item_validation_draft_and_completion(self) -> None:
        project_id = self._new_project("底稿校验测试")
        # 固定框架已初始化，但没有任何业务结论
        detail = self.client.get(f"/api/design/projects/{project_id}").json()
        self.assertEqual(len(detail["deliverables"]["4.2.2"]["content"]["scenarios"]), 10)
        self.assertTrue(all(row["behavior_design"] == "" for row in detail["deliverables"]["4.2.2"]["content"]["scenarios"]))
        self.assertEqual(len(detail["deliverables"]["5.1"]["content"]["scores"]), 0)

        incomplete = self._save(project_id, "1.1", {"materials": {"lead_source": "访谈"}}, done=True)
        self.assertEqual(incomplete.status_code, 422)
        self.assertEqual(incomplete.json()["detail"]["message"], "交付物校验未通过，请补全后再保存")
        self.assertGreaterEqual(len(incomplete.json()["detail"]["errors"]), 5)

        draft = self._save(project_id, "1.1", {"materials": {"lead_source": "访谈"}}, done=False)
        self.assertEqual(draft.status_code, 200)
        self.assertEqual(draft.json()["deliverables"]["1.1"]["status"], "in_progress")
        self.assertEqual(draft.json()["stats"]["in_progress"], 1)

        completed = self._save(project_id, "1.1", design_seed.SAMPLE_CONTENTS["1.1"], done=True)
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["deliverables"]["1.1"]["status"], "done")
        self.assertEqual(completed.json()["stats"]["done"], 1)

        # 固定框架不允许增删；空行会被丢弃；非法选项被拒绝
        fixed_bad = dict(design_seed.SAMPLE_CONTENTS["4.2.2"])
        fixed_bad["scenarios"] = fixed_bad["scenarios"][:9]
        response = self._save(project_id, "4.2.2", fixed_bad, done=False)
        self.assertEqual(response.status_code, 422)
        self.assertTrue(any("固定框架" in message for message in response.json()["detail"]["errors"]))

        bad_select = {"roles": [{"name": "甲", "role_type": "不存在的角色", "department": "部", "level": "总行", "region": "总部", "duty": "职责"}]}
        response = self._save(project_id, "1.2", bad_select, done=False)
        self.assertEqual(response.status_code, 422)
        self.assertTrue(any("取值不在允许范围" in message for message in response.json()["detail"]["errors"]))

        for bad_latency in ("0", "1.5"):
            bad_number = {"interactions": [{**design_seed.SAMPLE_CONTENTS["5.4.2"]["interactions"][0], "latency_ms": bad_latency}]}
            response = self._save(project_id, "5.4.2", bad_number, done=False)
            self.assertEqual(response.status_code, 422)
            self.assertTrue(any("可测的正整数" in message for message in response.json()["detail"]["errors"]))

        # 受控工作项不能通过底稿接口绕过校验
        for code in ("5.1", "5.7.1", "5.7.2", "5.7.3", "5.7.4", "5.7.5"):
            response = self._save(project_id, code, {}, done=True)
            self.assertEqual(response.status_code, 400, code)
        self.assertEqual(self._save(project_id, "9.9", {}, done=False).status_code, 404)
        self.assertEqual(self.client.post("/api/design/projects", json={"name": "x"}).status_code, 422)
        self.assertEqual(self.client.get("/api/design/projects/not-exist").status_code, 404)

    def test_03_matrix_scoring_exclusion_and_chain_integrity(self) -> None:
        project_id = self._new_project("矩阵标定测试")
        # 无矩阵节点时不能标定
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": []})
        self.assertEqual(response.status_code, 409)

        # 用演示矩阵内容准备候选节点，但保持自己的项目独立
        saved = self._save(project_id, "4.2.4", design_seed.SAMPLE_CONTENTS["4.2.4"], done=True)
        self.assertEqual(saved.status_code, 200)
        saved = self._save(project_id, "4.3", design_seed.SAMPLE_CONTENTS["4.3"], done=True)
        self.assertEqual(saved.status_code, 200)
        detail = self.client.get(f"/api/design/projects/{project_id}").json()
        candidates = detail["matrix"]["candidates"]
        self.assertEqual(len(candidates), 17)
        self.assertTrue(all(candidate["score"]["selected"] == "否" for candidate in candidates))

        # 只选一个监测节点：缺任务驱动和四类行为 → 保存为草稿而非完成
        partial = []
        for candidate in candidates:
            score = dict(candidate["score"])
            if candidate["node_id"] == "CA-01":
                score.update({"selected": "是", "rationale": "仅选择监测节点，用于验证链路不完整。"})
            partial.append({"node_id": candidate["node_id"], **score})
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": partial})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["matrix"]["selected_count"], 1)
        self.assertEqual(payload["deliverables"]["5.1"]["status"], "in_progress")
        self.assertFalse(payload["matrix"]["coverage"]["complete"])
        self.assertTrue(any("缺少任务驱动节点" in gap for gap in payload["matrix"]["coverage"]["gaps"]))
        self.assertTrue(any("决策支持" in gap for gap in payload["matrix"]["coverage"]["gaps"]))

        # 选中被排除节点 → 拒绝
        rows = self._rows_from_matrix(payload)
        excluded_id = "TD-06"
        for row in rows:
            if row["node_id"] == excluded_id:
                row.update({"selected": "是", "exclusion": "高风险且暂无风控配套", "rationale": "不应允许纳入。"})
            if row["node_id"] == "CA-01":
                row["selected"] = "否"
                row["rationale"] = "暂不选。"
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 422)
        self.assertTrue(any("已被排除" in error for error in response.json()["detail"]["errors"]))

        # 纳入缺少理由 → 拒绝；不选且无排除时可留空
        rows = self._rows_from_matrix(payload)
        for row in rows:
            if row["node_id"] == "CA-01":
                row["rationale"] = ""
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 422)
        self.assertTrue(any("须填写选择理由" in error for error in response.json()["detail"]["errors"]))

        # 评分不合法 → 拒绝
        rows = self._rows_from_matrix(payload)
        for row in rows:
            if row["node_id"] == "CA-01":
                row["value"] = "7"
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 422)
        self.assertTrue(any("必须为 1–5 的整数" in error for error in response.json()["detail"]["errors"]))

        # 权重实时计算：价值 5 / 频率 4 / 数据 4 / 可行 3 = 83 分；调低后不再推荐
        rows = self._rows_from_matrix(payload)
        for row in rows:
            if row["node_id"] == "CA-01":
                row.update({"value": "5", "frequency": "4", "data_availability": "4", "feasibility": "3", "rationale": "验证加权计算。"})
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 200)
        candidate = next(c for c in response.json()["matrix"]["candidates"] if c["node_id"] == "CA-01")
        self.assertEqual(candidate["score100"], 83)
        self.assertTrue(candidate["recommended"])

        # 全部使用演示推荐节点 → 链路完整并受控完成 5.1
        rows = self._rows_from_matrix(self.demo)
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["matrix"]["selected_count"], 10)
        self.assertTrue(payload["matrix"]["coverage"]["complete"])
        self.assertEqual(payload["deliverables"]["5.1"]["status"], "done")
        # 至少选择一个节点
        rows = self._rows_from_matrix(payload)
        for row in rows:
            row["selected"] = "否"
        response = self.client.post(f"/api/design/projects/{project_id}/matrix", json={"rows": rows})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["message"], "至少选择一个节点纳入当期交付")

    @staticmethod
    def _rows_from_matrix(payload: dict) -> list[dict]:
        rows = []
        for candidate in payload["matrix"]["candidates"]:
            score = candidate["score"]
            rows.append({
                "node_id": candidate["node_id"],
                "selected": score["selected"],
                "value": score["value"],
                "frequency": score["frequency"],
                "data_availability": score["data_availability"],
                "feasibility": score["feasibility"],
                "exclusion": score["exclusion"],
                "rationale": score["rationale"],
            })
        return rows

    def test_04_governance_gates_confirmation_and_immutable_release(self) -> None:
        detail = self.demo
        gov = detail["governance"]
        demo_id = DEMO
        open_internal = next(c for c in gov["internal"]["comments"] if c["status"] == "open")
        # 空闭环说明被拒绝；写清处理结果后闭环
        response = self.client.patch(f"/api/design/projects/{demo_id}/reviews/{open_internal['id']}", json={"status": "closed", "resolution": ""})
        self.assertEqual(response.status_code, 422)
        response = self.client.patch(f"/api/design/projects/{demo_id}/reviews/{open_internal['id']}", json={"status": "closed", "resolution": "已在 5.4.4 补充排除理由并保留技术跟踪。"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["governance"]["internal"]["can_sign"])

        # 双线未完成前不能确认
        confirm_payload = {"doc_no": "SJQR-TEST-001", "scope": "测试确认范围与商务效力说明。", "signer": "演示确认人", "signed_at": "2026-12-18"}
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/confirmation", json=confirm_payload).status_code, 409)
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/release", json={"released_by": "发布人", "reusable_assets": "模板"}).status_code, 409)

        # 内部评审签出：必须有签出人
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/reviews/internal/signoff", json={"reviewer": ""}).status_code, 422)
        response = self.client.post(f"/api/design/projects/{demo_id}/reviews/internal/signoff", json={"reviewer": "评审主持人", "department": "产品委员会", "note": "三视角覆盖，问题全部闭环。"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["governance"]["internal"]["signed"])
        self.assertEqual(payload["deliverables"]["5.7.2"]["status"], "done")
        # 签出后意见冻结，不能继续追加内部意见
        response = self.client.post(f"/api/design/projects/{demo_id}/reviews", json={"phase": "internal", "perspective": "设计", "reviewer": "追加评审人", "comment": "签出后追加"})
        self.assertEqual(response.status_code, 409)
        # 已闭环意见也冻结
        self.assertEqual(self.client.patch(f"/api/design/projects/{demo_id}/reviews/{open_internal['id']}", json={"status": "open", "resolution": ""}).status_code, 409)

        # 用户双线意见：必须逐条采纳/不采纳并写明理由
        for phase in ("business", "it"):
            for comment in payload["governance"][phase]["comments"]:
                if comment["status"] != "open":
                    continue
                self.assertEqual(self.client.patch(f"/api/design/projects/{demo_id}/reviews/{comment['id']}", json={"status": "adopted", "resolution": ""}).status_code, 422)
                status = "adopted" if phase == "business" else "rejected"
                resolution = "采纳：已在 5.4.2 同屏显示事实与条款。" if phase == "business" else "不采纳：当期外部接口不具备实时条件，按日批＋重要事件推送＋人工替代执行。"
                response = self.client.patch(f"/api/design/projects/{demo_id}/reviews/{comment['id']}", json={"status": status, "resolution": resolution})
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
        self.assertTrue(payload["governance"]["dual"]["can_complete"])
        response = self.client.post(f"/api/design/projects/{demo_id}/reviews/dual/complete", json={"note": "回归测试双线完成"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["governance"]["dual"]["complete"])
        self.assertEqual(payload["deliverables"]["5.7.3"]["status"], "done")
        self.assertEqual(payload["governance"]["open_issues"], 0)
        # 双线完成后意见冻结
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/reviews", json={"phase": "it", "reviewer": "追加", "comment": "完成后追加"}).status_code, 409)

        # 非法确认信息被拒绝；有效确认后设计基线只读
        bad_confirm = dict(confirm_payload, signed_at="2026/12/18")
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/confirmation", json=bad_confirm).status_code, 422)
        response = self.client.post(f"/api/design/projects/{demo_id}/confirmation", json=confirm_payload)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["project"]["status"], "confirmed")
        self.assertFalse(payload["governance"]["editable"])
        self.assertEqual(payload["deliverables"]["5.7.4"]["status"], "done")
        self.assertTrue(payload["governance"]["can_release"])
        locked = self._save(demo_id, "1.1", design_seed.SAMPLE_CONTENTS["1.1"], done=True)
        self.assertEqual(locked.status_code, 409)

        # 发布：缺少发布人或可复用资产清单被拒绝
        base_release = {"released_by": "产品总设计师（演示）", "note": "首次受控发布", "reusable_assets": "五阶段底稿模板、50项底稿结构、矩阵模板、评审模板；增购可复用。"}
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/release", json={"released_by": "", "reusable_assets": "模板"}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/release", json={**base_release, "reusable_assets": ""}).status_code, 422)
        response = self.client.post(f"/api/design/projects/{demo_id}/release", json=base_release)
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["project"]["status"], "released")
        self.assertEqual(payload["stats"], {"total": 50, "done": 50, "in_progress": 0, "pending": 0, "completion": 100})
        latest = payload["governance"]["latest_release"]
        self.assertEqual(latest["version"], "v1.0")
        self.assertEqual(len(latest["digest"]), 16)
        self.assertEqual(payload["deliverables"]["5.7.5"]["status"], "done")
        self.assertFalse(payload["governance"]["editable"])
        first_digest = latest["digest"]
        # 同一版本不得覆盖式重发
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/release", json=base_release).status_code, 409)
        with db.get_conn() as conn:
            snapshot_before = conn.execute("SELECT snapshot_json, digest FROM design_releases WHERE project_id = ? AND version = 'v1.0'", (demo_id,)).fetchone()
            self.assertIn('"format": "swm-design-package/1.0"', snapshot_before["snapshot_json"])
            self.assertEqual(snapshot_before["digest"], first_digest)

        # 完整报告与导出都体现真实状态，且含演示声明
        report = self.client.get(f"/api/design/projects/{demo_id}/report")
        self.assertEqual(report.status_code, 200)
        markdown = report.json()["markdown"]
        self.assertIn("演示样例声明", markdown)
        self.assertIn("发布与移交记录", markdown)
        self.assertIn("v1.0", markdown)
        self.assertIn("五阶段底稿模板、50项底稿结构", markdown)
        export = self.client.get(f"/api/design/projects/{demo_id}/export")
        self.assertEqual(export.status_code, 200)
        self.assertIn("attachment", export.headers["content-disposition"])
        self.assertEqual(export.text, markdown)

        # 变更流程：登记后解锁基线，可修改；再次发布生成 v1.1，v1.0 快照和摘要不变
        self.assertEqual(self.client.post(f"/api/design/projects/{demo_id}/changes", json={"title": "x", "reason": "依据"}).status_code, 422)
        response = self.client.post(f"/api/design/projects/{demo_id}/changes", json={"title": "新增区域行业风险因子", "reason": "分行提出区域制造业与外贸风险需纳入预警排序。", "affected": "5.5 区域事实适配、5.4.3 外部数据接口", "impact": "仅适配事实信息与输入权重，不改 P 逻辑，不新增费用。"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["project"]["status"], "changing")
        self.assertTrue(payload["governance"]["editable"])
        self.assertEqual(payload["governance"]["open_changes"], 1)
        edited = self._save(demo_id, "1.1", design_seed.SAMPLE_CONTENTS["1.1"], done=True)
        self.assertEqual(edited.status_code, 200)
        response = self.client.post(f"/api/design/projects/{demo_id}/release", json={**base_release, "note": "区域风险因子增量发布"})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["project"]["status"], "released")
        self.assertEqual(payload["governance"]["latest_release"]["version"], "v1.1")
        self.assertEqual(len(payload["governance"]["releases"]), 2)
        self.assertEqual([item["version"] for item in payload["governance"]["releases"]], ["v1.1", "v1.0"])
        self.assertNotEqual(payload["governance"]["latest_release"]["digest"], first_digest)
        self.assertEqual(payload["governance"]["open_changes"], 0)
        self.assertTrue(all(change["status"] == "closed" for change in payload["governance"]["changes"]))
        with db.get_conn() as conn:
            snapshot_after = conn.execute("SELECT snapshot_json, digest FROM design_releases WHERE project_id = ? AND version = 'v1.0'", (demo_id,)).fetchone()
            self.assertEqual(snapshot_after["digest"], first_digest)
            self.assertEqual(snapshot_after["snapshot_json"], snapshot_before["snapshot_json"])


if __name__ == "__main__":
    unittest.main()
