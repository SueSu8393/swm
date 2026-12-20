"""页面路由：首页、模块占位页、站点地图。

模块页支持“模板覆盖”：
    如果 app/templates/modules/<code>.html 存在，则优先渲染该模板；
    否则渲染统一的 placeholder.html 空白页。
这样后续开发某个页面时，只需新增一个模板文件，无需改路由。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import TemplateNotFound

from .. import content, db
from ..services import (
    design_workbench,
    dke_readiness,
    llm,
    ontology_artifacts,
    vocabulary,
)
from ..templating import templates

router = APIRouter()

HOME_SECTIONS = ("production", "commerce", "methods", "data", "kingsware", "foundation")


def _grouped_modules() -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {key: [] for key in HOME_SECTIONS}
    for module in db.list_modules():
        grouped.setdefault(module["group_key"], []).append(module)
    return grouped


@router.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    grouped = _grouped_modules()
    groups = db.group_map()

    ring = content.build_ring(grouped["methods"])
    stats = db.get_stats()
    project = content.project_snapshot()

    context = {
        "request": request,
        "page": "home",
        "active": "/",
        "groups": groups,
        "group_list": db.list_groups(),
        "production": grouped["production"],
        "commerce": grouped["commerce"],
        "methods": grouped["methods"],
        "data_modules": grouped["data"],
        "kingsware": grouped["kingsware"],
        "foundation": grouped["foundation"],
        "ring": ring,
        "stats": stats,
        "project": project,
        "copy": content.HOME_COPY,
        "dke_overview": dke_readiness.get_overview(),
    }
    return templates.TemplateResponse(request, "index.html", context)


def _dke_page_context(request: Request, view: str, project_id: str | None) -> dict:
    overview = dke_readiness.get_overview()
    projects = overview["projects"]
    current = None
    if project_id:
        current = next((item for item in projects if item["id"] == project_id), None)
        if current is None:
            raise HTTPException(status_code=404, detail="初始化项目不存在")
    elif projects:
        current = overview["featured"] or projects[0]
    detail = dke_readiness.get_project_detail(current["id"]) if current else None
    return {
        "request": request,
        "page": "dke",
        "view": view,
        "active": "/dke",
        "overview": overview,
        "projects": projects,
        "current": current,
        "detail": detail,
        "catalog": dke_readiness.catalog_payload(),
        "library_items": dke_readiness.library_view(detail),
    }


@router.get("/dke", response_class=HTMLResponse)
def dke_workspace(request: Request, project: str | None = None) -> HTMLResponse:
    context = _dke_page_context(request, "workspace", project)
    return templates.TemplateResponse(request, "dke.html", context)


@router.get("/dke/library", response_class=HTMLResponse)
def dke_library(request: Request, project: str | None = None) -> HTMLResponse:
    context = _dke_page_context(request, "library", project)
    return templates.TemplateResponse(request, "dke.html", context)


@router.get("/module/{code}", response_class=HTMLResponse)
def module_page(request: Request, code: str) -> HTMLResponse:
    module = db.get_module(code)
    if not module:
        raise HTTPException(status_code=404, detail="模块不存在")

    group = db.group_map().get(module["group_key"], {})
    siblings = db.list_modules(module["group_key"])

    context = {
        "request": request,
        "page": "module",
        "active": "",
        "module": module,
        "group": group,
        "siblings": siblings,
        "stats": db.get_stats(),
    }

    if module["code"] == "info-ontology":
        try:
            context["vocab"] = vocabulary.summary()
        except vocabulary.VocabularyNotReady:
            context["vocab"] = None

    if module["code"] == "swm-ontology":
        context["ontology_mount"] = ontology_artifacts.page_context()

    if module["code"] == "design":
        context["design_guide"] = design_workbench.guide_summary()

    custom_template = f"modules/{module['code']}.html"
    try:
        templates.env.get_template(custom_template)
        template_name = custom_template
    except TemplateNotFound:
        template_name = "placeholder.html"

    return templates.TemplateResponse(request, template_name, context)


@router.get("/sitemap", response_class=HTMLResponse)
def sitemap(request: Request) -> HTMLResponse:
    groups = db.list_groups()
    grouped: dict[str, list[dict]] = {group["key"]: [] for group in groups}
    for module in db.list_modules():
        grouped.setdefault(module["group_key"], []).append(module)

    return templates.TemplateResponse(
        request,
        "sitemap.html",
        {
            "request": request,
            "page": "sitemap",
            "active": "/sitemap",
            "groups": groups,
            "grouped": grouped,
            "stats": db.get_stats(),
        },
    )


@router.get("/settings", response_class=HTMLResponse)
@router.get("/settings/llm", response_class=HTMLResponse, include_in_schema=False)
def settings_page(request: Request) -> HTMLResponse:
    """大模型接入设置页；配置内容由 /api/settings/llm 异步读取。"""

    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "request": request,
            "page": "settings",
            "active": "/settings",
            "llm_presets": llm.public_presets(),
            "stats": db.get_stats(),
        },
    )


@router.get("/architecture", include_in_schema=False)
def architecture_redirect() -> RedirectResponse:
    return RedirectResponse("/module/platform-architecture", status_code=307)


@router.get("/skills", include_in_schema=False)
def skills_redirect() -> RedirectResponse:
    return RedirectResponse("/module/skills", status_code=307)


@router.get("/swm", include_in_schema=False)
def swm_redirect() -> RedirectResponse:
    return RedirectResponse("/module/swm-ontology", status_code=307)
