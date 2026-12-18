"""逻辑化存储（m03）工作台 API：大模型配置与四环节生成。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import llm, logical_storage

router = APIRouter(prefix="/api/m03", tags=["m03 · 逻辑化存储"])


class ConfigRequest(BaseModel):
    provider: str | None = Field(default=None, description="服务商 id，如 deepseek / dashscope / ollama")
    base_url: str | None = Field(default=None, description="OpenAI 兼容的 Base URL")
    model: str | None = Field(default=None, description="模型名称")
    api_key: str | None = Field(default=None, description="API Key；留空表示保留原值")
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=16, le=32000)
    clear_key: bool = False


class StageRequest(BaseModel):
    stage: Literal["info_classify", "data_map", "storage_select", "requirements"]
    payload: dict[str, Any] = Field(default_factory=dict)
    use_sample: bool = False


@router.get("/config", summary="读取大模型配置（Key 已掩码，与 m01 共用）")
def read_config() -> dict[str, Any]:
    return llm.public_config()


@router.post("/config", summary="保存大模型配置")
def write_config(body: ConfigRequest) -> dict[str, Any]:
    try:
        return llm.save_config(body.model_dump(exclude_unset=False))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/config/test", summary="测试大模型连通性")
def test_config() -> dict[str, Any]:
    try:
        return llm.test_connection()
    except llm.LLMNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/stage", summary="执行一个逻辑化存储环节")
def run_stage(body: StageRequest) -> dict[str, Any]:
    try:
        return logical_storage.run(body.stage, body.payload, use_sample=body.use_sample)
    except llm.LLMNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sample-brief", summary="获取内置示例任务（鲜虫草温湿度监管）")
def sample_brief() -> dict[str, str]:
    return logical_storage.sample_brief()
