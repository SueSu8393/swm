"""产品设计工作台（design）API：五阶段底稿、矩阵标定、评审发布与报告导出。"""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..services import design_catalog, design_workbench

router = APIRouter(prefix="/api/design", tags=["design · 产品设计工作台"])


def _call(function: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return function(*args, **kwargs)
    except design_workbench.DesignError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"message": exc.message, "errors": exc.errors}) from exc


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    org_name: str = Field(default="", max_length=120)
    industry: str = Field(default="", max_length=120)
    domain: str = Field(default="", max_length=120)
    task: str = Field(default="", max_length=500)
    owner: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=1000)


class DeliverableUpdate(BaseModel):
    content: dict[str, Any] = Field(default_factory=dict)
    mark_done: bool = False


class MatrixUpdate(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list)


class ReviewCreate(BaseModel):
    phase: Literal["internal", "business", "it"]
    perspective: str = Field(default="", max_length=20)
    reviewer: str = Field(min_length=1, max_length=80)
    department: str = Field(default="", max_length=80)
    comment: str = Field(min_length=1, max_length=2000)


class ReviewUpdate(BaseModel):
    status: Literal["closed", "adopted", "rejected", "open"]
    resolution: str = Field(default="", max_length=3000)


class SignoffRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    department: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=1000)


class DualCompleteRequest(BaseModel):
    note: str = Field(default="", max_length=1000)


class ConfirmationRequest(BaseModel):
    doc_no: str = Field(min_length=1, max_length=80)
    scope: str = Field(min_length=1, max_length=3000)
    signer: str = Field(min_length=1, max_length=80)
    signed_at: str = Field(min_length=10, max_length=10)
    note: str = Field(default="", max_length=1000)


class ReleaseRequest(BaseModel):
    released_by: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=2000)
    reusable_assets: str = Field(min_length=1, max_length=3000)
    handoff_to: str = Field(default="", max_length=80)
    change_control: str = Field(default="", max_length=3000)


class ChangeRequest(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=1, max_length=2000)
    affected: str = Field(default="", max_length=500)
    impact: str = Field(default="", max_length=2000)


@router.get("/catalog", summary="读取设计指南结构化目录（五阶段、50 项工作底稿与交付物表单）")
def catalog() -> dict[str, Any]:
    return design_catalog.public_catalog()


@router.get("/projects", summary="设计项目列表")
def projects() -> dict[str, Any]:
    return {"projects": design_workbench.list_projects(), "guide": design_workbench.guide_summary()}


@router.post("/projects", summary="新建设计项目（空白模板）")
def create_project(body: ProjectCreate) -> dict[str, Any]:
    return _call(design_workbench.create_project, body.model_dump())


@router.get("/projects/{project_id}", summary="读取项目完整工作台状态")
def project_detail(project_id: str) -> dict[str, Any]:
    return _call(design_workbench.get_project_payload, project_id)


@router.put("/projects/{project_id}/deliverables/{item_code}", summary="保存工作底稿；mark_done=true 时执行完整性校验")
def save_deliverable(project_id: str, item_code: str, body: DeliverableUpdate) -> dict[str, Any]:
    return _call(design_workbench.update_deliverable, project_id, item_code, body.content, mark_done=body.mark_done)


@router.post("/projects/{project_id}/matrix", summary="保存 5.1 节点标定并校验业务链路完整性")
def save_matrix(project_id: str, body: MatrixUpdate) -> dict[str, Any]:
    return _call(design_workbench.update_matrix, project_id, body.rows)


@router.post("/projects/{project_id}/report/generate", summary="完成前置底稿后生成设计完整报告（受控完成 5.7.1）")
def generate_report(project_id: str) -> dict[str, Any]:
    return _call(design_workbench.generate_report, project_id)


@router.get("/projects/{project_id}/report", summary="读取实时汇总的设计完整报告 Markdown")
def get_report(project_id: str) -> dict[str, Any]:
    return _call(design_workbench.build_report_markdown, project_id)


@router.get("/projects/{project_id}/export", summary="导出设计包（Markdown 报告，可下载）")
def export_report(project_id: str, download: bool = True) -> PlainTextResponse:
    report = _call(design_workbench.build_report_markdown, project_id)
    headers: dict[str, str] = {}
    if download:
        name = f"设计成果包_{report['project_name']}.md"
        headers["Content-Disposition"] = f"attachment; filename=\"design-package.md\"; filename*=UTF-8''{quote(name)}"
    return PlainTextResponse(report["markdown"], media_type="text/markdown; charset=utf-8", headers=headers)


@router.post("/projects/{project_id}/reviews", summary="登记内部 / 用户业务线 / 用户 IT 线评审意见")
def create_review(project_id: str, body: ReviewCreate) -> dict[str, Any]:
    return _call(design_workbench.add_review_comment, project_id, body.model_dump())


@router.patch("/projects/{project_id}/reviews/{comment_id}", summary="闭环内部意见或标注用户意见采纳 / 不采纳及理由")
def update_review(project_id: str, comment_id: int, body: ReviewUpdate) -> dict[str, Any]:
    return _call(design_workbench.update_review_comment, project_id, comment_id, body.model_dump())


@router.post("/projects/{project_id}/reviews/internal/signoff", summary="内部评审签出：要求报告已生成、三视角覆盖、问题全部闭环")
def internal_signoff(project_id: str, body: SignoffRequest) -> dict[str, Any]:
    return _call(design_workbench.sign_internal_review, project_id, body.model_dump())


@router.post("/projects/{project_id}/reviews/dual/complete", summary="确认用户业务线 + IT 线评审完成：要求双线有意见且全部处理")
def dual_complete(project_id: str, body: DualCompleteRequest) -> dict[str, Any]:
    return _call(design_workbench.complete_dual_review, project_id, body.model_dump())


@router.post("/projects/{project_id}/confirmation", summary="登记用户设计确认书；要求双线评审完成，确认后基线只读")
def save_confirmation(project_id: str, body: ConfirmationRequest) -> dict[str, Any]:
    return _call(design_workbench.save_confirmation, project_id, body.model_dump())


@router.post("/projects/{project_id}/changes", summary="登记独立设计变更；确认 / 发布后的基线解锁编辑")
def create_change(project_id: str, body: ChangeRequest) -> dict[str, Any]:
    return _call(design_workbench.register_change, project_id, body.model_dump())


@router.post("/projects/{project_id}/release", summary="发布不可变设计成果版本并移交生成阶段")
def release(project_id: str, body: ReleaseRequest) -> dict[str, Any]:
    return _call(design_workbench.release_project, project_id, body.model_dump())
