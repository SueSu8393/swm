"""系统设置 API：统一的大模型接入配置。

页面写入的仍是 :mod:`app.services.llm` 维护的 ``llm.*`` 设置，因此
m01–m08 方法工作台无需任何迁移即可立即使用新配置；尚未单独配置的
SWM 全局智能体 / 本体智能体也会自动继承。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import llm, ontology_agent

router = APIRouter(prefix="/api/settings", tags=["settings · 系统设置"])


class LLMConfigRequest(BaseModel):
    provider: str | None = Field(default=None, description="服务商 id，如 deepseek / dashscope / ollama")
    base_url: str | None = Field(default=None, description="OpenAI 兼容的 Base URL")
    model: str | None = Field(default=None, description="模型名称")
    api_key: str | None = Field(default=None, description="API Key；留空表示保留原值")
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=16, le=32000)
    clear_key: bool = False


def _applications(shared: dict[str, Any]) -> list[dict[str, Any]]:
    """说明一份平台配置会被哪些能力使用，以及智能体是否另行覆盖。"""

    try:
        agent = ontology_agent.get_config()
    except Exception:  # noqa: BLE001 - 概览失败不应阻断设置读取
        agent = {}
    agent_follows = bool(agent) and all(
        agent.get(field) == shared.get(field) for field in ("base_url", "model", "api_key")
    )
    agent_status = "inherits" if agent_follows else "override"
    return [
        {
            "id": "methods",
            "name": "八种生产方法工作台",
            "meta": "m01 – m08 · 模型生成环节",
            "status": "direct",
            "shares": True,
        },
        {
            "id": "global_agent",
            "name": "SWM 全局智能体",
            "meta": "全站悬浮入口 · 分模块对话",
            "status": agent_status,
            "shares": agent_follows,
        },
        {
            "id": "ontology_agent",
            "name": "本体智能体",
            "meta": "本体工作台 · 草案生成",
            "status": agent_status,
            "shares": agent_follows,
        },
    ]


def settings_payload() -> dict[str, Any]:
    """读取生效配置，并附上应用范围；绝不包含明文 Key。"""

    cfg = llm.get_config()
    data = llm.public_config()
    data["applications"] = _applications(cfg)
    data["agent_override"] = any(app["status"] == "override" for app in data["applications"])
    return data


@router.get("/llm", summary="读取平台大模型接入配置（Key 仅返回掩码）")
def read_llm_settings() -> dict[str, Any]:
    return settings_payload()


@router.put("/llm", summary="保存平台大模型接入配置")
@router.post("/llm", include_in_schema=False)
def save_llm_settings(body: LLMConfigRequest) -> dict[str, Any]:
    try:
        llm.save_config(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return settings_payload()


@router.post("/llm/test", summary="测试大模型配置连通性（可测试未保存的表单草稿）")
def test_llm_settings(body: LLMConfigRequest | None = None) -> dict[str, Any]:
    draft = body.model_dump(exclude_unset=True) if body is not None else None
    try:
        return llm.test_connection(draft)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except llm.LLMNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
