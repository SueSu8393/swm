"""初始化就绪（DKE）JSON API：项目、两本账、工作台导入与基线快照。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import dke_readiness as dke

router = APIRouter(prefix="/api/dke", tags=["dke · 初始化就绪"])


def _call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except dke.DkeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    industry: str = ""
    domain: str = ""
    level: str = ""
    region: str = ""
    target_user: str = ""
    task_boundary: str = ""
    deliverables: str = ""
    required_libraries: list[str] | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    industry: str | None = None
    domain: str | None = None
    level: str | None = None
    region: str | None = None
    target_user: str | None = None
    task_boundary: str | None = None
    deliverables: str | None = None
    required_libraries: list[str] | None = None


class ResourceCreate(BaseModel):
    library_code: str
    title: str = Field(min_length=1, max_length=500)
    source_url: str = ""
    publisher: str = ""
    published_at: str = ""
    genre: str = ""
    summary: str = ""
    origin: Literal["open", "closed"] = "open"


class KnowledgeCreate(BaseModel):
    element: str
    label: str = Field(min_length=1, max_length=500)
    summary: str = ""
    evidence: str = Field(min_length=1, max_length=4000)


class ActorCreate(BaseModel):
    kind: Literal["natural", "digital"]
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=160)
    capabilities: list[str] = Field(default_factory=list)
    credential: str = ""


class ReviewRequest(BaseModel):
    status: Literal["pending", "verified", "rejected"]


class M01ImportRequest(BaseModel):
    result: dict[str, Any]
    library_code: str | None = None


class M02ImportRequest(BaseModel):
    results: dict[str, Any]


class SnapshotRequest(BaseModel):
    created_by: str = "项目负责人"
    note: str = ""


@router.get("/catalog", summary="十八库、七元与四项基础能力目录")
def catalog() -> dict[str, Any]:
    return dke.catalog_payload()


@router.get("/overview", summary="初始化试点总览")
def overview() -> dict[str, Any]:
    return dke.get_overview()


@router.get("/projects", summary="项目列表（含就绪摘要）")
def projects() -> dict[str, Any]:
    items = dke.list_projects()
    return {"total": len(items), "items": items}


@router.post("/projects", status_code=201, summary="新建初始化项目")
def create_project(body: ProjectCreate) -> dict[str, Any]:
    return _call(dke.create_project, body.model_dump())


@router.get("/projects/{project_id}", summary="项目详情、两本账与就绪结论")
def project_detail(project_id: str) -> dict[str, Any]:
    return _call(dke.get_project_detail, project_id)


@router.patch("/projects/{project_id}", summary="更新范围或必需库")
def update_project(project_id: str, body: ProjectUpdate) -> dict[str, Any]:
    return _call(dke.update_project, project_id, body.model_dump(exclude_unset=True))


@router.post("/projects/{project_id}/resources", status_code=201, summary="登记一条资源（进入待核验）")
def add_resource(project_id: str, body: ResourceCreate) -> dict[str, Any]:
    return _call(dke.add_resource, project_id, body.model_dump())


@router.patch("/resources/{resource_id}", summary="核验／退回资源条目")
def review_resource(resource_id: int, body: ReviewRequest) -> dict[str, Any]:
    return _call(dke.review_resource, resource_id, body.status)


@router.post("/projects/{project_id}/knowledge", status_code=201, summary="手工登记主题知识（待核验）")
def add_knowledge(project_id: str, body: KnowledgeCreate) -> dict[str, Any]:
    return _call(dke.add_knowledge, project_id, body.model_dump())


@router.patch("/knowledge/{item_id}", summary="核验／退回主题知识条目")
def review_knowledge(item_id: int, body: ReviewRequest) -> dict[str, Any]:
    return _call(dke.review_knowledge, item_id, body.status)


@router.post("/projects/{project_id}/actors", status_code=201, summary="登记自然人或数字角色（待核验）")
def add_actor(project_id: str, body: ActorCreate) -> dict[str, Any]:
    return _call(dke.add_actor, project_id, body.model_dump())


@router.patch("/actors/{actor_id}", summary="核验／退回主体档案")
def review_actor(actor_id: int, body: ReviewRequest) -> dict[str, Any]:
    return _call(dke.review_actor, actor_id, body.status)


@router.post("/projects/{project_id}/import/m01", summary="保存 m01 成果到项目；execute 记录成为资源候选")
def import_m01(project_id: str, body: M01ImportRequest) -> dict[str, Any]:
    return _call(dke.import_m01, project_id, body.result, body.library_code)


@router.post("/projects/{project_id}/import/m02", summary="保存 m02 成果到项目；抽取主题知识候选")
def import_m02(project_id: str, body: M02ImportRequest) -> dict[str, Any]:
    return _call(dke.import_m02, project_id, body.results)


@router.post("/projects/{project_id}/snapshots", status_code=201, summary="通过门禁并冻结初始化基线快照")
def release_snapshot(project_id: str, body: SnapshotRequest) -> dict[str, Any]:
    return _call(dke.release_snapshot, project_id, body.model_dump())
