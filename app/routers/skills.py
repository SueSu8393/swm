"""Skill 管理 API 与 Skill 驱动的设计项目 API。"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..services import design_domains, design_studio, global_agent, skills

router = APIRouter(prefix="/api", tags=["skills · 技能与设计工作区"])


def _raise(exc: Exception) -> None:
    if isinstance(exc, (skills.SkillError, design_studio.DesignStudioError, global_agent.GlobalAgentError)):
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    raise exc


class SkillPayload(BaseModel):
    code: str | None = Field(default=None, max_length=48)
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    version: str | None = Field(default=None, max_length=30)
    enabled: bool | None = None
    icon: str | None = None
    accent: str | None = None
    stages: list[dict[str, Any]] | None = None
    definition: dict[str, Any] | None = None


class ProjectCreate(BaseModel):
    skill_id: str | None = None
    preset_id: str = Field(default="", max_length=80)
    name: str = Field(default="", max_length=120)
    domain: str = Field(default="", max_length=120)


class ProjectUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class StageSave(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class StageDraft(BaseModel):
    instruction: str = Field(default="", max_length=1500)


def _attachment(filename: str) -> dict[str, str]:
    return {"Content-Disposition": f"attachment; filename=\"download\"; filename*=UTF-8''{quote(filename)}"}


# ---------------------------------------------------------------------------
# Skill 管理
# ---------------------------------------------------------------------------
@router.get("/skills", summary="Skill 列表")
def list_skills(include_disabled: bool = True) -> dict[str, Any]:
    items = skills.list_skills(include_disabled=include_disabled)
    return {"items": [skills.skill_public_view(item, include_definition=False) for item in items], "total": len(items)}


@router.post("/skills", status_code=201, summary="新建自定义 Skill")
def create_skill(body: SkillPayload) -> dict[str, Any]:
    if not body.name:
        raise HTTPException(status_code=422, detail="Skill 名称不能为空")
    data = body.model_dump(exclude_unset=True)
    try:
        return skills.skill_public_view(skills.create_skill(data))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/skills/{skill_id}", summary="读取 Skill 详情（含阶段、指令与字段契约）")
def get_skill(skill_id: str) -> dict[str, Any]:
    try:
        return skills.skill_public_view(skills.get_skill(skill_id))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.put("/skills/{skill_id}", summary="更新 Skill 基本信息、启停状态或流程定义")
def update_skill(skill_id: str, body: SkillPayload) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    try:
        return skills.skill_public_view(skills.update_skill(skill_id, data))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.patch("/skills/{skill_id}", summary="启停或局部修改 Skill")
def patch_skill(skill_id: str, body: SkillPayload) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    try:
        return skills.skill_public_view(skills.update_skill(skill_id, data))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.delete("/skills/{skill_id}", summary="删除未被项目使用的自定义 Skill")
def delete_skill(skill_id: str) -> dict[str, Any]:
    try:
        return skills.delete_skill(skill_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/skills/{skill_id}/duplicate", status_code=201, summary="复制 Skill（含内置 Skill）为可编辑副本")
def duplicate_skill(skill_id: str) -> dict[str, Any]:
    try:
        return skills.skill_public_view(skills.duplicate_skill(skill_id))
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/skills/{skill_id}/export", summary="导出 Skill 定义 JSON")
def export_skill(skill_id: str) -> Response:
    try:
        data = skills.export_skill(skill_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
        raise AssertionError("unreachable")
    return Response(content=data["content"], media_type=data["media_type"], headers=_attachment(data["filename"]))


# ---------------------------------------------------------------------------
# Skill 驱动的设计项目
# ---------------------------------------------------------------------------
@router.get("/skill-projects/domains", summary="领域模板列表（示例草案）")
def domain_presets() -> dict[str, Any]:
    items = design_domains.list_presets()
    return {"presets": items, "total": len(items)}


@router.get("/skill-projects", summary="设计项目列表")
def list_projects(skill_id: str | None = None) -> dict[str, Any]:
    items = design_studio.list_projects(skill_id=skill_id)
    return {"items": items, "total": len(items)}


@router.post("/skill-projects", status_code=201, summary="从领域模板或空白领域新建设计项目")
def create_project(body: ProjectCreate) -> dict[str, Any]:
    try:
        return design_studio.create_project(body.model_dump())
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/skill-projects/{project_id}", summary="读取项目、Skill 与六阶段最新内容")
def project_detail(project_id: str) -> dict[str, Any]:
    try:
        return design_studio.get_project_payload(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.patch("/skill-projects/{project_id}", summary="重命名设计项目")
def update_project(project_id: str, body: ProjectUpdate) -> dict[str, Any]:
    try:
        return design_studio.update_project(project_id, body.model_dump())
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.put("/skill-projects/{project_id}/stages/{stage_key}", summary="保存某一阶段并实时重算进度")
def save_stage(project_id: str, stage_key: str, body: StageSave) -> dict[str, Any]:
    try:
        return design_studio.save_stage(project_id, stage_key, body.values)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.delete("/skill-projects/{project_id}", summary="删除设计项目")
def delete_project(project_id: str) -> dict[str, Any]:
    try:
        return design_studio.delete_project(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/skill-projects/{project_id}/stages/{stage_key}/draft", summary="由全局智能体起草当前阶段（返回建议，不直接保存）")
def draft_stage(project_id: str, stage_key: str, body: StageDraft) -> dict[str, Any]:
    try:
        return global_agent.draft_stage(project_id, stage_key, body.instruction)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/skill-projects/{project_id}/document", summary="预览当前设计文档 Markdown")
def preview_document(project_id: str) -> dict[str, Any]:
    try:
        data = design_studio.build_document(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
        raise AssertionError("unreachable")
    return {"project_id": project_id, **data}


@router.get("/skill-projects/{project_id}/export/document", summary="下载设计文档（Markdown）")
def export_document(project_id: str) -> Response:
    try:
        data = design_studio.build_document(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
        raise AssertionError("unreachable")
    return Response(
        content=data["markdown"].encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers=_attachment(data["filename"]),
    )


@router.get("/skill-projects/{project_id}/ontology", summary="预览 OWL/TTL 模型文本")
def preview_ontology(project_id: str) -> dict[str, Any]:
    try:
        data = design_studio.build_ttl_export(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
        raise AssertionError("unreachable")
    return {"project_id": project_id, **data}


@router.get("/skill-projects/{project_id}/export/ontology.ttl", summary="下载 OWL 2 Turtle 领域模型（.ttl）")
def export_ontology(project_id: str) -> Response:
    try:
        data = design_studio.build_ttl_export(project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
        raise AssertionError("unreachable")
    return Response(
        content=data["ttl"].encode("utf-8"),
        media_type="text/turtle; charset=utf-8",
        headers=_attachment(data["filename"]),
    )
