"""冒烟测试：页面、模块路由、API 与静态资源。

运行：python -m pytest tests -q
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

_TEST_DIR = tempfile.mkdtemp(prefix="swm-test-")
os.environ["SWM_DB_PATH"] = os.path.join(_TEST_DIR, "swm-test.db")
os.environ["SWM_DEBUG"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app import content  # noqa: E402
from app.config import TEMPLATES_DIR  # noqa: E402
from app.main import app  # noqa: E402


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def test_home_page(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.text
        for text in [
            "金智维应用智能体原生平台",
            "基于社会世界模型 SWM",
            "产品生产闭环智能体",
            "产品商务闭环智能体",
            "金智维人工智能股份有限公司",
            "人力成本",
            "硬件成本",
            "项目到期时间",
            "预算使用",
        ]:
            self.assertIn(text, html)
        # 八种生产方法不再是首页区块；首页中心位改为产品生产闭环主视觉。
        self.assertNotIn("领域知识工程八种生产方法智能体", html)
        self.assertNotIn("DKE · 8 METHODS", html)
        self.assertNotIn("ring-net.js", html)
        self.assertIn("prod-hero", html)
        self.assertNotIn("production-net.js", html)
        # 左侧栏整体移除：DKE、SWM、商务闭环平铺在顶部一行，生产闭环全宽占据页面。
        self.assertNotIn("prod-rail", html)
        self.assertNotIn("side-rail", html)
        self.assertNotIn("side-stats", html)
        self.assertNotIn("dash-grid", html)
        self.assertNotIn("dash-main", html)
        self.assertIn('class="home-flat"', html)
        self.assertIn('class="home-top"', html)
        self.assertIn("dke-tile", html)
        self.assertIn("swm-tile", html)
        self.assertGreater(html.index("prod-hero"), html.index('class="home-top"'))
        self.assertGreater(html.index("prod-hero"), html.index("panel--commerce"))
        self.assertLess(html.index("prod-hero"), html.index("dke-home"))
        # 中心不再有文字 / 网络子内容，只保留与左上角 Logo 同源的魔方动画。
        self.assertIn('id="prod-cube"', html)
        self.assertIn("brand-cube.js", html)
        for removed in ["FIVE-STAGE LOOP", "prod-core__label", "prod-core__line"]:
            self.assertNotIn(removed, html)
        # 平台概况三项指标进入底部 toolbar。
        toolbar = html[html.index('class="home-toolbar"'):]
        self.assertIn('class="home-toolbar__metrics"', toolbar)
        for label in ["生产方法", "导航模块", "今日访问", 'data-stat="visits_today"']:
            self.assertIn(label, toolbar)

    def test_all_module_pages(self) -> None:
        for module in content.MODULES:
            with self.subTest(code=module["code"]):
                response = self.client.get(f"/module/{module['code']}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(module["title"], response.text)
                has_custom_template = (TEMPLATES_DIR / "modules" / f"{module['code']}.html").exists()
                if module["code"] == "m01":
                    self.assertIn("预置信息资源库", response.text)
                    self.assertIn("搜集工作台", response.text)
                elif module["code"] == "m02":
                    self.assertIn("本体库", response.text)
                    self.assertIn("标引工作台", response.text)
                elif module["code"] == "m04":
                    self.assertIn("两系统五要素", response.text)
                    self.assertIn("关联化分析", response.text)
                elif module["code"] == "m05":
                    self.assertIn("指标群", response.text)
                    self.assertIn("数量化计算", response.text)
                    self.assertIn("参保率", response.text)
                elif module["code"] == "m06":
                    self.assertIn("模板库", response.text)
                    self.assertIn("指令库", response.text)
                    self.assertIn("结构化表达", response.text)
                elif module["code"] == "m07":
                    self.assertIn("监测对策的反馈", response.text)
                    self.assertIn("偏离度判断", response.text)
                    self.assertIn("重新监测", response.text)
                    self.assertIn("反馈化控制", response.text)
                elif module["code"] == "swm-ontology":
                    self.assertIn("社会世界模型 SWM 本体", response.text)
                    self.assertIn("本体网络图", response.text)
                    self.assertIn("公理编辑", response.text)
                    self.assertIn("新建关系", response.text)
                    self.assertNotIn("本体智能体", response.text)
                    self.assertIn("新建本体库", response.text)
                elif not has_custom_template:
                    self.assertIn("页面内容待接入", response.text)

    def test_info_ontology_page(self) -> None:
        response = self.client.get("/module/info-ontology")
        self.assertEqual(response.status_code, 200)
        for text in [
            "社会世界模型词表",
            "词表结构总览",
            "词表浏览器",
            "路径总表",
            "info-ontology.js",
            "info-ontology.css",
        ]:
            self.assertIn(text, response.text)

    def test_info_ontology_api(self) -> None:
        summary = self.client.get("/api/info-ontology/summary")
        self.assertEqual(summary.status_code, 200)
        meta = summary.json()
        self.assertEqual(meta["source_sheet"], "社会世界模型词表")
        self.assertEqual(meta["level_count"], 13)
        self.assertGreater(meta["node_total"], 10000)
        self.assertGreater(meta["unique_paths"], 7000)
        self.assertEqual(len(meta["branches"]), 3)
        self.assertEqual(len(meta["levels"]), 13)

        document = self.client.get("/api/info-ontology")
        self.assertEqual(document.status_code, 200)
        data = document.json()
        self.assertEqual(data["root"]["name"], "社会世界模型")
        self.assertEqual(data["meta"]["node_total"], meta["node_total"])
        self.assertEqual(len(data["root"]["children"]), 3)

    def test_m01_page(self) -> None:
        response = self.client.get("/module/m01")
        self.assertEqual(response.status_code, 200)
        for text in [
            "形式化搜集",
            "预置信息资源库",
            "情报整编师",
            "组织建设",
            "配置大模型",
            "m01.js",
            "m01.css",
        ]:
            self.assertIn(text, response.text)

    def test_m01_llm_config(self) -> None:
        config = self.client.get("/api/m01/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m01/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

        saved = self.client.post(
            "/api/m01/config",
            json={
                "provider": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model": "qwen2.5:7b",
                "temperature": 0.2,
                "max_tokens": 1024,
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.json()["local"])
        self.assertNotIn("api_key", saved.json())

    def test_m01_stage_samples(self) -> None:
        for stage in ("requirement", "scope", "template", "execute"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m01/stage",
                    json={"stage": stage, "payload": {"domain": "组织建设"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)

        missing = self.client.post("/api/m01/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m01/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("中央纪委国家监委网站", material.json()["material"])

    def test_m02_page(self) -> None:
        response = self.client.get("/module/m02")
        self.assertEqual(response.status_code, 200)
        for text in [
            "主题化标引",
            "通用本体",
            "领域本体",
            "关系指引",
            "知识萃取师",
            "配置大模型",
            "m02.js",
            "m02.css",
        ]:
            self.assertIn(text, response.text)

    def test_m02_config(self) -> None:
        config = self.client.get("/api/m02/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m02/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m02_stage_samples(self) -> None:
        for stage in ("formal", "content", "relation", "ontology"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m02/stage",
                    json={"stage": stage, "payload": {"domain": "藏药"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        formal = self.client.post(
            "/api/m02/stage",
            json={"stage": "formal", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertTrue(formal["annotations"])
        self.assertIn(formal["granularity"]["value"], ("篇", "章", "节", "条", "款", "项"))

        content = self.client.post(
            "/api/m02/stage",
            json={"stage": "content", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertEqual(
            sorted(item["element"] for item in content["elements"]),
            sorted(["主体", "行为", "客体", "时间", "空间"]),
        )

        relation = self.client.post(
            "/api/m02/stage",
            json={"stage": "relation", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertTrue(relation["triples"])

        ontology = self.client.post(
            "/api/m02/stage",
            json={"stage": "ontology", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertTrue(ontology["general_ontology"])
        self.assertTrue(ontology["instances"])
        self.assertIn(ontology["verdict"], ("pass", "rework"))

        missing = self.client.post("/api/m02/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m02/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("冬虫夏草", material.json()["material"])

    def test_m03_page(self) -> None:
        response = self.client.get("/module/m03")
        self.assertEqual(response.status_code, 200)
        for text in [
            "逻辑化存储",
            "信息数据交错映射关系",
            "TimescaleDB",
            "逻辑架构师",
            "鲜冬虫夏草",
            "配置大模型",
            "m03.js",
            "m03.css",
        ]:
            self.assertIn(text, response.text)

    def test_m03_config(self) -> None:
        config = self.client.get("/api/m03/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m03/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m03_stage_samples(self) -> None:
        for stage in ("info_classify", "data_map", "storage_select", "requirements"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m03/stage",
                    json={"stage": stage, "payload": {"domain": "中药材冷链"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("group", data)

        info = self.client.post(
            "/api/m03/stage",
            json={"stage": "info_classify", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertTrue(info["categories"])
        self.assertTrue(all(category["items"] for category in info["categories"]))

        mapping = self.client.post(
            "/api/m03/stage",
            json={"stage": "data_map", "payload": {}, "use_sample": True},
        ).json()["data"]
        relations = {row["relation"] for row in mapping["mappings"]}
        self.assertEqual(relations, {"1:1", "1:N", "N:N"})
        self.assertTrue(mapping["formats"])
        self.assertTrue(all(item["extension"].startswith(".") for item in mapping["formats"]))

        storage = self.client.post(
            "/api/m03/stage",
            json={"stage": "storage_select", "payload": {}, "use_sample": True},
        ).json()["data"]
        candidate_techs = {item["tech"] for item in storage["candidates"]}
        self.assertIn(storage["recommended"]["tech"], candidate_techs)

        requirements = self.client.post(
            "/api/m03/stage",
            json={"stage": "requirements", "payload": {}, "use_sample": True},
        ).json()["data"]
        self.assertEqual(
            {row["dimension"] for row in requirements["requirements"]},
            {"运维成本", "稳定性", "性能", "安全"},
        )
        self.assertIn(requirements["verdict"], ("pass", "rework"))

        missing = self.client.post("/api/m03/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        brief = self.client.get("/api/m03/sample-brief")
        self.assertEqual(brief.status_code, 200)
        self.assertIn("冬虫夏草", brief.json()["task"])
        self.assertIn("-3℃", brief.json()["focus"])

    def test_m04_page(self) -> None:
        response = self.client.get("/module/m04")
        self.assertEqual(response.status_code, 200)
        for text in [
            "关联化分析",
            "两系统五要素",
            "因果性分析",
            "相关性分析",
            "鸿茅药酒",
            "构建业务模型",
            "知识工程师",
            "配置大模型",
            "m04.js",
            "m04.css",
        ]:
            self.assertIn(text, response.text)

    def test_m04_config(self) -> None:
        config = self.client.get("/api/m04/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m04/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m04_stage_samples(self) -> None:
        for stage in ("statistics", "instance", "classify", "model"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m04/stage",
                    json={"stage": stage, "payload": {"domain": "疫苗监管"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        statistics = self.client.post(
            "/api/m04/stage", json={"stage": "statistics", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertGreater(statistics["total"], 0)
        self.assertTrue(statistics["distribution"])
        self.assertTrue(all(item["type"] in ("安全类死亡", "安全类非死亡", "非安全类") for item in statistics["distribution"]))

        instance = self.client.post(
            "/api/m04/stage", json={"stage": "instance", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(instance["phenomenon"])
        self.assertTrue(instance["root_causes"])
        self.assertTrue(instance["causal_chains"])

        classify = self.client.post(
            "/api/m04/stage", json={"stage": "classify", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(classify["classes"])
        self.assertTrue(all(item["common"] for item in classify["classes"]))

        model = self.client.post(
            "/api/m04/stage", json={"stage": "model", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(model["role_scene"]["role"])
        self.assertTrue(model["solution"])
        self.assertTrue(model["monitoring"])

        missing = self.client.post("/api/m04/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m04/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("event_material", material.json())
        self.assertIn("instance_material", material.json())

    def test_m05_page(self) -> None:
        response = self.client.get("/module/m05")
        self.assertEqual(response.status_code, 200)
        for text in [
            "数量化计算",
            "指标群",
            "五要素",
            "数学模型",
            "数学算法",
            "参保率",
            "结构发现",
            "数学建模工程师",
            "配置大模型",
            "m05.js",
            "m05.css",
        ]:
            self.assertIn(text, response.text)

    def test_m05_config(self) -> None:
        config = self.client.get("/api/m05/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m05/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m05_stage_samples(self) -> None:
        for stage in ("indicators", "model", "algorithm", "solve"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m05/stage",
                    json={"stage": stage, "payload": {"domain": "社会保障"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        indicators = self.client.post(
            "/api/m05/stage", json={"stage": "indicators", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(indicators["groups"])
        self.assertTrue(all(group["indicators"] for group in indicators["groups"]))
        self.assertTrue(indicators["relations"])

        model = self.client.post(
            "/api/m05/stage", json={"stage": "model", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(model["variables"])
        self.assertTrue(model["equations"])

        algorithm = self.client.post(
            "/api/m05/stage", json={"stage": "algorithm", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertEqual(
            [item["name"] for item in algorithm["features"]],
            ["有穷性", "确定性", "输入", "输出", "有效性"],
        )
        self.assertTrue(algorithm["steps"])

        solve = self.client.post(
            "/api/m05/stage", json={"stage": "solve", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(solve["calculations"])
        self.assertTrue(solve["outputs"])
        self.assertTrue(solve["checks"])
        self.assertTrue(all(item["pass"] in ("pass", "fail") for item in solve["checks"]))

        missing = self.client.post("/api/m05/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m05/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("农民工", material.json()["material"])
        self.assertIn("parameters", material.json())

    def test_m06_page(self) -> None:
        response = self.client.get("/module/m06")
        self.assertEqual(response.status_code, 200)
        for text in [
            "结构化表达",
            "模板库",
            "指令库",
            "体裁",
            "符号",
            "形态",
            "实体",
            "本体",
            "危化品",
            "六味地黄丸",
            "浙江省公路条例",
            "表达设计师",
            "配置大模型",
            "m06.js",
            "m06.css",
        ]:
            self.assertIn(text, response.text)

    def test_m06_config(self) -> None:
        config = self.client.get("/api/m06/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m06/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m06_stage_samples(self) -> None:
        for stage in ("requirement", "template", "content", "command"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m06/stage",
                    json={"stage": stage, "payload": {"domain": "危险化学品监管"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        requirement = self.client.post(
            "/api/m06/stage", json={"stage": "requirement", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(requirement["information_types"])
        self.assertTrue(any(item["target"] == "机" for item in requirement["audiences"]))
        self.assertTrue(any(item["target"] == "人" for item in requirement["audiences"]))
        self.assertTrue(requirement["resource_match"])
        self.assertTrue(requirement["decision"])

        template = self.client.post(
            "/api/m06/stage", json={"stage": "template", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(template["genre"])
        self.assertTrue(template["symbols"])
        self.assertTrue(template["outline"])
        self.assertTrue(template["form"]["format"])

        content = self.client.post(
            "/api/m06/stage", json={"stage": "content", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(content["entities"])
        self.assertTrue(content["paragraphs"])
        self.assertTrue(all(item["ontology"] for item in content["entities"]))
        self.assertIn("58 家", content["paragraphs"][0]["text"])

        command = self.client.post(
            "/api/m06/stage", json={"stage": "command", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertEqual(command["level"], "红色")
        self.assertTrue(command["format"]["opcode"])
        self.assertIn("def dispatch", command["code"])
        self.assertTrue(command["io"])
        self.assertTrue(command["tests"])

        missing = self.client.post("/api/m06/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m06/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("苯胺", material.json()["material"])
        self.assertIn("entity_material", material.json())

    def test_m07_page(self) -> None:
        response = self.client.get("/module/m07")
        self.assertEqual(response.status_code, 200)
        for text in [
            "反馈化控制",
            "监测对策的反馈",
            "对象系统角色行为",
            "人机模式",
            "机机模式",
            "偏离度判断",
            "偏离归因",
            "方案重制与评价",
            "重新监测",
            "药品质量抽检合格率",
            "夜间连续驾驶",
            "运行控制工程师",
            "配置大模型",
            "m07.js",
            "m07.css",
        ]:
            self.assertIn(text, response.text)

    def test_m07_config(self) -> None:
        config = self.client.get("/api/m07/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m07/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m07_stage_samples(self) -> None:
        for stage in ("deviation", "attribution", "plan", "remonitor"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m07/stage",
                    json={"stage": stage, "payload": {"domain": "药品监管"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        deviation = self.client.post(
            "/api/m07/stage", json={"stage": "deviation", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertEqual(deviation["judgement"]["state"], "偏离")
        self.assertEqual(len(deviation["measurements"]), 4)
        self.assertIn("90%", deviation["indicator"]["target"])
        self.assertTrue(deviation["forecast"]["value"])
        self.assertIn("86%", deviation["summary"]["value"])

        attribution = self.client.post(
            "/api/m07/stage", json={"stage": "attribution", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(attribution["monitor"]["checks"])
        self.assertTrue(attribution["policy"]["causes"])
        self.assertTrue(attribution["sources"])
        self.assertTrue(any(item["side"] == "对策侧" for item in attribution["root_causes"]))
        self.assertTrue(any(item["side"] == "监测侧" for item in attribution["root_causes"]))

        plan = self.client.post(
            "/api/m07/stage", json={"stage": "plan", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertEqual(len(plan["solutions"]), 3)
        self.assertEqual(len(plan["matrix"]), 3)
        self.assertIn("方案 B", plan["selected"])
        self.assertTrue(plan["reason"])
        self.assertEqual(plan["decision"]["leader"], "分管药品监管的副职领导")

        remonitor = self.client.post(
            "/api/m07/stage", json={"stage": "remonitor", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertEqual(remonitor["status"]["decision"], "保持")
        self.assertTrue(remonitor["comparison"])
        self.assertTrue(remonitor["loop"]["correct"])

        missing = self.client.post("/api/m07/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m07/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("1516", material.json()["material"])
        for key in ("material", "attribution_material", "plan_material", "monitor_material"):
            self.assertIn(key, material.json())

    def test_m08_page(self) -> None:
        response = self.client.get("/module/m08")
        self.assertEqual(response.status_code, 200)
        for text in [
            "可视化呈现",
            "视觉捕捉",
            "信息传达",
            "印象留存",
            "空间艺术",
            "21",
            "藏药",
            "配置大模型",
            "m08.js",
            "m08.css",
        ]:
            self.assertIn(text, response.text)

    def test_m08_config(self) -> None:
        config = self.client.get("/api/m08/config")
        self.assertEqual(config.status_code, 200)
        payload = config.json()
        self.assertIn("presets", payload)
        self.assertNotIn("api_key", payload)

        bad = self.client.post(
            "/api/m08/config",
            json={"provider": "deepseek", "base_url": "ftp://example.com", "model": "x"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_m08_stage_samples(self) -> None:
        for stage in ("structure", "charts", "layout", "impression"):
            with self.subTest(stage=stage):
                response = self.client.post(
                    "/api/m08/stage",
                    json={"stage": stage, "payload": {"domain": "藏药"}, "use_sample": True},
                )
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["source"], "sample")
                self.assertEqual(data["stage"], stage)
                self.assertIn("data", data)
                self.assertIn("title", data)

        structure = self.client.post(
            "/api/m08/stage", json={"stage": "structure", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(structure["elements"])
        self.assertTrue(structure["relations"])
        self.assertEqual(
            [item["type"] for item in structure["info_types"]],
            ["构成", "分布", "比较", "联系"],
        )
        self.assertIn(structure["variables"]["count"], (1, 2, 3, 4, 5, 6))

        charts = self.client.post(
            "/api/m08/stage", json={"stage": "charts", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(charts["charts"])
        self.assertTrue(charts["primary"])
        self.assertEqual(len(charts["matrix"]), 4)
        self.assertTrue(
            {item["family"] for item in charts["charts"]} <= {"比较", "联系", "分布", "构成"}
        )
        self.assertGreaterEqual(len({item["family"] for item in charts["charts"]}), 3)

        layout = self.client.post(
            "/api/m08/stage", json={"stage": "layout", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(layout["palette"])
        self.assertTrue(all(item["hex"].startswith("#") for item in layout["palette"]))
        self.assertTrue(layout["layout"]["zones"])
        self.assertTrue(layout["flow"])
        self.assertTrue(layout["interaction"])

        impression = self.client.post(
            "/api/m08/stage", json={"stage": "impression", "payload": {}, "use_sample": True}
        ).json()["data"]
        self.assertTrue(impression["mark"]["name"])
        self.assertTrue(impression["footprint"])
        self.assertTrue(impression["checklist"])
        self.assertIn("pass", impression["checklist"][0])

        missing = self.client.post("/api/m08/stage", json={"stage": "unknown"})
        self.assertEqual(missing.status_code, 422)

        material = self.client.get("/api/m08/sample-material")
        self.assertEqual(material.status_code, 200)
        self.assertIn("藏药", material.json()["material"])
        self.assertIn("scene", material.json())

    def test_kingsware_product_pages(self) -> None:
        kapa = self.client.get("/module/kapa")
        self.assertEqual(kapa.status_code, 200)
        for text in [
            "K-APA",
            "智能流程自动化",
            "对话即开发模式",
            "自主规划模式",
            "场景复用",
            "kingsware.cn/tech-apa",
            "kw.css",
            "kw.js",
        ]:
            self.assertIn(text, kapa.text)

        rpa = self.client.get("/module/rpa")
        self.assertEqual(rpa.status_code, 200)
        for text in [
            "RPA 技术",
            "跨系统执行",
            "自主可控",
            "等保三级",
            "kingsware.cn/r-p-ajishu",
            "kw.css",
            "kw.js",
        ]:
            self.assertIn(text, rpa.text)

    def test_info_entity_page(self) -> None:
        response = self.client.get("/module/info-entity")
        self.assertEqual(response.status_code, 200)
        for text in [
            "信息实体库",
            "本体数据源",
            "九类本体资产",
            "社会世界模型词典",
            "info-entity.css",
            "info-entity.js",
        ]:
            self.assertIn(text, response.text)
        self.assertNotIn("页面内容待接入", response.text)

    def test_info_entity_api(self) -> None:
        meta = self.client.get("/api/info-entity/meta")
        self.assertEqual(meta.status_code, 200)
        payload = meta.json()
        self.assertEqual(payload["totals"]["datasets"], 9)
        self.assertEqual(payload["totals"]["dictionary"], 13632)
        self.assertEqual([item["key"] for item in payload["datasets"]], [
            "dictionary",
            "industry",
            "domain-s",
            "market",
            "i65",
            "bank",
            "hierarchy",
            "region-county",
            "region-below",
        ])

        tree = self.client.get("/api/info-entity/tree/dictionary")
        self.assertEqual(tree.status_code, 200)
        self.assertEqual(tree.json()["count"], 13632)
        self.assertEqual(tree.json()["nodes"][0][3], "社会世界模型")

        node = self.client.get("/api/info-entity/node/dictionary/1")
        self.assertEqual(node.status_code, 200)
        self.assertEqual(node.json()["name"], "社会世界模型")
        self.assertTrue(node.json()["definition"])

        search = self.client.get("/api/info-entity/search/dictionary", params={"q": "法人"})
        self.assertEqual(search.status_code, 200)
        self.assertGreater(search.json()["total"], 0)

        rows = self.client.get(
            "/api/info-entity/rows/region-below",
            params={"page_size": 25, "prov_name": "北京市"},
        )
        self.assertEqual(rows.status_code, 200)
        self.assertEqual(len(rows.json()["rows"]), 25)
        self.assertGreater(rows.json()["total"], 0)
        self.assertEqual(rows.json()["page"], 1)

        hierarchy = self.client.get("/api/info-entity/hierarchy")
        self.assertEqual(hierarchy.status_code, 200)
        self.assertEqual(len(hierarchy.json()["chains"]), 2)
        self.assertEqual(len(hierarchy.json()["chains"][0]["levels"]), 6)
        self.assertEqual(len(hierarchy.json()["chains"][1]["levels"]), 8)

        missing = self.client.get("/api/info-entity/tree/not-exists")
        self.assertEqual(missing.status_code, 404)

    def test_unknown_module_404(self) -> None:
        response = self.client.get("/module/not-exists")
        self.assertEqual(response.status_code, 404)
        self.assertIn("404", response.text)

    def test_sitemap(self) -> None:
        response = self.client.get("/sitemap")
        self.assertEqual(response.status_code, 200)
        for module in content.MODULES:
            self.assertIn(f"/module/{module['code']}", response.text)

    def test_redirects(self) -> None:
        self.assertEqual(self.client.get("/architecture", follow_redirects=False).status_code, 307)
        self.assertEqual(self.client.get("/swm", follow_redirects=False).status_code, 307)

    def test_api(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["modules"], len(content.MODULES))
        self.assertEqual(stats["methods"], 8)
        self.assertEqual(stats["production"], 5)
        self.assertEqual(stats["commerce"], 8)

        methods = self.client.get("/api/modules", params={"group": "methods"}).json()
        self.assertEqual(methods["total"], 8)

        detail = self.client.get("/api/modules/m01")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["title"], "形式化搜集")

        missing = self.client.get("/api/modules/nope")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["detail"], "模块 nope 不存在")

    def test_static_assets(self) -> None:
        for path in [
            "/static/img/logo.svg",
            "/static/css/theme.css",
            "/static/css/kw.css",
            "/static/js/home.js",
            "/static/js/kw.js",
            "/static/js/brand-cube.js",
            "/static/js/commerce-net.js",
            "/static/img/kw/hero.mp4",
        ]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    # ------------------------------------------------------------------
    # 初始化就绪（DKE）：页面入口、两本账、m01/m02 入项目、门禁与快照
    # ------------------------------------------------------------------
    def _dke_create(self, **overrides) -> dict:
        payload = {
            "name": "初始化就绪测试项目",
            "description": "自动化测试：验证两本账与门禁，不用于真实业务。",
            "industry": "公共管理、社会保障和社会组织",
            "domain": "市场监督管理 / 竞争政策协调 / 公平竞争审查",
            "level": "中央",
            "region": "全国",
            "target_user": "测试用户代表",
            "task_boundary": "验证从范围锁定到基线快照的完整路径。",
            "deliverables": "就绪测试报告",
            "required_libraries": ["leadership", "laws"],
        }
        payload.update(overrides)
        response = self.client.post("/api/dke/projects", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_dke_pages_and_home_entry(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        for text in ["初始化就绪", "进入项目工作台", "预置构件中心 · 十八库", "两本账", "就绪门禁", "基线快照"]:
            self.assertIn(text, home.text)
        self.assertIn('href="/dke', home.text)

        self.assertEqual(self.client.get("/dke").status_code, 200)
        workspace = self.client.get("/dke?project=prj_demo_fair_competition")
        self.assertEqual(workspace.status_code, 200)
        for text in [
            "初始化就绪", "公平竞争审查 · 初始化试点（示例）", "当前项目", "客体账", "主体账",
            "预置信息资源", "主题知识库", "领域知识工程师", "就绪门禁",
            "dke.js", "dke.css",
        ]:
            self.assertIn(text, workspace.text)
        self.assertIn("示例项目 · 不含已核验证据", workspace.text)

        library = self.client.get("/dke/library?project=prj_demo_fair_competition")
        self.assertEqual(library.status_code, 200)
        for text in ["预置构件中心", "十八库，一张项目资产地图", "主要流向", "党的文献库", "ICT 技术资源库", "法人信息资源库", "底座继续沿用", "尚未形成持久化馆藏"]:
            self.assertIn(text, library.text)

        for code in ("m01", "m02"):
            page = self.client.get(f"/module/{code}")
            self.assertEqual(page.status_code, 200)
            for text in ["初始化就绪", "dke-bridge.js", "dke.css", "目标项目", "打开项目工作台"]:
                self.assertIn(text, page.text)

        for path in ["/static/css/dke.css", "/static/js/dke.js", "/static/js/dke-bridge.js"]:
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_dke_catalog_and_seed_are_honest(self) -> None:
        catalog = self.client.get("/api/dke/catalog")
        self.assertEqual(catalog.status_code, 200)
        data = catalog.json()
        self.assertEqual(len(data["libraries"]), 18)
        self.assertEqual(len(data["elements"]), 7)
        self.assertEqual(len(data["capabilities"]), 4)
        self.assertEqual(sum(1 for item in data["libraries"] if item["in_m01"]), 11)
        self.assertEqual(len({item["code"] for item in data["libraries"]}), 18)

        projects = self.client.get("/api/dke/projects")
        self.assertEqual(projects.status_code, 200)
        items = projects.json()["items"]
        self.assertGreaterEqual(len(items), 1)
        demo = next(item for item in items if item["id"] == "prj_demo_fair_competition")
        self.assertTrue(demo["is_demo"])
        self.assertEqual(demo["state"]["code"], "scope_locked")
        readiness = demo["readiness"]
        self.assertFalse(readiness["formal_ready"])
        self.assertFalse(readiness["released"])
        # 示例项目只有范围定义，不允许伪造任何已核验证据或就绪分。
        self.assertEqual(readiness["object"]["verified_resources"], 0)
        self.assertEqual(readiness["object"]["theme_covered"], [])
        self.assertEqual(readiness["subject"]["natural_verified"], 0)
        self.assertEqual(readiness["subject"]["digital_verified"], 0)
        self.assertEqual(len(readiness["blockers"]), 4)

        missing = self.client.get("/api/dke/projects/prj_not_exists")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self.client.get("/dke?project=prj_not_exists").status_code, 404)

    def test_dke_project_crud_validation(self) -> None:
        created = self._dke_create(name="仅名称的探索态项目", industry="", domain="", level="", region="", target_user="", task_boundary="", deliverables="")
        project = created["project"]
        readiness = created["readiness"]
        self.assertFalse(project["is_demo"])
        self.assertEqual(readiness["state"]["code"], "exploring")
        self.assertFalse(readiness["scope"]["ready"])
        self.assertEqual(len(readiness["scope"]["missing"]), 6)
        self.assertIn("scope_missing", [b["code"] for b in readiness["blockers"]])

        pid = project["id"]
        patched = self.client.patch(
            f"/api/dke/projects/{pid}",
            json={"industry": "公共管理", "domain": "市场监管", "level": "省级", "region": "安徽省", "target_user": "测试用户", "task_boundary": "补齐范围", "required_libraries": ["policies", "statistics"]},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["readiness"]["state"]["code"], "scope_locked")
        self.assertEqual(patched.json()["project"]["required_libraries"], ["policies", "statistics"])

        bad_required = self.client.patch(f"/api/dke/projects/{pid}", json={"required_libraries": ["not-a-library"]})
        self.assertEqual(bad_required.status_code, 400)
        bad_empty = self.client.post("/api/dke/projects", json={"name": "   "})
        self.assertEqual(bad_empty.status_code, 400)
        bad_type = self.client.post("/api/dke/projects", json={"name": "x", "required_libraries": []})
        self.assertEqual(bad_type.status_code, 400)
        self.assertEqual(self.client.post("/api/dke/projects", json={}).status_code, 422)

    def test_dke_sample_guard_and_platform_cannot_be_forged(self) -> None:
        created = self._dke_create(name="样例隔离测试", required_libraries=["leadership"])
        pid = created["project"]["id"]

        sample = self.client.post("/api/m01/stage", json={"stage": "execute", "payload": {}, "use_sample": True}).json()
        self.assertEqual(sample["source"], "sample")
        imported = self.client.post(f"/api/dke/projects/{pid}/import/m01", json={"result": sample}).json()
        self.assertTrue(imported["is_sample"])
        self.assertEqual(imported["resources_created"], 2)
        rid = imported["resources"][0]["id"]
        blocked = self.client.patch(f"/api/dke/resources/{rid}", json={"status": "verified"})
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("内置样例", blocked.json()["detail"])

        results = {
            stage: self.client.post("/api/m02/stage", json={"stage": stage, "payload": {}, "use_sample": True}).json()
            for stage in ("formal", "content", "relation", "ontology")
        }
        imported_m02 = self.client.post(f"/api/dke/projects/{pid}/import/m02", json={"results": results}).json()
        self.assertTrue(imported_m02["is_sample"])
        self.assertGreater(imported_m02["knowledge_created"], 0)
        kid = imported_m02["knowledge"][0]["id"]
        blocked_k = self.client.patch(f"/api/dke/knowledge/{kid}", json={"status": "verified"})
        self.assertEqual(blocked_k.status_code, 409)
        self.assertIn("内置样例", blocked_k.json()["detail"])

        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(detail["readiness"]["object"]["verified_resources"], 0)
        self.assertEqual(detail["readiness"]["object"]["theme_covered"], [])
        self.assertEqual(detail["readiness"]["object"]["pending_resources"], 2)
        self.assertEqual(sum(1 for r in detail["resources"] if r["is_sample"]), 2)
        self.assertEqual(detail["readiness"]["object"]["theme_progress"], 0)

    def test_dke_end_to_end_readiness_and_snapshot(self) -> None:
        created = self._dke_create(name="端到端就绪测试", required_libraries=["leadership", "laws"])
        pid = created["project"]["id"]
        self.assertEqual(created["readiness"]["state"]["code"], "scope_locked")

        # --- m01：只有非样例结果且人工核验后才计入正式客体账 ---------------------
        sample = self.client.post("/api/m01/stage", json={"stage": "execute", "payload": {}, "use_sample": True}).json()
        modeled = {**sample, "source": "model", "model": "unit-test-model", "note": "测试中以模型来源模拟真实产出"}
        imported = self.client.post(f"/api/dke/projects/{pid}/import/m01", json={"result": modeled})
        self.assertEqual(imported.status_code, 200, imported.text)
        imp = imported.json()
        self.assertEqual(imp["resources_created"], 2)
        self.assertFalse(imp["is_sample"])
        duplicate = self.client.post(f"/api/dke/projects/{pid}/import/m01", json={"result": modeled}).json()
        self.assertTrue(duplicate["duplicate_run"])
        self.assertEqual(duplicate["resources_created"], 0)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(len(detail["resources"]), 2)
        self.assertEqual(detail["readiness"]["object"]["verified_resources"], 0)
        for item in detail["resources"]:
            reviewed = self.client.patch(f"/api/dke/resources/{item['id']}", json={"status": "verified"})
            self.assertEqual(reviewed.status_code, 200)
            self.assertEqual(reviewed.json()["status"], "verified")
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(detail["readiness"]["object"]["verified_resources"], 2)
        self.assertEqual(detail["readiness"]["object"]["covered_libraries"], ["leadership"])
        self.assertFalse(detail["readiness"]["object"]["library_gate"])
        self.assertEqual(detail["readiness"]["state"]["code"], "scope_locked")

        # --- m02：四个环节结果全部服务端留痕；只有可归入七元的候选入主题知识账 ----
        results = {
            stage: self.client.post("/api/m02/stage", json={"stage": stage, "payload": {}, "use_sample": True}).json()
            for stage in ("formal", "content", "relation", "ontology")
        }
        for value in results.values():
            value["source"] = "model"
            value["model"] = "unit-test-model"
        imported_k = self.client.post(f"/api/dke/projects/{pid}/import/m02", json={"results": results})
        self.assertEqual(imported_k.status_code, 200, imported_k.text)
        ik = imported_k.json()
        self.assertEqual(ik["runs_saved"], 4)
        self.assertEqual(ik["knowledge_created"], 4)
        self.assertEqual(ik["by_element"], {"对象系统": 2, "目标约束": 1, "主动系统": 1})
        repeat = self.client.post(f"/api/dke/projects/{pid}/import/m02", json={"results": results}).json()
        self.assertEqual(repeat["runs_saved"], 0)
        self.assertEqual(repeat["duplicate_runs"], 4)
        self.assertEqual(repeat["knowledge_created"], 0)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(len(detail["runs"]), 5)  # 1 次 m01 + 4 个 m02 环节
        self.assertEqual(len(detail["knowledge"]), 4)
        self.assertEqual(detail["readiness"]["object"]["theme_progress"], 0)
        for item in detail["knowledge"]:
            reviewed = self.client.patch(f"/api/dke/knowledge/{item['id']}", json={"status": "verified"})
            self.assertEqual(reviewed.status_code, 200)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(detail["readiness"]["object"]["theme_covered"], ["主动系统", "对象系统", "目标约束"])
        self.assertEqual(detail["readiness"]["object"]["theme_progress"], round(100 * 3 / 7))
        self.assertEqual(len(detail["readiness"]["object"]["theme_missing"]), 4)

        # 样本只可待审，不可通过核验接口绕过来源约束。
        # 缺失的四个七元要素通过手工登记（带来源依据）补齐；这是真实可操作路径。
        for element in list(detail["readiness"]["object"]["theme_missing"]):
            added = self.client.post(
                f"/api/dke/projects/{pid}/knowledge",
                json={"element": element, "label": f"测试知识 · {element}", "summary": "自动化测试中的手工登记路径", "evidence": "来源依据示例：由测试用例登记，用于验证模型完整性。"},
            )
            self.assertEqual(added.status_code, 201, added.text)
            reviewed = self.client.patch(f"/api/dke/knowledge/{added.json()['id']}", json={"status": "verified"})
            self.assertEqual(reviewed.status_code, 200)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertEqual(len(detail["readiness"]["object"]["theme_covered"]), 7)
        self.assertTrue(detail["readiness"]["object"]["theme_gate"])
        self.assertFalse(detail["readiness"]["object"]["library_gate"])
        self.assertFalse(detail["readiness"]["formal_ready"])

        # --- 主体账：能力证据、数字人绑定、自然人四项覆盖 -------------------------
        nat_empty = self.client.post(f"/api/dke/projects/{pid}/actors", json={"kind": "natural", "name": "能力为空负责人", "role": "领域知识工程师", "capabilities": []}).json()
        self.assertEqual(self.client.patch(f"/api/dke/actors/{nat_empty['id']}", json={"status": "verified"}).status_code, 409)
        nat = self.client.post(f"/api/dke/projects/{pid}/actors", json={"kind": "natural", "name": "测试工程师", "role": "领域知识工程师", "capabilities": ["需求还原", "情报整编", "知识萃取", "逻辑呈现"], "credential": "自动化测试认证记录"}).json()
        self.assertEqual(nat["status"], "pending")
        self.assertEqual(self.client.patch(f"/api/dke/actors/{nat['id']}", json={"status": "verified"}).status_code, 200)
        digital_no_bind = self.client.post(f"/api/dke/projects/{pid}/actors", json={"kind": "digital", "name": "未绑定数字角色", "role": "数字标引助手"}).json()
        self.assertEqual(self.client.patch(f"/api/dke/actors/{digital_no_bind['id']}", json={"status": "verified"}).status_code, 409)
        digital = self.client.post(f"/api/dke/projects/{pid}/actors", json={"kind": "digital", "name": "数字标引助手 v1", "role": "数字知识萃取师", "capabilities": ["知识萃取"], "credential": "测试模型 v1；绑定 SWM 词表版本与项目快照；只读资源权限；人工复核：测试工程师。"}).json()
        self.assertEqual(self.client.patch(f"/api/dke/actors/{digital['id']}", json={"status": "verified"}).status_code, 200)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertTrue(detail["readiness"]["subject"]["ready"])
        self.assertEqual(detail["readiness"]["subject"]["natural_verified"], 1)
        self.assertEqual(detail["readiness"]["subject"]["digital_verified"], 1)
        self.assertEqual(detail["readiness"]["subject"]["capabilities_missing"], [])

        # --- 仍缺：法律法规库没有已核验资源；不能放行 ----------------------------
        before = self.client.post(f"/api/dke/projects/{pid}/snapshots", json={"created_by": "测试负责人"})
        self.assertEqual(before.status_code, 409)
        self.assertIn("法律法规库", before.json()["detail"])
        added_law = self.client.post(
            f"/api/dke/projects/{pid}/resources",
            json={"library_code": "laws", "title": "测试用法律法规资源条目（占位标题，非真实法规）", "publisher": "自动化测试", "published_at": "2026-01-01", "genre": "法律", "summary": "仅用于验证登记与门禁路径。", "origin": "open", "source_url": "https://example.gov.cn/test-law"},
        )
        self.assertEqual(added_law.status_code, 201)
        self.assertEqual(added_law.json()["status"], "pending")
        law_id = added_law.json()["id"]
        self.assertEqual(self.client.patch(f"/api/dke/resources/{law_id}", json={"status": "verified"}).status_code, 200)
        detail = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertTrue(detail["readiness"]["formal_ready"])
        self.assertEqual(detail["readiness"]["state"]["code"], "ready_to_release")
        self.assertEqual(detail["readiness"]["blockers"], [])
        self.assertEqual(detail["readiness"]["object"]["verified_resources"], 3)

        # --- 批准并冻结不可变基线快照 -------------------------------------------
        snapshot_response = self.client.post(f"/api/dke/projects/{pid}/snapshots", json={"created_by": "测试负责人", "note": "自动化测试通过两轴门禁"})
        self.assertEqual(snapshot_response.status_code, 201, snapshot_response.text)
        snap = snapshot_response.json()
        self.assertEqual(len(snap["digest"]), 64)
        final = self.client.get(f"/api/dke/projects/{pid}").json()
        self.assertTrue(final["readiness"]["released"])
        self.assertEqual(final["readiness"]["state"]["code"], "released")
        self.assertEqual(final["readiness"]["snapshot"]["id"], snap["id"])
        summary = final["readiness"]["snapshot"]["summary"]
        self.assertEqual(len(summary["resources"]), 3)
        self.assertTrue(all(item["status"] == "verified" for item in summary["resources"]))
        self.assertEqual(len(summary["actors"]), 2)
        self.assertEqual(len(summary["knowledge"]), 8)

        page = self.client.get(f"/dke?project={pid}")
        self.assertEqual(page.status_code, 200)
        for text in ["端到端就绪测试", "已放行", "基线快照", "已冻结", "SHA-256", "自动化测试通过两轴门禁"]:
            self.assertIn(text, page.text)
        library = self.client.get(f"/dke/library?project={pid}")
        self.assertEqual(library.status_code, 200)
        self.assertIn("端到端就绪测试", library.text)
        self.assertIn("项目客体账", library.text)


if __name__ == "__main__":
    unittest.main()
