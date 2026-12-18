"""为指定模块生成空白页面模板。

用法：
    python scripts/new_page.py m01
    python scripts/new_page.py ontology-tool --force

生成文件：app/templates/modules/<code>.html
路由无需修改：/module/<code> 会自动优先渲染该模板。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import content  # noqa: E402

TEMPLATE = """{{% extends "base.html" %}}
{{% block title %}}{{{{ module.title }}}} · {{{{ site.name }}}}{{% endblock %}}
{{% block body_class %}}page-module{{% endblock %}}

{{% block styles %}}
<link rel="stylesheet" href="{{{{ url_for('static', path='css/page.css') }}}}">
{{% endblock %}}

{{% block main %}}
<main id="main" class="module-page">
  <nav class="crumbs" aria-label="面包屑">
    <a href="/">首页</a>
    <span class="crumbs__sep">/</span>
    <a href="/sitemap">{group_name}</a>
    <span class="crumbs__sep">/</span>
    <span class="crumbs__current" aria-current="page">{{{{ module.title }}}}</span>
  </nav>

  <header class="module-head panel reveal">
    <span class="module-head__mark">{{{{ module.meta.phase or '··' }}}}</span>
    <div class="module-head__copy">
      <p class="eyebrow">{group_en} · {group_name}</p>
      <h1 class="module-head__title">{{{{ module.title }}}}</h1>
      <p class="module-head__en">{{{{ module.en_title }}}}</p>
      <p class="module-head__desc">{{{{ module.description }}}}</p>
    </div>
  </header>

  <!-- ===================================================================
       在这里开发模块页面内容。
       可用上下文：module / group / siblings / prev_module / next_module / stats
       数据接口：GET /api/modules/{code}
       =================================================================== -->
  <section class="panel blank-panel reveal" style="margin-top:22px">
    <div class="blank-panel__stage" style="min-height:520px">
      <div class="blank-panel__grid" aria-hidden="true"></div>
      <div class="blank-panel__center">
        <p class="eyebrow">TODO · {code}</p>
        <h2 class="blank-panel__title">{{{{ module.title }}}} · 页面开发中</h2>
        <p class="blank-panel__text">在此处编写业务内容，样式可复用 theme.css / page.css 中的设计令牌与组件。</p>
      </div>
    </div>
  </section>
</main>
{{% endblock %}}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="生成模块空白页面模板")
    parser.add_argument("code", help="模块编码，例如 m01 / design / reach")
    parser.add_argument("--force", action="store_true", help="覆盖已存在的模板")
    args = parser.parse_args()

    module = next((item for item in content.MODULES if item["code"] == args.code), None)
    if not module:
        print(f"未找到模块：{args.code}")
        print("可用模块：", ", ".join(item["code"] for item in content.MODULES))
        return 1

    group = next((item for item in content.GROUPS if item["key"] == module["group_key"]), {})
    target = BASE_DIR / "app" / "templates" / "modules" / f"{args.code}.html"
    if target.exists() and not args.force:
        print(f"模板已存在：{target.relative_to(BASE_DIR)}（使用 --force 覆盖）")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        TEMPLATE.format(
            code=args.code,
            group_name=group.get("name", ""),
            group_en=group.get("en_name", ""),
        ),
        encoding="utf-8",
    )
    print(f"已生成：{target.relative_to(BASE_DIR)}")
    print(f"访问：http://127.0.0.1:8000/module/{args.code}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
