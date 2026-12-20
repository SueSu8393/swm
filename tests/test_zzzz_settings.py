"""系统设置：大模型接入页、共享配置 API 与连通性诊断。

放在测试集合末尾，避免配置写入影响前面依赖默认模型设置的冒烟用例。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

_TEST_DIR = tempfile.mkdtemp(prefix="swm-settings-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-settings.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services import llm

_MANAGED_PREFIXES = ("llm.", "ontology_agent.")
_SECRET = "sk-settings-test-secret-0123456789"


class LLMSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._original = dict(db.get_settings())
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._clear_managed()
        restore = {
            key: value
            for key, value in cls._original.items()
            if key.startswith(_MANAGED_PREFIXES) and value
        }
        db.set_settings(restore)
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    @classmethod
    def _clear_managed(cls) -> None:
        db.set_settings(
            {
                key: ""
                for key in db.get_settings()
                if key.startswith(_MANAGED_PREFIXES)
            }
        )

    def setUp(self) -> None:
        self._clear_managed()

    def _save(self, **overrides):
        payload = {
            "provider": "deepseek",
            "base_url": "https://api.example.test/v1",
            "model": "demo-chat",
            "api_key": _SECRET,
            "temperature": 0.4,
            "max_tokens": 2048,
        }
        payload.update(overrides)
        return self.client.put("/api/settings/llm", json=payload)

    def test_01_page_and_navigation_are_integrated(self) -> None:
        for path in ("/settings", "/settings/llm"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.text
                for marker in (
                    "模型设置",
                    "接入配置",
                    "API Base URL",
                    "API Key",
                    "只写不读",
                    "服务商",
                    "DeepSeek",
                    "通义千问",
                    "Ollama 本地",
                    "保存配置",
                    "测试连接",
                    "生效范围",
                    "settings.css",
                    "settings.js",
                ):
                    self.assertIn(marker, html)
                self.assertNotIn(_SECRET, html)

        home = self.client.get("/")
        self.assertIn('href="/settings"', home.text)
        self.assertIn("模型设置", home.text)
        settings_html = self.client.get("/settings").text
        self.assertIn('href="/settings" aria-current="page"', settings_html)
        for asset in ("/static/css/settings.css", "/static/js/settings.js"):
            self.assertEqual(self.client.get(asset).status_code, 200)

        agent_meta = self.client.get("/api/agent/meta", params={"path": "/settings"}).json()
        self.assertEqual(agent_meta["module"]["key"], "settings")
        self.assertEqual(agent_meta["module"]["title"], "模型设置")
        self.assertIn("API Key", agent_meta["module"]["welcome"])
        self.assertTrue(any("测试" in item for item in agent_meta["module"]["presets"]))

    def test_02_public_config_never_returns_raw_key(self) -> None:
        initial = self.client.get("/api/settings/llm")
        self.assertEqual(initial.status_code, 200)
        data = initial.json()
        self.assertNotIn("api_key", data)
        self.assertFalse(data["configured"])
        self.assertEqual(
            [item["id"] for item in data["applications"]],
            ["methods", "global_agent", "ontology_agent"],
        )
        self.assertEqual(len(data["presets"]), 7)
        self.assertEqual(data["presets"][0]["id"], "deepseek")
        self.assertTrue(all("models" in preset for preset in data["presets"]))

        saved = self._save()
        self.assertEqual(saved.status_code, 200)
        body = saved.json()
        self.assertTrue(body["configured"])
        self.assertTrue(body["has_key"])
        self.assertEqual(body["key_hint"], "sk-••••••6789")
        self.assertNotIn(_SECRET, saved.text)
        self.assertNotIn("api_key", body)
        public = self.client.get("/api/settings/llm")
        self.assertNotIn(_SECRET, public.text)
        self.assertNotIn("api_key", public.json())

    def test_03_shared_configuration_is_used_by_method_workbenches(self) -> None:
        saved = self._save(
            provider="dashscope",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1/",
            model="qwen-plus",
            temperature=0.6,
            max_tokens=4096,
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        data = saved.json()
        self.assertEqual(data["provider"], "dashscope")
        self.assertEqual(data["label"], "通义千问 · DashScope")
        self.assertEqual(data["base_url"], "https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.assertEqual(data["temperature"], 0.6)
        self.assertEqual(data["max_tokens"], 4096)
        self.assertEqual(data["source"], "database")
        self.assertFalse(data["local"])

        # 旧工作台仍读取同一份 SQLite 配置，无需迁移。
        for endpoint in ("/api/m01/config", "/api/m04/config", "/api/m08/config"):
            legacy = self.client.get(endpoint)
            self.assertEqual(legacy.status_code, 200)
            self.assertEqual(legacy.json()["model"], "qwen-plus")
            self.assertEqual(legacy.json()["provider"], "dashscope")
            self.assertTrue(legacy.json()["has_key"])
            self.assertNotIn(_SECRET, legacy.text)
        self.assertEqual(llm.get_config()["api_key"], _SECRET)
        # 智能体尚无独立配置时，读取到的就是新的共享配置。
        settings = self.client.get("/api/settings/llm").json()
        self.assertFalse(settings["agent_override"])
        self.assertTrue(all(app["shares"] for app in settings["applications"]))
        self.assertEqual(
            [app["status"] for app in settings["applications"]],
            ["direct", "inherits", "inherits"],
        )

    def test_04_blank_key_keeps_value_and_clear_key_removes_it(self) -> None:
        self.assertEqual(self._save().status_code, 200)

        renamed = self.client.put(
            "/api/settings/llm",
            json={"provider": "deepseek", "base_url": "https://api.example.test/v1", "model": "demo-chat-2", "api_key": ""},
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["model"], "demo-chat-2")
        self.assertTrue(renamed.json()["has_key"])
        self.assertEqual(llm.get_config()["api_key"], _SECRET)

        # 不传 api_key 也视为留空保持。
        without_key = self.client.put("/api/settings/llm", json={"model": "demo-chat-3"})
        self.assertEqual(without_key.status_code, 200)
        self.assertTrue(without_key.json()["has_key"])
        self.assertEqual(llm.get_config()["api_key"], _SECRET)

        cleared = self.client.put("/api/settings/llm", json={"clear_key": True})
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["has_key"])
        self.assertFalse(cleared.json()["configured"])
        self.assertEqual(cleared.json()["key_hint"], "")
        self.assertNotIn(_SECRET, cleared.text)
        self.assertEqual(llm.get_config()["api_key"], "")
        self.assertEqual(llm.get_config()["model"], "demo-chat-3")

    def test_05_validation_rejects_bad_values_without_overwriting(self) -> None:
        self.assertEqual(self._save().status_code, 200)
        before = llm.get_config()

        bad_requests = [
            ({"provider": "no-such-provider"}, 400),
            ({"base_url": "ftp://example.test/v1"}, 400),
            ({"base_url": "https://example.test/v1 with space"}, 400),
            ({"model": ""}, 400),
            ({"model": "bad model name"}, 400),
            ({"model": "m" * 121}, 400),
            ({"api_key": "sk-bad key"}, 400),
            ({"api_key": "k" * 401}, 400),
            ({"temperature": 2.1}, 422),
            ({"max_tokens": 8}, 422),
        ]
        for payload, status in bad_requests:
            with self.subTest(payload=payload):
                response = self.client.put("/api/settings/llm", json=payload)
                self.assertEqual(response.status_code, status, response.text)
        after = llm.get_config()
        for field in ("provider", "base_url", "model", "api_key", "temperature", "max_tokens"):
            self.assertEqual(after[field], before[field], field)

    def test_06_local_ollama_works_without_key(self) -> None:
        saved = self._save(
            provider="ollama",
            base_url="http://127.0.0.1:11434/v1",
            model="qwen2.5:7b",
            api_key="",
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        data = saved.json()
        self.assertEqual(data["provider"], "ollama")
        self.assertTrue(data["local"])
        self.assertTrue(data["configured"])
        self.assertFalse(data["has_key"])
        self.assertEqual(data["key_hint"], "")

    def test_07_saved_and_draft_connection_tests(self) -> None:
        self.assertEqual(self._save(provider="ollama", base_url="http://127.0.0.1:11434/v1", model="qwen2.5:7b", api_key="").status_code, 200)

        with mock.patch.object(llm, "_request_chat", return_value="OK") as fake:
            saved_test = self.client.post("/api/settings/llm/test")
        self.assertEqual(saved_test.status_code, 200, saved_test.text)
        self.assertTrue(saved_test.json()["ok"])
        self.assertEqual(saved_test.json()["model"], "qwen2.5:7b")
        self.assertEqual(fake.call_args.args[0]["api_key"], "")

        before = llm.get_config()
        draft_key = "sk-draft-only-secret-key-987654321"
        draft = {
            "provider": "openai",
            "base_url": "https://draft.example.test/v1",
            "model": "draft-model",
            "api_key": draft_key,
            "temperature": 0.2,
            "max_tokens": 1024,
            "clear_key": False,
        }
        with mock.patch.object(llm, "_request_chat", return_value="OK") as fake:
            result = self.client.post("/api/settings/llm/test", json=draft)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["provider"], "openai")
        self.assertEqual(result.json()["base_url"], "https://draft.example.test/v1")
        self.assertEqual(result.json()["model"], "draft-model")
        self.assertNotIn(draft_key, result.text)
        called = fake.call_args.args[0]
        self.assertEqual(called["api_key"], draft_key)
        self.assertEqual(called["model"], "draft-model")
        self.assertEqual(called["temperature"], 0.2)
        self.assertEqual(called["max_tokens"], 1024)

        # 测试草稿不会保存到 SQLite，也不会替换原 Key。
        after = llm.get_config()
        for field in ("provider", "base_url", "model", "api_key", "temperature", "max_tokens"):
            self.assertEqual(after[field], before[field], field)
        self.assertNotIn(draft_key, json.dumps(db.get_settings(), ensure_ascii=False))

        # 草稿也可以显式清除原 Key 后再测试，同样不会写回数据库。
        self.assertEqual(self._save().status_code, 200)
        preview = llm.preview_config({"clear_key": True})
        self.assertEqual(preview["api_key"], "")
        self.assertFalse(preview["configured"])
        self.assertEqual(llm.get_config()["api_key"], _SECRET)

    def test_08_connection_errors_are_readable(self) -> None:
        not_configured = self.client.post("/api/settings/llm/test")
        self.assertEqual(not_configured.status_code, 400)
        self.assertIn("API Key", not_configured.json()["detail"])

        self.assertEqual(self._save().status_code, 200)
        with mock.patch.object(llm, "_request_chat", side_effect=llm.LLMError("模型服务返回 401：invalid api key")):
            failed = self.client.post("/api/settings/llm/test", json={"model": "draft-model", "api_key": "sk-draft-key"})
        self.assertEqual(failed.status_code, 502)
        self.assertIn("401", failed.json()["detail"])
        self.assertNotIn("sk-draft-key", failed.text)

        invalid = self.client.post("/api/settings/llm/test", json={"base_url": "ftp://bad"})
        self.assertEqual(invalid.status_code, 400)

    def test_09_agent_dedicated_config_is_reported_but_never_leaked(self) -> None:
        self.assertEqual(self._save().status_code, 200)
        own_agent_key = "sk-agent-dedicated-secret-556677"
        saved_agent = self.client.put(
            "/api/ontology/agent/config",
            json={"base_url": "https://agent.example.test/v1", "model": "agent-model", "api_key": own_agent_key},
        )
        self.assertEqual(saved_agent.status_code, 200, saved_agent.text)

        settings = self.client.get("/api/settings/llm")
        self.assertEqual(settings.status_code, 200)
        self.assertNotIn(own_agent_key, settings.text)
        self.assertNotIn(_SECRET, settings.text)
        self.assertTrue(settings.json()["agent_override"])
        statuses = {item["id"]: item["status"] for item in settings.json()["applications"]}
        self.assertEqual(statuses["methods"], "direct")
        self.assertEqual(statuses["global_agent"], "override")
        self.assertEqual(statuses["ontology_agent"], "override")

        db.set_settings({"ontology_agent.base_url": "", "ontology_agent.model": "", "ontology_agent.api_key": ""})
        inherited = self.client.get("/api/settings/llm").json()
        self.assertFalse(inherited["agent_override"])
        statuses = {item["id"]: item["status"] for item in inherited["applications"]}
        self.assertEqual(statuses["global_agent"], "inherits")
        self.assertEqual(statuses["ontology_agent"], "inherits")


if __name__ == "__main__":
    unittest.main()
