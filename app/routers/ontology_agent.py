"""本体智能体 API：模型配置、样例与「材料 → 插入当前本体库」。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import ontology_agent

router = APIRouter(prefix="/api/ontology/agent", tags=["ontology · agent"])


class AgentConfigRequest(BaseModel):
    base_url: str | None = Field(default=None, description="OpenAI 兼容的模型服务 Base URL")
    model: str | None = Field(default=None, description="模型 ID")
    api_key: str | None = Field(default=None, description="API Key；留空表示保留原值")
    clear_key: bool = False


class AgentInsertRequest(BaseModel):
    instruction: str = Field(default="", description="一段话或 JSON / CSV 等数据结构")


def _raise(exc: Exception) -> None:
    if isinstance(exc, ontology_agent.OntologyAgentNotConfigured):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, ontology_agent.OntologyAgentError):
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=f"本体库 {exc.args[0] if exc.args else ''} 不存在") from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.get("/config", summary="读取本体智能体配置（Key 已掩码）")
def read_agent_config() -> dict[str, Any]:
    return ontology_agent.public_config()


@router.put("/config", summary="保存本体智能体配置")
def write_agent_config(body: AgentConfigRequest) -> dict[str, Any]:
    try:
        return ontology_agent.save_config(body.model_dump(exclude_unset=False))
    except Exception as exc:  # noqa: BLE001 - 统一映射为可读的 HTTP 错误
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/config/test", summary="测试 DeepSeek Harness 与模型连通性")
def test_agent_config() -> dict[str, Any]:
    try:
        return ontology_agent.test_connection()
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/samples", summary="本体智能体样例")
def agent_samples() -> dict[str, Any]:
    return {
        "samples": ontology_agent.samples(),
        "input_max_chars": ontology_agent.MAX_INSTRUCTION_CHARS,
        "runtime": ontology_agent.public_config().get("runtime"),
    }


@router.post("/{ontology_id}/insert", summary="用一段话或数据结构向当前本体库插入本体")
def agent_insert(ontology_id: str, body: AgentInsertRequest) -> dict[str, Any]:
    try:
        return ontology_agent.insert_from_instruction(ontology_id, body.instruction)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")
