"""SWM 本体库视频教程：入口只在 SWM 本体工作台出现，静态视频/封面可访问。"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest


_TEST_DIR = tempfile.mkdtemp(prefix="swm-ontology-tutorial-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-tutorial-test.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class OntologyTutorialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def test_workbench_renders_video_entry_and_player(self) -> None:
        response = self.client.get("/module/swm-ontology")
        self.assertEqual(response.status_code, 200)
        html = response.text
        self.assertIn('id="ga-tutorial-open"', html)
        self.assertIn("查看本体库怎么使用", html)
        self.assertIn('data-ga-tutorial-open', html)
        self.assertIn('aria-controls="ga-tutorial-modal"', html)
        self.assertIn('id="ga-tutorial-modal"', html)
        self.assertIn('id="ga-tutorial-video"', html)
        self.assertIn('<source src="http://testserver/static/video/ontology-tutorial.mp4" type="video/mp4">', html)
        self.assertIn('poster="http://testserver/static/video/ontology-tutorial-poster.jpg"', html)
        self.assertIn('id="ga-preset-list"', html)
        self.assertIn("css/ontology-tutorial.css", html)
        self.assertIn("js/ontology-tutorial.js", html)
        # 九个章节按钮占位在模板中，最终时间点由录屏时间线回填。
        self.assertEqual(html.count("data-ga-tutorial-seek="), 9)
        for chapter in ["建库与总览", "关系与数据属性", "公理与库设置", "Skill 审阅批注", "修订双检与交付"]:
            self.assertIn(chapter, html)

    def test_tutorial_stays_scoped_to_ontology_workbench(self) -> None:
        for path in ("/", "/skills", "/settings"):
            response = self.client.get(path, follow_redirects=True)
            self.assertEqual(response.status_code, 200, path)
            self.assertNotIn("ga-tutorial-open", response.text, path)
            self.assertNotIn("ontology-tutorial.js", response.text, path)

    def test_static_video_assets_are_served(self) -> None:
        for path, content_type, minimum in (
            ("/static/video/ontology-tutorial.mp4", "video/mp4", 200_000),
            ("/static/video/ontology-tutorial-poster.jpg", "image/jpeg", 10_000),
            ("/static/js/ontology-tutorial.js", "javascript", 1_000),
            ("/static/css/ontology-tutorial.css", "text/css", 1_000),
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(content_type, response.headers.get("content-type", ""), path)
            self.assertGreater(len(response.content), minimum, path)

    def test_player_script_plays_on_open_and_is_keyboard_accessible(self) -> None:
        source = self.client.get("/static/js/ontology-tutorial.js").text
        for token in ("video.play()", "video.pause()", "data-ga-tutorial-seek", "Escape", "lastFocus", "focusableItems"):
            self.assertIn(token, source)


if __name__ == "__main__":
    unittest.main()
