"""信息实体库 API：数据集元信息、树、节点、检索、明细表与层级链。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from ..services import info_entity

router = APIRouter(prefix="/api/info-entity", tags=["info-entity · 信息实体库"])


def _guard(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail="记录不存在")
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=503, detail=str(exc))


@router.get("/meta", summary="信息实体库数据集总览")
def read_meta() -> dict[str, Any]:
    try:
        return info_entity.meta()
    except info_entity.InfoEntityError as exc:
        raise _guard(exc) from exc


@router.get("/tree/{key}", summary="读取树形数据集的完整节点数组")
def read_tree(key: str) -> dict[str, Any]:
    try:
        return info_entity.tree(key)
    except (info_entity.InfoEntityError, KeyError, ValueError) as exc:
        raise _guard(exc) from exc


@router.get("/node/{key}/{node_id}", summary="读取树节点详情与祖先链")
def read_node(key: str, node_id: str) -> dict[str, Any]:
    try:
        return info_entity.node(key, node_id)
    except (info_entity.InfoEntityError, KeyError, ValueError) as exc:
        raise _guard(exc) from exc


@router.get("/search/dictionary", summary="按名称、备注或定义检索词典")
def search_dictionary(q: str = Query(default="", max_length=80), limit: int = Query(default=60, ge=1, le=200)) -> dict[str, Any]:
    try:
        return info_entity.search_dictionary(q, limit)
    except info_entity.InfoEntityError as exc:
        raise _guard(exc) from exc


@router.get("/rows/{key}", summary="分页读取明细表")
def read_rows(
    key: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=10, le=200),
    q: str = Query(default="", max_length=120),
) -> dict[str, Any]:
    dataset = info_entity.DATASETS_BY_KEY.get(key)
    if not dataset or dataset["mode"] != "table":
        raise HTTPException(status_code=404, detail="明细表不存在")
    filters = {config["key"]: request.query_params.get(config["key"], "") for config in dataset.get("filters", [])}
    try:
        return info_entity.rows(key, page=page, page_size=page_size, query=q, filters=filters)
    except (info_entity.InfoEntityError, KeyError, ValueError) as exc:
        raise _guard(exc) from exc


@router.get("/hierarchy", summary="读取政府侧与市场侧层级链")
def read_hierarchy() -> dict[str, Any]:
    try:
        return info_entity.hierarchy()
    except info_entity.InfoEntityError as exc:
        raise _guard(exc) from exc


@router.get("/health", summary="信息实体库健康检查")
def read_health() -> dict[str, Any]:
    try:
        return info_entity.health()
    except info_entity.InfoEntityError as exc:
        raise _guard(exc) from exc
