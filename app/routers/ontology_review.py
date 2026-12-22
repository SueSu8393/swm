"""doc-review-loop × SWM 本体建模审阅 API。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import ontology_review

router = APIRouter(prefix="/api/ontology/review", tags=["ontology · doc-review-loop"])


class StartReviewRequest(BaseModel):
    ontology_id: str = Field(min_length=1, max_length=200)


class AnnotationCreate(BaseModel):
    type: str = Field(default="revise", max_length=20)
    block: str = Field(default="__ALL__", max_length=30)
    quote: str = Field(default="", max_length=600)
    requirement: str = Field(min_length=1, max_length=1500)


class AnnotationPatch(BaseModel):
    type: str | None = Field(default=None, max_length=20)
    requirement: str | None = Field(default=None, max_length=1500)


def _raise(exc: Exception) -> None:
    if isinstance(exc, ontology_review.ReviewError):
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=f"本体库 {exc.args[0] if exc.args else ''} 不存在") from exc
    raise exc


@router.get("/status", summary="Skill 启用状态、当前建模就绪度与最近交付")
def review_status(ontology_id: str | None = None) -> dict[str, Any]:
    try:
        return ontology_review.status(ontology_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/sessions", status_code=201, summary="用 doc-review-loop 解析当前本体并开始新一轮审阅")
def start_review(body: StartReviewRequest) -> dict[str, Any]:
    try:
        return ontology_review.start_session(body.ontology_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/sessions/{session_id}", summary="读取一轮审阅的建模稿、批注与双检结果")
def get_review(session_id: str) -> dict[str, Any]:
    try:
        return ontology_review._public(ontology_review.get_session(session_id))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/sessions/{session_id}/annotations", status_code=201, summary="新增一条批注（选句 / 整段 / 整篇）")
def add_review_annotation(session_id: str, body: AnnotationCreate) -> dict[str, Any]:
    try:
        return ontology_review.add_annotation(session_id, body.model_dump())
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.patch("/sessions/{session_id}/annotations/{annotation_id}", summary="修改本轮批注的类型或要求")
def patch_review_annotation(session_id: str, annotation_id: int, body: AnnotationPatch) -> dict[str, Any]:
    try:
        return ontology_review.update_annotation(session_id, annotation_id, body.model_dump(exclude_unset=True))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.delete("/sessions/{session_id}/annotations/{annotation_id}", summary="移除一条批注（预检建议也可移除）")
def delete_review_annotation(session_id: str, annotation_id: int) -> dict[str, Any]:
    try:
        return ontology_review.delete_annotation(session_id, annotation_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/sessions/{session_id}/revise", summary="逐条修订 → 双检 → 不合格返工 → 合格才交付修订副本")
def revise_review(session_id: str) -> dict[str, Any]:
    try:
        return ontology_review.revise_session(session_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")
