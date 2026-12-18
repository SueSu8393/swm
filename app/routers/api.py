"""JSON API：为首页交互面板与后续前端开发提供数据接口。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from .. import db
from ..config import settings

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health", summary="健康检查")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.name,
        "version": settings.version,
        "database": str(settings.db_path),
    }


@router.get("/groups", summary="全部分组")
def groups() -> dict:
    return {"items": db.list_groups()}


@router.get("/modules", summary="模块列表（可按分组过滤）")
def modules(group: str | None = Query(default=None, description="分组 key，如 production / methods")) -> dict:
    items = db.list_modules(group)
    return {"total": len(items), "items": items}


@router.get("/modules/{code}", summary="单个模块详情")
def module_detail(code: str) -> dict:
    module = db.get_module(code)
    if not module:
        raise HTTPException(status_code=404, detail=f"模块 {code} 不存在")
    return module


@router.get("/stats", summary="平台统计")
def stats() -> dict:
    return db.get_stats()
