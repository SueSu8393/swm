# 模块页面模板目录

本目录用于存放各模块的自定义页面模板，文件名必须为 `<code>.html`。

- 已存在对应模板时，`/module/<code>` 会自动渲染该模板；
- 不存在时，回退到 `app/templates/placeholder.html` 占位页；
- 可用 `python scripts/new_page.py <code>` 快速生成空白模板；
- 无需修改路由或数据库。

示例：

```powershell
python scripts/new_page.py ontology-tool
# 生成 app/templates/modules/ontology-tool.html
```

模板上下文：`module`、`group`、`siblings`、`prev_module`、`next_module`、`stats`、`site`、`request`。

详细说明见 `docs/开发文档.md`。
