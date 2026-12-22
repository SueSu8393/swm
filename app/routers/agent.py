"""SWM 全局智能体 API：模块上下文、配置、流式对话与分模块记忆。"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from functools import partial
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..services import global_agent

router = APIRouter(prefix="/api/agent", tags=["agent · 全局智能体"])


class AgentConfigRequest(BaseModel):
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    clear_key: bool = False


class ChatRequest(BaseModel):
    visitor_id: str = Field(min_length=8, max_length=64)
    path: str = Field(default="/", max_length=500)
    message: str = Field(min_length=1, max_length=8000)
    project_id: str | None = Field(default=None, max_length=80)
    ontology_id: str | None = Field(default=None, max_length=200)


def _raise(exc: Exception) -> None:
    if isinstance(exc, global_agent.GlobalAgentError):
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    raise exc


def _sse(payload: dict[str, Any]) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


@router.get("/meta", summary="当前模块的智能体身份、欢迎语、预设问题与运行模式")
def agent_meta(path: str = "/", project_id: str | None = None) -> dict[str, Any]:
    try:
        return global_agent.meta(path, project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/config", summary="读取智能体模型配置（Key 已掩码）")
def agent_config() -> dict[str, Any]:
    return global_agent.public_config()


@router.put("/config", summary="保存智能体模型配置（与本体智能体共享同一组设置）")
def save_agent_config(body: AgentConfigRequest) -> dict[str, Any]:
    try:
        return global_agent.save_config(body.model_dump())
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/config/test", summary="测试模型与 DeepSeek Harness 运行时连通性")
def test_agent_config() -> dict[str, Any]:
    try:
        return global_agent.test_config()
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.get("/history", summary="读取当前访客在当前模块的对话记忆")
def agent_history(visitor_id: str, path: str = "/", project_id: str | None = None) -> dict[str, Any]:
    try:
        return global_agent.history(visitor_id, path, project_id)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.delete("/history", summary="仅清空当前访客在当前模块的对话记忆")
def clear_agent_history(visitor_id: str, path: str = "/") -> dict[str, Any]:
    try:
        return global_agent.clear_history(visitor_id, path)
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/chat", summary="向全局智能体发送消息（JSON 响应，自动写入分模块记忆）")
def agent_chat(body: ChatRequest) -> dict[str, Any]:
    try:
        return global_agent.chat(
            visitor_id=body.visitor_id,
            path=body.path,
            message=body.message,
            project_id=body.project_id,
            ontology_id=body.ontology_id,
        )
    except Exception as exc:  # noqa: BLE001
        _raise(exc)
    raise AssertionError("unreachable")


@router.post("/chat/stream", summary="向全局智能体发送消息（SSE 事件流）")
async def agent_chat_stream(body: ChatRequest) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        yield _sse({"type": "stage", "message": "正在读取当前模块上下文"})
        try:
            result = await anyio.to_thread.run_sync(
                partial(
                    global_agent.chat,
                    visitor_id=body.visitor_id,
                    path=body.path,
                    message=body.message,
                    project_id=body.project_id,
                    ontology_id=body.ontology_id,
                )
            )
        except global_agent.GlobalAgentError as exc:
            yield _sse({"type": "error", "message": exc.message, "status": exc.status_code})
            return
        except Exception as exc:  # noqa: BLE001 - SSE 已开始，只能以 error 事件返回
            yield _sse({"type": "error", "message": f"智能体暂时无法回答：{exc}", "status": 500})
            return
        reply = result["reply"]
        # 模型调用在服务端完成后，以短片段回放为事件流，前端可获得逐步呈现的体验。
        step = 36
        for index in range(0, len(reply), step):
            yield _sse({"type": "delta", "delta": reply[index : index + step]})
            await asyncio.sleep(0.008)
        yield _sse({"type": "done", **result})

    return StreamingResponse(
        events(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
