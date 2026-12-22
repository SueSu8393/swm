"""金智维应用智能体原生平台 · FastAPI 应用入口。"""

from __future__ import annotations

import logging
import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .config import ONTOLOGY_DIR, STATIC_DIR, settings
from .routers import (
    agent as agent_router,
    api,
    design,
    dke,
    info_entity,
    info_ontology,
    m01,
    m02,
    m03,
    m04,
    m05,
    m06,
    m07,
    m08,
    ontology,
    ontology_agent,
    ontology_review,
    pages,
    settings as settings_router,
    skills as skills_router,
)
from .services import design_studio, design_workbench, dke_readiness, skills
from .templating import templates

logger = logging.getLogger("swm")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    result = db.seed_db()
    logger.info("SQLite 初始化完成：%s（%s 个分组 / %s 个模块）", settings.db_path, result["groups"], result["modules"])
    if dke_readiness.seed_demo_project():
        logger.info("初始化就绪：已写入示例试点项目（不含任何伪造证据）")
    if design_workbench.seed_demo():
        logger.info("产品设计工作台：已写入演示样例与评审台账（全部为虚构示例）")
    seeded_skills = skills.seed_builtin()
    if seeded_skills:
        logger.info("Skill 管理：已载入 %s 个内置 Skill（产品设计 / 本体建模审阅闭环）", seeded_skills)
    if design_studio.seed_demo():
        logger.info("Skill 设计工作区：已写入示例设计（对公信贷贷后风险监测，虚构示例）")
    yield
    logger.info("服务已停止")


app = FastAPI(
    title=settings.name,
    description=settings.subtitle,
    version=settings.version,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1024)
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET"],
        allow_headers=["*"],
    )

ONTOLOGY_DIR.mkdir(parents=True, exist_ok=True)
mimetypes.add_type("application/rdf+xml", ".owl")
mimetypes.add_type("text/turtle", ".ttl")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
# 由 scripts/build_swm_ontology.py 生成的本体文件：/ontology/swm-social-world.owl 等
app.mount("/ontology", StaticFiles(directory=str(ONTOLOGY_DIR)), name="ontology")

app.include_router(api.router)
app.include_router(settings_router.router)
app.include_router(skills_router.router)
app.include_router(agent_router.router)
app.include_router(design.router)
app.include_router(dke.router)
app.include_router(m01.router)
app.include_router(m02.router)
app.include_router(m03.router)
app.include_router(m04.router)
app.include_router(m05.router)
app.include_router(m06.router)
app.include_router(m07.router)
app.include_router(m08.router)
app.include_router(ontology_agent.router)
app.include_router(ontology_review.router)
app.include_router(ontology.router)
app.include_router(info_entity.router)
app.include_router(info_ontology.router)
app.include_router(pages.router)


@app.middleware("http")
async def track_and_harden(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path

    # 仅记录 HTML 页面访问，静态资源、API 与挂载的 OWL 文件不落库
    if (
        request.method == "GET"
        and response.status_code < 400
        and not path.startswith(("/static", "/api", "/ontology"))
        and path != "/favicon.ico"
    ):
        module_code = path[len("/module/"):].strip("/") if path.startswith("/module/") else None
        db.log_visit(
            path=path,
            module_code=module_code or None,
            referer=request.headers.get("referer"),
            user_agent=request.headers.get("user-agent"),
        )

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    if exc.status_code == 404:
        return templates.TemplateResponse(
            request,
            "404.html",
            {
                "request": request,
                "page": "404",
                "active": "",
                "message": exc.detail,
                "stats": db.get_stats(),
            },
            status_code=404,
        )

    return HTMLResponse(
        f"<h1>{exc.status_code}</h1><p>{exc.detail}</p>",
        status_code=exc.status_code,
    )


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
