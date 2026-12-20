"""本体工作台 API：列表、读取、保存、导入导出、分析与重置。"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..services import ontology as ontology_service

router = APIRouter(prefix="/api/ontology", tags=["ontology"])


class CreateRequest(BaseModel):
    name: str = Field(default="新建本体库", max_length=120)
    iri: str = Field(default="", max_length=500)
    prefix: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=4000)
    template: str = Field(default="blank", pattern="^(blank|copy)$")
    source_id: str = Field(default="", max_length=200)


class SaveRequest(BaseModel):
    ontology: dict[str, Any]


class AnalyzeRequest(BaseModel):
    ontology: dict[str, Any]


class ImportRequest(BaseModel):
    content: str
    filename: str = Field(default="", max_length=300)
    format: str = Field(default="auto", max_length=20)
    ontology_id: str | None = Field(default=None, max_length=200)


def _not_found(ontology_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"本体 {ontology_id} 不存在")


@router.get("/list", summary="本体列表")
def list_ontologies() -> dict[str, Any]:
    return ontology_service.overview()


@router.post("/create", summary="新建本体库")
def create_ontology(payload: CreateRequest) -> dict[str, Any]:
    try:
        return ontology_service.create_ontology(
            name=payload.name,
            iri=payload.iri,
            prefix=payload.prefix,
            description=payload.description,
            template=payload.template,
            source_id=payload.source_id,
        )
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/import", summary="导入 OWL / RDF / JSON")
def import_ontology(payload: ImportRequest) -> dict[str, Any]:
    if len(payload.content.encode("utf-8")) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="导入文件超过 8MB 限制")
    target = payload.ontology_id or ""
    try:
        return ontology_service.import_ontology(
            content=payload.content,
            filename=payload.filename,
            fmt=payload.format,
            target_id=target,
        )
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyze", summary="分析草稿本体（不落库）")
def analyze_ontology(payload: AnalyzeRequest) -> dict[str, Any]:
    return ontology_service.analyze(payload.ontology)


@router.get("/{ontology_id}/export", summary="导出本体")
def export_ontology(
    ontology_id: str,
    format: str = Query(default="rdfxml", description="rdfxml / turtle / json"),
) -> Response:
    try:
        content, media_type, filename = ontology_service.export_ontology(ontology_id, format)
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    disposition = f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": disposition, "Cache-Control": "no-store"},
    )


@router.get("/{ontology_id}", summary="本体详情")
def get_ontology(ontology_id: str) -> dict[str, Any]:
    result = ontology_service.get_ontology(ontology_id)
    if not result:
        raise _not_found(ontology_id)
    return result


@router.put("/{ontology_id}", summary="保存本体")
def save_ontology(ontology_id: str, payload: SaveRequest) -> dict[str, Any]:
    try:
        return ontology_service.save_ontology(ontology_id, payload.ontology)
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{ontology_id}", summary="删除本体")
def delete_ontology(ontology_id: str) -> dict[str, Any]:
    try:
        ontology_service.delete_ontology(ontology_id)
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "id": ontology_id}


@router.post("/{ontology_id}/reset", summary="重置内置示例本体")
def reset_ontology(ontology_id: str) -> dict[str, Any]:
    try:
        return ontology_service.reset_ontology(ontology_id)
    except KeyError as exc:
        raise _not_found(str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
