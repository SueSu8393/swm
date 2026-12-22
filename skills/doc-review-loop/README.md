# doc-review-loop · SWM 适配包

本目录来自用户提供的 `C:\Users\einst\Desktop\doc-review-loop` Skill：

- `SKILL.md`、`references/`、`scripts/`、`assets/` 为原技能文件，原样内嵌，未改一字。
- `skill.json` 是 SWM 平台的内置 Skill 清单（不是原技能文件），定义四阶段：解析渲染 → 批注 → 修订 → 双检交付，供 `/module/skills` 与公共 SWM 智能体读取。
- 实际 SWM 本体建模适配代码在 `app/services/ontology_review.py`、`app/routers/ontology_review.py`、`app/services/global_agent.py`、`app/static/js/ontology-skill.js` 与 `app/static/css/ontology-skill.css`。
- 审阅交付时服务端真实运行本目录 `scripts/check_coverage.py`；原文档审阅用的是原脚本处理 docx/xlsx/md，SWM 适配保留脚本原逻辑，输入是本体审阅批注与修订台账的同一契约。

使用入口只有一个：<http://127.0.0.1:8006/module/swm-ontology> 右下角的公共 **SWM 智能体**。直接说「用 doc-review-loop 审阅当前本体」「开始逐条修订并双检」「补充批注：…」；技能回答会在同一个智能体面板里按建模审阅模板显示。

详见 [SWM 实施与验收说明](../../docs/doc-review-loop本体建模审阅.md)。
