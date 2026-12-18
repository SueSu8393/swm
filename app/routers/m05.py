"""数量化计算（m05）工作台 API：大模型配置与四环节生成。"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import llm, quantitative_computation

router = APIRouter(prefix="/api/m05", tags=["m05 · 数量化计算"])


class ConfigRequest(BaseModel):
    provider: str | None = Field(default=None, description="服务商 id，如 deepseek / dashscope / ollama")
    base_url: str | None = Field(default=None, description="OpenAI 兼容的 Base URL")
    model: str | None = Field(default=None, description="模型名称")
    api_key: str | None = Field(default=None, description="API Key；留空表示保留原值")
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=16, le=32000)
    clear_key: bool = False


class StageRequest(BaseModel):
    stage: Literal["indicators", "model", "algorithm", "solve"]
    payload: dict[str, Any] = Field(default_factory=dict)
    use_sample: bool = False


@router.get("/config", summary="读取大模型配置（Key 已掩码）")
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


@router.post("/stage", summary="执行一个数量化计算环节")
def run_stage(body: StageRequest) -> dict[str, Any]:
    try:
        return quantitative_computation.run(body.stage, body.payload, use_sample=body.use_sample)
    except llm.LLMNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sample-material", summary="获取内置示例素材")
def sample_material() -> dict[str, str]:
    return quantitative_computation.sample_materials()
